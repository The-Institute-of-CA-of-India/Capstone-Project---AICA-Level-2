"""Main window: sidebar navigation, action bar, page host, event pump."""
from __future__ import annotations

import logging
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .. import engine as eng, organizer, paths, reports
from ..database import Database
from ..log_setup import GUI_LOG_QUEUE, log
from ..security import Vault
from ..selection import resolve
from ..settings import Settings
from .dialogs import GuiInteraction
from .pages import (ClientsPage, DashboardPage, FailedPage, FoldersPage, HistoryPage, LogsPage, PendingPage,
                    ReportsPage, SelectionPage, SettingsPage)
from .widgets import style_treeview

NAV = [("dashboard", "Dashboard", DashboardPage), ("clients", "Client Management", ClientsPage),
       ("selection", "Download Selection", SelectionPage), ("history", "Download History", HistoryPage),
       ("pending", "Pending Downloads", PendingPage), ("failed", "Failed Downloads", FailedPage),
       ("reports", "Reports", ReportsPage), ("folders", "Folder Management", FoldersPage),
       ("settings", "Settings", SettingsPage), ("logs", "Activity Logs", LogsPage)]


class App(ctk.CTk):
    def __init__(self, db: Database, vault: Vault, settings: Settings):
        super().__init__()
        self.db, self.vault, self.s = db, vault, settings
        ctk.set_appearance_mode(settings.get("appearance") or "light")
        self.title(f"{paths.APP_TITLE}  v{paths.APP_VERSION}")
        self.geometry("1440x900")
        self.minsize(1180, 760)
        style_treeview(self)
        self.ui = GuiInteraction(self, lambda: float(self.s.get("manual_wait_timeout_min") or 15))
        self.engine = eng.Engine(db, vault, settings, self.ui)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_sidebar()
        self._build_actionbar()
        self.host = ctk.CTkFrame(self, fg_color=("#F3F5F8", "#1E1E1E"), corner_radius=0)
        self.host.grid(row=1, column=1, sticky="nsew")
        self.status = ctk.CTkLabel(self, text="Ready", anchor="w", height=24, fg_color=("#E9EEF5", "#2B2B2B"))
        self.status.grid(row=2, column=0, columnspan=2, sticky="ew")

        self.pages = {}
        for key, _, cls in NAV:
            self.pages[key] = cls(self.host, self)
        self.current = None
        self.show("dashboard")
        self.refresh_all()
        self._update_buttons()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._tick)
        log.info("Application started (%s mode). Data folder: %s", self.s.get("portal_mode"), paths.DATA_DIR)

    # ------------------------------------------------------------------ layout
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=210, corner_radius=0, fg_color=("#1F2D3D", "#151515"))
        sb.grid(row=0, column=0, rowspan=2, sticky="nsw")
        sb.grid_propagate(False)
        ctk.CTkLabel(sb, text="TRACES\nDownloader", font=ctk.CTkFont(size=20, weight="bold"),
                     text_color="#FFFFFF", justify="left").pack(anchor="w", padx=18, pady=(18, 2))
        ctk.CTkLabel(sb, text="Form 130/131/133 · 16/16A/27D", text_color="#9FB3C8").pack(anchor="w", padx=18)
        self.mode_badge = ctk.CTkLabel(sb, text="", corner_radius=6, text_color="#FFFFFF", height=22)
        self.mode_badge.pack(anchor="w", padx=18, pady=(8, 14))
        self.nav_btns = {}
        for key, label, _ in NAV:
            b = ctk.CTkButton(sb, text=label, anchor="w", height=36, corner_radius=6, fg_color="transparent",
                              text_color="#DCE6F0", hover_color="#2E4560", command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=10, pady=2)
            self.nav_btns[key] = b
        self.update_mode_badge()

    def update_mode_badge(self):
        sim = self.s.get("portal_mode") == "simulation"
        self.mode_badge.configure(text="  SIMULATION MODE  " if sim else "  LIVE - TRACES  ",
                                  fg_color="#BF8F00" if sim else "#548235")

    def _build_actionbar(self):
        bar = ctk.CTkFrame(self, corner_radius=0, fg_color=("#FFFFFF", "#252525"), height=58)
        bar.grid(row=0, column=1, sticky="ew")
        specs = [("start", "▶ START DOWNLOAD", lambda: self.start_engine(eng.MODE_FULL), "#548235", 150),
                 ("pause", "❚❚ PAUSE", self.engine.pause, "#BF8F00", 90),
                 ("resume", "▶ RESUME", self.engine.resume, "#2E75B6", 95),
                 ("stop", "■ STOP", self._stop, "#C00000", 80),
                 ("retry", "↻ RETRY FAILED", lambda: self.start_engine(eng.MODE_RETRY), "#7030A0", 125),
                 ("missing", "DOWNLOAD MISSING ONLY", lambda: self.start_engine(eng.MODE_MISSING), "#1F4E78", 180),
                 ("refresh", "⟳ REFRESH STATUS", lambda: self.start_engine(eng.MODE_REFRESH), "#2E75B6", 140),
                 ("folder", "OPEN DOWNLOAD FOLDER",
                  lambda: organizer.open_folder(Path(self.s.get("download_root"))), "gray40", 170),
                 ("export", "EXPORT REPORT", self.export_report, "gray40", 120)]
        self.btn = {}
        for key, text, cmd, color, w in specs:
            b = ctk.CTkButton(bar, text=text, command=cmd, fg_color=color, width=w, height=34,
                              font=ctk.CTkFont(size=12, weight="bold"))
            b.pack(side="left", padx=4, pady=12)
            self.btn[key] = b

    def show(self, key: str):
        if self.current:
            self.pages[self.current].pack_forget()
            self.nav_btns[self.current].configure(fg_color="transparent")
        self.pages[key].pack(fill="both", expand=True)
        self.nav_btns[key].configure(fg_color="#2E75B6")
        self.current = key
        try:
            self.pages[key].refresh()
        except Exception as exc:  # never let a page refresh crash the app
            log.exception("Refresh of %s failed: %s", key, exc)

    def refresh_all(self):
        for key in ("dashboard", "clients", "selection") + ((self.current,) if self.current else ()):
            try:
                self.pages[key].refresh()
            except Exception as exc:
                log.exception("Refresh of %s failed: %s", key, exc)

    # ------------------------------------------------------------------ actions
    def selected_clients(self) -> list[int]:
        sel = self.pages["selection"].selected_ids() if "selection" in getattr(self, "pages", {}) else []
        return sel

    def start_engine(self, mode: str, explicit_ids: list[int] | None = None):
        if self.engine.running:
            messagebox.showinfo("Busy", "A session is already running. Use PAUSE/STOP first.", parent=self)
            return
        ids = list(explicit_ids or self.selected_clients())
        if not ids and mode in (eng.MODE_FULL, eng.MODE_MISSING):
            active = [c["id"] for c in self.db.clients(include_inactive=False)]
            if not active:
                messagebox.showwarning("No clients", "Import the client Excel first (Client Management).", parent=self)
                return
            if not messagebox.askyesno("No clients selected",
                                       f"No clients are ticked in Download Selection.\nProcess all {len(active)} "
                                       "active clients?", parent=self):
                return
            ids = active
        jobs = []
        if mode in (eng.MODE_FULL, eng.MODE_MISSING):
            self.pages["selection"].save(quiet=True)
            jobs, notes = resolve(self.db, ids, self.s.get("form131_statement_types"), self.s.get("new_act_first_tax_year"),
                                  all_forms=bool(self.s.get("all_forms_start")))
            if not jobs:
                messagebox.showwarning("Nothing selected",
                                       "The selection produces no requests.\nTick years/quarters and forms in "
                                       "Download Selection.\n\n" + "\n".join(notes[:10]), parent=self)
                return
            n_clients = len({j.client_id for j in jobs})
            if not messagebox.askyesno(eng.MODE_NAMES[mode],
                                       f"{len(jobs)} certificate request(s) for {n_clients} client(s).\n\n"
                                       f"Mode: {self.s.get('portal_mode').upper()}\n"
                                       f"PDFs: {'WITH DSC (you will be asked for the token PIN in the utility)' if self.s.get('pdf_dsc') and n_clients == 1 else 'without DSC - generated and saved automatically'}\n"
                                       + ("CAPTCHA round first: you type all CAPTCHAs of a round (up to "
                                          f"{self.s.get('login_batch_size')} clients) one after another, then the "
                                          "downloads, PDFs and filing run unattended.\n\n"
                                          if n_clients > 1 and self.s.get("login_first", True) else
                                          "You will be asked to type the CAPTCHA once per client.\n\n")
                                       + "Start now?", parent=self):
                return
        if mode in (eng.MODE_RETRY, eng.MODE_REFRESH) and not explicit_ids:
            ids = []  # all clients with failed / pending items
        try:
            total = self.engine.start(mode, jobs, ids)
        except Exception as exc:
            messagebox.showerror("Cannot start", str(exc), parent=self)
            return
        if total == 0 and mode in (eng.MODE_RETRY, eng.MODE_REFRESH):
            log.info("%s: nothing to process", eng.MODE_NAMES[mode])
        self.show("dashboard")
        self._update_buttons()

    def start_all_forms(self, client_id):
        """Every enabled form (130/131/133) for one or more clients, one TRACES login per client."""
        if self.engine.running:
            messagebox.showinfo("Busy", "A session is already running. Use PAUSE/STOP first.", parent=self)
            return
        ids = [client_id] if isinstance(client_id, int) else list(client_id)
        ids = [i for i in ids if (self.db.client(i) or {"active": 0})["active"]]
        if not ids:
            messagebox.showwarning("Download all forms", "Select at least one active client.", parent=self)
            return
        if len(ids) > 1:
            self.pages["selection"].save(quiet=True)
            jobs, notes = resolve(self.db, ids, self.s.get("form131_statement_types"),
                                  self.s.get("new_act_first_tax_year"), all_forms=True)
            if not messagebox.askyesno(
                    "Download all forms - several clients",
                    f"{len(ids)} clients, {len(jobs)} certificate request(s), all enabled forms.\n\n"
                    "You type the CAPTCHAs of each round up front; everything else runs unattended "
                    "(one login per client). Start now?", parent=self):
                return
            try:
                self.engine.start(eng.MODE_FULL, jobs, ids)
            except Exception as exc:
                messagebox.showerror("Cannot start", str(exc), parent=self)
                return
            self.show("dashboard")
            self._update_buttons()
            return
        client_id = ids[0]
        c = self.db.client(client_id)
        self.pages["selection"].save(quiet=True)
        jobs, notes = resolve(self.db, [client_id], self.s.get("form131_statement_types"),
                              self.s.get("new_act_first_tax_year"), all_forms=True)
        pending = [t for t in self.db.tasks_view(statuses=["REQUESTED", "AVAILABLE", "DOWNLOADED"],
                                                  client_id=client_id)]
        if not jobs and not pending:
            messagebox.showwarning("Download all forms",
                                   f"Nothing to download for {c['name']}.\nTick years/quarters in Download Selection "
                                   "(common or this client's override) and enable forms for the client.\n\n"
                                   + "\n".join(notes[:8]), parent=self)
            return
        forms = sorted({j.form for j in jobs})
        periods = sorted({(j.fy, j.quarter) for j in jobs})
        dsc = bool(self.s.get("pdf_dsc"))
        if not messagebox.askyesno(
                "Download all forms - one login",
                f"{c['name']} ({c['tan']})\n\n"
                f"Forms: {', '.join('Form ' + f for f in forms) or '-'}\n"
                f"Periods: {len(periods)}   Certificates to request: {len(jobs)}\n"
                f"Earlier pending files collected in the same session: {len(pending)}\n"
                f"PDFs: {'WITH DSC (you type the token PIN in the utility)' if dsc else 'without DSC, automatic'}\n\n"
                "Everything is done in ONE TRACES login (one CAPTCHA). Start now?", parent=self):
            return
        try:
            self.engine.start(eng.MODE_FULL, jobs, [client_id])
        except Exception as exc:
            messagebox.showerror("Cannot start", str(exc), parent=self)
            return
        self.show("dashboard")
        self._update_buttons()

    def _stop(self):
        if self.engine.running and messagebox.askyesno("Stop", "Stop after the current step?", parent=self):
            self.engine.stop()

    def export_report(self):
        p = filedialog.asksaveasfilename(parent=self, title="Save report",
                                         initialfile=f"TRACES_Report_{time.strftime('%Y%m%d_%H%M')}.xlsx",
                                         initialdir=self.s.get("download_root"), defaultextension=".xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if not p:
            return
        try:
            reports.export(self.db, p, self.s.get("new_act_first_tax_year"))
        except PermissionError:
            messagebox.showerror("Report", "File is open in Excel - close it and retry.", parent=self)
            return
        log.info("Report exported: %s", p)
        if messagebox.askyesno("Report", f"Report saved:\n{p}\n\nOpen folder?", parent=self):
            organizer.open_folder(Path(p).parent)

    def _update_buttons(self):
        run = self.engine.running
        paused = self.engine.p.paused
        state = lambda on: "normal" if on else "disabled"  # noqa: E731
        for k in ("start", "retry", "missing", "refresh"):
            self.btn[k].configure(state=state(not run))
        self.btn["pause"].configure(state=state(run and not paused))
        self.btn["resume"].configure(state=state(run and paused))
        self.btn["stop"].configure(state=state(run))

    # ------------------------------------------------------------------ event pump
    def _tick(self):
        try:
            self.ui.pump()
            last = None
            while True:
                try:
                    last = self.engine.events.get_nowait()
                except Exception:
                    break
            if last is not None:
                self.pages["dashboard"].show_progress(last)
                self.status.configure(text=f"  {last.operation}  |  {last.client or ''}")
                if not last.running:
                    self.refresh_all()
                else:
                    self.pages["dashboard"].refresh()
            lines = []
            fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%H:%M:%S")
            for _ in range(300):
                try:
                    lines.append(fmt.format(GUI_LOG_QUEUE.get_nowait()))
                except Exception:
                    break
            if lines:
                self.pages["dashboard"].append_log(lines)
            self._update_buttons()
        finally:
            self.after(200, self._tick)

    def _on_close(self):
        if self.engine.running:
            if not messagebox.askyesno("Exit", "A download session is running. Stop it and exit?", parent=self):
                return
            self.engine.stop()
            t0 = time.time()
            while self.engine.running and time.time() - t0 < 10:
                self.update()
                time.sleep(0.1)
        self.destroy()
