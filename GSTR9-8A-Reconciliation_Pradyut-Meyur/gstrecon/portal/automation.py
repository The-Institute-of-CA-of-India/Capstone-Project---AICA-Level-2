"""Assisted GST Portal automation (Playwright).

Design principles
-----------------
* Uses only the official portal in a visible browser window.
* CAPTCHA, OTP and the final "Login" click are always done by the user.
  Nothing here reads, solves or bypasses them.
* Every page element is looked up through the editable portal_config.json
  locator lists; when none matches, automation stops and asks the user to do
  that step by hand in the same window ("manual fallback").
* Clicks whose text looks like filing/submission are refused.
* A download counts as successful only after the file has been saved and
  verified locally (non-empty, valid ZIP/Excel/CSV with invoice rows).
* All Playwright calls run in one dedicated worker thread, because
  Playwright's sync objects are bound to the thread that created them and
  Streamlit re-runs scripts on different threads.
"""
from __future__ import annotations

import json
import queue
import re
import threading
import time
import uuid
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .. import winfocus
from ..config import data_root
from ..dataset import apply_mapping, find_8a_files, new_file
from ..xlio import safe_extract_zip
from ..logging_setup import get_logger
from ..paths import unique_path

log = get_logger("gstrecon.portal")
def _default_config_path() -> Path:
    import sys
    here = Path(__file__).with_name("portal_config.json")
    if here.exists():
        return here
    # packaged .exe: shipped outside the package folder to avoid shadowing the code
    return Path(getattr(sys, "_MEIPASS", ".")) / "gstrecon_resources" / "portal_config.json"


DEFAULT_CONFIG_PATH = _default_config_path()


def user_config_path() -> Path:
    """Editable copy in the data folder (the packaged default is read-only in the .exe)."""
    return data_root() / "portal_config.json"


def load_portal_config(path: Path | None = None) -> dict:
    if path:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    default = default_portal_config()
    if user_config_path().exists():
        try:
            with open(user_config_path(), encoding="utf-8") as fh:
                user = json.load(fh)
            # an edited copy from an older version is replaced by the newer default steps
            if user.get("config_version", 1) >= default.get("config_version", 1):
                return user
            log.info("Ignoring outdated portal_config.json (version %s)", user.get("config_version", 1))
        except Exception as exc:
            log.warning("Ignoring unreadable portal_config.json: %s", exc)
    return default


def default_portal_config() -> dict:
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def save_portal_config(cfg: dict, path: Path | None = None) -> None:
    for key in ("portal_home_url", "login", "annual_return_steps", "table_8a_steps"):
        if key not in cfg:
            raise PortalError(f"Portal config is missing '{key}'")
    with open(path or user_config_path(), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)


class PortalError(Exception):
    pass


class ManualActionRequired(PortalError):
    """Raised when automation must pause for the user to act in the browser.

    `index` is the position in flow_steps() where the flow stopped, so the app
    can offer "I did it - continue" (index + 1) or "Retry" (index).
    """

    def __init__(self, message: str, index: int | None = None, description: str = ""):
        super().__init__(message)
        self.index = index
        self.description = description


# ---------------------------------------------------------------------------
# download verification (pure function - independent of the browser)
# ---------------------------------------------------------------------------
@dataclass
class DownloadVerification:
    ok: bool
    path: Path
    message: str
    extracted: list[Path] = field(default_factory=list)
    data_file: Path | None = None
    data_rows: int = 0


def verify_download(path: Path, extract_dir: Path) -> DownloadVerification:
    path = Path(path)
    if not path.exists():
        return DownloadVerification(False, path, "File not found on disk")
    size = path.stat().st_size
    if size == 0:
        return DownloadVerification(False, path, "Downloaded file is empty (0 bytes)")
    suffix = path.suffix.lower()
    try:
        if suffix == ".zip":
            target = unique_path(extract_dir / path.stem)
            files = safe_extract_zip(path, target)
            ranked = find_8a_files(files)
            if not ranked or ranked[0][1] == 0:
                return DownloadVerification(False, path, "ZIP extracted, but no Excel/CSV file with "
                                            "invoice rows was found inside", files)
            best, rows = ranked[0]
            return DownloadVerification(True, path, f"ZIP verified ({size:,} bytes); {len(files)} file(s) "
                                        f"extracted; using {best.name} ({rows} rows)", files, best, rows)
        if suffix in (".xlsx", ".xls", ".csv", ".xlsm"):
            f = apply_mapping(new_file(path.read_bytes(), path.name, "G"))
            rows = len(f["records"]) if f["map"].get("invoice", -1) != -1 else 0
            if rows == 0:
                return DownloadVerification(False, path, "File opened, but no invoice table was "
                                            "recognised in it")
            return DownloadVerification(True, path, f"File verified ({size:,} bytes; {rows} rows)",
                                        [], path, rows)
        return DownloadVerification(False, path, f"Unexpected file type '{suffix}'")
    except Exception as exc:
        return DownloadVerification(False, path, f"File could not be verified: {exc}")


# ---------------------------------------------------------------------------
# browser session
# ---------------------------------------------------------------------------
@dataclass
class PortalStatus:
    phase: str = "not_started"
    message: str = ""
    url: str = ""
    logged_in: bool = False
    login_confirmed_by: str = ""     # "portal" (auto-detected) or "user"
    downloads: list[DownloadVerification] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    portal_messages: list[str] = field(default_factory=list)


class PortalSession:
    def __init__(self, download_dir: Path, extract_dir: Path, settings: dict | None = None,
                 config: dict | None = None):
        self.download_dir = Path(download_dir)
        self.extract_dir = Path(extract_dir)
        self.settings = settings or {}
        self.cfg = config or load_portal_config()
        self.status = PortalStatus()
        self._q: queue.Queue = queue.Queue()
        self._pending_downloads: list = []
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._start_error: Exception | None = None
        self._pw = self._browser = self._context = None
        self._lock = threading.Lock()

    # ---- lifecycle -------------------------------------------------------------
    def _event(self, msg: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self.status.events.append(f"{stamp}  {msg}")
            self.status.events = self.status.events[-200:]
        log.info("PORTAL %s", msg)

    def start(self, timeout: float = 90) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="gst-portal", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            raise PortalError("Browser did not start in time")
        if self._start_error:
            raise PortalError(str(self._start_error))

    @property
    def alive(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _launch(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        errors = []
        for channel in self.settings.get("browser_channels", ["msedge", "chrome", "chromium"]):
            try:
                kwargs = {"headless": bool(self.settings.get("headless", False)),
                          "args": ["--start-maximized"]}
                if self.settings.get("executable_path"):
                    kwargs["executable_path"] = self.settings["executable_path"]
                    channel = "custom executable"
                elif channel and channel != "chromium":
                    kwargs["channel"] = channel
                self._browser = self._pw.chromium.launch(**kwargs)
                self._event(f"Browser started ({channel})")
                break
            except Exception as exc:  # try next browser
                errors.append(f"{channel}: {str(exc).splitlines()[0]}")
        if not self._browser:
            raise PortalError("No supported browser could be started. Install Microsoft Edge or "
                              "Google Chrome. Details: " + " | ".join(errors))
        # no_viewport: the page fills the (maximised) window instead of a fixed 1280x720 area
        self._context = self._browser.new_context(accept_downloads=True, no_viewport=True)
        self._context.on("page", self._attach_page)
        page = self._context.new_page()
        self._attach_page(page)
        self.hwnd = None
        if winfocus.IS_WINDOWS and not self.settings.get("headless"):
            # identify this browser window: give the blank page a unique title, then look it up
            marker = f"GSTR9-PORTAL-{uuid.uuid4().hex[:8]}"
            try:
                page.evaluate(f"document.title = '{marker}'")
                self.hwnd = winfocus.find_by_title_marker(marker)
            except Exception:
                self.hwnd = None
        return page

    def to_front(self) -> bool:
        """Show the portal window maximised and in front (Windows)."""
        return winfocus.bring_to_front(getattr(self, "hwnd", None), maximize=True)

    def _attach_page(self, page) -> None:
        # the context "page" event and the explicit call can both fire for the first tab
        if getattr(page, "_gstrecon_attached", False):
            return
        page._gstrecon_attached = True
        page.on("download", lambda d: self._pending_downloads.append(d))
        page.on("dialog", self._on_dialog)

    def _on_dialog(self, dialog) -> None:
        """Portal pop-ups (alert/confirm). Playwright would silently CANCEL them, which stops
        downloads - so accept them, except anything that looks like filing/submitting."""
        msg = (dialog.message or "").strip()
        self.status.portal_messages.append(msg)
        low = msg.lower()
        # pop-ups are judged on filing-related words only ("proceed to download?" must be accepted)
        bad = [b for b in ("file gstr", "filing", "submit", "nil", "compute liabilit", "reset",
                           "dsc", "evc", "cannot be revised") if b in low]
        try:
            if bad:
                dialog.dismiss()
                self._event(f"Portal pop-up CANCELLED (looks like filing): {msg[:200]}")
            else:
                dialog.accept()
                self._event(f"Portal pop-up accepted: {msg[:200]}")
        except Exception as exc:
            self._event(f"Could not answer portal pop-up: {exc}")

    def _run(self) -> None:
        try:
            self._launch()
        except Exception as exc:
            self._start_error = exc
            self.status.phase = "error"
            self.status.message = str(exc)
            self._ready.set()
            self._shutdown()
            return
        self.status.phase = "browser_open"
        self._ready.set()
        while True:
            try:
                item = self._q.get(timeout=0.4)
            except queue.Empty:
                item = False
            if item is None:
                break
            if item:
                fn, fut = item
                try:
                    fut.set_result(fn())
                except Exception as exc:
                    fut.set_exception(exc)
            try:
                self._pump()
            except Exception as exc:  # browser closed by the user
                if "closed" in str(exc).lower() or "target" in str(exc).lower():
                    self._event("Browser window was closed")
                    break
                log.warning("Portal pump error: %s", exc)
        self._shutdown()

    def _pump(self) -> None:
        page = self.page
        if page is None:
            if self._browser and not self._browser.is_connected():
                raise PortalError("browser closed")
            return
        page.wait_for_timeout(150)  # lets Playwright dispatch events (downloads, popups)
        self.status.url = page.url
        self._process_downloads()

    def _shutdown(self) -> None:
        for obj in (self._context, self._browser):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self.status.phase = "closed" if self.status.phase != "error" else "error"

    def call(self, fn: Callable, timeout: float = 120):
        if not self.alive:
            raise PortalError("Browser session is not running - click 'Launch browser' first")
        fut: Future = Future()
        self._q.put((fn, fut))
        return fut.result(timeout=timeout)

    def close(self) -> None:
        if self.alive:
            self._q.put(None)
            self._thread.join(timeout=15)
        self.status.phase = "closed"
        self._event("Browser session closed")

    # ---- helpers (run inside the worker thread) -----------------------------------
    @property
    def page(self):
        if not self._context:
            return None
        pages = [p for p in self._context.pages if not p.is_closed()]
        return pages[-1] if pages else None

    def _resolve(self, spec: str, scope):
        kind, _, val = spec.partition("=")
        rx = re.compile(val[1:].rsplit("/", 1)[0], re.I) if val.startswith("/") else None
        if kind == "text":
            return scope.get_by_text(rx or val, exact=False)
        if kind == "role":
            role, _, name = val.partition(":")
            if name.startswith("/"):
                name = re.compile(name[1:].rsplit("/", 1)[0], re.I)
            return scope.get_by_role(role, name=name) if name else scope.get_by_role(role)
        if kind == "css":
            return scope.locator(val)
        if kind == "label":
            return scope.get_by_label(rx or val)
        if kind == "placeholder":
            return scope.get_by_placeholder(rx or val)
        raise PortalError(f"Unknown locator type in config: {spec}")

    def _find(self, locators: list[str], timeout_ms: int):
        deadline = time.time() + timeout_ms / 1000
        while time.time() < deadline:
            page = self.page
            for scope in [page, *page.frames[1:]]:
                for spec in locators:
                    try:
                        loc = self._resolve(spec, scope)
                        n = loc.count()
                        for i in range(min(n, 5)):
                            cand = loc.nth(i)
                            if cand.is_visible():
                                return cand, spec
                    except PortalError:
                        raise
                    except Exception:
                        continue
            page.wait_for_timeout(400)
            self._process_downloads()
        return None, None

    def _guard(self, element) -> None:
        try:
            text = (element.inner_text(timeout=2000) or "").strip().lower()
        except Exception:
            text = ""
        for bad in self.cfg.get("forbidden_click_text", []):
            if bad.lower() in text:
                raise PortalError(f"Refused to click '{text[:60]}' - this tool never files or "
                                  "submits returns")

    def _click_step(self, step: dict, fy: str | None = None) -> str:
        timeout = int(self.settings.get("step_timeout_ms", 15000))
        if step.get("optional"):
            timeout = min(timeout, int(self.settings.get("optional_step_timeout_ms", 6000)))
        el, spec = self._find(step["locators"], timeout)
        if el is None:
            if step.get("optional"):
                return f"Skipped optional step: {step['description']}"
            raise ManualActionRequired(
                f"Could not find '{step['description']}' on the current page. The portal layout "
                "may have changed, a pop-up may be open, or the page is still loading. Please do "
                "this step yourself in the browser window, then continue. Downloads made by hand "
                "are captured automatically.")
        if step.get("action") == "select_fy":
            if not fy:
                raise PortalError("Financial year not provided")
            options = el.locator("option").all_inner_texts()
            match = next((o for o in options if fy in o or fy.replace("-", "-20") in o), None)
            if not match:
                raise ManualActionRequired(f"Financial year {fy} is not offered in the drop-down "
                                           f"(options: {', '.join(o.strip() for o in options[:8])}). "
                                           "Please select it manually.")
            el.select_option(label=match)
            return f"Selected financial year {match.strip()}"
        self._guard(el)
        action = step.get("action", "click")
        if action == "hover":
            el.hover()
            self.page.wait_for_timeout(700)
            return f"Done: {step['description']} (hovered {spec})"
        if action == "check":
            try:
                el.check(timeout=3000)
            except Exception:
                el.click()
            self.page.wait_for_timeout(500)
            return f"Done: {step['description']} (selected {spec})"
        el.click()
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=timeout)
        except Exception:
            pass
        return f"Done: {step['description']} (matched {spec})"

    def _process_downloads(self) -> None:
        while self._pending_downloads:
            d = self._pending_downloads.pop(0)
            try:
                name = re.sub(r"[^A-Za-z0-9._-]+", "_", d.suggested_filename or "table8a_download")
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                target = unique_path(self.download_dir / f"{stamp}_{name}")
                self.download_dir.mkdir(parents=True, exist_ok=True)
                failure = d.failure()
                if failure:
                    self._event(f"Download failed in browser: {failure}")
                    continue
                d.save_as(str(target))
                result = verify_download(target, self.extract_dir)
                self.status.downloads.append(result)
                if result.ok:
                    self.status.phase = "download_verified"
                    self._event(f"Download saved and verified: {target.name} - {result.message}")
                else:
                    self._event(f"Download saved but NOT verified: {target.name} - {result.message}")
            except Exception as exc:
                self._event(f"Could not save download: {exc}")

    # ---- public actions -----------------------------------------------------
    def open_portal(self) -> str:
        def _do():
            self.page.goto(self.cfg["portal_home_url"], wait_until="domcontentloaded", timeout=60000)
            self.status.phase = "portal_open"
            self._event("Opened GST Portal home page")
            return self.page.url
        return self.call(_do, timeout=90)

    def open_login(self) -> str:
        def _do():
            step = {"description": "Login link", "locators": self.cfg["login"]["open_login_locators"]}
            msg = self._click_step(step)
            self.status.phase = "login_page"
            self._event(msg)
            return msg
        return self.call(_do)

    def fill_credentials(self, user_id: str, password: str | None) -> str:
        """Fill username (and password, if given). The user enters CAPTCHA and clicks Login."""
        def _do():
            timeout = int(self.settings.get("step_timeout_ms", 15000))
            user_el, _ = self._find(self.cfg["login"]["username_locators"], timeout)
            if user_el is None:
                raise ManualActionRequired("Username field not found. Please open the login page "
                                           "and type the username yourself.")
            user_el.fill(user_id)
            filled = "username"
            if password:
                pw_el, _ = self._find(self.cfg["login"]["password_locators"], timeout)
                if pw_el is None:
                    raise ManualActionRequired("Password field not found - please type the "
                                               "password yourself.")
                pw_el.fill(password)
                filled += " and password"
            self.status.phase = "awaiting_user_login"
            self._event(f"Filled {filled}. Waiting for you to enter CAPTCHA/OTP and click LOGIN.")
            return filled
        try:
            return self.call(_do)
        finally:
            password = None  # noqa: F841 - drop reference promptly

    def check_login(self) -> bool:
        def _do():
            cfg = self.cfg["login"]
            url = self.page.url
            on_login_page = any(s in url for s in cfg.get("login_page_url_contains", []))
            url_ok = any(s in url for s in cfg.get("logged_in_url_contains", []))
            text_ok = False
            for t in cfg.get("logged_in_text_any", []):
                try:
                    if self.page.get_by_text(t, exact=False).first.is_visible():
                        text_ok = True
                        break
                except Exception:
                    continue
            ok = (url_ok or text_ok) and not on_login_page
            if ok and not self.status.logged_in:
                self.status.logged_in, self.status.login_confirmed_by = True, "portal"
                self.status.phase = "logged_in"
                self._event("Login detected on the portal")
            return ok
        return bool(self.call(_do))

    def confirm_login_manually(self) -> None:
        self.status.logged_in, self.status.login_confirmed_by = True, "user"
        self.status.phase = "logged_in"
        self._event("User confirmed login manually (not auto-detected)")

    def flow_steps(self) -> list[dict]:
        """The full post-login navigation: Annual Return -> GSTR-9 -> Table 8A download."""
        return list(self.cfg.get("annual_return_steps", [])) + list(self.cfg.get("table_8a_steps", []))

    def run_flow(self, fy: str, start: int = 0, download_wait_s: int = 90,
                 progress=None) -> DownloadVerification | None:
        """Run flow_steps() from `start`. Stops as soon as a download is saved.

        Raises ManualActionRequired(index=...) when a step cannot be done automatically.
        Returns the download verification, or None if no download arrived.
        """
        steps = self.flow_steps()

        def _do():
            before = len(self.status.downloads)
            for i in range(start, len(steps)):
                step = steps[i]
                try:
                    msg = self._click_step(step, fy)
                except ManualActionRequired as exc:
                    raise ManualActionRequired(str(exc), i, step["description"]) from None
                self._event(f"[{i + 1}/{len(steps)}] {msg}")
                if progress:
                    progress(i, len(steps), msg)
                if step.get("expect_download") and not msg.startswith("Skipped"):
                    deadline = time.time() + download_wait_s
                    clicked_links = False
                    while time.time() < deadline and len(self.status.downloads) == before:
                        self.page.wait_for_timeout(700)
                        self._process_downloads()
                        # the portal may answer with a "Click here to download - File 1" link
                        if not clicked_links and time.time() > deadline - download_wait_s + 4:
                            clicked_links = self._click_download_links() > 0
                if len(self.status.downloads) > before:
                    return self.status.downloads[-1]
            # nothing arrived: one last look for generated file links
            if self._click_download_links():
                end = time.time() + 30
                while time.time() < end and len(self.status.downloads) == before:
                    self.page.wait_for_timeout(700)
                    self._process_downloads()
            return self.status.downloads[-1] if len(self.status.downloads) > before else None

        self.status.phase = "navigating"
        try:
            res = self.call(_do, timeout=900)
            self.status.phase = "download_verified" if (res and res.ok) else "awaiting_download"
            return res
        except ManualActionRequired as exc:
            self.status.phase = "awaiting_manual_step"
            self.status.message = str(exc)
            self._event(f"Paused at step {exc.index + 1 if exc.index is not None else '?'}: {exc}")
            raise

    _LINK_RX = re.compile(r"click here to download|download\s*-?\s*file\s*\d|^\s*file\s*\d+\s*$", re.I)
    _NOTE_RX = re.compile(r"generat|request|accepted|available|try (again )?after|no record|"
                          r"not available|error|minutes|hours|click here|in progress|processing", re.I)

    def _click_download_links(self) -> int:
        """Click every visible 'Click here to download - File N' style link (worker thread)."""
        n = 0
        for page in [p for p in self._context.pages if not p.is_closed()]:
            for scope in [page, *page.frames[1:]]:
                try:
                    loc = scope.get_by_text(self._LINK_RX)
                    for i in range(min(loc.count(), 10)):
                        el = loc.nth(i)
                        if el.is_visible():
                            el.click()
                            n += 1
                            page.wait_for_timeout(800)
                except Exception:
                    continue
        if n:
            self._event(f"Clicked {n} generated download link(s)")
        return n

    def download_step_index(self) -> int:
        steps = self.flow_steps()
        return next((i for i, st in enumerate(steps) if st.get("expect_download")), len(steps) - 1)

    def diagnose(self, save_dir: Path) -> dict:
        """Screenshot + the portal's own messages, shown to the user when no file arrived."""
        def _do():
            out = {"url": self.page.url, "screenshot": None, "notes": []}
            try:
                save_dir.mkdir(parents=True, exist_ok=True)
                shot = save_dir / f"portal_{datetime.now():%Y%m%d_%H%M%S}.png"
                self.page.screenshot(path=str(shot), full_page=True)
                out["screenshot"] = shot
            except Exception as exc:
                self._event(f"Screenshot failed: {exc}")
            try:
                text = self.page.inner_text("body", timeout=5000)
                lines = [ln.strip() for ln in text.splitlines() if 8 < len(ln.strip()) < 300]
                out["notes"] = [ln for ln in lines if self._NOTE_RX.search(ln)][:12]
            except Exception:
                pass
            out["notes"] = list(dict.fromkeys(self.status.portal_messages[-5:] + out["notes"]))
            return out
        return self.call(_do, timeout=60)

    def focus_captcha(self) -> bool:
        """Bring the browser to the front and put the cursor in the CAPTCHA box (if found)."""
        def _do():
            try:
                self.page.bring_to_front()
            except Exception:
                pass
            el, _ = self._find(self.cfg["login"].get("captcha_locators", []), 3000)
            if el is not None:
                el.focus()
                return True
            return False
        return bool(self.call(_do))

    def run_steps(self, group: str, fy: str | None = None) -> list[str]:
        """Run 'annual_return_steps' or 'table_8a_steps'. Raises ManualActionRequired on a miss."""
        def _do():
            done = []
            for step in self.cfg.get(group, []):
                msg = self._click_step(step, fy)
                self._event(msg)
                done.append(msg)
            return done
        self.status.phase = "navigating"
        try:
            out = self.call(_do, timeout=300)
            self.status.phase = "awaiting_download" if group == "table_8a_steps" else "logged_in"
            return out
        except ManualActionRequired as exc:
            self.status.phase = "awaiting_manual_step"
            self.status.message = str(exc)
            self._event(f"Paused for manual action: {exc}")
            raise

    def current_url(self) -> str:
        return self.call(lambda: self.page.url)

    def wait_for_download(self, seconds: int = 60) -> DownloadVerification | None:
        """Wait for the next browser download (automatic or manual click)."""
        before = len(self.status.downloads)

        def _do():
            deadline = time.time() + seconds
            while time.time() < deadline and len(self.status.downloads) == before:
                self.page.wait_for_timeout(500)
                self._process_downloads()
            return self.status.downloads[-1] if len(self.status.downloads) > before else None
        return self.call(_do, timeout=seconds + 30)


def import_manual_file(src_name: str, data: bytes, download_dir: Path, extract_dir: Path
                       ) -> DownloadVerification:
    """Manual fallback: user uploads the Table 8A file downloaded from the portal themselves."""
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", src_name)
    target = unique_path(Path(download_dir) / f"{datetime.now():%Y%m%d_%H%M%S}_{safe}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return verify_download(target, extract_dir)


def playwright_available() -> tuple[bool, str]:
    try:
        import playwright  # noqa: F401
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True, ""
    except Exception as exc:
        return False, str(exc)


__all__ = ["PortalSession", "PortalError", "ManualActionRequired", "verify_download",
           "import_manual_file", "load_portal_config", "save_portal_config", "default_portal_config",
           "playwright_available"]
