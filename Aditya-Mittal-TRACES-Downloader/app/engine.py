"""Download engine: runs in a worker thread, supports pause / resume / stop,
automatic retries, and reports live progress to the GUI through a queue."""
from __future__ import annotations

import queue
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import converter, organizer, years
from .database import (AVAILABLE, COMPLETED, DOWNLOADED, FAILED, MANUAL, NO_DATA, QUEUED, REQUESTED,
                       Database)
from .log_setup import log
from .portal import selectors as selmod
from .portal.base import (CaptchaError, Interaction, LoginError, ManualAttention, NoDataError,
                          PortalError, UserAbort, classify_status)
from .security import Vault
from .selection import Job

MODE_FULL = "full"          # START DOWNLOAD
MODE_MISSING = "missing"    # DOWNLOAD MISSING ONLY
MODE_RETRY = "retry"        # RETRY FAILED
MODE_REFRESH = "refresh"    # REFRESH STATUS (no new requests)
MODE_VALIDATE = "validate"  # credential check only

MODE_NAMES = {MODE_FULL: "Start download", MODE_MISSING: "Download missing only",
              MODE_RETRY: "Retry failed", MODE_REFRESH: "Refresh status", MODE_VALIDATE: "Validate logins"}


@dataclass
class Progress:
    running: bool = False
    paused: bool = False
    mode: str = ""
    client: str = ""
    tan: str = ""
    fy: str = ""
    quarter: str = ""
    form: str = ""
    operation: str = "Idle"
    done: int = 0
    total: int = 0
    client_done: int = 0
    client_total: int = 0
    clients_done: int = 0
    clients_total: int = 0
    ok: int = 0
    failed: int = 0
    pending: int = 0
    manual: int = 0
    started: float = 0.0
    messages: list[str] = field(default_factory=list)


class Engine:
    def __init__(self, db: Database, vault: Vault, settings, ui: Interaction,
                 portal_factory: Optional[Callable] = None):
        self.db = db
        self.vault = vault
        self.s = settings
        self.ui = ui
        self.portal_factory = portal_factory
        self.events: "queue.Queue[Progress]" = queue.Queue()
        self._pause = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.p = Progress()
        self.use_dsc = False   # sign PDFs with DSC - only ever True for a single-client run
        self._relogins: dict = {}

    # ------------------------------------------------------------------ control
    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def pause(self) -> None:
        if self.running:
            self._pause.set()
            self.p.paused = True
            self._emit("Paused - current step will finish first")

    def resume(self) -> None:
        self._pause.clear()
        self.p.paused = False
        self._emit("Resumed")

    def stop(self) -> None:
        if self.running:
            self._stop.set()
            self._pause.clear()
            self._emit("Stopping after the current step...")

    def checkpoint(self) -> None:
        """Called between steps: honour pause and stop."""
        while self._pause.is_set() and not self._stop.is_set():
            time.sleep(0.3)
        if self._stop.is_set():
            raise UserAbort("Stopped by user")

    def _emit(self, op: str | None = None, **kw) -> None:
        if op:
            self.p.operation = op
        for k, v in kw.items():
            setattr(self.p, k, v)
        snap = Progress(**{k: getattr(self.p, k) for k in Progress.__dataclass_fields__})
        self.events.put(snap)

    # ------------------------------------------------------------------ planning
    def plan(self, mode: str, jobs: list[Job], client_ids: list[int]) -> "OrderedDict[int, list[int]]":
        """Return {client_id: [task ids]} to work on."""
        plan: "OrderedDict[int, list[int]]" = OrderedDict()
        if mode in (MODE_FULL, MODE_MISSING):
            for j in jobs:
                t = self.db.ensure_task(j.client_id, j.fy, j.quarter, j.form, j.statement)
                if mode == MODE_MISSING and t["status"] in (COMPLETED, NO_DATA):
                    continue
                if mode == MODE_FULL and t["status"] in (COMPLETED, FAILED, MANUAL, NO_DATA, "SKIPPED"):
                    # re-download: keep request history, start fresh
                    self.db.update_task(t["id"], "REQUEUED", f"{MODE_NAMES[mode]}",
                                        status=QUEUED, request_no=None, last_error=None, attempts=0)
                plan.setdefault(j.client_id, []).append(t["id"])
            # One login per client: also finish anything still pending for these clients from earlier
            # runs (requested / downloaded / awaiting PDF) in the same session - no separate REFRESH login.
            for cid, ids in plan.items():
                for t in self.db.tasks_view(statuses=[REQUESTED, AVAILABLE, DOWNLOADED, MANUAL], client_id=cid):
                    if t["id"] in ids:
                        continue
                    if t["status"] == MANUAL and not (t["zip_path"] or t["request_no"]):
                        continue
                    ids.append(t["id"])
        elif mode == MODE_RETRY:
            for t in self.db.tasks_view(statuses=[FAILED, MANUAL]):
                if client_ids and t["client_id"] not in client_ids:
                    continue
                if t["status"] == MANUAL and t["request_no"]:
                    # manual attention after download (conversion) - just re-check
                    plan.setdefault(t["client_id"], []).append(t["id"])
                    continue
                self.db.update_task(t["id"], "RETRY", "queued for retry", status=QUEUED, request_no=None,
                                    last_error=None)
                plan.setdefault(t["client_id"], []).append(t["id"])
        elif mode == MODE_REFRESH:
            for t in self.db.tasks_view(statuses=[REQUESTED, AVAILABLE, DOWNLOADED, MANUAL]):
                if client_ids and t["client_id"] not in client_ids:
                    continue
                if t["status"] == MANUAL and not t["request_no"]:
                    continue
                plan.setdefault(t["client_id"], []).append(t["id"])
        elif mode == MODE_VALIDATE:
            for cid in client_ids:
                plan[cid] = []
        # active clients only
        for cid in list(plan):
            c = self.db.client(cid)
            if not c or not c["active"] or c["deleted"]:
                plan.pop(cid)
        # within a client: new-portal items first, then old-portal ones; grouped by form / year / quarter
        first = years.parse_year(self.s.get("new_act_first_tax_year"))
        for cid, ids in plan.items():
            rows = {i: self.db.task(i) for i in ids}
            ids.sort(key=lambda i: (years.parse_year(rows[i]["fy"]) < first, rows[i]["form"],
                                    years.parse_year(rows[i]["fy"]), rows[i]["quarter"], rows[i]["statement"]))
        return plan

    # ------------------------------------------------------------------ run
    def start(self, mode: str, jobs: list[Job], client_ids: list[int]) -> int:
        if self.running:
            raise RuntimeError("A download session is already running")
        plan = self.plan(mode, jobs, client_ids)
        # DSC signing needs the person (token PIN), so it is only allowed when one client is processed
        self.use_dsc = bool(self.s.get("pdf_dsc")) and len(plan) == 1
        total = sum(len(v) for v in plan.values()) if mode != MODE_VALIDATE else len(plan)
        self._stop.clear()
        self._pause.clear()
        self.p = Progress(running=True, mode=mode, total=total, clients_total=len(plan), started=time.time())
        self._thread = threading.Thread(target=self._run, args=(mode, plan), daemon=True, name="engine")
        self._thread.start()
        return total

    def _new_portal(self):
        if self.portal_factory:
            return self.portal_factory()
        sels = selmod.load()
        if self.s.get("portal_mode") == "simulation":
            from .portal.simulation import SimulatedPortal
            return SimulatedPortal(self.s, sels, self.checkpoint)
        from .portal.traces import TracesPortal
        return TracesPortal(self.s, sels, self.checkpoint)

    def _run(self, mode: str, plan: "OrderedDict[int, list[int]]") -> None:
        run_id = self.db.start_run(mode)
        log.info("=== %s started: %d client(s), %d item(s) [%s mode] ===", MODE_NAMES[mode],
                 len(plan), self.p.total, self.s.get("portal_mode"))
        self._emit("Starting")
        portal = None
        aborted = False
        try:
            if not plan:
                self._emit("Nothing to do for the current selection")
                log.info("Nothing to do.")
                return
            portal = self._new_portal()
            self._emit("Opening browser")
            portal.open()
            items = list(plan.items())
            if (self.s.get("login_first", True) and len(items) > 1 and mode != MODE_VALIDATE
                    and hasattr(portal, "new_session")):
                self._run_login_rounds(portal, items, mode)
                items = []
            for n, (cid, task_ids) in enumerate(items):
                self.checkpoint()
                c = self.db.client(cid)
                self._emit(f"Client {n + 1}/{len(plan)}", client=c["name"], tan=c["tan"], fy="", quarter="",
                           form="", client_done=0, client_total=len(task_ids))
                try:
                    self._process_client(portal, c, task_ids, mode)
                except UserAbort:
                    raise
                except Exception as exc:  # safety net - never kill the whole run for one client
                    log.exception("Unexpected error for %s: %s", c["name"], exc)
                    for tid in task_ids:
                        t = self.db.task(tid)
                        if t and t["status"] in (QUEUED,):
                            self._fail(tid, f"Unexpected error: {exc}")
                self.p.clients_done += 1
                self._emit()
                if n < len(plan) - 1:
                    self._sleep(float(self.s.get("delay_between_clients_s") or 0))
        except UserAbort as exc:
            aborted = True
            log.warning("Session stopped: %s", exc)
        except Exception as exc:
            log.exception("Session failed: %s", exc)
            self.ui.notify(f"Download session failed: {exc}")
        finally:
            if portal:
                try:
                    portal.close()
                except Exception:
                    pass
            try:
                from . import pdf_utility
                pdf_utility.shutdown()
            except Exception:
                pass
            summary = {"ok": self.p.ok, "failed": self.p.failed, "pending": self.p.pending,
                       "manual": self.p.manual, "aborted": aborted}
            self.db.end_run(run_id, summary)
            elapsed = int(time.time() - self.p.started)
            log.info("=== %s %s in %ds: %d completed, %d pending, %d failed, %d need attention ===",
                     MODE_NAMES[mode], "stopped" if aborted else "finished", elapsed,
                     self.p.ok, self.p.pending, self.p.failed, self.p.manual)
            self._emit("Stopped" if aborted else "Finished", running=False, paused=False)

    def _run_login_rounds(self, portal, items, mode: str) -> None:
        """Multi-client START: type all CAPTCHAs of a round up front, then everything runs unattended.
        Each client gets its own browser session so logins never mix."""
        size = max(1, int(self.s.get("login_batch_size") or 10))
        rounds = (len(items) + size - 1) // size
        for r in range(rounds):
            chunk = items[r * size:(r + 1) * size]
            log.info("=== CAPTCHA round %d/%d: logging in %d client(s) ===", r + 1, rounds, len(chunk))
            ready = []
            for k, (cid, task_ids) in enumerate(chunk):
                self.checkpoint()
                c = self.db.client(cid)
                self._emit(f"CAPTCHA round {r + 1}/{rounds}: login {k + 1}/{len(chunk)}", client=c["name"],
                           tan=c["tan"], fy="", quarter="", form="", client_done=0, client_total=len(task_ids))
                portal.new_session(cid)
                try:
                    ok = self._login_client(portal, c, task_ids)
                except UserAbort:
                    raise
                except Exception as exc:
                    log.exception("Login error for %s: %s", c["name"], exc)
                    self._fail_all([t for t in task_ids if self.db.task(t)["status"] == QUEUED], f"Login error: {exc}")
                    ok = False
                if ok:
                    ready.append((cid, task_ids))
                else:
                    portal.close_session(cid)
                    self.p.clients_done += 1
            if ready:
                log.info("All logins of round %d done - continuing unattended for %d client(s)", r + 1, len(ready))
                self.ui_notify_unattended(len(ready))
            for n, (cid, task_ids) in enumerate(ready):
                self.checkpoint()
                c = self.db.client(cid)
                self._emit(f"Client {n + 1}/{len(ready)} (round {r + 1}/{rounds}) - unattended", client=c["name"],
                           tan=c["tan"], fy="", quarter="", form="", client_done=0, client_total=len(task_ids))
                portal.use_session(cid)
                try:
                    self._work_client(portal, c, task_ids, mode)
                except UserAbort:
                    raise
                except Exception as exc:
                    log.exception("Unexpected error for %s: %s", c["name"], exc)
                    for tid in task_ids:
                        t = self.db.task(tid)
                        if t and t["status"] == QUEUED:
                            self._fail(tid, f"Unexpected error: {exc}")
                finally:
                    portal.close_session(cid)
                self.p.clients_done += 1
                self._emit()

    def ui_notify_unattended(self, n: int) -> None:
        self._emit(f"All CAPTCHAs typed - {n} client(s) now run unattended")

    def _sleep(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            self.checkpoint()
            time.sleep(0.2)

    def _retry(self, what: str, fn, *, retries: Optional[int] = None):
        """Retry transient PortalErrors with linear backoff. Non-retryable errors pass through."""
        n = int(self.s.get("max_retries") if retries is None else retries)
        delay = float(self.s.get("retry_backoff_s") or 3)
        last: Exception | None = None
        for attempt in range(1, n + 2):
            self.checkpoint()
            try:
                return fn()
            except (LoginError, NoDataError, ManualAttention, UserAbort):
                raise
            except PortalError as exc:
                last = exc
                if attempt <= n:
                    log.warning("%s failed (attempt %d/%d): %s - retrying", what, attempt, n + 1, exc)
                    self._sleep(delay * attempt)
            except Exception as exc:  # playwright timeouts etc.
                last = PortalError(str(exc).splitlines()[0][:300])
                if attempt <= n:
                    log.warning("%s error (attempt %d/%d): %s - retrying", what, attempt, n + 1, last)
                    self._sleep(delay * attempt)
        raise last or PortalError(what)

    # ------------------------------------------------------------------ per client
    def _login_client(self, portal, c, task_ids: list[int]) -> bool:
        """Log one client in (CAPTCHA typed by the user). False = its items were marked failed."""
        ctx = f"{c['name']} ({c['tan']})"
        try:
            password = self.vault.decrypt(c["enc_password"])
        except RuntimeError as exc:
            password = ""
            log.error("%s: %s", ctx, exc)
        if not password:
            msg = "No password stored - import the client Excel with the password"
            log.error("%s: %s", ctx, msg)
            self._fail_all(task_ids, msg)
            self.db.set_client_flag(c["id"], last_login_error=msg)
            return False

        # ---- login (CAPTCHA errors retried, credential errors not)
        self._emit("Logging in")
        log.info("%s: logging in as %s", ctx, c["user_id"])
        try:
            self._retry("Login", lambda: portal.login(c["user_id"], password, c["tan"], self.ui, ctx),
                        retries=max(2, int(self.s.get("max_retries"))))
        except LoginError as exc:
            log.error("%s: login rejected - %s", ctx, exc)
            self.db.set_client_flag(c["id"], last_login_error=str(exc))
            self.db.add_history("LOGIN_FAILED", str(exc), client_id=c["id"])
            self._fail_all(task_ids, f"Login failed: {exc}")
            return False
        except PortalError as exc:
            log.error("%s: could not log in - %s", ctx, exc)
            self.db.add_history("LOGIN_FAILED", str(exc), client_id=c["id"])
            self._fail_all(task_ids, f"Login failed: {exc}")
            return False
        self.db.set_client_flag(c["id"], last_login_ok=time.strftime("%Y-%m-%d %H:%M:%S"), last_login_error=None)
        self.db.add_history("LOGIN_OK", "", client_id=c["id"])
        log.info("%s: login successful - processing %d item(s) in this one session", ctx, len(task_ids))
        self._relogins[c["id"]] = lambda: portal.login(c["user_id"], password, c["tan"], self.ui,
                                                       ctx + "\n(TRACES ended the session - log in again to continue)")
        return True

    def _process_client(self, portal, c, task_ids: list[int], mode: str) -> None:
        if self._login_client(portal, c, task_ids):
            self._work_client(portal, c, task_ids, mode)

    def _work_client(self, portal, c, task_ids: list[int], mode: str) -> None:
        """Everything after login for one client, ending with its logout."""
        ctx = f"{c['name']} ({c['tan']})"
        self._relogin = self._relogins.get(c["id"])
        self._session_ctx = (c, ctx)
        self._converted_now: set = set()

        try:
            if mode == MODE_VALIDATE:
                self.p.done += 1
                self.p.ok += 1
                return
            # ---- phase 1: submit requests
            self._resubmitted: set = set()
            self._submitted_now: set = set()      # tasks whose TRACES request was made in THIS run
            for tid in task_ids:
                t = self.db.task(tid)
                # START / MISSING always initiate a fresh request - also for periods still pending
                # from an earlier run (their old request may have expired on TRACES)
                if not (t["status"] == QUEUED or
                        (mode in (MODE_FULL, MODE_MISSING) and t["status"] in (REQUESTED, AVAILABLE))):
                    continue
                self.checkpoint()
                self._ensure_session(portal)
                self._submit(portal, c, t, ctx)
            # ---- phase 2: download in the same session. TRACES usually prepares the file within
            # seconds, so keep checking for a while (ready_wait_s) and download each file as soon as it
            # is Available. Very large files that take longer stay REQUESTED for REFRESH STATUS.
            waiting = [tid for tid in task_ids if self.db.task(tid)["status"] in (REQUESTED, AVAILABLE)]
            if waiting:
                if hasattr(portal, "want_sites"):
                    first = years.parse_year(self.s.get("new_act_first_tax_year"))
                    portal.want_sites = {"new" if years.parse_year(self.db.task(t)["fy"]) >= first else "old"
                                         for t in waiting}
                wait_s = float(self.s.get("ready_wait_s") or 0) if mode != MODE_REFRESH else 0
                poll_s = max(3.0, float(self.s.get("ready_poll_s") or 10))
                deadline = time.time() + wait_s
                first_pass = True
                while waiting:
                    if not first_pass:
                        left = int(deadline - time.time())
                        self._emit(f"Waiting for TRACES to prepare {len(waiting)} file(s) (up to {left}s)")
                        self._sleep(poll_s)
                    first_pass = False
                    self._emit("Checking requested files", fy="", quarter="", form="")
                    self._ensure_session(portal)
                    try:
                        rows = self._retry("Read Requested Downloads", portal.list_requests)
                    except PortalError as exc:
                        log.warning("%s: could not read Requested Downloads: %s", ctx, exc)
                        rows = []
                    by_no = {r.request_no: r for r in rows}
                    for tid in waiting:
                        self.checkpoint()
                        if self._check_and_download(portal, c, self.db.task(tid), by_no, ctx):
                            # a new request was initiated just now - give TRACES time to prepare it
                            deadline = max(deadline, time.time() + max(wait_s, 120.0))
                        t = self.db.task(tid)
                        if t["status"] == DOWNLOADED:   # convert immediately - no button needed
                            self._convert(c, t, ctx)
                            self._converted_now.add(tid)
                    waiting = [tid for tid in waiting if self.db.task(tid)["status"] in (REQUESTED, AVAILABLE)]
                    if time.time() >= deadline:
                        break
                for tid in waiting:
                    log.info("%s: %s still being prepared by TRACES - use REFRESH STATUS later",
                             ctx, self._label(self.db.task(tid)))
            # ---- phase 3: conversion for anything downloaded earlier
            for tid in task_ids:
                t = self.db.task(tid)
                if tid in self._converted_now:
                    continue
                if t["status"] in (DOWNLOADED,) or (t["status"] == MANUAL and t["zip_path"]):
                    self._convert(c, t, ctx)
            # ---- tally
            for tid in task_ids:
                self._tally(self.db.task(tid))
        finally:
            try:
                portal.logout()
            except Exception:
                pass
            log.info("%s: logged out", ctx)

    def _ensure_session(self, portal) -> None:
        """If TRACES silently logged the client out (idle timeout), log in again once and carry on
        with the remaining items instead of failing them."""
        check = getattr(portal, "session_expired", None)
        if not check:
            return
        try:
            expired = check()
        except Exception:
            expired = False
        if not expired:
            return
        c, ctx = self._session_ctx
        log.warning("%s: TRACES session expired - logging in again to continue", ctx)
        self.db.add_history("SESSION_RESUMED", "session expired during run", client_id=c["id"])
        self._retry("Re-login", self._relogin, retries=2)

    def _tally(self, t) -> None:
        st = t["status"]
        self.p.done += 1
        self.p.client_done += 1
        if st == COMPLETED:
            self.p.ok += 1
        elif st == FAILED:
            self.p.failed += 1
        elif st == MANUAL:
            self.p.manual += 1
        elif st in (REQUESTED, AVAILABLE, DOWNLOADED, QUEUED):
            self.p.pending += 1
        self._emit()

    def _fail_all(self, task_ids: list[int], msg: str) -> None:
        if not task_ids:  # validate mode
            self.p.done += 1
            self.p.failed += 1
            self._emit()
        for tid in task_ids:
            self._fail(tid, msg)
            self._tally(self.db.task(tid))

    def _fail(self, tid: int, msg: str) -> None:
        t = self.db.task(tid)
        self.db.update_task(tid, "FAILED", msg, status=FAILED, last_error=msg[:500],
                            attempts=(t["attempts"] or 0) + 1)

    def _label(self, t) -> str:
        pf = years.portal_form(t["form"], t["fy"], t["statement"], self.s.get("new_act_first_tax_year"))
        return f"{pf.portal_name} {pf.year} {t['quarter']} {pf.statement}"

    def _submit(self, portal, c, t, ctx: str) -> None:
        pf = years.portal_form(t["form"], t["fy"], t["statement"], self.s.get("new_act_first_tax_year"))
        label = self._label(t)
        self._emit(f"Submitting request: {label}", fy=t["fy"], quarter=t["quarter"],
                   form=f"Form {t['form']} ({pf.portal_name})")
        kyc = self.db.kyc(c["id"], t["fy"], t["quarter"], t["statement"]) or \
            self.db.kyc(c["id"], t["fy"], t["quarter"], pf.statement)
        try:
            out = self._retry(f"Request {label}",
                              lambda: portal.request_certificate(pf, t["quarter"], kyc, self.ui,
                                                                 f"{ctx}\n{label}"))
            self.db.update_task(t["id"], "REQUESTED", f"Request no. {out.request_no} {out.message}".strip(),
                                status=REQUESTED, request_no=out.request_no,
                                requested_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                                attempts=(t["attempts"] or 0) + 1, last_error=None)
            log.info("%s: %s requested - request no. %s", ctx, label, out.request_no)
            self.__dict__.setdefault("_submitted_now", set()).add(t["id"])
        except NoDataError as exc:
            self.db.update_task(t["id"], "NO_DATA", str(exc), status=NO_DATA, last_error=str(exc)[:500])
            log.info("%s: %s - NO DATA, quarter skipped (%s)", ctx, label, exc)
        except ManualAttention as exc:
            self.db.update_task(t["id"], "MANUAL", str(exc), status=MANUAL, last_error=str(exc)[:500])
            log.warning("%s: %s needs manual attention - %s", ctx, label, exc)
        except PortalError as exc:
            shot = portal.screenshot(f"{c['tan']}_{t['fy']}_{t['quarter']}_{t['form']}")
            self._fail(t["id"], f"{exc}" + (f" (screenshot: {shot.name})" if shot else ""))
            log.error("%s: %s request failed - %s", ctx, label, exc)

    def _rerequest(self, portal, c, t, ctx: str, why: str) -> bool:
        """The earlier TRACES request can no longer be downloaded (link expired / no Download button):
        initiate a new one in the same login. Done once per period per run."""
        seen = getattr(self, "_resubmitted", set())
        if t["id"] in seen:
            self._fail(t["id"], f"{why} - a new request was already made in this run; try REFRESH STATUS later")
            log.error("%s: %s - %s (new request also not downloadable yet)", ctx, self._label(t), why)
            return False
        seen.add(t["id"])
        self._resubmitted = seen
        log.info("%s: %s - %s; initiating a new request now", ctx, self._label(t), why)
        self._ensure_session(portal)
        self._submit(portal, c, self.db.task(t["id"]), ctx)
        return self.db.task(t["id"])["status"] == REQUESTED

    def _check_and_download(self, portal, c, t, by_no: dict, ctx: str) -> bool:
        """Returns True when a new request had to be initiated (caller waits longer)."""
        label = self._label(t)
        self._emit(f"Checking status: {label}", fy=t["fy"], quarter=t["quarter"], form=f"Form {t['form']}")
        row = by_no.get(str(t["request_no"]))
        if not row:
            log.info("%s: %s request %s not yet listed on TRACES", ctx, label, t["request_no"])
            return False
        st = classify_status(row.status)
        if st == "REQUESTED":
            log.info("%s: %s request %s - %s (waiting)", ctx, label, t["request_no"], row.status)
            return False
        if st == "NO_DATA":
            self.db.update_task(t["id"], "NO_DATA", row.status, status=NO_DATA, last_error=row.status)
            return False
        if st in ("FAILED", "EXPIRED"):
            if t["id"] in getattr(self, "_submitted_now", set()):
                # we initiated this request minutes ago: an expired / old status belongs to an OLDER card
                # for the same period (TRACES keeps them) - ours is still being prepared
                log.info("%s: %s request %s - new request not listed yet (older card: %s); waiting",
                         ctx, label, t["request_no"], row.status)
                return False
            return self._rerequest(portal, c, t, ctx, f"earlier request is {row.status} (link no longer valid)")
        # available -> download
        self.db.update_task(t["id"], "AVAILABLE", "", status=AVAILABLE)
        folder = organizer.task_folder(self.s, c["name"], c["tan"], t["fy"], t["quarter"], t["form"],
                                       t["statement"])
        self._emit(f"Downloading: {label}")
        try:
            path = self._retry(f"Download {label}",
                               lambda: portal.download(str(t["request_no"]), organizer.source_dir(folder)))
            import re as _re
            rid = _re.search(r"_(\d{6,})_", Path(path).name)   # new portal: TRACES request id is in the file name
            detail = Path(path).name + (f" (TRACES request ID {rid.group(1)})" if rid else "")
            replaced = self._replace_old_files(folder, Path(path)) if self.s.get("replace_old_files", True) else 0
            if replaced:
                detail += f" - replaced {replaced} old file(s)"
            self.db.update_task(t["id"], "DOWNLOADED", detail, status=DOWNLOADED,
                                zip_path=str(path), output_dir=str(folder), pdf_count=0)
            log.info("%s: %s downloaded (%s)%s", ctx, label, Path(path).name,
                     f" - {replaced} old file(s) of this period replaced" if replaced else "")
        except PortalError as exc:
            if "not found" in str(exc).lower():
                # TRACES shows the period but offers no Download button (old request, expired link)
                return self._rerequest(portal, c, t, ctx, f"no Download button on TRACES ({row.status})")
            self._fail(t["id"], f"Download failed: {exc}")
            log.error("%s: %s download failed - %s", ctx, label, exc)
        return False

    @staticmethod
    def _replace_old_files(folder: Path, new_zip: Path) -> int:
        """A fresh download replaces the previous one for the same client / form / year / quarter:
        older ZIPs in _TRACES_zip and the PDFs made from them are removed (only inside this period folder)."""
        removed = 0
        folder = Path(folder)
        if not folder.exists():
            return 0
        src = organizer.source_dir(folder)
        for z in src.glob("*.zip") if src.exists() else []:
            if z.resolve() != Path(new_zip).resolve():
                try:
                    z.unlink(); removed += 1
                except OSError:
                    pass
        for pdf in folder.rglob("*.pdf"):
            if src in pdf.parents:
                continue
            try:
                pdf.unlink(); removed += 1
            except OSError:
                pass
        for sub in [p for p in folder.iterdir() if p.is_dir() and not p.name.startswith("_")]:
            try:
                if not any(sub.rglob("*")):
                    sub.rmdir()
            except OSError:
                pass
        return removed

    def _convert(self, c, t, ctx: str) -> None:
        label = self._label(t)
        folder = Path(t["output_dir"]) if t["output_dir"] else organizer.task_folder(
            self.s, c["name"], c["tan"], t["fy"], t["quarter"], t["form"], t["statement"])
        try:
            from .pdf_utility import flatten_pdfs
            flatten_pdfs(folder)
        except Exception:
            pass
        existing = organizer.pdfs_in(folder)
        if existing:
            self.db.update_task(t["id"], "COMPLETED", f"{len(existing)} PDF(s) found", status=COMPLETED,
                                pdf_count=len(existing), last_error=None)
            log.info("%s: %s completed - %d PDF(s)", ctx, label, len(existing))
            return
        self._emit(f"Generating PDFs: {label}")
        zip_path = Path(t["zip_path"])
        if zip_path.suffix.lower() == ".pdf" and zip_path.exists():
            # new portal may deliver ready PDF certificates: just file them
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / zip_path.name
            zip_path.replace(target)
            self.db.update_task(t["id"], "COMPLETED", "PDF downloaded directly", status=COMPLETED, pdf_count=1,
                                zip_path=str(target), last_error=None)
            log.info("%s: %s completed - PDF downloaded", ctx, label)
            return
        if zip_path.suffix.lower() == ".zip" and zip_path.exists():
            import zipfile
            try:
                with zipfile.ZipFile(zip_path) as z:
                    names = z.namelist()
                    encrypted = any(i.flag_bits & 0x1 for i in z.infolist())
                    if names and not encrypted and all(n.lower().endswith(".pdf") for n in names):
                        # plain ZIP of ready PDFs (no TRACES converter needed)
                        z.extractall(folder)
                        n = len(organizer.pdfs_in(folder))
                        self.db.update_task(t["id"], "COMPLETED", f"{n} PDF(s) extracted", status=COMPLETED,
                                            pdf_count=n, last_error=None)
                        log.info("%s: %s completed - %d PDF(s) extracted", ctx, label, n)
                        return
            except zipfile.BadZipFile:
                pass
        if self.s.get("portal_mode") == "simulation":
            res = converter.simulate_convert(zip_path, folder)
        else:
            res = converter.convert(self.s, zip_path, c["tan"], folder, dsc=self.use_dsc, ui=self.ui)
        if res.pdf_count:
            self.db.update_task(t["id"], "COMPLETED", f"{res.pdf_count} PDF(s) generated", status=COMPLETED,
                                pdf_count=res.pdf_count, last_error=None)
            log.info("%s: %s completed - %d PDF(s)", ctx, label, res.pdf_count)
        else:
            self.db.update_task(t["id"], "AWAITING_CONVERSION", res.message, status=MANUAL,
                                last_error=res.message[:500])
            log.warning("%s: %s - ZIP downloaded, PDF conversion pending: %s", ctx, label, res.message)


def scan_converted(db: Database, settings) -> int:
    """Mark downloaded tasks as completed when PDFs exist in their folders (assisted conversion)."""
    n = 0
    for t in db.tasks_view(statuses=[DOWNLOADED, MANUAL]):
        if not t["output_dir"]:
            continue
        from .pdf_utility import flatten_pdfs
        flatten_pdfs(Path(t["output_dir"]))   # utility writes into its own sub-folder
        pdfs = organizer.pdfs_in(Path(t["output_dir"]))
        if pdfs:
            db.update_task(t["id"], "COMPLETED", f"{len(pdfs)} PDF(s) found in folder", status=COMPLETED,
                           pdf_count=len(pdfs), last_error=None)
            n += 1
    return n
