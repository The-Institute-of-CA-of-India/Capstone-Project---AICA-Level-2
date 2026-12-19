"""The ten navigation sections."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .. import converter, engine as eng, excel_master, organizer, paths, years
from ..database import FAILED, MANUAL, PENDING_STATES
from ..log_setup import log
from ..selection import Selection, resolve
from .dialogs import ClientDialog
from .widgets import Card, FormPicker, Table, YearQuarterMatrix

H1 = dict(size=20, weight="bold")


class Page(ctk.CTkFrame):
    title = ""

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(14, 6))
        ctk.CTkLabel(head, text=self.title, font=ctk.CTkFont(**H1)).pack(side="left")
        self.head_tools = ctk.CTkFrame(head, fg_color="transparent", height=1)
        self.head_tools.pack(side="right")
        self.build()

    def build(self) -> None: ...

    def refresh(self) -> None: ...

    def tool(self, text: str, cmd, color: str | None = None, width: int = 120, parent=None):
        kw = {"fg_color": color} if color else {}
        b = ctk.CTkButton(parent or self.head_tools, text=text, command=cmd, width=width, height=30, **kw)
        b.pack(side="left", padx=4)
        return b


def task_rows(tasks, s):
    out = []
    for t in tasks:
        pf = years.portal_form(t["form"], t["fy"], t["statement"], s.get("new_act_first_tax_year"))
        out.append({"id": t["id"], "client": t["client_name"], "tan": t["tan"], "fy": t["fy"], "q": t["quarter"],
                    "form": f"{t['form']} ({pf.portal_name})", "st": pf.statement,
                    "status": STATUS_TEXT.get(t["status"], t["status"]),
                    "req": t["request_no"] or "", "reqat": t["requested_at"] or "", "pdfs": t["pdf_count"],
                    "att": t["attempts"], "err": t["last_error"] or "", "upd": t["updated_at"],
                    "dir": t["output_dir"] or ""})
    return out


STATUS_TEXT = {"NO_DATA": "No data", "REQUESTED": "Requested", "AVAILABLE": "Ready",
               "DOWNLOADED": "Downloaded", "COMPLETED": "Completed", "FAILED": "Failed", "MANUAL": "Needs attention",
               "QUEUED": "Queued", "SKIPPED": "Skipped"}

TASK_COLS = [("client", "Client", 190), ("tan", "TAN", 100), ("fy", "Year", 70), ("q", "Qtr", 45),
             ("form", "Form", 130), ("st", "Stmt", 50), ("status", "Status", 170), ("req", "Request No", 95),
             ("reqat", "Requested", 135), ("pdfs", "PDFs", 45), ("att", "Tries", 45), ("err", "Message", 320)]


# =====================================================================================
class DashboardPage(Page):
    title = "Dashboard"

    def build(self):
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="x", padx=14)
        specs = [("total_clients", "Total Clients", "#1F4E78"), ("active_clients", "Active Clients", "#2E75B6"),
                 ("selected", "Selected Clients", "#7030A0"), ("completed_clients", "Completed Clients", "#548235"),
                 ("certificates", "Certificates Downloaded", "#00B050"), ("pending", "Pending Certificates", "#BF8F00"),
                 ("failed", "Failed Downloads", "#C00000"), ("manual", "Needs Manual Attention", "#C55A11")]
        self.cards: dict[str, Card] = {}
        for i, (k, t, c) in enumerate(specs):
            card = Card(grid, t, c)
            card.grid(row=i // 4, column=i % 4, padx=6, pady=6, sticky="nsew")
            self.cards[k] = card
        for j in range(4):
            grid.grid_columnconfigure(j, weight=1)

        live = ctk.CTkFrame(self, corner_radius=10, fg_color=("#FFFFFF", "#2B2B2B"))
        live.pack(fill="x", padx=20, pady=8)
        ctk.CTkLabel(live, text="Live progress", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(8, 2))
        self.state_lbl = ctk.CTkLabel(live, text="Idle", text_color="gray")
        self.state_lbl.grid(row=0, column=3, sticky="e", padx=12)
        self.f: dict[str, ctk.CTkLabel] = {}
        fields = [("client", "Client"), ("tan", "TAN"), ("fy", "Year"), ("quarter", "Quarter"),
                  ("form", "Form"), ("operation", "Operation")]
        for i, (k, label) in enumerate(fields):
            r, c = 1 + i // 2, (i % 2) * 2
            ctk.CTkLabel(live, text=label + ":", text_color="gray", width=80, anchor="w").grid(
                row=r, column=c, sticky="w", padx=(12, 2))
            self.f[k] = ctk.CTkLabel(live, text="-", anchor="w", width=380)
            self.f[k].grid(row=r, column=c + 1, sticky="w")
        ctk.CTkLabel(live, text="Overall:", text_color="gray").grid(row=5, column=0, sticky="w", padx=12, pady=(6, 0))
        self.overall = ctk.CTkProgressBar(live, height=14)
        self.overall.grid(row=5, column=1, columnspan=2, sticky="ew", pady=(6, 0))
        self.overall_lbl = ctk.CTkLabel(live, text="0 / 0")
        self.overall_lbl.grid(row=5, column=3, sticky="w", padx=8, pady=(6, 0))
        ctk.CTkLabel(live, text="Client:", text_color="gray").grid(row=6, column=0, sticky="w", padx=12, pady=4)
        self.client_bar = ctk.CTkProgressBar(live, height=10, progress_color="#7030A0")
        self.client_bar.grid(row=6, column=1, columnspan=2, sticky="ew", pady=4)
        self.client_lbl = ctk.CTkLabel(live, text="")
        self.client_lbl.grid(row=6, column=3, sticky="w", padx=8)
        self.counts = ctk.CTkLabel(live, text="", font=ctk.CTkFont(weight="bold"))
        self.counts.grid(row=7, column=0, columnspan=4, sticky="w", padx=12, pady=(2, 10))
        live.grid_columnconfigure(1, weight=1)
        live.grid_columnconfigure(3, weight=1)
        self.overall.set(0)
        self.client_bar.set(0)

        ctk.CTkLabel(self, text="Live activity log (passwords are never shown)",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=22)
        self.log = ctk.CTkTextbox(self, height=180, font=ctk.CTkFont(family="Consolas", size=12))
        self.log.pack(fill="both", expand=True, padx=20, pady=(4, 14))
        self.log.configure(state="disabled")

    def refresh(self):
        st = self.app.db.stats()
        st["selected"] = len(self.app.selected_clients())
        for k, c in self.cards.items():
            c.set(st.get(k, 0))

    def show_progress(self, p: eng.Progress):
        for k in self.f:
            self.f[k].configure(text=getattr(p, k) or "-")
        self.overall.set(p.done / p.total if p.total else (1 if not p.running and p.done else 0))
        self.overall_lbl.configure(text=f"{p.done} / {p.total}   clients {p.clients_done}/{p.clients_total}")
        self.client_bar.set(p.client_done / p.client_total if p.client_total else 0)
        self.client_lbl.configure(text=f"{p.client_done} / {p.client_total}")
        self.counts.configure(text=f"✔ Successful: {p.ok}     ✖ Failed: {p.failed}     ⏳ Pending: {p.pending}"
                                   f"     ⚠ Manual: {p.manual}")
        mode = eng.MODE_NAMES.get(p.mode, "")
        self.state_lbl.configure(text=("PAUSED - " if p.paused else "RUNNING - " if p.running else "") + mode
                                 if p.running else (f"Last run: {mode} - {p.operation}" if mode else "Idle"),
                                 text_color="#BF8F00" if p.paused else "#548235" if p.running else "gray")

    def append_log(self, lines: list[str]):
        self.log.configure(state="normal")
        self.log.insert("end", "\n".join(lines) + "\n")
        n = int(self.log.index("end-1c").split(".")[0])
        if n > 1500:
            self.log.delete("1.0", f"{n - 1200}.0")
        self.log.see("end")
        self.log.configure(state="disabled")


# =====================================================================================
class ClientsPage(Page):
    title = "Client Management"

    def build(self):
        self.tool("Import Excel", self.import_excel)
        self.tool("New Excel Template", self.new_template, color="#548235", width=150)
        self.tool("Export Clients", self.export_clients, color="gray45")
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=4)
        self.search = ctk.CTkEntry(bar, placeholder_text="Search name / TAN / Client ID", width=260)
        self.search.pack(side="left", padx=(0, 6))
        self.search.bind("<KeyRelease>", lambda e: self.refresh())
        self.filter = ctk.CTkSegmentedButton(bar, values=["All", "Active", "Inactive"], command=lambda v: self.refresh())
        self.filter.set("All")
        self.filter.pack(side="left", padx=6)
        for text, cmd, color in (("Add", self.add, None), ("Edit", self.edit, None),
                                 ("Activate", lambda: self.set_active(1), "#548235"),
                                 ("Deactivate", lambda: self.set_active(0), "#BF8F00"),
                                 ("Delete", self.delete, "#C00000"),
                                 ("Validate Logins", self.validate, "#7030A0"),
                                 ("Download All Forms", self.all_forms, "#548235"),
                                 ("Open Excel", self.open_master, "gray45")):
            self.tool(text, cmd, color=color, width={"Add": 56, "Edit": 56, "Delete": 66, "Activate": 76, "Deactivate": 86,
                                                 "Validate Logins": 112, "Open Excel": 86}.get(text, 140),
                      parent=bar)
        self.table = Table(self, [("code", "Client ID", 80), ("name", "Client Name", 230), ("tan", "TAN", 100),
                                  ("user", "User ID", 110), ("active", "Active", 60), ("f130", "Form 130", 70),
                                  ("f131", "Form 131", 70), ("f133", "Form 133", 70), ("st", "131 Stmts", 80), ("dfy", "Default FY", 80),
                                  ("pwd", "Password", 80), ("login", "Last login", 260), ("notes", "Notes", 200)],
                           height=18)
        self.table.pack(fill="both", expand=True, padx=18, pady=(6, 14))
        self.table.bind_double(self.edit)
        self.master_lbl = ctk.CTkLabel(self, text="", text_color="gray", anchor="w")
        self.master_lbl.pack(fill="x", padx=20, pady=(0, 8))

    def refresh(self):
        f = self.filter.get()
        rows = []
        for c in self.app.db.clients(search=self.search.get().strip()):
            if f == "Active" and not c["active"] or f == "Inactive" and c["active"]:
                continue
            login = (f"OK {c['last_login_ok']}" if c["last_login_ok"] and not c["last_login_error"]
                     else f"ERROR: {c['last_login_error']}" if c["last_login_error"] else "-")
            rows.append({"id": c["id"], "code": c["client_code"], "name": c["name"], "tan": c["tan"],
                         "user": c["user_id"], "active": "YES" if c["active"] else "NO",
                         "f130": "YES" if c["form130"] else "NO", "f131": "YES" if c["form131"] else "NO",
                         "f133": "YES" if c["form133"] else "NO",
                         "st": c["form131_statements"] or "default", "dfy": c["default_fy"] or "",
                         "pwd": "stored" if c["enc_password"] else "MISSING", "login": login, "notes": c["notes"]})
        self.table.load(rows, iid_key="id")
        mp = self.app.s.get("client_master_path")
        self.master_lbl.configure(text=f"Client master: {mp or 'not set - use Import Excel'}    |    "
                                       f"Credential store: {self.app.vault.backend}")

    def _ids(self) -> list[int]:
        ids = [int(i) for i in self.table.selected()]
        if not ids:
            messagebox.showinfo("Select client", "Select one or more clients in the list first.", parent=self)
        return ids

    def import_excel(self):
        start = self.app.s.get("client_master_path") or str(Path.home())
        p = filedialog.askopenfilename(parent=self, title="Select Client_Credentials.xlsx",
                                       initialdir=str(Path(start).parent) if start else None,
                                       filetypes=[("Excel", "*.xlsx *.xlsm")])
        if not p:
            return
        try:
            rows, pre = excel_master.read_clients(p)
        except Exception as exc:
            messagebox.showerror("Import failed", f"Could not read Excel:\n{exc}", parent=self)
            return
        if not rows and pre.errors:
            messagebox.showerror("Import failed", pre.summary(), parent=self)
            return
        deact = messagebox.askyesno("Import options",
                                    f"{len(rows)} valid client row(s) found, {len(pre.errors)} row(s) with errors.\n\n"
                                    "Mark clients that are NOT in this Excel as inactive?\n"
                                    "(History is never deleted either way.)", parent=self)
        res = excel_master.import_master(p, self.app.db, self.app.vault, deactivate_missing=deact)
        self.app.s.set("client_master_path", p)
        (messagebox.showwarning if res.errors else messagebox.showinfo)("Import result", res.summary(), parent=self)
        if res.created + res.updated and messagebox.askyesno(
                "Remove plaintext passwords?",
                "Passwords are now stored encrypted in the application.\n\nBlank the Password column in the Excel "
                "file for extra safety? (Close the file in Excel first.)", parent=self):
            try:
                excel_master.blank_password_column(p)
            except PermissionError:
                messagebox.showerror("File in use", "Close the Excel file and try again.", parent=self)
        self.app.refresh_all()

    def new_template(self):
        p = filedialog.asksaveasfilename(parent=self, title="Save template", initialfile="Client_Credentials.xlsx",
                                         defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
        if p:
            excel_master.create_template(p)
            messagebox.showinfo("Template created", f"Template saved:\n{p}", parent=self)

    def export_clients(self):
        p = filedialog.asksaveasfilename(parent=self, initialfile="Client_Master_Export.xlsx",
                                         defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
        if p:
            excel_master.export_clients(p, self.app.db)
            messagebox.showinfo("Exported", f"Clients exported (without passwords):\n{p}", parent=self)

    def _existing(self, exclude_id=None):
        cs = self.app.db.clients(include_deleted=True)
        return ({c["client_code"] for c in cs},
                {c["tan"] for c in cs if c["id"] != exclude_id and not c["deleted"]})

    def add(self):
        codes, tans = self._existing()
        d = ClientDialog(self, None, codes, tans).result
        if d:
            self._store(d)

    def edit(self):
        ids = [int(i) for i in self.table.selected()]
        if len(ids) != 1:
            messagebox.showinfo("Edit", "Select exactly one client.", parent=self)
            return
        row = self.app.db.client(ids[0])
        codes, tans = self._existing(exclude_id=row["id"])
        d = ClientDialog(self, row, codes, tans).result
        if d:
            self._store(d)

    def _store(self, d: dict):
        pwd = d.pop("password", "")
        if pwd:
            d["enc_password"] = self.app.vault.encrypt(pwd)
        cid, created = self.app.db.upsert_client(d)
        self.app.db.add_history("CLIENT_ADDED" if created else "CLIENT_EDITED", d["name"], client_id=cid)
        log.info("Client %s %s", d["name"], "added" if created else "updated")
        self.app.refresh_all()

    def set_active(self, flag: int):
        for cid in self._ids():
            self.app.db.set_client_flag(cid, active=flag)
            self.app.db.add_history("ACTIVATED" if flag else "DEACTIVATED", "", client_id=cid)
        self.app.refresh_all()

    def delete(self):
        ids = self._ids()
        if ids and messagebox.askyesno("Remove from active master",
                                       f"Remove {len(ids)} client(s) from the active master?\n\n"
                                       "Download history and files are kept. Re-importing the client from Excel "
                                       "restores it.", parent=self):
            for cid in ids:
                self.app.db.set_client_flag(cid, deleted=1, active=0)
                self.app.db.add_history("CLIENT_REMOVED", "", client_id=cid)
            self.app.refresh_all()

    def validate(self):
        ids = [int(i) for i in self.table.selected()] or [c["id"] for c in self.app.db.clients(include_inactive=False)]
        if ids and messagebox.askyesno("Validate logins",
                                       f"Log in to TRACES for {len(ids)} client(s) to check credentials?\n"
                                       "You will be asked for each CAPTCHA.", parent=self):
            self.app.start_engine(eng.MODE_VALIDATE, explicit_ids=ids)

    def all_forms(self):
        ids = [int(i) for i in self.table.selected()]
        if not ids:
            messagebox.showinfo("Download all forms", "Select one or more clients in the list "
                                                      "(Ctrl/Shift-click for several).", parent=self)
            return
        self.app.start_all_forms(ids if len(ids) > 1 else ids[0])

    def open_master(self):
        p = self.app.s.get("client_master_path")
        if p and Path(p).exists():
            if sys.platform.startswith("win"):
                os.startfile(p)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", p])
        else:
            messagebox.showinfo("Client master", "No client master Excel imported yet.", parent=self)


# =====================================================================================
class SelectionPage(Page):
    title = "Download Selection"

    def build(self):
        self.tool("Save Selection", self.save, color="#548235")
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        # ---- left: client picker
        left = ctk.CTkFrame(body, width=300, corner_radius=10, fg_color=("#FFFFFF", "#2B2B2B"))
        left.grid(row=0, column=0, sticky="nsw", padx=(4, 8), pady=4)
        ctk.CTkLabel(left, text="Clients to process", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10, pady=(8, 2))
        lb = ctk.CTkFrame(left, fg_color="transparent")
        lb.pack(fill="x", padx=6)
        for t, cmd in (("All active", lambda: self._pick_all(True)), ("None", lambda: self._pick_all(False))):
            ctk.CTkButton(lb, text=t, width=80, height=24, command=cmd).pack(side="left", padx=3)
        self.c_search = ctk.CTkEntry(left, placeholder_text="Filter...", width=270)
        self.c_search.pack(padx=8, pady=6)
        self.c_search.bind("<KeyRelease>", lambda e: self._render_clients())
        self.client_box = ctk.CTkScrollableFrame(left, width=270, height=420, fg_color="transparent")
        self.client_box.pack(fill="both", expand=True, padx=4, pady=(0, 8))
        ctk.CTkLabel(left, text="Tick = include in run.  Click name = edit its own selection.",
                     text_color="gray", font=ctk.CTkFont(size=11), wraplength=270).pack(padx=8, pady=(0, 8))
        self.client_vars: dict[int, tk.BooleanVar] = {}

        # ---- right: tabs
        right = ctk.CTkFrame(body, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        self.tabs = ctk.CTkTabview(right, height=380)
        self.tabs.pack(fill="both", expand=True)
        tc = self.tabs.add("Common selection (all clients)")
        to = self.tabs.add("Client-specific override")

        yrs = self._years()
        tools = ctk.CTkFrame(tc, fg_color="transparent")
        tools.pack(fill="x")
        ctk.CTkLabel(tools, text="Range:").pack(side="left", padx=(2, 4))
        self.r_from = ctk.CTkOptionMenu(tools, values=yrs, width=95)
        self.r_to = ctk.CTkOptionMenu(tools, values=yrs, width=95)
        self.r_from.pack(side="left")
        ctk.CTkLabel(tools, text="to").pack(side="left", padx=4)
        self.r_to.pack(side="left")
        if yrs:
            self.r_from.set(yrs[0])
            self.r_to.set(yrs[-1])
        ctk.CTkButton(tools, text="Select range (all quarters)", width=170, command=self._apply_range).pack(side="left", padx=6)
        ctk.CTkButton(tools, text="All years", width=80, command=lambda: self.common.set_all(True)).pack(side="left", padx=3)
        ctk.CTkButton(tools, text="Select All Quarters", width=130,
                      command=lambda: self.common.set_all(True, only_years=list(self.common.get_matrix()) or None)
                      ).pack(side="left", padx=3)
        ctk.CTkButton(tools, text="Clear All Quarters", width=120, fg_color="gray55",
                      command=lambda: self.common.set_all(False)).pack(side="left", padx=3)
        self.common = YearQuarterMatrix(tc, yrs, on_change=self.update_preview, term_for=self._term)
        self.common.pack(fill="both", expand=True, pady=6)
        self.common_forms = FormPicker(tc, on_change=self.update_preview)
        self.common_forms.pack(fill="x", pady=(0, 4))

        top = ctk.CTkFrame(to, fg_color="transparent")
        top.pack(fill="x")
        self.ov_label = ctk.CTkLabel(top, text="Click a client name on the left", font=ctk.CTkFont(weight="bold"))
        self.ov_label.pack(side="left", padx=4)
        self.ov_switch = ctk.CTkSwitch(top, text="Custom selection", command=self._ov_toggle)
        self.ov_switch.pack(side="left", padx=14)
        ctk.CTkButton(top, text="Copy common", width=100, command=self._copy_common).pack(side="left", padx=3)
        ctk.CTkButton(top, text="Save client", width=100, fg_color="#548235", command=self._save_override).pack(side="left", padx=3)
        ctk.CTkButton(top, text="Remove", width=70, fg_color="#C00000", command=self._remove_override).pack(side="left", padx=3)
        ctk.CTkButton(top, text="All forms · 1 login", width=140, fg_color="#1F4E78",
                      command=self._all_forms).pack(side="left", padx=3)
        self.ov = YearQuarterMatrix(to, yrs, on_change=self._ov_changed, term_for=self._term)
        self.ov.pack(fill="both", expand=True, pady=6)
        self.ov_forms = FormPicker(to, on_change=self._ov_changed)
        self.ov_forms.pack(fill="x")
        self.cur_client: int | None = None

        # ---- PDF signing (DSC only for a single client; bulk runs are always unsigned & automatic)
        sg = ctk.CTkFrame(self, corner_radius=8, fg_color=("#FFFFFF", "#2B2B2B"))
        sg.pack(fill="x", padx=18, pady=(4, 0))
        ctk.CTkLabel(sg, text="PDF certificates:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(12, 8), pady=8)
        self.dsc_seg = ctk.CTkSegmentedButton(sg, values=["Without DSC", "With DSC"], command=self._dsc_changed)
        self.dsc_seg.pack(side="left", pady=8)
        self.all_forms_var = tk.BooleanVar(value=bool(self.app.s.get("all_forms_start")))
        ctk.CTkSwitch(sg, text="All enabled forms per client", variable=self.all_forms_var,
                      command=self._all_forms_changed).pack(side="right", padx=12)
        self.dsc_note = ctk.CTkLabel(sg, text="", text_color="gray", anchor="w", justify="left")
        self.dsc_note.pack(side="left", padx=12, fill="x", expand=True)

        # ---- bottom: final preview
        pv = ctk.CTkFrame(self, fg_color="transparent")
        pv.pack(fill="both", expand=False, padx=18, pady=(4, 12))
        self.pv_label = ctk.CTkLabel(pv, text="Final download selection", font=ctk.CTkFont(weight="bold"))
        self.pv_label.pack(anchor="w")
        self.preview = Table(pv, [("client", "Client", 200), ("tan", "TAN", 100), ("src", "Source", 90),
                                  ("sel", "Years & quarters", 420), ("forms", "Forms", 120), ("jobs", "Requests", 70)],
                             height=6)
        self.preview.pack(fill="both", expand=True)
        self.notes = ctk.CTkLabel(pv, text="", text_color="gray", anchor="w", justify="left", wraplength=1100)
        self.notes.pack(fill="x")
        self._load_saved()

    # -- helpers -------------------------------------------------------------------------
    def _years(self) -> list[str]:
        s = self.app.s
        return years.available_years(s.get("first_year"), s.get("extra_future_years"), s.get("custom_years"))

    def _term(self, fy: str) -> str:
        return "TY" if years.parse_year(fy) >= years.parse_year(self.app.s.get("new_act_first_tax_year")) else "FY"

    def reload_years(self):
        yrs = self._years()
        self.common.set_years(yrs)
        self.ov.set_years(yrs)
        self.r_from.configure(values=yrs)
        self.r_to.configure(values=yrs)

    def _load_saved(self):
        sel = Selection.from_dict(self.app.db.load_selection("common"))
        self.common.set_matrix(sel.matrix)
        self.common_forms.set(sel.forms)
        saved = set(self.app.s.get("selected_clients") or [])
        self._saved_ids = saved

    def _apply_range(self):
        rng = years.year_range(self.r_from.get(), self.r_to.get())
        self.common.set_all(True, only_years=rng)

    def _pick_all(self, on: bool):
        for cid, v in self.client_vars.items():
            c = self.app.db.client(cid)
            v.set(on and bool(c and c["active"]))
        self._picked_changed()

    def _all_forms_changed(self):
        self.app.s.set("all_forms_start", bool(self.all_forms_var.get()))
        self.update_preview()

    def _dsc_changed(self, value: str):
        self.app.s.set("pdf_dsc", value == "With DSC" and len(self.selected_ids()) == 1)
        self._update_dsc()

    def _update_dsc(self):
        n = len(self.selected_ids())
        if n == 1:
            self.dsc_seg.configure(state="normal")
            self.dsc_seg.set("With DSC" if self.app.s.get("pdf_dsc") else "Without DSC")
            self.dsc_note.configure(text=(
                "With DSC: the TRACES utility will ask you to pick your DSC and type its token PIN yourself."
                if self.app.s.get("pdf_dsc") else
                "PDFs are generated and saved to the client folder automatically after download."))
        else:
            self.dsc_seg.set("Without DSC")
            self.dsc_seg.configure(state="disabled")
            self.dsc_note.configure(text="Bulk download: PDFs are generated WITHOUT DSC and saved automatically. "
                                         "Select a single client to sign with DSC.")

    def _picked_changed(self):
        self.app.s.set("selected_clients", self.selected_ids())
        self._update_dsc()
        self.update_preview()
        self.app.pages["dashboard"].refresh()

    def selected_ids(self) -> list[int]:
        return [cid for cid, v in self.client_vars.items() if v.get()]

    def _render_clients(self):
        for w in self.client_box.winfo_children():
            w.destroy()
        flt = self.c_search.get().strip().lower()
        overrides = {k for k, v in self.app.db.all_selections().items() if k.startswith("client:") and v.get("override")}
        for c in self.app.db.clients():
            if flt and flt not in c["name"].lower() and flt not in c["tan"].lower():
                continue
            if c["id"] not in self.client_vars:
                self.client_vars[c["id"]] = tk.BooleanVar(value=c["id"] in self._saved_ids and bool(c["active"]))
            row = ctk.CTkFrame(self.client_box, fg_color="transparent")
            row.pack(fill="x", pady=1)
            cb = ctk.CTkCheckBox(row, text="", width=24, variable=self.client_vars[c["id"]], command=self._picked_changed)
            cb.pack(side="left")
            if not c["active"]:
                cb.configure(state="disabled")
            tag = " ★" if f"client:{c['id']}" in overrides else ""
            color = None if c["active"] else "gray"
            btn = ctk.CTkButton(row, text=f"{c['name']}{tag}", anchor="w", height=24, fg_color="transparent",
                                text_color=color or ("#1F2D3D", "#EEEEEE"), hover_color=("#E9EEF5", "#3A3A3A"),
                                command=lambda cid=c["id"]: self._edit_client(cid))
            btn.pack(side="left", fill="x", expand=True)

    def _edit_client(self, cid: int):
        self.cur_client = cid
        c = self.app.db.client(cid)
        sel = Selection.from_dict(self.app.db.load_selection(f"client:{cid}"))
        self.ov_label.configure(text=f"{c['name']} ({c['tan']})")
        if sel.override:
            self.ov_switch.select()
        else:
            self.ov_switch.deselect()
            sel = Selection(matrix=self.common.get_matrix(), forms=self.common_forms.get())
            if c["default_fy"] and not sel.matrix:
                sel.matrix = {c["default_fy"]: list(years.QUARTERS)}
        self.ov.set_matrix(sel.matrix)
        self.ov_forms.set(sel.forms)
        self.tabs.set("Client-specific override")

    def _ov_toggle(self):
        self._save_override(quiet=True)

    def _ov_changed(self):
        if self.cur_client is not None and not self.ov_switch.get():
            self.ov_switch.select()

    def _copy_common(self):
        self.ov.set_matrix(self.common.get_matrix())
        self.ov_forms.set(self.common_forms.get())
        self._ov_changed()

    def _save_override(self, quiet: bool = False):
        if self.cur_client is None:
            if not quiet:
                messagebox.showinfo("Override", "Click a client name on the left first.", parent=self)
            return
        sel = Selection(matrix=self.ov.get_matrix(), forms=self.ov_forms.get(), override=bool(self.ov_switch.get()))
        self.app.db.save_selection(f"client:{self.cur_client}", sel.to_dict())
        self._render_clients()
        self.update_preview()

    def _all_forms(self):
        if self.cur_client is None:
            messagebox.showinfo("Download all forms", "Click a client name on the left first.", parent=self)
            return
        if self.ov_switch.get():
            self._save_override(quiet=True)
        self.app.start_all_forms(self.cur_client)

    def _remove_override(self):
        if self.cur_client is not None:
            self.app.db.delete_selection(f"client:{self.cur_client}")
            self.ov_switch.deselect()
            self._render_clients()
            self.update_preview()

    def save(self, quiet: bool = False):
        self.app.db.save_selection("common", Selection(matrix=self.common.get_matrix(),
                                                       forms=self.common_forms.get()).to_dict())
        if self.cur_client is not None and self.ov_switch.get():
            self._save_override(quiet=True)
        self.app.s.set("selected_clients", self.selected_ids())
        if not quiet:
            messagebox.showinfo("Saved", "Selection preferences saved.", parent=self)
        self.update_preview()

    def update_preview(self):
        # persist common silently so resolve() sees the current state
        self.app.db.save_selection("common", Selection(matrix=self.common.get_matrix(),
                                                       forms=self.common_forms.get()).to_dict())
        ids = self.selected_ids()
        all_forms = bool(self.app.s.get("all_forms_start"))
        jobs, notes = resolve(self.app.db, ids, self.app.s.get("form131_statement_types"),
                              self.app.s.get("new_act_first_tax_year"), all_forms=all_forms)
        per: dict[int, int] = {}
        for j in jobs:
            per[j.client_id] = per.get(j.client_id, 0) + 1
        rows = []
        from ..selection import effective
        for cid in ids:
            c = self.app.db.client(cid)
            sel = effective(self.app.db, c)
            forms = ([f for f in ("130", "131", "133") if c[f"form{f}"]] if all_forms else sel.forms)
            rows.append({"client": c["name"], "tan": c["tan"], "src": "Override" if sel.override else "Common",
                         "sel": sel.describe(), "forms": ", ".join(f"Form {f}" for f in forms) or "-",
                         "jobs": per.get(cid, 0)})
        self.preview.load(rows)
        self.pv_label.configure(text=f"Final download selection - {len(ids)} client(s), {len(jobs)} request(s)")
        self.notes.configure(text="\n".join(dict.fromkeys(notes))[:1200])

    def refresh(self):
        self._render_clients()
        self._update_dsc()
        self.update_preview()


# =====================================================================================
class HistoryPage(Page):
    title = "Download History"

    def build(self):
        self.search = ctk.CTkEntry(self.head_tools, placeholder_text="Search", width=240)
        self.search.pack(side="left", padx=4)
        self.search.bind("<KeyRelease>", lambda e: self.refresh())
        self.tool("Open Folder", self.open_sel, color="gray45")
        self.tool("Clear History", self.clear_history, color="#C00000")
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        a = self.tabs.add("Certificates by period")
        b = self.tabs.add("Event history")
        self.tasks = Table(a, TASK_COLS + [("upd", "Updated", 135), ("dir", "Folder", 400)], status_key="status", height=20)
        self.tasks.pack(fill="both", expand=True)
        self.tasks.bind_double(self.open_sel)
        self.hist = Table(b, [("ts", "Time", 140), ("client", "Client", 190), ("tan", "TAN", 100), ("fy", "Year", 70),
                              ("q", "Qtr", 45), ("form", "Form", 55), ("req", "Request", 90), ("event", "Event", 130),
                              ("detail", "Detail", 500)], height=20)
        self.hist.pack(fill="both", expand=True)

    def refresh(self):
        s = self.search.get().strip()
        self.tasks.load(task_rows(self.app.db.tasks_view(search=s), self.app.s), iid_key="id")
        self.hist.load([{"ts": h["ts"], "client": h["client_name"], "tan": h["tan"], "fy": h["fy"], "q": h["quarter"],
                         "form": h["form"], "req": h["request_no"], "event": h["event"], "detail": h["detail"]}
                        for h in self.app.db.history_view(search=s)])

    def clear_history(self):
        if self.app.engine.running:
            messagebox.showinfo("Clear History", "Stop the running session first.", parent=self)
            return
        if messagebox.askyesno("Clear History",
                               "Delete ALL download history and pending/failed items?\n\n"
                               "Clients, settings and the certificate files in your folders are kept.",
                               parent=self):
            n = self.app.db.clear_history()
            log.info("Download history cleared by user (%d period record(s))", n)
            self.app.refresh_all()
            self.refresh()

    def open_sel(self):
        for iid in self.tasks.selected()[:3]:
            t = self.app.db.task(int(iid))
            if t and t["output_dir"]:
                organizer.open_folder(Path(t["output_dir"]))


class _TaskListPage(Page):
    statuses: tuple = ()

    def build(self):
        self.extra_tools()
        self.table = Table(self, TASK_COLS, status_key="status", height=22)
        self.table.pack(fill="both", expand=True, padx=16, pady=(4, 6))
        self.table.bind_double(self.open_sel)
        self.info = ctk.CTkLabel(self, text="", text_color="gray", anchor="w", justify="left")
        self.info.pack(fill="x", padx=20, pady=(0, 12))

    def extra_tools(self): ...

    def refresh(self):
        self.table.load(task_rows(self.app.db.tasks_view(statuses=self.statuses), self.app.s), iid_key="id")

    def open_sel(self):
        for iid in self.table.selected()[:3]:
            t = self.app.db.task(int(iid))
            if t and t["output_dir"]:
                organizer.open_folder(Path(t["output_dir"]))


class PendingPage(_TaskListPage):
    title = "Pending Downloads"
    statuses = PENDING_STATES

    def extra_tools(self):
        self.tool("Refresh Status", lambda: self.app.start_engine(eng.MODE_REFRESH), width=130)
        self.tool("Open PDF Utility", self.open_utility, color="#7030A0", width=130)
        self.tool("Scan for Converted PDFs", self.scan, color="#548235", width=180)
        self.tool("Open Folder", self.open_sel, color="gray45")
        self.tool("Clear Pending", self.clear_pending, color="#C00000")

    def clear_pending(self):
        if self.app.engine.running:
            messagebox.showinfo("Clear Pending", "Stop the running session first.", parent=self)
            return
        if messagebox.askyesno("Clear Pending", "Remove all pending, failed and needs-attention items from the "
                                                "list?\n\nCompleted history and all files are kept.", parent=self):
            n = self.app.db.clear_pending()
            log.info("Pending list cleared by user (%d item(s))", n)
            self.app.refresh_all()
            self.refresh()

    def refresh(self):
        super().refresh()
        self.info.configure(text="REQUESTED = submitted on TRACES, file not ready yet (TRACES usually needs minutes to 48 hours). "
                                 "Use REFRESH STATUS later.\nDOWNLOADED = ZIP saved; convert it with the TRACES PDF utility "
                                 "into the same folder (password = TAN in capitals), then click 'Scan for Converted PDFs'.")

    def open_utility(self):
        ok, why = converter.converter_ready(self.app.s)
        if not ok:
            messagebox.showwarning("PDF utility", why, parent=self)
            return
        converter.launch_utility(self.app.s)

    def scan(self):
        n = eng.scan_converted(self.app.db, self.app.s)
        messagebox.showinfo("Scan", f"{n} period(s) marked completed.", parent=self)
        self.app.refresh_all()


class FailedPage(_TaskListPage):
    title = "Failed Downloads & Manual Attention"
    statuses = (FAILED, MANUAL)

    def extra_tools(self):
        self.tool("Retry Failed", lambda: self.app.start_engine(eng.MODE_RETRY), color="#C00000")
        self.tool("Mark Skipped", self.skip, color="gray45")
        self.tool("Screenshots", lambda: organizer.open_folder(paths.SCREENSHOT_DIR), color="gray45")

    def refresh(self):
        super().refresh()
        self.info.configure(text="FAILED items are retried automatically by RETRY FAILED. MANUAL items need you: "
                                 "complete KYC / convert ZIP / read the message, then retry or refresh.")

    def skip(self):
        for iid in self.table.selected():
            self.app.db.update_task(int(iid), "SKIPPED", "marked skipped by user", status="SKIPPED")
        self.app.refresh_all()


# =====================================================================================
class ReportsPage(Page):
    title = "Reports"

    def build(self):
        box = ctk.CTkFrame(self, corner_radius=10, fg_color=("#FFFFFF", "#2B2B2B"))
        box.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(box, text="Excel report workbook", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(box, justify="left", anchor="w", text=(
            "Sheets: Summary, Client-wise, All Periods, Pending, Failed, Manual Attention, History, Clients.\n"
            "Every figure is read from the application database at the time of export.")).pack(anchor="w", padx=14)
        ctk.CTkButton(box, text="EXPORT REPORT", height=36, command=self.app.export_report).pack(anchor="w", padx=14, pady=12)
        self.stats = ctk.CTkTextbox(self, height=260, font=ctk.CTkFont(family="Consolas", size=13))
        self.stats.pack(fill="both", expand=True, padx=20, pady=(0, 14))

    def refresh(self):
        st = self.app.db.stats()
        lines = [f"{k.replace('_', ' ').title():<34}{v:>8}" for k, v in st.items()]
        by: dict[str, int] = {}
        for t in self.app.db.tasks_view():
            by[t["status"]] = by.get(t["status"], 0) + 1
        lines += ["", "Periods by status:"] + [f"  {k:<32}{v:>8}" for k, v in sorted(by.items())]
        runs = self.app.db.q("SELECT * FROM runs ORDER BY id DESC LIMIT 10")
        lines += ["", "Recent sessions:"] + [
            f"  {r['started_at']}  {eng.MODE_NAMES.get(r['mode'], r['mode']):<24} {r['summary'] or 'running'}" for r in runs]
        self.stats.configure(state="normal")
        self.stats.delete("1.0", "end")
        self.stats.insert("1.0", "\n".join(lines))
        self.stats.configure(state="disabled")


class FoldersPage(Page):
    title = "Folder Management"

    def build(self):
        f = ctk.CTkFrame(self, corner_radius=10, fg_color=("#FFFFFF", "#2B2B2B"))
        f.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(f, text="Download root folder").grid(row=0, column=0, sticky="w", padx=12, pady=8)
        self.root_e = ctk.CTkEntry(f, width=560)
        self.root_e.grid(row=0, column=1, padx=6, pady=8)
        ctk.CTkButton(f, text="Browse", width=80, command=self.browse).grid(row=0, column=2, padx=6)
        ctk.CTkLabel(f, text="Folder pattern").grid(row=1, column=0, sticky="w", padx=12, pady=8)
        self.pat_e = ctk.CTkEntry(f, width=560)
        self.pat_e.grid(row=1, column=1, padx=6, pady=8)
        ctk.CTkButton(f, text="Save", width=80, command=self.save, fg_color="#548235").grid(row=1, column=2, padx=6)
        ctk.CTkLabel(f, text="Placeholders: {client_name} {tan} {fy} {fy_label} {quarter} {form} {form_label} {statement}",
                     text_color="gray").grid(row=2, column=1, sticky="w", padx=6)
        self.example = ctk.CTkLabel(f, text="", text_color="#1F4E78")
        self.example.grid(row=3, column=1, sticky="w", padx=6, pady=(0, 10))
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=20)
        self.tool("Open Root Folder", lambda: organizer.open_folder(Path(self.app.s.get("download_root"))), width=150, parent=bar)
        self.tool("Create Client Folders", self.create_all, width=170, parent=bar)
        self.tool("Scan for Converted PDFs", lambda: (eng.scan_converted(self.app.db, self.app.s), self.app.refresh_all()),
                  width=180, parent=bar, color="#548235")
        self.table = Table(self, [("client", "Client", 220), ("tan", "TAN", 100), ("pdfs", "PDF files", 80),
                                  ("path", "Folder", 600)], height=14)
        self.table.pack(fill="both", expand=True, padx=20, pady=10)
        self.table.bind_double(self.open_sel)

    def _client_root(self, c) -> Path:
        p = organizer.task_folder(self.app.s, c["name"], c["tan"], "2025-26", "Q4", "131", "26Q")
        rel = p.relative_to(Path(self.app.s.get("download_root")))
        return Path(self.app.s.get("download_root")) / rel.parts[0]

    def refresh(self):
        self.root_e.delete(0, "end")
        self.root_e.insert(0, self.app.s.get("download_root"))
        self.pat_e.delete(0, "end")
        self.pat_e.insert(0, self.app.s.get("folder_pattern"))
        ex = organizer.task_folder(self.app.s, "ABC Traders", "DELA12345B", "2025-26", "Q4", "131", "26Q")
        self.example.configure(text=f"Example: {ex}")
        rows = []
        for c in self.app.db.clients():
            p = self._client_root(c)
            n = len(list(p.rglob("*.pdf"))) if p.exists() else 0
            rows.append({"id": c["id"], "client": c["name"], "tan": c["tan"], "pdfs": n, "path": str(p)})
        self.table.load(rows, iid_key="id")

    def browse(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.root_e.get())
        if d:
            self.root_e.delete(0, "end")
            self.root_e.insert(0, d)
            self.save()

    def save(self):
        pat = self.pat_e.get().strip() or "{client_name}_{tan}/{fy_label}/{quarter}/{form_label}"
        try:
            pat.format(client_name="a", tan="b", fy="c", fy_label="d", quarter="e", form="f", form_label="g", statement="h")
        except (KeyError, IndexError) as e:
            messagebox.showerror("Pattern", f"Unknown placeholder {e}", parent=self)
            return
        self.app.s.set("download_root", self.root_e.get().strip())
        self.app.s.set("folder_pattern", pat)
        self.refresh()

    def create_all(self):
        for c in self.app.db.clients(include_inactive=False):
            self._client_root(c).mkdir(parents=True, exist_ok=True)
        self.refresh()

    def open_sel(self):
        for iid in self.table.selected()[:3]:
            c = self.app.db.client(int(iid))
            organizer.open_folder(self._client_root(c))


# =====================================================================================
class SettingsPage(Page):
    title = "Settings"

    def build(self):
        self.tool("Save Settings", self.save, color="#548235")
        sc = ctk.CTkScrollableFrame(self, fg_color="transparent")
        sc.pack(fill="both", expand=True, padx=16, pady=4)
        self.w: dict[str, object] = {}

        def section(t):
            ctk.CTkLabel(sc, text=t, font=ctk.CTkFont(size=15, weight="bold"), text_color="#1F4E78").pack(
                anchor="w", pady=(14, 4))
            fr = ctk.CTkFrame(sc, corner_radius=8, fg_color=("#FFFFFF", "#2B2B2B"))
            fr.pack(fill="x")
            fr.grid_columnconfigure(1, weight=1)
            return fr

        def entry(fr, key, label, width=420, hint=""):
            r = len(fr.grid_slaves()) // 3
            ctk.CTkLabel(fr, text=label, anchor="w", width=240).grid(row=r, column=0, sticky="w", padx=10, pady=5)
            e = ctk.CTkEntry(fr, width=width)
            e.grid(row=r, column=1, sticky="w", padx=6, pady=5)
            ctk.CTkLabel(fr, text=hint, text_color="gray", anchor="w").grid(row=r, column=2, sticky="w", padx=6)
            self.w[key] = e

        def option(fr, key, label, values, hint=""):
            r = len(fr.grid_slaves()) // 3
            ctk.CTkLabel(fr, text=label, anchor="w", width=240).grid(row=r, column=0, sticky="w", padx=10, pady=5)
            o = ctk.CTkOptionMenu(fr, values=values, width=200)
            o.grid(row=r, column=1, sticky="w", padx=6, pady=5)
            ctk.CTkLabel(fr, text=hint, text_color="gray", anchor="w").grid(row=r, column=2, sticky="w", padx=6)
            self.w[key] = o

        p = section("Portal")
        option(p, "portal_mode", "Mode", ["live", "simulation"], "simulation = practice without TRACES")
        entry(p, "login_url", "TRACES login URL")
        option(p, "browser_channel", "Browser", ["chrome", "msedge", "chromium"],
               "chrome = Google Chrome (separate window, your own Chrome is not touched)")
        option(p, "captcha_mode", "CAPTCHA entry", ["dialog", "browser"], "dialog = image shown in this app")
        entry(p, "manual_wait_timeout_min", "Max wait for manual step (min)", 80)
        entry(p, "slow_mo_ms", "Browser action delay (ms)", 80, "higher = gentler on the portal")
        entry(p, "page_timeout_s", "Page timeout (s)", 80)
        entry(p, "form131_statement_types", "Default Form 131 statements", 160, "e.g. 26Q,27Q")
        r = len(p.grid_slaves()) // 3
        ctk.CTkButton(p, text="Edit portal selectors (selectors.json)", width=260,
                      command=lambda: self._open(paths.SELECTORS_PATH)).grid(row=r, column=1, sticky="w", padx=6, pady=8)

        y = section("Years")
        entry(y, "first_year", "First year shown", 100)
        entry(y, "extra_future_years", "Years after current to show", 80)
        entry(y, "custom_years", "Additional years", 300, "comma separated, e.g. 2019-20,2020-21")
        entry(y, "new_act_first_tax_year", "First Tax Year under IT Act 2025", 100,
              "from this year TRACES names are Form 130/131")

        rb = section("Retries & pacing")
        entry(rb, "max_retries", "Automatic retries per step", 80)
        entry(rb, "retry_backoff_s", "Retry back-off (s)", 80)
        entry(rb, "delay_between_clients_s", "Pause between clients (s)", 80)
        entry(rb, "ready_wait_s", "Wait for file after request (s)", 80, "download in the same run; large files later")
        entry(rb, "ready_poll_s", "Check every (s)", 80)
        entry(rb, "login_batch_size", "Clients per CAPTCHA round", 80, "all CAPTCHAs of a round first, then unattended")

        cv = section("PDF conversion (official TRACES utility)")
        option(cv, "converter_mode", "Mode", ["utility", "assisted", "cli", "off"],
               "utility = app runs TRACES PDF Generation Utility itself")
        entry(cv, "pdf_utility_exe", "PDF Generation Utility .exe", 460, "blank = tools\\pdf_utility (auto)")
        r = len(cv.grid_slaves()) // 3
        ctk.CTkButton(cv, text="Test PDF utility", width=130, command=self._test_utility).grid(
            row=r, column=1, sticky="w", padx=6, pady=4)
        entry(cv, "converter_jar", "TRACES PDF Converter .jar", 460)
        r = len(cv.grid_slaves()) // 3
        ctk.CTkButton(cv, text="Browse .jar", width=110, command=self._pick_jar).grid(row=r, column=1, sticky="w", padx=6)
        entry(cv, "java_path", "Java executable", 300, "java on PATH or full path to java.exe")
        entry(cv, "converter_cli_template", "CLI template (cli mode)", 460, "{java} {jar} {zip} {password} {out}")

        ui = section("Appearance")
        option(ui, "appearance", "Theme", ["light", "dark", "system"])
        info = section("Data locations")
        for t in (f"Database: {paths.DB_PATH}", f"Logs: {paths.LOG_DIR}", f"Config: {paths.CONFIG_DIR}",
                  f"Credential store: {self.app.vault.backend}"):
            ctk.CTkLabel(info, text=t, anchor="w").grid(sticky="w", padx=10, pady=2)

    def _open(self, p: Path):
        if not p.exists():
            from ..portal import selectors
            selectors.load(p)
        if sys.platform.startswith("win"):
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(p)])

    def _test_utility(self):
        from .. import pdf_utility
        try:
            p = pdf_utility.dump_controls(self.app.s)
            messagebox.showinfo("PDF utility", f"Utility opened and its screen labels were saved to:\n{p}\n\n"
                                               "Send this file to support if automatic conversion fails.", parent=self)
        except Exception as exc:
            messagebox.showerror("PDF utility", str(exc), parent=self)

    def _pick_jar(self):
        f = filedialog.askopenfilename(parent=self, filetypes=[("Java archive", "*.jar")])
        if f:
            e = self.w["converter_jar"]
            e.delete(0, "end")
            e.insert(0, f)

    def refresh(self):
        s = self.app.s
        for k, w in self.w.items():
            v = s.get(k)
            if isinstance(v, list):
                v = ",".join(v)
            if k == "browser_channel" and not v:
                v = "chromium"
            if isinstance(w, ctk.CTkOptionMenu):
                w.set(str(v))
            else:
                w.delete(0, "end")
                w.insert(0, "" if v is None else str(v))

    def save(self):
        s = self.app.s
        ints = {"manual_wait_timeout_min", "slow_mo_ms", "page_timeout_s", "extra_future_years", "max_retries",
                "retry_backoff_s", "delay_between_clients_s", "ready_wait_s", "ready_poll_s",
                "login_batch_size"}
        errs = []
        new = {}
        for k, w in self.w.items():
            v = w.get().strip() if isinstance(w, ctk.CTkEntry) else w.get()
            if k in ints:
                try:
                    v = int(float(v))
                except ValueError:
                    errs.append(f"{k}: number expected")
                    continue
            if k in ("custom_years", "form131_statement_types"):
                v = [x.strip().upper() if k == "form131_statement_types" else x.strip() for x in v.split(",") if x.strip()]
            if k in ("first_year", "new_act_first_tax_year"):
                try:
                    v = years.normalize(v)
                except ValueError as e:
                    errs.append(str(e))
                    continue
            if k == "browser_channel" and v == "chromium":
                v = ""
            new[k] = v
        for cy in new.get("custom_years", []):
            try:
                years.normalize(cy)
            except ValueError as e:
                errs.append(str(e))
        if errs:
            messagebox.showerror("Settings", "\n".join(errs), parent=self)
            return
        for k, v in new.items():
            s.set(k, v, save=False)
        s.save()
        ctk.set_appearance_mode(s.get("appearance"))
        self.app.pages["selection"].reload_years()
        self.app.update_mode_badge()
        messagebox.showinfo("Settings", "Settings saved.", parent=self)


class LogsPage(Page):
    title = "Activity Logs"

    def build(self):
        self.tool("Reload", self.refresh)
        self.tool("Open Logs Folder", lambda: organizer.open_folder(paths.LOG_DIR), color="gray45", width=140)
        self.level = ctk.CTkSegmentedButton(self.head_tools, values=["ALL", "WARNING", "ERROR"], command=lambda v: self.refresh())
        self.level.set("ALL")
        self.level.pack(side="left", padx=6)
        self.box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.box.pack(fill="both", expand=True, padx=18, pady=(4, 14))

    def refresh(self):
        p = paths.LOG_DIR / "activity.log"
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[-3000:] if p.exists() else []
        lvl = self.level.get()
        if lvl == "WARNING":
            lines = [l for l in lines if "| WARNING" in l or "| ERROR" in l]
        elif lvl == "ERROR":
            lines = [l for l in lines if "| ERROR" in l]
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.insert("1.0", "\n".join(lines))
        self.box.see("end")
        self.box.configure(state="disabled")
