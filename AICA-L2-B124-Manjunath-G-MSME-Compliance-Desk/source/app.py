"""MSME Compliance Desk - main file.

Open this file in IDLE and press F5, or use the Windows app made from it.
Keep it in the same folder as all the files whose names begin with md_.
"""
import gc
import os
import queue
import sys
import threading
import tkinter as tk
import traceback
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
PIP = "py -m pip install customtkinter pandas openpyxl python-docx reportlab pdfplumber"


def _stop(title, text):
    print(title, "\n", text)
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(title, text)
    root.destroy()
    raise SystemExit


if sys.version_info < (3, 10):
    _stop("Python is too old", "Please install Python 3.10 or later from python.org.")
try:
    import customtkinter as ctk
    import openpyxl  # noqa: F401
    import pdfplumber  # noqa: F401
except ImportError as e:
    _stop("A library is missing", f"Missing: {e.name}\n\nOpen CMD, run this once, then press F5 again:\n\n{PIP}")
try:
    import md_ask as ask
    import md_calc as calc
    import md_checks as checks
    import md_dash as dash
    import md_db as db
    import md_files as files
    import md_import as imp
    import md_lock as lock
    import md_look as look
    import md_output as output
    import md_reports as reports
    import md_remind as remind
    import md_selftest as selftest
    import md_table as tables
    import md_vendors as ven
except ImportError as e:
    _stop("A file is missing", f"{e.name}.py was not found.\n\nUnzip the whole MSMEDesk folder and keep all files together.")

from md_look import ACCENT, AMBER, CARD, GREEN, GREY, INK, LINE, NAVY, PAGE, RED, SIDE, SIDE_ON, SIDE_TEXT, Chart, Table, Tile, button, heading, label  # noqa: E402

PRACTICE = {"dummy_data": dict(name="Demo Components Pvt Ltd", pan="ZZZCD0001Z", constitution="Company", records=db.BILLWISE),
            "dummy_data_2_no_bills": dict(name="Sri Lakshmi Stores", pan="ZZZPL0002Z", constitution="Proprietorship", records=db.OLDEST),
            "dummy_data_3_excel": dict(name="Hoysala Foods Pvt Ltd", pan="ZZZCN0003Z", constitution="Company", records=db.BILLWISE)}


class Popup(ctk.CTkToplevel):
    def __init__(self, app, title, size):
        super().__init__(app, fg_color=PAGE)
        self.app = app
        self.title(title)
        w, h = (int(x) for x in size.split("x"))
        self.geometry(f"{w}x{min(h, app.winfo_screenheight() - 90)}+{max(min(app.winfo_rootx() + 60, app.winfo_screenwidth() - w - 20), 0)}+{max(app.winfo_rooty() + 10, 0)}")
        self.transient(app)
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(150, self._front)

    def _front(self):
        if self.winfo_exists():
            self.lift()
            self.focus_set()
            self.grab_set()


def typed(iso):
    return "-".join(reversed(iso.split("-"))) if iso else ""


class App(ctk.CTk):
    def __init__(self):
        look.theme()
        super().__init__(fg_color=PAGE)
        self.title("MSME Compliance Desk")
        self.geometry("1180x720")
        self.minsize(980, 600)
        if os.name == "nt":
            self.after(50, lambda: self.state("zoomed"))
        self.common = db.Common()
        ctk.set_appearance_mode(self.common.setting("look", "light"))
        look.style(self)
        self.user = self.client = self.fy = None
        self.busy = False
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        if sys.platform == "win32" and (HERE / "app.ico").exists():
            self.iconbitmap(str(HERE / "app.ico"))
        self.body = None
        self.login_page()

    # -------------------------------------------------------- general
    def report_callback_exception(self, kind, value, tb):
        """Every problem is shown in a window. Nothing fails silently."""
        if isinstance(value, db.DeskError):
            messagebox.showwarning("Please check", str(value), parent=self.front())
            return
        text = "".join(traceback.format_exception(kind, value, tb))
        print(text)
        messagebox.showerror("Unexpected problem", "Something went wrong. Please send a screenshot of this message.\n\n"
                             + text[-900:], parent=self.front())

    def front(self):
        tops = [w for w in self.winfo_children() if isinstance(w, Popup) and w.winfo_exists()]
        return tops[-1] if tops else self

    def quit_app(self):
        if self.busy:
            messagebox.showinfo("Please wait", "Files are still being loaded.", parent=self)
            return
        if self.client:
            self.client.close()
        self.destroy()

    def fresh(self):
        if self.body:
            self.body.destroy()
        self.body = ctk.CTkFrame(self, fg_color=PAGE, corner_radius=0)
        self.body.pack(fill="both", expand=True)
        return self.body

    # -------------------------------------------------------- login
    def login_page(self):
        first = not self.common.has_users()
        if self.client:
            self.client.close()
        self.user = self.client = None
        box = ctk.CTkFrame(self.fresh(), fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE)
        box.place(relx=.5, rely=.47, anchor="center")
        label(box, "MSME Compliance Desk", font=("Segoe UI", 24, "bold"), text_color=NAVY).pack(padx=50, pady=(30, 4))
        label(box, "First use: create your login" if first else "Please log in", text_color=GREY).pack(pady=(0, 14))
        name = ctk.CTkEntry(box, width=300, height=36, placeholder_text="User name")
        name.pack(pady=6)
        pw = ctk.CTkEntry(box, width=300, height=36, placeholder_text="Password", show="*")
        pw.pack(pady=6)
        again = ctk.CTkEntry(box, width=300, height=36, placeholder_text="Type the password again", show="*")
        if first:
            again.pack(pady=6)
            label(box, "At least 8 characters. Keep it safe: it cannot be recovered,\n"
                       "but READ_ME_FIRST.txt explains how to set up a new login.",
                  font=("Segoe UI", 11), text_color=GREY).pack(pady=(4, 0), padx=30)

        def go(_=None):
            if first:
                if pw.get() != again.get():
                    raise db.DeskError("The two passwords are not the same.")
                self.common.add_user(name.get(), pw.get(), "Reviewer")
            self.user = self.common.login(name.get(), pw.get())
            self.clients_page()
        button(box, "Create login" if first else "Log in", go, width=300).pack(pady=(16, 30))
        for e in (name, pw, again):
            e.bind("<Return>", go)
        self.after(200, lambda: name.winfo_exists() and name.focus_set())

    # -------------------------------------------------------- clients
    def clients_page(self):
        if self.client:
            self.client.close()
            self.client = None
        page = self.fresh()
        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x", padx=26, pady=(20, 10))
        heading(top, "Clients", "Double-click a client to open it. New here? Try a practice client first.").pack(side="left")
        button(top, "Log out", self.login_page, False, 90).pack(side="right")
        button(top, "Users", self.users_popup, False, 90).pack(side="right", padx=8)
        button(top, "Download quick guide", self.save_guide, True, 180).pack(side="right", padx=(8, 0))
        button(top, "Help", self.help_popup, False, 90).pack(side="right")
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=26, pady=(0, 10))
        table = Table(page, [("Client", 380, "w"), ("PAN", 140, "w"), ("Constitution", 160, "w"), ("Tally data up to", 150, "w"), ("Problems", 130, "e")],
                      lambda cid: self.open_client(cid))

        def need():
            if table.selected() is None:
                raise db.DeskError("Please click a client in the list first.")
            return table.selected()
        button(row, "Open client", lambda: self.open_client(need()), bool(self.common.clients())).pack(side="left")
        button(row, "New client", lambda: self.client_popup(None), not self.common.clients()).pack(side="left", padx=8)
        button(row, "Practice client", self.practice_popup, False).pack(side="left")
        button(row, "Backup and restore", lambda: self.backup_popup(table.selected()), False, 170).pack(side="right")
        rows = []
        for c in self.common.clients():
            cl = db.Client(c["id"])
            if cl.upgraded and checks.data_date(cl):
                imp.rework(cl)
                checks.run_checks(cl)
            p = cl.profile()
            n = cl.one("SELECT COUNT(*) FROM exceptions WHERE active=1 AND cleared_note IS NULL")[0]
            rows.append(([p["name"], p["pan"], p["constitution"], db.show_date(checks.data_date(cl)) or "No data yet", n], c["id"], None))
            cl.close()
        table.fill(rows)
        table.pack(fill="both", expand=True, padx=26, pady=(0, 8))
        label(page, f"Data folder: {db.data_dir()}     Version {db.APP_VERSION}", font=("Segoe UI", 11), text_color=GREY).pack(anchor="w", padx=28, pady=(0, 10))

    def users_popup(self):
        w = Popup(self, "Users", "520x470")
        heading(w, "Users").pack(anchor="w", padx=20, pady=(16, 6))
        t = Table(w, [("Name", 260, "w"), ("Role", 160, "w")], height=5)
        t.pack(fill="both", expand=True, padx=20)
        show = lambda: t.fill([((u["name"], u["role"]), u["name"], None) for u in self.common.users()])
        show()
        f = ctk.CTkFrame(w, fg_color="transparent")
        f.pack(fill="x", padx=20, pady=12)
        name = ctk.CTkEntry(f, placeholder_text="New user name", width=230)
        pw = ctk.CTkEntry(f, placeholder_text="Password", show="*", width=230)
        role = ctk.CTkOptionMenu(f, values=db.ROLES, width=230)
        old = ctk.CTkEntry(f, placeholder_text="My present password", show="*", width=230)
        new = ctk.CTkEntry(f, placeholder_text="My new password", show="*", width=230)

        def add():
            self.need_reviewer("add users")
            self.common.add_user(name.get(), pw.get(), role.get())
            name.delete(0, "end")
            pw.delete(0, "end")
            show()

        def change():
            self.common.change_password(self.user["name"], old.get(), new.get())
            messagebox.showinfo("Done", "Your password was changed.", parent=w)
        for i, x in enumerate((name, pw, role, button(f, "Add user", add, width=230))):
            x.grid(row=i, column=0, pady=4, padx=(0, 14))
        for i, x in enumerate((old, new, button(f, "Change my password", change, False, 230))):
            x.grid(row=i, column=1, pady=4)

    def need_reviewer(self, what):
        if self.user["role"] != "Reviewer":
            raise db.DeskError(f"Only a user with the Reviewer role can {what}.")

    def client_popup(self, client):
        old = client.profile() if client else {}
        w = Popup(self, "Client details", "720x680")
        heading(w, "Client details").pack(anchor="w", padx=22, pady=(14, 4))
        f = ctk.CTkScrollableFrame(w, fg_color=CARD)
        f.pack(fill="both", expand=True, padx=20)
        f.grid_columnconfigure(1, weight=1)
        get, line = {}, [0]
        basic = f
        more = ctk.CTkFrame(basic, fg_color=CARD)
        more.grid_columnconfigure(1, weight=1)

        def add(key, text, widget, hint=""):
            label(f, text).grid(row=line[0], column=0, sticky="w", padx=10, pady=(7, 0))
            widget.grid(row=line[0], column=1, sticky="ew", padx=10, pady=(7, 0))
            if hint:
                label(f, hint, font=("Segoe UI", 11), text_color=GREY, wraplength=400, justify="left").grid(row=line[0] + 1, column=1, sticky="w", padx=12)
            line[0] += 2
            get[key] = widget.get

        def entry(value):
            e = ctk.CTkEntry(f)
            e.insert(0, value or "")
            return e

        def menu(values, value):
            m = ctk.CTkOptionMenu(f, values=values)
            m.set(value or values[0])
            return m
        yn = lambda k, d: "Yes" if old.get(k, d) else "No"
        AGREE = ["No agreement: 15 days", "Assume written agreement: 45 days"]
        add("name", "Client name", entry(old.get("name")))
        add("pan", "PAN", entry(old.get("pan")))
        add("constitution", "Type of client", menu(db.CONSTITUTIONS, old.get("constitution")))
        add("opening_date", "Tally books begin on", entry(typed(old.get("opening_date"))), "Day-month-year, for example 01-04-2025. The Day Book is needed from this date.")
        add("records", "Vendor bills in Tally", menu(db.RECORDS, old.get("records")),
            "Bill-wise: payments in Tally point to bills. Without bill references: each payment clears the oldest bill first, as an estimate.")
        add("default_days", "If no agreement is recorded", menu(AGREE, AGREE[1] if old.get("default_days") == 45 else AGREE[0]),
            "The law gives 15 days. 45 days needs a written agreement, so an assumed one is flagged. You can set this vendor by vendor later.")
        add("contact", "Contact person", entry(old.get("contact")), "For payment reminders. These three can be left blank.")
        add("email", "E-mail", entry(old.get("email")))
        add("phone", "Mobile (WhatsApp)", entry(old.get("phone")))
        n = line[0]
        label(basic, "Already filled in: mercantile books, audited, tax audit applies, full GST credit.\nIf any of these is different, open More options." if not client
              else "GSTIN, audit, GST credit and Tally groups are under More options.", font=("Segoe UI", 12), text_color=GREY, justify="left").grid(row=n, column=0, columnspan=2, sticky="w", padx=10, pady=(12, 0))

        def toggle():
            more.lift()             # keeps the Tab key going from top to bottom
            if more.winfo_manager():
                more.grid_forget()
                opener.configure(text="More options")
            else:
                more.grid(row=n + 2, column=0, columnspan=2, sticky="ew")
                opener.configure(text="Fewer options")
        opener = button(basic, "More options", toggle, False, 130)
        opener.grid(row=n + 1, column=0, sticky="w", padx=10, pady=8)
        f = more            # the boxes below go inside More options
        line[0] = 0
        add("gstin", "GSTIN", entry(old.get("gstin")), "Leave blank if not registered.")
        add("books_basis", "Books basis", menu(db.BOOKS_BASIS, old.get("books_basis")))
        add("accounts_audited", "Accounts audited under any law", menu(["Yes", "No"], yn("accounts_audited", 1)))
        add("tax_audit", "Tax audit applies", menu(["Yes", "No"], yn("tax_audit", 1)))
        add("presumptive", "Presumptive taxation", menu(["No", "Yes"], yn("presumptive", 0)))
        add("itc", "GST input credit", menu(db.ITC_OPTIONS, old.get("itc")))
        add("creditor_groups", "Tally groups holding vendors", entry(old.get("creditor_groups") or "Sundry Creditors"),
            "Groups inside Sundry Creditors are included automatically. Separate extra groups with commas.")

        def save():
            p = {k: g() for k, g in get.items()}
            for k in ("accounts_audited", "tax_audit", "presumptive"):
                p[k] = 1 if p[k] == "Yes" else 0
            p["default_days"] = 45 if p["default_days"] == AGREE[1] else 15
            if client:
                client.save_profile(p, self.user["name"])
                self.common.rename_client(client.id, client.profile()["name"])
                if checks.data_date(client):
                    imp.rework(client)
                    checks.run_checks(client)
                w.destroy()
                self.main_page("Home")
            else:
                cid = self.common.create_client(p, self.user["name"])
                w.destroy()
                self.open_client(cid)
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(pady=12)
        button(row, "Save", save).pack(side="left", padx=6)
        button(row, "Cancel", w.destroy, False).pack(side="left", padx=6)

    def do_backup(self, ids):
        if not ids:
            raise db.DeskError("There are no clients to back up yet.")
        path = filedialog.asksaveasfilename(parent=self, title="Save backup as", defaultextension=".zip", filetypes=[("Backup", "*.zip")],
                                            initialfile=f"MSMEDesk_backup_{db.date.today():%Y-%m-%d}.zip")
        if path:
            m = db.backup(ids, path)
            messagebox.showinfo("Backup made", f"{len(m['clients'])} client(s) saved to:\n{path}\n\n"
                                "The backup is not encrypted. Keep it in a safe place.", parent=self)

    def do_restore(self):
        self.need_reviewer("restore a backup")
        path = filedialog.askopenfilename(parent=self, title="Choose a backup", filetypes=[("Backup", "*.zip")])
        if not path:
            return
        m = db.read_backup(path)
        names = "\n".join(c["name"] for c in m["clients"])
        if messagebox.askyesno("Restore backup", f"Backup of {m['made'].replace('T', ' ')} contains:\n\n{names}\n\n"
                               "These clients will go back to how they were then. The present copies are kept in the "
                               "'before_restore' folder. Continue?", parent=self):
            db.restore(path, self.common, self.user["name"])
            self.clients_page()
            messagebox.showinfo("Done", "The backup was restored.", parent=self)

    # -------------------------------------------------------- inside a client
    def backup_popup(self, cid):
        w = Popup(self, "Backup and restore", "460x260")
        heading(w, "Backup and restore", "Keep backups on a pen drive or another PC.").pack(anchor="w", padx=22, pady=(16, 10))

        def then(action):
            w.destroy()
            action()
        button(w, "Back up all clients", lambda: then(lambda: self.do_backup([c["id"] for c in self.common.clients()])), width=300).pack(pady=5)
        one = button(w, "Back up the selected client", lambda: then(lambda: self.do_backup([cid])), False, 300)
        one.pack(pady=5)
        if cid is None:
            one.configure(state="disabled", text="Back up one client (select it first)")
        button(w, "Restore from a backup", lambda: then(self.do_restore), False, 300).pack(pady=5)

    def practice_popup(self):
        w = Popup(self, "Practice client", "560x260")
        heading(w, "Try with a practice client", "All names and figures are made up. The files are loaded for you.").pack(anchor="w", padx=22, pady=(16, 12))
        for folder, text in (("dummy_data", "Client who keeps bill-wise records in Tally"), ("dummy_data_2_no_bills", "Small client without bill references"), ("dummy_data_3_excel", "Client with only Excel, CSV and PDF files")):
            button(w, text, lambda f=folder: (w.destroy(), self.start_practice(f)), width=400).pack(pady=6)

    def start_practice(self, folder):
        p = PRACTICE[folder]
        for c in self.common.clients():
            cl = db.Client(c["id"])
            same = cl.profile()["pan"] == p["pan"]
            cl.close()
            if same:
                if messagebox.askyesno("Practice client", "This practice client is already here. Open it as you left it?\n\nPress No to start again with a fresh copy.", parent=self):
                    self.open_client(c["id"])
                    return
                p = {**p, "name": f"{p['name']} (fresh copy)"}
                break
        found = [x for f in sorted((HERE / folder).glob("[1-9]*")) for x in files.recognise_all(f, None, None)]
        if not found:
            raise db.DeskError(f"The folder {folder} is missing. Install or unzip the app again.")
        for x in found:
            x["as_on"] = x["as_on"] or "2026-03-31"
            if x["kind"] == files.BALANCES and folder == "dummy_data_3_excel":
                raise db.DeskError("The practice files were changed. Install or unzip the app again.")
        self.open_client(self.common.create_client({**p, "opening_date": "01-04-2025", "books_basis": "Mercantile", "accounts_audited": 1, "tax_audit": 1,
                                                    "presumptive": 0, "itc": "Full"}, self.user["name"]))
        self.load_files(found)

    GUIDES = {"Quick guide": ("Quick_guide.pdf", "Two pages in plain words: the steps, and which file goes where."),
              "Detailed guide": ("How_to_use.pdf", "Every screen with pictures.")}

    def guide(self, which):
        path = HERE / self.GUIDES[which][0]
        if not path.exists():
            raise db.DeskError(f"{path.name} is missing. Install or unzip the app again.")
        return path

    def open_guide(self, which):
        path = self.guide(which)
        webbrowser.open(path.as_uri()) if not hasattr(os, "startfile") else os.startfile(path)

    def save_guide(self, which="Quick guide"):
        source = self.guide(which)
        path = filedialog.asksaveasfilename(parent=self.front(), title="Save the guide as", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                            initialfile=f"MSME Compliance Desk - {which}.pdf")
        if path:
            if Path(path).resolve() != source.resolve():
                Path(path).write_bytes(source.read_bytes())
            self.saved(path)

    def help_popup(self):
        w = Popup(self, "Help", "640x310")
        heading(w, "Help", "Read a guide now, or download it to print or share.", 580).pack(anchor="w", padx=22, pady=(16, 8))
        for i, (name, (_, about)) in enumerate(self.GUIDES.items()):
            box = look.card(w)
            box.pack(fill="x", padx=20, pady=5)
            button(box, "Download PDF", lambda n=name: self.save_guide(n), not i, 130).pack(side="right", padx=(6, 14))
            button(box, "Open", lambda n=name: self.open_guide(n), False, 80).pack(side="right")
            label(box, name, font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=14, pady=(9, 0))
            label(box, about, text_color=GREY, font=("Segoe UI", 12), wraplength=330, justify="left").pack(anchor="w", padx=14, pady=(0, 9))
        button(w, "Close", w.destroy, False, 90).pack(anchor="w", padx=20, pady=10)

    def open_client(self, cid):
        if self.client:
            self.client.close()
        self.client = db.Client(cid)
        if self.client.upgraded and checks.data_date(self.client):
            imp.rework(self.client)
            checks.run_checks(self.client)
        last = checks.data_date(self.client)
        self.fy = db.fy_of(last or db.date.today().isoformat())
        self.client.use_year(self.fy)
        self.main_page("Dashboard" if last else "Home")

    def main_page(self, which):
        page = self.fresh()
        self.now_on = which
        bar = ctk.CTkFrame(page, fg_color=SIDE, corner_radius=0, width=200)
        bar.pack(side="left", fill="y")
        bar.pack_propagate(False)
        label(bar, "MSME Desk", font=("Segoe UI", 19, "bold"), text_color="white").pack(anchor="w", padx=18, pady=(16, 10))
        pages = {"Home": self.home_page, "Dashboard": self.dashboard_page, "Add files": self.files_page, "Vendors": self.vendors_page, "Bills": self.bills_page,
                 "Payments": self.payments_page, "Problems": self.problems_page, "Dues": self.dues_page, "Tax result": self.tax_page, "Reports": self.reports_page,
                 "Reminders": self.reminders_page, "Compare with Tally": self.bp_page}

        def item(text, sign, command, on=False, **k):
            ctk.CTkButton(bar, text="  " + text, image=look.icon(sign, "#FFFFFF" if on else SIDE_TEXT), anchor="w", height=34, font=("Segoe UI", 14), corner_radius=8, text_color="#FFFFFF" if on else SIDE_TEXT,
                          fg_color=SIDE_ON if on else "transparent", hover_color=SIDE_ON, command=command).pack(fill="x", padx=10, pady=1, **k)
        for name in list(pages)[:-1]:
            item(name, name, lambda n=name: self.go(n), name == which or (name, which) == ("Problems", "Compare with Tally"))
        label(bar, f"{self.user['name']}, {self.user['role']}", text_color="#9FB3C7", font=("Segoe UI", 11)).pack(side="bottom", anchor="w", padx=20, pady=(2, 8))
        item("Back to clients", "Back", lambda: self.go(None), side="bottom")
        item("Help", "Help", self.help_popup, side="bottom")
        item("Light look" if look.dark() else "Dark look", "Light" if look.dark() else "Dark", self.change_look, side="bottom")
        right = ctk.CTkFrame(page, fg_color=PAGE, corner_radius=0)
        right.pack(side="left", fill="both", expand=True)
        top = ctk.CTkFrame(right, fg_color=CARD, corner_radius=0)
        top.pack(fill="x")
        p = self.client.profile()
        label(top, p["name"][:38], font=("Segoe UI", 15, "bold")).pack(side="left", padx=(22, 8), pady=10)
        label(top, p["pan"], text_color=GREY).pack(side="left")
        years = {db.fy_label(y): y for y in db.year_choices()}
        locked = lock.year(self.client, self.fy)["locked"]
        pick = ctk.CTkOptionMenu(top, values=list(years), width=170, command=lambda t: self.set_year(years[t], which))
        pick.set(db.fy_label(self.fy))
        pick.pack(side="right", padx=18)
        label(top, "Year, LOCKED" if locked else "Year", text_color=RED if locked else GREY).pack(side="right", padx=4)
        button(top, "Ask", lambda: self.ask(box.get()), False, 54).pack(side="right", padx=(4, 16))
        box = ctk.CTkEntry(top, width=270, placeholder_text="Ask, for example: MSME-1 download")
        box.pack(side="right")
        box.bind("<Return>", lambda e: self.ask(box.get()))
        area = ctk.CTkFrame(right, fg_color="transparent")
        area.pack(fill="both", expand=True, padx=22, pady=16)
        pages[which](area)

    def change_look(self):
        """Light or dark. The choice is remembered."""
        if self.busy:
            raise db.DeskError("Please wait until the present work has finished.")
        new = "light" if look.dark() else "dark"
        self.common.save_setting("look", new)
        ctk.set_appearance_mode(new)
        look.style(self)
        self.main_page(self.now_on)

    def go(self, name):
        if self.busy:
            raise db.DeskError("Please wait until the files are loaded.")
        self.main_page(name) if name else self.clients_page()

    def set_year(self, fy, which):
        if self.busy:
            raise db.DeskError("Please wait until the files are loaded.")
        self.client.use_year(fy)
        self.fy = fy
        self.main_page(which)

    # ---- home
    def home_page(self, a):
        c, p = self.client, self.client.profile()
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        heading(head, "Home", "Follow the steps below. The blue button shows what to do next.").pack(side="left")
        button(head, "Client details", lambda: self.client_popup(c), False).pack(side="right")
        upto, every = checks.data_date(c), checks.exceptions(c)
        open_ = [e for e in every if not e["cleared_note"]]
        cards = ctk.CTkFrame(a, fg_color="transparent")
        cards.pack(fill="x", pady=14)
        bills = checks.bill_list(c)
        for title, value, colour, page in (("Data up to", db.show_date(upto) or "No data yet", NAVY, "Add files"), ("Bills", f"{len(bills)}", NAVY, "Bills"),
                                           ("Unpaid bills (Rs.)", db.rupees(sum(b["gross"] - b["paid"] for b in bills)), NAVY, "Dashboard"),
                                           ("Problems to look at", str(len(open_)), RED if open_ else GREEN, "Problems")):
            Tile(cards, title, value, colour, lambda n=page: self.go(n)).pack(side="left", fill="x", expand=True, padx=(0, 10))
        kinds = {r[0] for r in c.q("SELECT DISTINCT kind FROM imports")}
        excel = kinds & {tables.LIST, tables.OPEN, tables.BILL, tables.PAY, "Day Book (Excel)"}
        if excel and "Masters" not in kinds:
            need = [n for n, ok in (("purchase bills", kinds & {tables.BILL, "Day Book (Excel)"}), ("payments", kinds & {tables.PAY, "Day Book (Excel)"})) if not ok]
            have = "Bills and payments are in from Excel. Add the files again when there are new entries."
        else:
            need = [n for n, ok in (("Masters", "Masters" in kinds), ("Day Book", "Day Book" in kinds),
                                    ("year-end vendor balances", kinds & {"Bills Payable", "Vendor balances"})) if not ok]
            have = "Masters, Day Book and year-end balances are in. Add the Day Book again when there are new entries."
        total, pending = c.one("SELECT COUNT(*), COALESCE(SUM(status='Pending'),0) FROM vendors")
        steps = (
            (p["opening_date"], "Fill in the client details", "The date the Tally books begin is missing." if not p["opening_date"] else f"Books begin on {db.show_date(p['opening_date'])}.",
             "Client details", lambda: self.client_popup(c)),
            (not need, "Add the bills and payments", (("Still to add: " + ", ".join(need) + ".") if kinds else "From Tally (XML), or in Excel, CSV or PDF in any layout.") if need else have,
             "Add files", self.pick_files),
            (upto and not pending, "Mark which vendors are MSME", f"{pending} of {total} vendors are still pending." if pending else f"All {total} vendors are marked." if upto else "After the files are in.",
             "Open vendors", lambda: self.go("Vendors")),
            (upto and not open_, "Look at the problems found", f"{len(open_)} to look at, {sum(e['severity'] == 'High' for e in open_)} of them high." if open_ else "Nothing is waiting." if upto else "After the files are in.",
             "Open problems", lambda: self.go("Problems")),
            (False, "See the results", self.home_result() if upto else "After the files are in.", "Open tax result", lambda: self.go("Tax result")),
            (False, "Make the reports", "Tax audit, MSME-1, section 22 note, ageing, interest, letters and more, in Excel, PDF and Word.", "Open reports", lambda: self.go("Reports")))
        box = ctk.CTkFrame(a, fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE)
        box.pack(fill="x")
        box.grid_columnconfigure(1, weight=1)
        now = next((i for i, x in enumerate(steps) if not x[0]), None)
        for i, (done, title, text, action, command) in enumerate(steps):
            ctk.CTkLabel(box, text="Done" if done else str(i + 1), width=54, height=34, corner_radius=8, font=("Segoe UI", 13, "bold"),
                         fg_color=look.DONE if done else look.SOFT, text_color=GREEN if done else NAVY).grid(row=i * 2, column=0, rowspan=2, padx=(16, 14), pady=9)
            label(box, title, font=("Segoe UI", 15, "bold")).grid(row=i * 2, column=1, sticky="sw", pady=(7, 0))
            label(box, text, text_color=GREY).grid(row=i * 2 + 1, column=1, sticky="nw", pady=(0, 7))
            button(box, action, command, i == now).grid(row=i * 2, column=2, rowspan=2, padx=16)
        if upto:
            bad = checks.self_proof(c)
            label(a, "Warning: some vendor balances do not agree with Tally. Please send a screenshot of this page." if bad
                  else "Checked: bills less payments agree with every vendor's balance in the Tally files.", text_color=RED if bad else GREEN).pack(anchor="w", pady=(12, 0))

    def home_result(self):
        rules, book = self.figures()
        t = calc.year_result(book, rules, self.fy)["total"]
        late = calc.dues_cards(calc.dues(book, self.figures(True)[0], db.date.today().isoformat(), 0))["overdue"]
        return f"{db.fy_label(self.fy)}: disallowed Rs. {db.rupees(t['added'])}. Overdue to MSMEs today: Rs. {db.rupees(late)}."

    # ---- adding files of every kind
    def files_page(self, a):
        heading(a, "Add files", "Choose any files, together or one by one. The app recognises each file and loads it in the right order. "
                "Your files and Tally are only read, never changed.").pack(anchor="w")
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x", pady=12)
        button(row, "Add files", self.pick_files, width=170).pack(side="left")
        button(row, "Excel templates", self.templates_popup, False, 140).pack(side="left", padx=8)
        self.status = label(row, "", text_color=AMBER)
        self.status.pack(side="left", padx=12)
        button(row, "Remove loaded data", self.remove_data, False).pack(side="right")
        box = ctk.CTkFrame(a, fg_color="transparent")
        box.pack(fill="x", pady=(0, 10))
        for i, (x, y) in enumerate((("From Tally (best)", "Masters and Day Book as XML. Bills Payable or Group Summary in Excel, to compare."),
                                    ("Excel, CSV, Word or PDF", "Bills, payments, registers or ledgers in any layout. You check the columns before loading."),
                                    ("From vendors", "Udyam certificates and signed declarations, as PDF."),
                                    ("Saved from this app", "The vendor list or bill details, after you fill them in Excel."))):
            c = look.card(box)
            c.grid(row=0, column=i, sticky="nsew", padx=(0, 10 if i < 3 else 0))
            box.grid_columnconfigure(i, weight=1, uniform="a")
            label(c, x, font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=14, pady=(10, 0))
            label(c, y, text_color=GREY, font=("Segoe UI", 12), wraplength=170, justify="left").pack(anchor="w", padx=14, pady=(0, 10))
        label(a, "Files added so far", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        t = Table(a, [("Added on", 150, "w"), ("File", 260, "w"), ("Result", 480, "w"), ("By", 90, "w")],
                  lambda i: messagebox.showinfo("Result", self.client.one("SELECT summary FROM imports WHERE id=?", (i,))[0], parent=self))
        t.pack(fill="both", expand=True, pady=(4, 0))
        t.fill([((r["at"].replace("T", " "), r["file_name"], r["summary"], r["user"]), r["id"], None)
                for r in self.client.q("SELECT * FROM imports ORDER BY id DESC")])

    def templates_popup(self):
        w = Popup(self, "Excel templates", "820x640")
        heading(w, "Excel templates", "Save one, fill it or paste from Tally, and add it with Add files. Each has notes and an Example sheet.", 760).pack(anchor="w", padx=22, pady=(16, 8))
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(side="bottom", anchor="w", padx=20, pady=12)
        box = ctk.CTkScrollableFrame(w, fg_color=CARD, corner_radius=12)
        box.pack(fill="both", expand=True, padx=20)
        box.grid_columnconfigure(0, weight=1)
        name = lambda x: "MSME template - " + x.replace(" (recommended)", "")

        def save(x):
            path = filedialog.asksaveasfilename(parent=w, title="Save template as", defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")], initialfile=name(x) + ".xlsx")
            if path:
                tables.make_template(x, path)
                self.saved(path)

        def every():
            folder = filedialog.askdirectory(parent=w, title="Choose a folder for the templates")
            if folder:
                for x, _ in tables.TEMPLATES:
                    tables.make_template(x, Path(folder) / (name(x) + ".xlsx"))
                look.toast(w, f"{len(tables.TEMPLATES)} templates saved in {folder}")
        for i, (x, about) in enumerate(tables.TEMPLATES):
            label(box, x, font=("Segoe UI", 14, "bold")).grid(row=i * 2, column=0, sticky="sw", padx=12, pady=(7, 0))
            label(box, about, text_color=GREY, font=("Segoe UI", 12)).grid(row=i * 2 + 1, column=0, sticky="nw", padx=12, pady=(0, 6))
            button(box, "Save", lambda x=x: save(x), not i, 80).grid(row=i * 2, column=1, rowspan=2, padx=12)
        button(row, "Save all", every, False, 110).pack(side="left", padx=(0, 8))
        button(row, "Close", w.destroy, False, 90).pack(side="left")

    def pick_files(self):
        if self.busy:
            raise db.DeskError("Please wait until the present files are loaded.")
        if not self.client.profile()["opening_date"]:
            raise db.DeskError("First open Client details on the Home page and enter the date the Tally books begin.")
        start = next((HERE / f for f, p in PRACTICE.items() if p["pan"] == self.client.profile()["pan"]), None)
        chosen = filedialog.askopenfilenames(parent=self, title="Choose files (hold Ctrl to pick several)", initialdir=str(start) if start and start.exists() else None,
                                             filetypes=[("Files the app can read", "*.xml *.xlsx *.xlsm *.xls *.csv *.txt *.docx *.pdf"), ("All files", "*.*")])
        if chosen:
            self.recognise_files(chosen)

    def recognise_files(self, chosen):
        self.confirm_files([x for f in chosen for x in files.recognise_all(f, self.common, self.client)])

    def confirm_files(self, found):
        found.sort(key=files._order)
        w = Popup(self, "Files recognised", "900x500")
        heading(w, "Is this right?", "Check what each file was recognised as, then press Load. Lists in your own layout are shown to you first.").pack(anchor="w", padx=22, pady=(16, 8))
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(side="bottom", anchor="w", padx=20, pady=12)
        box = ctk.CTkScrollableFrame(w, fg_color=CARD, corner_radius=12)
        box.pack(fill="both", expand=True, padx=20)
        box.grid_columnconfigure(1, weight=1)
        dates, pdfs, line = [], [x for x in found if x["kind"] == files.PDF], 0
        for x in found:
            if x["kind"] == files.PDF and len(pdfs) > 3 and x is not pdfs[0]:
                continue
            many = x["kind"] == files.PDF and len(pdfs) > 3
            bad, own = x["kind"] == files.UNKNOWN, x["kind"] == files.TABLE
            label(box, f"{len(pdfs)} PDF files" if many else x["file"], wraplength=330, justify="left").grid(row=line, column=0, sticky="w", padx=10, pady=5)
            what = label(box, "MSME certificates and declarations" if many else (x["grid"].kind or "Headings not found") if own else files.NAMES[x["kind"]], text_color=RED if bad else AMBER if own and x["grid"].missing() else GREEN)
            what.grid(row=line, column=1, sticky="w", padx=10)
            if own:
                def check(x=x, what=what):
                    self.columns_popup(x, found, lambda: what.winfo_exists() and what.configure(text=f"{x['grid'].kind}, checked", text_color=GREEN))
                button(box, "Check columns", check, False, 120).grid(row=line, column=2, columnspan=2, padx=(0, 10), pady=4)
            if x["kind"] == files.BALANCES:
                label(box, "as on").grid(row=line, column=2, padx=4)
                e = ctk.CTkEntry(box, width=110)
                e.insert(0, typed(x["as_on"]) or typed(db.read_date(files.year_end_hint(self.client, self.fy))))
                e.grid(row=line, column=3, padx=(0, 10))
                dates.append((x, e))
            if bad:
                line += 1
                label(box, x["why"], font=("Segoe UI", 12), text_color=GREY, wraplength=780, justify="left").grid(row=line, column=0, columnspan=4, sticky="w", padx=10)
            line += 1
        good = [x for x in found if x["kind"] != files.UNKNOWN]

        def go():
            for x, e in dates:
                x["as_on"] = db.read_date(e.get())
                if not x["as_on"]:
                    raise db.DeskError(f"Please type the date of {x['file']}.")
            todo = next((x for x in good if x["kind"] == files.TABLE and not (x["grid"].checked and x.get("seen"))), None)
            if todo:                    # every list in an unknown layout is seen by the user before it is loaded
                self.columns_popup(todo, found, lambda: w.winfo_exists() and go())
                return
            w.destroy()
            self.load_files(good)
        if good:
            button(row, f"Load {len(good)} file(s)" if all(x["kind"] != files.TABLE for x in good) else "Continue", go).pack(side="left", padx=(0, 8))
        button(row, "Cancel", w.destroy, False, 90).pack(side="left")

    def columns_popup(self, x, found, done):
        """The user sees how each column is read, what comes out of it, and can change it."""
        g, client = x["grid"], self.client
        names = [n for y in found if y["kind"] == files.TABLE and y is not x and y["grid"].kind in (tables.LIST, tables.BILL, tables.OPEN) and not y["grid"].missing()
                 for n in y["grid"].read(client)["names"].exact.values()]
        w = Popup(self, "Check the columns", "1180x700")
        heading(w, x["file"][:80], "Left: what each column holds. Right: what the app reads from it. Change anything that is wrong.", 1100).pack(anchor="w", padx=20, pady=(12, 6))
        foot = ctk.CTkFrame(w, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=20, pady=10)
        line = ctk.CTkFrame(w, fg_color="transparent")
        line.pack(fill="x", padx=20, pady=(0, 6))
        label(line, "This list has").pack(side="left")
        kind = ctk.CTkOptionMenu(line, values=tables.KINDS, width=190)
        kind.pack(side="left", padx=8)
        label(line, "Headings are in row").pack(side="left", padx=(10, 4))
        head = ctk.CTkEntry(line, width=50)
        head.insert(0, str(g.head + 1) if g.head is not None else "")
        head.pack(side="left")
        extra = ctk.CTkFrame(line, fg_color="transparent", height=30, width=10)
        extra.pack(side="left", padx=14)
        body = ctk.CTkFrame(w, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20)
        left = ctk.CTkScrollableFrame(body, fg_color=CARD, corner_radius=12, width=470)
        left.pack(side="left", fill="y")
        left.grid_columnconfigure(0, weight=1)
        right = ctk.CTkFrame(body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        say = label(right, "", font=("Segoe UI", 14, "bold"), wraplength=560, justify="left")
        say.pack(anchor="w")
        note = label(right, "", text_color=AMBER, font=("Segoe UI", 12), wraplength=560, justify="left")
        note.pack(side="bottom", anchor="w", pady=(6, 0))
        which = ctk.CTkSegmentedButton(right, values=["Will be loaded", "Needs attention"], command=lambda _: show())
        which.set("Will be loaded")
        which.pack(anchor="w", pady=6)
        place = ctk.CTkFrame(right, fg_color="transparent")
        place.pack(fill="both", expand=True)
        state = dict(p=None)

        def columns():
            for c in left.winfo_children():
                c.destroy()
            words = {tables.ROLES[r][0]: r for r in tables.FIELDS.get(g.kind, [])}
            if g.kind == tables.MIX and (g.parties or g.party):         # the vendor is named above, and this column has the other account
                words = {("Other account" if r == "vendor" else n): r for n, r in words.items()}
            back = {r: n for n, r in words.items()}
            order = sorted(words, key=lambda n: list(tables.ROLES).index(words[n]))
            n = 0
            for k, title in enumerate(g.names):
                sample = g.examples(k)
                if not title and not sample:
                    continue
                label(left, title[:34] or "(no heading)", font=("Segoe UI", 13, "bold"), anchor="w").grid(row=n, column=0, sticky="sw", padx=10, pady=(6, 0))
                label(left, (sample[:36] + "..." if len(sample) > 38 else sample) or "(empty)", font=("Segoe UI", 11), text_color=GREY, anchor="w").grid(row=n + 1, column=0, sticky="nw", padx=10)
                m = ctk.CTkOptionMenu(left, values=[tables.IGNORE] + order, width=185, command=lambda t, k=k: choose(k, words.get(t)))
                m.set(back.get(g.roles.get(k), tables.IGNORE))
                if k not in g.roles:
                    m.configure(text_color=GREY)
                m.grid(row=n, column=1, rowspan=2, padx=8, pady=(6, 0))
                n += 2

        def choose(k, role):
            if role and not tables.ROLES[role][2]:
                for other in [c for c, r in g.roles.items() if r == role]:
                    del g.roles[other]          # only one column can be the date, and so on
            if role:
                g.roles[k] = role
            else:
                g.roles.pop(k, None)
            columns()
            work()

        def set_kind(t):
            g.set_kind(t)
            options()
            columns()
            work()

        def set_head(_=None):
            n = head.get().strip()
            if not n.isdigit() or not 1 <= int(n) <= len(g.rows):
                raise db.DeskError("Type the number of the row that has the headings.")
            g.set_head(int(n) - 1)
            kind.set(g.kind)
            options()
            columns()
            work()

        def options():
            for c in extra.winfo_children():
                c.destroy()
            if g.kind == tables.BILL:
                label(extra, "If GST is not shown").pack(side="left", padx=4)
                rates = {"amount has no GST": None, "amount includes 5%": "5", "amount includes 12%": "12", "amount includes 18%": "18", "amount includes 28%": "28"}

                def rate(t):
                    g.rate = rates[t]
                    work()
                m = ctk.CTkOptionMenu(extra, values=list(rates), width=170, command=rate)
                m.set(next(n for n, r in rates.items() if r == g.rate))
                m.pack(side="left")
            elif g.kind == tables.MIX:
                label(extra, "If it is one vendor's ledger, the vendor").pack(side="left", padx=4)
                e = ctk.CTkEntry(extra, width=190)
                e.insert(0, g.party or next(iter(g.parties.values()), ""))
                e.pack(side="left")
                if not g.parties:
                    e.bind("<Return>", lambda _: (setattr(g, "party", e.get().strip()), work()))
                    e.bind("<FocusOut>", lambda _: g.party != e.get().strip() and (setattr(g, "party", e.get().strip()), work()))
                else:
                    e.configure(state="disabled")
            elif g.kind == tables.BAL:
                label(extra, "as on").pack(side="left", padx=4)
                e = ctk.CTkEntry(extra, width=110)
                e.insert(0, typed(x["as_on"]))
                e.pack(side="left")
                e.bind("<KeyRelease>", lambda _: x.update(as_on=e.get().strip()))

        def work():
            state["p"] = None
            try:
                state["p"] = p = tables.preview(client, g, names)
            except db.DeskError as e:
                say.configure(text=str(e), text_color=RED)
                note.configure(text="")
                show()
                return
            say.configure(text=p["say"] + ".", text_color=GREEN if p["entries"] or p["old"] or p["vendors"] else RED)
            bits = []
            if p["new"] and g.kind != tables.LIST:
                bits.append(f"{len(p['new'])} new vendor(s) will be added: " + ", ".join(p["new"][:5]) + ("..." if len(p["new"]) > 5 else "") + ".")
            if p["same"]:
                bits.append(f"{len(p['same'])} are already in from another file and will not be counted twice.")
            if p["bad"] or p["left"]:
                bits.append(f"{len(p['bad'])} row(s) cannot be read, and {sum(p['left'].values())} do not concern vendors. See 'Needs attention'.")
            note.configure(text="\n".join(bits + p["notes"]))
            tick.pack_forget()
            if p["earlier"]:
                tick.configure(text=f"Remove {len(p['earlier'])} row(s) loaded earlier that are not in this file (you corrected or deleted them)")
                tick.pack(side="left", padx=14)
            show()

        def show():
            for c in place.winfo_children():
                c.destroy()
            p, m, d = state["p"], db.rupees, db.show_date
            if not p:
                return
            if which.get() == "Needs attention":
                t = Table(place, [("Row", 55, "e"), ("Vendor", 170, "w"), ("Why", 340, "w")])
                t.fill([((n, v, why), n, "red") for n, v, why in p["bad"][:2000]] + [((f"{c} x", "", why), why, "grey") for why, c in p["left"].most_common(200)])
            elif g.kind == tables.LIST:
                t = Table(place, [("Vendor", 190, "w"), ("PAN", 105, "w"), ("Opening (Rs.)", 105, "e"), ("Category", 75, "w"), ("Udyam", 160, "w"), ("Mobile", 100, "w")])
                t.fill([((v["name"], v["pan"], m(v["opening"]) if v["opening"] is not None else "", v["more"].get("size", ""), v["more"].get("udyam", ""), v["phone"]), v, None) for v in p["vendors"][:2000]])
            elif g.kind in (tables.OPEN, tables.BAL):
                t = Table(place, [("Vendor", 220, "w"), ("Bill no.", 110, "w"), ("Bill date", 100, "w"), ("Amount (Rs.)", 110, "e")])
                t.fill([((v["vendor"], v["number"], d(v["date"]), m(v["amount"])), v, None) for v in p["old"][:2000]])
            else:
                t = Table(place, [("Date", 98, "w"), ("Kind", 78, "w"), ("Vendor", 155, "w"), ("Bill no.", 80, "w"), ("Amount", 98, "e"), ("Expense", 98, "e"), ("GST", 82, "e")])
                same = set(p["same"])
                t.fill([((d(e["date"]), "Bill" if e["is"] == "bill" else e["vtype"], e["vendor"], e.get("number") or e["ref"], m(e["amount"]), m(e.get("expense"), True) or m(e.get("capital"), True), m(e.get("gst"), True)), e, "grey" if gid in same else None)
                        for gid, e in ((gid, v["entry"]) for gid, v in list(p["vouchers"].items())[:2000])])
            t.pack(fill="both", expand=True)

        def accept():
            if not state["p"]:
                raise db.DeskError("Please choose the columns first. " + say.cget("text"))
            if g.kind == tables.BAL:
                x["as_on"] = db.read_date(x["as_on"]) if x["as_on"] else None
                if not x["as_on"]:
                    raise db.DeskError("Please type the date of these balances, next to the kind of list.")
            if not (state["p"]["entries"] or state["p"]["old"] or state["p"]["vendors"]):
                raise db.DeskError("Nothing can be loaded from this list. Check the columns, or press Cancel.")
            g.remove, g.checked, x["seen"] = bool(tick.get()) and bool(state["p"]["earlier"]), True, True
            self.common.save_setting(g.signature(), g.choices())
            w.destroy()
            done()
        button(foot, "Looks right", accept).pack(side="left")
        button(foot, "Cancel", w.destroy, False, 90).pack(side="left", padx=8)
        tick = ctk.CTkCheckBox(foot, text="")
        kind.configure(command=set_kind)
        kind.set(g.kind or "Choose")
        head.bind("<Return>", set_head)
        if g.head is not None:
            options()
            columns()
            work()
        else:
            say.configure(text="The row with the headings was not found. Type its number above and press Enter.", text_color=RED)

    def load_files(self, items):
        had_data, user = checks.data_date(self.client), self.user["name"]
        self.main_page("Add files")

        def done(results, found):
            last = checks.data_date(self.client)
            if last and not had_data:
                self.fy = db.fy_of(last)
                self.client.use_year(self.fy)
            self.main_page(("Dashboard" if last and not had_data and not any(not r[1] for r in results) else "Home") if results else "Vendors")
            if results:
                good, bad = [r for r in results if r[1]], [r for r in results if not r[1]]
                n = len([e for e in checks.exceptions(self.client) if not e["cleared_note"]])
                text = "\n\n".join(f"{f}\n{t}" for f, _, t in good)
                if bad:
                    text += ("\n\n" if good else "") + "NOT LOADED\n\n" + "\n\n".join(f"{f}\n{t}" for f, _, t in bad)
                elif last:
                    text += f"\n\n{n} problem(s) to look at."
                (messagebox.showwarning if bad else messagebox.showinfo)("Some files were not loaded" if bad else "Files loaded", text, parent=self)
            if found:
                self.review_certificates(found)
        self.work(lambda c, say: files.load(c, items, user, say), done)

    def work(self, job, then, page="Add files"):
        """Long work runs beside the window, so the window stays alive."""
        self.busy = True
        box, cid = queue.Queue(), self.client.id
        gc.collect()
        gc.disable()            # Python must clear away old windows here, never from the second thread: that can crash

        def run():
            result, error = None, None
            try:
                c = db.Client(cid)
                try:
                    result = job(c, lambda t: box.put(("say", t)))
                finally:
                    c.close()
            except db.DeskError as e:
                error = str(e)
            except Exception:
                error = "Something went wrong. Please send a screenshot of this message.\n\n" + traceback.format_exc()[-900:]
            box.put(("end", (result, error)))

        def look():
            try:
                while True:
                    kind, data = box.get_nowait()
                    if kind == "say":
                        self.status.configure(text=data)
                        gc.collect()
                        continue
                    self.busy = False
                    gc.enable()
                    self.status.configure(text="")
                    result, error = data
                    if error:
                        self.main_page(page)
                        messagebox.showwarning("Please check", error, parent=self)
                    else:
                        then(*result)
                    return
            except queue.Empty:
                self.after(120, look)
        self.status.configure(text="Starting...")
        threading.Thread(target=run, daemon=True).start()
        self.after(120, look)

    def remove_data(self):
        self.need_reviewer("remove the Tally data")
        d = ctk.CTkInputDialog(title="Remove Tally data", text="This removes all imported Tally data for this client, so you can import again. "
                               "Client details, vendor details and evidence are kept.\n\nType the reason:")
        reason = d.get_input()
        if reason is not None:
            imp.clear_tally_data(self.client, self.user["name"], reason)
            self.main_page("Add files")

    # ---- problems
    def problems_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        heading(head, "Problems", "Red is high, brown is medium. Double-click a row to see what to do.").pack(side="left")
        button(head, "Save to Excel", self.save_checks, False, 120).pack(side="right")
        button(head, "Compare with Tally", lambda: self.go("Compare with Tally"), False, 160).pack(side="right", padx=8)
        every = checks.exceptions(self.client)
        open_ = [e for e in every if not e["cleared_note"]]
        count = {}
        for e in open_:
            count[e["title"]] = count.get(e["title"], 0) + 1
        choice = {f"All to look at ({len(open_)})": lambda e: not e["cleared_note"],
                  f"High only ({sum(e['severity'] == 'High' for e in open_)})": lambda e: not e["cleared_note"] and e["severity"] == "High",
                  **{f"{k} ({n})": (lambda e, k=k: not e["cleared_note"] and e["title"] == k) for k, n in count.items()},
                  f"Resolved ({len(every) - len(open_)})": lambda e: bool(e["cleared_note"])}
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x", pady=10)
        label(row, "Show").pack(side="left")
        show = ctk.CTkOptionMenu(row, values=list(choice), width=330)
        show.pack(side="left", padx=8)
        t = Table(a, [("Level", 75, "w"), ("Problem", 225, "w"), ("Vendor", 190, "w"), ("Detail", 470, "w"), ("Amount (Rs.)", 115, "e")], self.problem_popup, many=True)
        button(row, "Mark selected as resolved", lambda: self.resolve_many(t.selected_all()), False, 200).pack(side="left")
        t.pack(fill="both", expand=True)

        def fill(_=None):
            t.fill([((e["severity"], e["title"], e["party"], e["detail"], db.rupees(e["amount"])), e,
                     "grey" if e["cleared_note"] else {"High": "red", "Medium": "amber"}.get(e["severity"])) for e in every if choice[show.get()](e)])
        show.configure(command=fill)
        fill()

    def resolve_many(self, rows):
        rows = [e for e in rows if not e["cleared_note"]]
        if not rows:
            raise db.DeskError("Select one or more problems first. Hold Ctrl or Shift to pick several.")
        why = ctk.CTkInputDialog(title="Mark as resolved", text=f"{len(rows)} problem(s) selected.\nHow were they resolved?").get_input()
        if why is not None:
            for e in rows:
                checks.clear_exception(self.client, e["key"], why, self.user["name"])
            self.main_page("Problems")

    def problem_popup(self, e):
        w = Popup(self, e["title"], "640x480")
        heading(w, e["title"], e["party"] or "").pack(anchor="w", padx=22, pady=(16, 6))
        label(w, e["detail"], wraplength=560, justify="left").pack(anchor="w", padx=22)
        label(w, "What to do", font=("Segoe UI", 14, "bold"), text_color=NAVY).pack(anchor="w", padx=22, pady=(12, 0))
        label(w, files.ADVICE.get(e["code"], "Check this entry in Tally."), wraplength=580, justify="left").pack(anchor="w", padx=22)
        if e["cleared_note"]:
            label(w, f"Resolved by {e['cleared_by']} on {e['cleared_at'].replace('T', ' ')}: {e['cleared_note']}", wraplength=560, justify="left", text_color=GREEN).pack(anchor="w", padx=22, pady=10)
        label(w, "If nothing needs correcting, write why and mark it resolved. Problems corrected in Tally go away when you add the files again.", text_color=GREY, wraplength=560, justify="left").pack(anchor="w", padx=22, pady=(16, 4))
        note = ctk.CTkTextbox(w, height=80)
        note.pack(fill="x", padx=22)

        def save():
            checks.clear_exception(self.client, e["key"], note.get("1.0", "end"), self.user["name"])
            w.destroy()
            self.main_page("Problems")
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=22, pady=14)
        button(row, "Mark resolved", save).pack(side="left")
        if e["voucher_id"]:
            button(row, "Open Tally voucher", lambda: self.voucher_popup(e["voucher_id"]), False).pack(side="left", padx=8)
        button(row, "Close", w.destroy, False, 90).pack(side="left", padx=0 if e["voucher_id"] else 8)

    def save_checks(self):
        if not checks.data_date(self.client):
            raise db.DeskError("Add the Tally files first.")
        path = filedialog.asksaveasfilename(parent=self, title="Save as", defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                            initialfile=f"Import checks {self.fy}.xlsx")
        if path:
            checks.export_checks(self.client, self.fy, self.user["name"], path)
            if messagebox.askyesno("Saved", f"Saved to:\n{path}\n\nOpen it now?", parent=self) and hasattr(os, "startfile"):
                os.startfile(path)

    # ---- bills payable comparison
    def bp_page(self, a):
        heading(a, "Compare with Tally", "Year-end balances from Tally against the bills in this app. Double-click a row for the explanation.").pack(anchor="w", pady=(0, 10))
        rows = checks.compare_bills_payable(self.client)
        if not rows:
            label(a, "No year-end balances from Tally have been added yet.", text_color=GREY).pack(anchor="w")
            return
        t = Table(a, [("As on", 100, "w"), ("Party", 230, "w"), ("In Tally (Rs.)", 125, "e"), ("In this app (Rs.)", 130, "e"), ("Difference (Rs.)", 125, "e"), ("Result", 80, "w"), ("Explanation", 300, "w")],
                  lambda r: messagebox.showinfo(r["party"], r["why"] or "Both figures agree, bill by bill.", parent=self))
        t.pack(fill="both", expand=True)
        t.fill([((db.show_date(r["as_on"]), r["party"], db.rupees(r["file"]), db.rupees(r["app"]), db.rupees(r["diff"]), r["status"], r["why"]), r,
                 "red" if r["status"] == "Differs" else None) for r in sorted(rows, key=lambda r: (r["status"] != "Differs", r["as_on"], r["party"]))])
        bad = [r for r in rows if r["status"] == "Differs"]
        label(a, f"{len(rows) - len(bad)} agree, {len(bad)} differ by a net {db.rupees(sum(r['diff'] for r in bad))}.", text_color=RED if bad else GREEN).pack(anchor="w", pady=(8, 0))

    # ---- bills and drill-down
    def bills_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x", pady=(0, 10))
        heading(head, "Bills", "Double-click a bill to see its payments, its Tally entry, and to record a dispute. Brown means estimated.").pack(side="left")
        find = ctk.CTkEntry(head, width=230, placeholder_text="Search vendor or bill no.")
        find.pack(side="right")
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))
        button(row, "Save bill details to Excel", self.save_bill_details, False, 190).pack(side="left")
        label(row, "For many bills at once: save, fill in Excel, then use Add files. Also for old opening bills.", text_color=GREY).pack(side="left", padx=10)
        t = Table(a, [("Vendor", 200, "w"), ("Bill no.", 130, "w"), ("Bill date", 105, "w"), ("Bill (Rs.)", 110, "e"), ("Paid/adjusted (Rs.)", 150, "e"), ("Unpaid (Rs.)", 110, "e"), ("Matching", 100, "w")], self.bill_popup)
        t.pack(fill="both", expand=True)
        foot = label(a, "")
        foot.pack(anchor="w", pady=(8, 0))

        def show(_=None):
            rows = checks.bill_list(self.client, search=find.get())
            t.fill([((b["party"], b["bill_no"], db.show_date(b["bill_date"]), db.rupees(b["gross"]), db.rupees(b["paid"]), db.rupees(b["gross"] - b["paid"]),
                      checks.match_word(b)), b, "amber" if b["est"] else None) for b in rows])
            foot.configure(text=f"{len(rows)} bill{'' if len(rows) == 1 else 's'}. Total {db.rupees(sum(b['gross'] for b in rows))}, unpaid {db.rupees(sum(b['gross'] - b['paid'] for b in rows))}.")
        find.bind("<KeyRelease>", show)
        self.find_bill, self.show_bills = find, show
        show()

    def bill_popup(self, b):
        w = Popup(self, f"Bill {b['bill_no']}", "820x560")
        heading(w, f"{b['party']}, bill {b['bill_no']}",
                f"Bill date {db.show_date(b['bill_date'])}, entered {db.show_date(b['book_date'])}. Total {db.rupees(b['gross'])} = expense {db.rupees(b['expense'])} + GST {db.rupees(b['gst'])} "
                f"+ capital {db.rupees(b['capital'])} + other {db.rupees(b['other'])}." + (" This is an opening balance." if b["is_opening"] else "")).pack(anchor="w", padx=20, pady=(14, 8))
        t = Table(w, [("Settled by", 150, "w"), ("Voucher date", 105, "w"), ("Date counted", 105, "w"), ("Date taken from", 220, "w"), ("Amount (Rs.)", 110, "e"), ("Matching", 90, "w")],
                  lambda v: self.voucher_popup(v) if v else None, 8)
        t.pack(fill="both", expand=True, padx=20)
        t.fill([((s["kind"], db.show_date(s["voucher_date"]), db.show_date(s["actual_date"]), s["date_basis"], db.rupees(s["amt"]), s["basis"]), s["voucher_id"] or 0, None) for s in self.client.q(
            "SELECT s.*, m.amount AS amt, m.basis AS basis FROM matches m JOIN settlements s ON s.id=m.settlement_id WHERE m.bill_id=? ORDER BY s.actual_date", (b["id"],))])
        label(w, f"Unpaid: Rs. {db.rupees(b['gross'] - b['paid'])}", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=22, pady=8)
        old = self.client.one("SELECT * FROM bill_inputs WHERE bill_key=?", (b["bill_key"],))
        f = ctk.CTkFrame(w, fg_color=CARD)
        f.pack(fill="x", padx=20, pady=(0, 10))
        boxes = []
        for i, (title, key) in enumerate((("Accepted on", "accept_date"), ("Objection on", "objection_date"), ("Objection removed", "objection_removed"))):
            label(f, title, font=("Segoe UI", 12), text_color=GREY).grid(row=0, column=i, sticky="w", padx=10)
            e = ctk.CTkEntry(f, width=140, placeholder_text="day-month-year")
            if old and old[key]:
                e.insert(0, typed(old[key]))
            e.grid(row=1, column=i, padx=10, pady=(0, 10))
            boxes.append(e)
        disputed = ctk.CTkCheckBox(f, text="Disputed", width=90)
        if old and old["disputed"]:
            disputed.select()
        disputed.grid(row=1, column=3, padx=10, pady=(0, 10))

        def save():
            ven.save_bill_input(self.client, b, *(e.get().strip() for e in boxes), disputed.get(), self.user["name"])
            w.destroy()
        button(f, "Save dates", save, width=110).grid(row=1, column=4, padx=10, pady=(0, 10))
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=20, pady=(0, 14))
        if b["voucher_id"]:
            button(row, "Open Tally voucher", lambda: self.voucher_popup(b["voucher_id"])).pack(side="left", padx=(0, 8))
        button(row, "Tax working", lambda: self.bill_working(b), False, 120).pack(side="left", padx=(0, 8))
        button(row, "Change treatment", lambda: self.treatment_popup(b, w), False).pack(side="left", padx=(0, 8))
        button(row, "Close", w.destroy, False, 90).pack(side="left")

    def bill_working(self, b):
        rules, book = self.figures()
        self.working_popup(self.year_row(book, rules, next(x for x in book.bills if x["id"] == b["id"]), self.fy), self.fy, rules)

    def voucher_popup(self, vid):
        v = self.client.one("SELECT v.*, i.file_name FROM vouchers v LEFT JOIN imports i ON i.id=v.import_id WHERE v.id=?", (vid,))
        if not v:
            raise db.DeskError("This voucher is no longer in the data. Please open the page again.")
        w = Popup(self, f"Tally voucher {v['number']}", "760x460")
        heading(w, f"{v['vtype']} {v['number']}, {db.show_date(v['date'])}",
                f"Reference {v['reference'] or 'none'}. {v['narration'] or ''}\nFrom file {v['file_name']}. Tally ID {v['guid']}").pack(anchor="w", padx=20, pady=(14, 8))
        t = Table(w, [("Ledger", 240, "w"), ("Debit (Rs.)", 110, "e"), ("Credit (Rs.)", 110, "e"), ("Bill reference", 240, "w")], height=8)
        t.pack(fill="both", expand=True, padx=20)
        rows = []
        for x in self.client.q("SELECT l.*, g.name FROM lines l JOIN ledgers g ON g.id=l.ledger_id WHERE voucher_id=? ORDER BY l.id", (vid,)):
            refs = "; ".join(f"{r['ref_type']} {r['ref']} {db.rupees(abs(r['amount']))}" for r in self.client.q("SELECT * FROM line_refs WHERE line_id=?", (x["id"],)))
            rows.append(((x["name"], db.rupees(-x["amount"]) if x["amount"] < 0 else "", db.rupees(x["amount"]) if x["amount"] > 0 else "", refs), x["id"], None))
        t.fill(rows)
        button(w, "Close", w.destroy, False, 90).pack(pady=12)


    def save_bill_details(self):
        self.save_excel("Bill details", lambda p: ven.export_bill_details(self.client, p))

    def save_excel(self, name, make):
        if not checks.data_date(self.client):
            raise db.DeskError("Add the Tally files first.")
        path = filedialog.asksaveasfilename(parent=self, title="Save as", defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                            initialfile=f"{name}.xlsx")
        if path:
            make(path)
            if messagebox.askyesno("Saved", f"Saved to:\n{path}\n\nFill it in Excel, save and close it, then use Add files to load it.\n\nOpen it now?", parent=self) and hasattr(os, "startfile"):
                os.startfile(path)

    # ---- vendors
    def vendors_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        heading(head, "Vendors", "Double-click a vendor to open it. To change many together, hold Ctrl or Shift to select them.").pack(side="left")
        button(head, "Add certificates", self.pick_files).pack(side="right")
        button(head, "Save list to Excel", lambda: self.save_excel("Vendor details", lambda p: ven.export_vendors(self.client, p)), False).pack(side="right", padx=8)
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x", pady=(10, 8))
        show = ctk.CTkOptionMenu(row, values=["All vendors", "Pending", "Verified", "Declared non-MSME", "Weak records", "Agreement assumed"], width=180)
        show.pack(side="left")
        find = ctk.CTkEntry(row, width=180, placeholder_text="Search vendor or PAN")
        find.pack(side="left", padx=6)
        t = Table(a, [("Vendor", 200, "w"), ("MSME status", 145, "w"), ("Category", 105, "w"), ("Activity", 100, "w"), ("Days allowed", 115, "e"), ("Agreement", 90, "w"),
                      ("Unpaid (Rs.)", 110, "e"), ("Records", 70, "w")], lambda v: self.vendor_popup(v), many=True)
        button(row, "Select all shown", t.select_every_row, False, 130).pack(side="left")
        button(row, "Change selected", lambda: self.bulk_popup(t.selected_all()), width=140).pack(side="left", padx=6)
        t.pack(fill="both", expand=True)
        foot = label(a, "")
        foot.pack(anchor="w", pady=(6, 0))
        every = ven.vendor_rows(self.client, self.fy)

        def fill(_=None):
            k, s = show.get(), find.get().strip().lower()
            rows = [v for v in every if (k == "All vendors" or v["status"] == k or (k == "Weak records" and v["grade"] == "Weak") or (k == "Agreement assumed" and v["days_flag"]))
                    and (not s or s in v["name"].lower() or s in (v["pan"] or "").lower())]
            t.fill([((v["name"], v["status"], v["cat"] + (" (earlier)" if v["cat_old"] else ""), v["activity"], v["days"],
                      "Assumed" if v["days_flag"] else "Written" if v["written"] else "None", db.rupees(v["open"]), v["grade"]), v["id"],
                     "amber" if v["status"] == "Pending" else "grey" if v["status"] == "Declared non-MSME" else None) for v in rows])
            n = sum(v["status"] == "Pending" for v in every)
            foot.configure(text=f"{len(rows)} shown. {n} of {len(every)} vendors still pending. Category is for {db.fy_label(self.fy)}.")
        show.configure(command=fill)
        find.bind("<KeyRelease>", fill)
        fill()

    def refresh(self, which):
        checks.run_checks(self.client)
        self.main_page(which)

    def bulk_popup(self, vids):
        if not vids:
            raise db.DeskError("Select one or more vendors first. 'Select all shown' picks every vendor in the list.")
        w = Popup(self, "Change selected vendors", "560x340")
        heading(w, f"Change {len(vids)} selected vendor(s)").pack(anchor="w", padx=22, pady=(16, 8))
        f = ctk.CTkFrame(w, fg_color=CARD)
        f.pack(fill="x", padx=22)
        KEEP = "No change"
        label(f, "Written agreement").grid(row=0, column=0, sticky="w", padx=12, pady=(12, 4))
        agree = ctk.CTkOptionMenu(f, values=[KEEP, "Yes, agreement seen", "Assumed, not seen", "No agreement (15 days)"], width=250)
        agree.grid(row=0, column=1, padx=12, pady=(12, 4))
        label(f, "Credit days in the agreement").grid(row=1, column=0, sticky="w", padx=12, pady=4)
        days = ctk.CTkEntry(f, width=250)
        days.insert(0, "45")
        days.grid(row=1, column=1, padx=12, pady=4)
        label(f, "How bills are kept").grid(row=2, column=0, sticky="w", padx=12, pady=(4, 12))
        rec = ctk.CTkOptionMenu(f, values=[KEEP, "As in Client details"] + db.RECORDS, width=250)
        rec.grid(row=2, column=1, padx=12, pady=(4, 12))
        label(w, "More than 15 days is allowed by law only with a written agreement, and never more than 45. 'Assumed' is shown on the Problems page and will be listed "
                 "as an assumption in the reports.", text_color=AMBER, wraplength=510, justify="left").pack(anchor="w", padx=22, pady=12)

        def save():
            d = {}
            if agree.get() != KEEP:
                d["written"] = not agree.get().startswith("No")
                d["assumed"] = agree.get().startswith("Assumed")
                d["credit_days"] = days.get() if d["written"] else None
            if rec.get() != KEEP:
                d["records"] = rec.get() if rec.get() in db.RECORDS else None
            if not d:
                raise db.DeskError("Nothing was chosen to change.")
            kept = ven.bulk_update(self.client, vids, d, self.user["name"])
            w.destroy()
            self.refresh("Vendors")
            if kept:
                messagebox.showinfo("Saved", f"{len(kept)} vendor(s) already have an agreement that was seen, so their days were not changed:\n\n" + ", ".join(kept[:12]), parent=self)
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=22)
        button(row, "Save for all selected", save, width=180).pack(side="left")
        button(row, "Cancel", w.destroy, False, 90).pack(side="left", padx=8)

    def vendor_popup(self, vid):
        v = ven.vendor(self.client, vid)
        w = Popup(self, v["name"], "860x670")
        _, _, weak = ven.quality(self.client, v)
        days, why, _ = ven.credit_terms(self.client, v)
        heading(w, v["name"], f"{v['status']}. {why}." + (f" Records: {', '.join(weak)}." if weak else "")).pack(anchor="w", padx=20, pady=(12, 6))
        box = ctk.CTkScrollableFrame(w, fg_color=CARD)
        box.pack(fill="both", expand=True, padx=20)
        box.grid_columnconfigure((1, 3), weight=1)
        get, pos = {}, [0]
        basic, more = box, ctk.CTkFrame(box, fg_color=CARD)
        more.grid_columnconfigure((1, 3), weight=1)

        def put(key, title, widget):
            r, c = divmod(pos[0], 2)
            label(box, title).grid(row=r, column=c * 2, sticky="w", padx=(10, 4), pady=4)
            widget.grid(row=r, column=c * 2 + 1, sticky="ew", padx=(0, 10), pady=4)
            get[key] = widget.get
            pos[0] += 1

        def entry(x):
            e = ctk.CTkEntry(box)
            e.insert(0, "" if x is None else str(x))
            return e

        def menu(values, x):
            m = ctk.CTkOptionMenu(box, values=values)
            m.set(x or values[0])
            return m
        NONE, CLIENT = "Not known", "As in Client details"
        years = ven.cat_years()
        this = self.fy if self.fy in years else years[-1]
        ag = {"Not recorded": None, "Yes, agreement seen": (True, False), "Assumed, not seen": (True, True), "No agreement (15 days)": (False, False)}
        put("status", "MSME status", menu(ven.STATUS, v["status"]))
        put("activity", "Activity", menu([NONE] + ven.ACTIVITY, v["activity"]))
        put("udyam", "Udyam number", entry(v["udyam"]))
        put("udyam_date", "Udyam date", entry(typed(v["udyam_date"])))
        put("cat " + this, f"Category {this}", menu([NONE] + ven.CATEGORY, v["category"].get(this)))
        pos[0] += 1
        put("agree", "Written agreement", menu(list(ag), next(k for k, x in ag.items() if x == ((v["written"], v["assumed"]) if v["terms_known"] else None))))
        put("credit_days", "Agreed credit days", entry(v["credit_days"]))
        r = (pos[0] + 1) // 2 + 1
        label(box, "Evidence (double-click to open)", font=("Segoe UI", 14, "bold")).grid(row=r, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 2))
        t = Table(box, [("Kind", 170, "w"), ("Received", 100, "w"), ("File or note", 300, "w"), ("Added by", 100, "w")], self.open_evidence, 3)
        t.grid(row=r + 1, column=0, columnspan=4, sticky="ew", padx=6)
        t.fill([((e["kind"], db.show_date(e["received"]), e["file_name"] or e["note"], e["user"]), e, None) for e in v["evidence"]])

        def take_away():
            e = t.selected()
            if not e:
                raise db.DeskError("Click the evidence row first.")
            why = ctk.CTkInputDialog(title="Remove evidence", text="Reason for removing it:").get_input()
            if why is not None:
                note = ven.remove_evidence(self.client, e["id"], why, self.user["name"])
                again(note)

        def again(note=""):
            w.destroy()
            self.refresh("Vendors")
            if note:
                messagebox.showinfo("Saved", note, parent=self)
            self.vendor_popup(vid)
        er = ctk.CTkFrame(box, fg_color="transparent")
        er.grid(row=r + 2, column=0, columnspan=4, sticky="w", padx=6, pady=6)
        button(er, "Add evidence", lambda: self.evidence_popup(vid, again), False, 120).pack(side="left")
        button(er, "Remove evidence", take_away, False, 130).pack(side="left", padx=6)

        def toggle():
            more.lift()             # keeps the Tab key going from top to bottom
            if more.winfo_manager():
                more.grid_forget()
                opener.configure(text="More options")
            else:
                more.grid(row=r + 4, column=0, columnspan=4, sticky="ew")
                opener.configure(text="Fewer options")
        opener = button(basic, "More options", toggle, False, 130)
        opener.grid(row=r + 3, column=0, columnspan=2, sticky="w", padx=6, pady=6)
        box, pos[0] = more, 0            # the boxes below go inside More options
        for y in years:
            if y != this:
                put("cat " + y, f"Category {y}", menu([NONE] + ven.CATEGORY, v["category"].get(y)))
        put("pan", "PAN", entry(v["pan"]))
        put("gstin", "GSTIN", entry(v["gstin"]))
        put("terms_from", "Agreement from", entry(typed(v["terms_from"])))
        put("records", "How bills are kept", menu([CLIENT] + db.RECORDS, v["records"]))
        put("email", "E-mail", entry(v["email"]))
        put("phone", "Phone", entry(v["phone"]))
        put("notes", "Notes", entry(v["notes"]))
        r2 = pos[0] // 2 + 1
        label(more, "Tally ledgers: " + ", ".join(v["ledgers"]), text_color=GREY, wraplength=560, justify="left").grid(row=r2, column=0, columnspan=4, sticky="w", padx=10, pady=4)
        lr = ctk.CTkFrame(more, fg_color="transparent")
        lr.grid(row=r2 + 1, column=0, columnspan=4, sticky="w", padx=6, pady=4)
        button(lr, "Join another ledger", lambda: self.merge_popup(v, w), False, 160).pack(side="left")

        def save():
            d = {k: g().strip() for k, g in get.items()}
            d["activity"] = None if d["activity"] == NONE else d["activity"]
            d["records"] = None if d["records"] == CLIENT else d["records"]
            d["category"] = {k[4:]: ("" if x == NONE else x) for k, x in d.items() if k.startswith("cat ")}
            choice = ag[d.pop("agree")]
            if choice:
                d["written"], d["assumed"] = choice
                if not choice[0]:
                    d["credit_days"] = d["terms_from"] = None
            else:
                d["clear_terms"], d["credit_days"], d["terms_from"] = True, None, None
            note = ven.save_vendor(self.client, vid, d, self.user["name"])
            imp.rework(self.client)
            w.destroy()
            self.refresh("Vendors")
            if note:
                messagebox.showinfo("Saved, but still pending", note, parent=self)
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=20, pady=12)
        button(row, "Save", save, width=100).pack(side="left")
        if len(v["ledgers"]) > 1:
            def split():
                ven.separate_ledger(self.client, vid, next(x for x in reversed(v["ledgers"]) if x != v["name"]), self.user["name"])
                w.destroy()
                self.refresh("Vendors")
            button(lr, "Separate added ledger", split, False, 170).pack(side="left", padx=8)
        button(row, "Cancel", w.destroy, False, 90).pack(side="left", padx=8)

    def open_evidence(self, e):
        path = ven.evidence_path(self.client, e)
        if not path:
            messagebox.showinfo("Note", e["note"], parent=self.front())
        elif hasattr(os, "startfile"):
            os.startfile(path)

    def evidence_popup(self, vid, done):
        w = Popup(self, "Add evidence", "480x330")
        kind = ctk.CTkOptionMenu(w, values=ven.KINDS, width=400)
        kind.pack(pady=(24, 8))
        when = ctk.CTkEntry(w, width=400, placeholder_text="Received on (day-month-year). Blank means today")
        when.pack(pady=8)
        note = ctk.CTkEntry(w, width=400, placeholder_text="Without a file: where can the original be seen?")
        note.pack(pady=8)
        chosen = {"path": None}
        name = label(w, "No file chosen", text_color=GREY)

        def choose():
            chosen["path"] = filedialog.askopenfilename(parent=w, title="Choose the file") or None
            name.configure(text=Path(chosen["path"]).name if chosen["path"] else "No file chosen")
        button(w, "Choose file", choose, False).pack(pady=4)
        name.pack()

        def save():
            ven.add_evidence(self.client, vid, kind.get(), chosen["path"], when.get().strip(), note.get(), self.user["name"])
            w.destroy()
            done()
        button(w, "Save evidence", save).pack(pady=10)

    def merge_popup(self, v, parent):
        w = Popup(self, "Join another ledger", "560x470")
        heading(w, "Same supplier, two ledgers", f"Choose the ledger that is also {v['name']}. Tally is not changed.").pack(anchor="w", padx=20, pady=(14, 6))
        t = Table(w, [("Vendor", 280, "w"), ("PAN", 110, "w")], height=8)
        t.pack(fill="both", expand=True, padx=20)
        t.fill([((r["name"], r["pan"]), r["id"], None) for r in self.client.q("SELECT id,name,pan FROM vendors WHERE id<>? ORDER BY name", (v["id"],))])
        why = ctk.CTkEntry(w, placeholder_text="Reason, for example: same GSTIN")
        why.pack(fill="x", padx=20, pady=8)

        def save():
            if t.selected() is None:
                raise db.DeskError("Please click a vendor in the list.")
            ven.merge_vendors(self.client, v["id"], t.selected(), why.get(), self.user["name"])
            w.destroy()
            parent.destroy()
            self.refresh("Vendors")
        button(w, "Join", save).pack(pady=(0, 14))

    def review_certificates(self, found):
        w = Popup(self, "Check what was read", "1080x600")
        heading(w, "Check what was read", "Nothing is saved yet. Compare with the PDF, and double-click a row to choose its vendor. Then accept.").pack(anchor="w", padx=20, pady=(14, 6))
        t = Table(w, [("File", 190, "w"), ("Vendor", 190, "w"), ("Read as", 175, "w"), ("Udyam number", 185, "w"), ("Registered", 105, "w"), ("Activity", 110, "w"), ("Category", 180, "w"), ("Note", 420, "w")],
                  lambda c: choose(c), 14)
        t.pack(fill="both", expand=True, padx=20)
        for c in found:
            c["vendor"] = ven.find_vendor(self.client, c) if c["kind"] != ven.OTHER else None
        names = {r["id"]: r["name"] for r in self.client.q("SELECT id,name FROM vendors")}

        def show():
            rows = []
            for c in found:
                clash = ven.certificate_conflicts(self.client, c["vendor"], c) if c["vendor"] else []
                note = " ".join(x for x in (c["note"], "Will replace: " + "; ".join(clash) + "." if clash else "",
                                            "Choose the vendor." if not c["vendor"] and c["kind"] != ven.OTHER else "") if x)
                rows.append(((c["file"], names.get(c["vendor"], ""), c["kind"] if c["kind"] != ven.OTHER else "Not read", c["udyam"], db.show_date(c["udyam_date"]), c["activity"],
                              ", ".join(f"{y} {x}" for y, x in sorted(c["category"].items())), note), c, "red" if c["kind"] == ven.OTHER else "amber" if note else None))
            t.fill(rows)

        def choose(c):
            if c["kind"] == ven.OTHER:
                raise db.DeskError(c["note"])
            p = Popup(self, "Choose vendor", "460x430")
            k = Table(p, [("Vendor", 380, "w")], lambda vid: pick(vid), 12)
            k.pack(fill="both", expand=True, padx=16, pady=16)
            k.fill([((n,), i, None) for i, n in sorted(names.items(), key=lambda x: x[1].lower())])

            def pick(vid):
                c["vendor"] = vid
                p.destroy()
                show()

        def accept():
            ready = [c for c in found if c["vendor"]]
            if not ready:
                raise db.DeskError("No row has a vendor yet.")
            notes, n = [], 0
            for c in ready:
                try:
                    x = ven.accept_certificate(self.client, c["vendor"], c, self.user["name"])
                    n += not x
                    notes += [x] if x else []
                except db.DeskError as e:
                    notes.append(str(e))
            left = [c["file"] for c in found if not c["vendor"]]
            w.destroy()
            self.refresh("Vendors")
            messagebox.showinfo("Saved", f"{n} vendor(s) updated from the PDFs." + ("\n\n" + "\n".join(notes[:8]) if notes else "") +
                                (f"\n\nNot used: {', '.join(left[:8])}" if left else ""), parent=self)
        show()
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=20, pady=12)
        button(row, "I have checked these: accept", accept, width=230).pack(side="left")
        button(row, "Cancel", w.destroy, False, 90).pack(side="left", padx=8)

    # ---- dues, tax result, what-if and rules
    def figures(self, live=False):
        """A locked year keeps its own rules. Today's dues always use the present rules."""
        return calc.load_rules(self.common, self.client, None if live else self.fy), calc.Book(self.client)

    def cards(self, a, items):
        box = ctk.CTkFrame(a, fg_color="transparent")
        box.pack(fill="x", pady=(12, 8))
        for title, value, colour in items:
            Tile(box, title, db.rupees(value), colour).pack(side="left", fill="x", expand=True, padx=(0, 8))

    def no_data(self, a):
        if checks.data_date(self.client):
            return False
        label(a, "Add the files first. The Home page shows the steps.", text_color=GREY).pack(anchor="w", pady=20)
        return True

    def dashboard_page(self, a):
        """Everything here can be clicked. A click filters the other charts and the list."""
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        today, upto = db.date.today().isoformat(), checks.data_date(self.client)
        heading(head, "Dashboard", f"As on {db.show_date(today)}. Click a figure or a bar to see its bills." + (f" Data is up to {db.show_date(upto)}." if upto else "")).pack(side="left")
        if self.no_data(a):
            return
        fy, m = db.fy_of(today), db.rupees
        rules, book = self.figures(True)
        rate, _ = calc.tax_rate(self.client, fy)
        every = calc.dues(book, rules, today, rate)
        paid = dash.payments(book, rules, self.fy)
        groups = dash.status(ven.vendor_rows(self.client, self.fy), rules.switch["TRADERS"] != "Leave out")
        now = dict(bucket=None, vendor=None, month=None, status=None, plan=0)
        pending = ctk.CTkSwitch(head, text="Include pending vendors", font=("Segoe UI", 12), command=lambda: clear())
        pending.pack(side="right", anchor="s", pady=6)

        tiles = ctk.CTkFrame(a, fg_color="transparent")
        tiles.pack(fill="x", pady=(10, 8))
        boxes, tests = {}, {"late": lambda x: dash.bucket(x) == "late", "week": lambda x: dash.bucket(x) == "week", "15": lambda x: dash.bucket(x) in ("week", "fortnight"), "risk": lambda x: x["risk"] > 0,
                            "interest": lambda x: x["interest"] > 0, "fortnight": lambda x: dash.bucket(x) == "fortnight", "month": lambda x: dash.bucket(x) == "month", "later": lambda x: dash.bucket(x) == "later"}
        names = {"late": "overdue", "week": "due in 7 days", "15": "due in 15 days", "risk": "disallowed if unpaid on 31 March", "interest": "with interest running", "fortnight": "due in 8 to 15 days", "month": "due in 16 to 30 days", "later": "due after 30 days"}
        c = calc.dues_cards(every)
        for key, title, value, colour in (("late", "Overdue (Rs.)", c["overdue"], RED if c["overdue"] else GREEN), ("week", "Due in 7 days (Rs.)", c["week"], INK), ("15", "Due in 15 days (Rs.)", c["fortnight"], INK),
                                          ("risk", "Disallowed if unpaid on 31 March (Rs.)", c["risk"], RED if c["risk"] else GREEN), ("interest", "Interest so far (Rs.)", c["interest"], RED if c["interest"] else GREEN)):
            boxes[key] = Tile(tiles, title, m(value), colour, lambda k=key: put(bucket=None if now["bucket"] == k else k))
            boxes[key].pack(side="left", fill="x", expand=True, padx=(0, 8 if key != "interest" else 0))
        wait = [x for x in every if x["r"]["cls"] == calc.DECIDE]
        if wait:
            row = ctk.CTkFrame(a, fg_color="transparent")
            row.pack(fill="x", pady=(0, 6))
            label(row, f"Rs. {m(sum(x['unpaid'] for x in wait))} unpaid to {len({x['b']['vendor'] for x in wait})} vendor(s) is not decided yet, mostly because the MSME status is pending.", text_color=AMBER).pack(side="left")
            button(row, "Open vendors", lambda: self.go("Vendors"), False, 110).pack(side="right")
        if wait and not dash.rows(every):
            pending.select()

        charts = ctk.CTkFrame(a, fg_color="transparent")
        charts.pack(fill="x")
        spots = []
        for i, title in enumerate(("When payments to MSMEs fall due", "Vendors with the most unpaid", "")):
            b = look.card(charts)
            b.grid(row=0, column=i, sticky="nsew", padx=(0, 8 if i < 2 else 0))
            charts.grid_columnconfigure(i, weight=1, uniform="c")
            if title:
                label(b, title, font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=14, pady=(8, 0))
            spots.append(b)
        due = Chart(spots[0], colours=(look.CRITICAL, look.BLUE), on_click=lambda k: put(bucket=None if now["bucket"] == k else k), empty="Nothing is unpaid")
        due.pack(fill="both", expand=True, padx=12, pady=(4, 8))
        most = Chart(spots[1], flat=True, on_click=lambda k: k and put(vendor=None if now["vendor"] == k else k), empty="Nothing is unpaid")
        most.pack(fill="both", expand=True, padx=12, pady=(4, 8))
        which = ctk.CTkSegmentedButton(spots[2], values=["Paid in time or late", "Vendors by status"], font=("Segoe UI", 12), command=lambda _: third())
        which.set("Paid in time or late")
        which.pack(anchor="w", padx=12, pady=(8, 0))
        last = ctk.CTkFrame(spots[2], fg_color="transparent")
        last.pack(fill="both", expand=True, padx=12, pady=(2, 8))

        low = ctk.CTkFrame(a, fg_color="transparent")
        low.pack(fill="both", expand=True, pady=(8, 0))
        side = look.card(low, width=290)
        side.pack(side="right", fill="y", padx=(8, 0))
        side.pack_propagate(False)
        label(side, "If I pay today", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=14, pady=(10, 0))
        label(side, "Move the slider. Best tax saving is paid first.", font=("Segoe UI", 11), text_color=GREY).pack(anchor="w", padx=14)
        money = label(side, "", font=("Segoe UI", 19, "bold"), text_color=NAVY)
        money.pack(anchor="w", padx=14, pady=(4, 0))
        slide = ctk.CTkSlider(side, from_=0, to=100, number_of_steps=100, command=lambda v: pay(v))
        slide.set(0)
        slide.pack(fill="x", padx=12, pady=6)
        gain = label(side, "", justify="left", wraplength=255)
        gain.pack(anchor="w", padx=14)
        button(side, "Open What-if", lambda: self.whatif_popup(fy), False, 130).pack(anchor="w", padx=14, pady=8)
        main = ctk.CTkFrame(low, fg_color="transparent")
        main.pack(side="left", fill="both", expand=True)
        row = ctk.CTkFrame(main, fg_color="transparent")
        row.pack(fill="x", pady=(0, 4))
        say = label(row, "", font=("Segoe UI", 13, "bold"))
        say.pack(side="left")
        reset = button(row, "Show all", lambda: clear(), False, 90)
        place = ctk.CTkFrame(main, fg_color="transparent")
        place.pack(fill="both", expand=True)

        mine = lambda: dash.rows(every, pending.get())

        def put(**k):
            now.update(dict(month=None, status=None, plan=0) if "month" not in k and "status" not in k and "plan" not in k else dict(bucket=None, vendor=None, month=None, status=None, plan=0))
            now.update(k)
            if not now["plan"]:
                slide.set(0)
                pay(0, False)
            draw()

        def clear():
            put(bucket=None, vendor=None)

        def third():
            for x in last.winfo_children():
                x.destroy()
            if which.get() == "Paid in time or late":
                look.legend(last, [(look.BLUE, "In time"), (look.ORANGE, "Late")]).pack(side="bottom", anchor="w")
                chosen = [x for x in paid if not now["vendor"] or x["vendor"] == now["vendor"]]
                n = lambda k: sum(x["month"] == k for x in chosen)
                ch = Chart(last, [(k, t, v, [t, f"In time Rs. {m(v[0])}", f"Late Rs. {m(v[1])}", f"{n(k)} payment(s). Click to see them."]) for k, t, v in dash.by_month(chosen, self.fy)],
                           (look.BLUE, look.ORANGE), lambda k: put(month=None if now["month"] == k else k), empty=f"No payment to an MSME in {db.fy_label(self.fy)}", height=140)
                ch.set(chosen=[now["month"]] if now["month"] else [])
            else:
                ch = Chart(last, [(k, k, [len(v)], [k, f"{len(v)} vendor(s). Click to see them."]) for k, v in groups.items()], on_click=lambda k: put(status=None if now["status"] == k else k), flat=True, show=str, height=140)
                ch.set(chosen=[now["status"]] if now["status"] else [])
            ch.pack(fill="both", expand=True)

        def pay(v, show=True):
            rows = mine()
            total = sum(x["unpaid"] for x in rows)
            amount = total if v >= 100 else int(total * v / 100) // 100000 * 100000        # whole thousands
            p = dash.pay_now(rows, amount)
            money.configure(text=f"Rs. {m(amount)}")
            gain.configure(text=f"Clears {p['full']} bill(s)" + (f" and part of {len(p['rows']) - p['full']}" if len(p["rows"]) > p["full"] else "") + f".\nTax saved about Rs. {m(p['saved'])} at {rate:g}%." if amount else "Nothing chosen yet.")
            if show:
                if amount:
                    now.update(bucket=None, vendor=None, month=None, status=None, plan=amount)
                else:
                    now["plan"] = 0
                draw()

        def draw():
            rows = mine()
            b = dash.by_bucket([x for x in rows if not now["vendor"] or x["b"]["vendor"] == now["vendor"]])
            lit = {"15": ["week", "fortnight"]}.get(now["bucket"], [now["bucket"]] if now["bucket"] in dict(dash.BUCKETS) else [])
            due.set([(k, t, [b[k][0]], dash.tip(names[k].capitalize(), *b[k])) for k, t in dash.BUCKETS], lit)
            test = tests.get(now["bucket"], lambda x: True)
            top = dash.by_vendor([x for x in rows if test(x)])
            most.set([(k, k or f"{v[3]} others", [v[0]], dash.tip(k, v[0], v[1]) if k else [f"{v[3]} other vendors", f"Rs. {m(v[0])}"]) for k, v in top], [now["vendor"]] if now["vendor"] else [])
            for k, t in boxes.items():
                t.light(now["bucket"] == k)
                n = sum(x[{"risk": "risk", "interest": "interest"}.get(k, "unpaid")] for x in rows if tests[k](x))
                t.value.configure(text=m(n), text_color=INK if k in ("week", "15") else RED if n else GREEN)
            third()
            for x in place.winfo_children():
                x.destroy()
            tags = lambda x: "red" if (x["late"] or 0) > 0 else None
            if now["status"]:
                vs = groups[now["status"]]
                t = Table(place, [("Vendor", 220, "w"), ("MSME status", 150, "w"), ("Category", 90, "w"), ("Activity", 110, "w"), ("Unpaid (Rs.)", 120, "e")], lambda i: self.vendor_popup(i), 5)
                t.fill([((v["name"], v["status"], v["cat"], v["activity"], m(v["open"])), v["id"], "amber" if v["status"] == "Pending" else None) for v in vs])
                text = f"{now['status']}: {len(vs)} vendor(s). Double-click to open."
            elif now["month"]:
                ps = [x for x in paid if x["month"] == now["month"]]
                t = Table(place, [("Vendor", 200, "w"), ("Bill no.", 110, "w"), ("Due date", 100, "w"), ("Paid on", 100, "w"), ("Days late", 75, "e"), ("Paid (Rs.)", 115, "e")], lambda x: self.working_popup(self.year_row(book, rules, x["b"], self.fy), self.fy, rules), 5)
                t.fill([((x["vendor"], x["b"]["bill_no"], db.show_date(x["due"]), db.show_date(x["on"]), x["late"] if x["late"] > 0 else "", m(x["amount"])), x, tags(x)) for x in ps])
                text = f"Paid in {db.date.fromisoformat(now['month'] + '-01'):%B %Y}: {len(ps)} payment(s), Rs. {m(sum(x['amount'] for x in ps))}"
            else:
                part = {}
                if now["plan"]:
                    p = dash.pay_now(rows, now["plan"])
                    shown, part = p["rows"], p["paid"]
                    text = f"Pay these first: {len(shown)} bill(s), Rs. {m(now['plan'])}"
                else:
                    shown = [x for x in rows if test(x) and (not now["vendor"] or x["b"]["vendor"] == now["vendor"])]
                    say_ = [names[now["bucket"]]] if now["bucket"] else []
                    text = (now["vendor"] + ", " if now["vendor"] else "") + ("bills " + say_[0] if say_ else "all unpaid bills" if not now["vendor"] else "unpaid bills")
                    text = f"{text[0].upper()}{text[1:]}: {len(shown)}, Rs. {m(sum(x['unpaid'] for x in shown))}"
                t = Table(place, [("Vendor", 180, "w"), ("Bill no.", 100, "w"), ("Due date", 100, "w"), ("Days late", 75, "e"), ("Unpaid (Rs.)", 110, "e"), ("Pay now (Rs.)" if part else "Interest (Rs.)", 105, "e"), ("Tax saved (Rs.)", 115, "e")],
                          lambda x: self.working_popup(self.year_row(book, rules, x["b"], fy), fy, rules), 5)
                t.fill([((x["b"]["vendor"], x["b"]["bill_no"], db.show_date(x["due"]) or "Not started", x["late"] if (x["late"] or 0) > 0 else "", m(x["unpaid"]), m(part[x["b"]["id"]]) if part else m(x["interest"], True), m(x["saved"], True)), x, tags(x)) for x in shown])
            t.pack(fill="both", expand=True)
            say.configure(text=text)
            reset.pack_forget()
            if any(now.values()):
                reset.pack(side="right")
        pay(0, False)
        draw()

    def reminders_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        heading(head, "Reminders", "The app only writes drafts. After you approve one, it opens in your own e-mail or WhatsApp, and you press Send there.").pack(side="left")
        if self.no_data(a):
            return
        box = look.card(a)
        box.pack(fill="x", pady=(10, 8))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(10, 4))
        label(row, "1. What to write").pack(side="left")
        kind = ctk.CTkOptionMenu(row, values=list(remind.KINDS), width=230)
        kind.pack(side="left", padx=8)
        way = ctk.CTkSegmentedButton(row, values=[remind.MAIL, remind.WHATSAPP])
        way.set(remind.MAIL)
        way.pack(side="left", padx=8)
        label(row, "Signed by").pack(side="left", padx=(8, 4))
        firm = ctk.CTkEntry(row, width=230, placeholder_text="Your firm name and mobile")
        if self.common.setting("firm"):
            firm.insert(0, self.common.setting("firm"))
        firm.pack(side="left")
        about = label(box, "", text_color=GREY, font=("Segoe UI", 12))
        about.pack(anchor="w", padx=14)
        who = Table(box, [("2. To whom", 230, "w"), ("E-mail", 210, "w"), ("Mobile", 120, "w"), ("About", 200, "w"), ("Last opened on", 150, "w")], height=5, many=True)
        who.pack(fill="x", padx=14, pady=4)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(2, 10))
        label(a, "3. Drafts and what was sent. Double-click to read, change and approve.", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        t = Table(a, [("State", 120, "w"), ("Message", 200, "w"), ("To", 210, "w"), ("By", 90, "w"), ("Address", 200, "w"), ("Made on", 145, "w"), ("Approved by", 200, "w")], lambda i: self.draft_popup(i, fill), many=True)
        t.pack(fill="both", expand=True, pady=(4, 0))
        foot = ctk.CTkFrame(a, fg_color="transparent")
        foot.pack(fill="x", pady=(6, 0))
        when = lambda x: f"{db.show_date(x[:10])} {x[11:16]}" if x else ""
        names = {"Opened": "Opened, not marked", "Draft": "To approve"}

        def people(_=None):
            k = kind.get()
            rows = remind.people(self.client, k, self.fy)
            who.fill([((x["name"], x["email"], x["phone"], x["what"], when(x["last"])), x, None) for x in rows])
            about.configure(text=remind.ABOUT[k] + ("" if rows else " Nobody needs this now."))
            if remind.KINDS[k] == "client":
                who.select_every_row()

        def fill():
            t.fill([((names.get(r["state"], r["state"]), r["kind"], r["name"], r["channel"], r["email"] if r["channel"] == remind.MAIL else r["phone"], when(r["made_at"]), f"{r['approved_by']}, {when(r['approved_at'])}" if r["approved_by"] else ""), r["id"],
                     {"Draft": "amber", "Sent": "green"}.get(r["state"])) for r in remind.listed(self.client)])

        def write():
            k, people_ = kind.get(), who.selected_all()
            self.common.save_setting("firm", firm.get().strip())
            more = {}
            if k == remind.DUES:
                today = db.date.today().isoformat()
                rules, book = self.figures(True)
                rate, _ = calc.tax_rate(self.client, db.fy_of(today))
                more = dict(dues=calc.dues(book, rules, today, rate), rate=rate, section=rules.at("TAX_SECTION", today))
            ids = remind.make(self.client, k, people_, way.get(), self.user["name"], firm.get().strip(), **more)
            fill()
            if len(ids) == 1:
                self.draft_popup(ids[0], fill)
            else:
                look.toast(self, f"{len(ids)} drafts are ready below. Nothing was sent.")

        def remove():
            if not t.selected_all():
                raise db.DeskError("Please select the drafts first.")
            n = remind.delete(self.client, t.selected_all(), self.user["name"])
            fill()
            look.toast(self, f"{n} draft(s) deleted. What was opened for sending is kept as a record.")
        button(row, "Write draft", write, width=130).pack(side="left")
        button(row, "Select all", who.select_every_row, False, 100).pack(side="left", padx=8)
        label(row, "For the full list of bills, press Save to Excel on the Dues page and attach it.", text_color=GREY, font=("Segoe UI", 12)).pack(side="left", padx=8)
        button(foot, "Delete selected drafts", remove, False, 180).pack(side="left")
        kind.configure(command=people)
        people()
        fill()

    def draft_popup(self, rid, done):
        r = remind.one(self.client, rid)
        mail, over = r["channel"] == remind.MAIL, r["state"] in ("Opened", "Sent")
        w = Popup(self, f"{r['kind']}, {r['name']}", "760x640")
        heading(w, f"{r['channel']} to {r['name']}"[:60], "Read it, change what you like, then approve. Nothing goes out until you press Send in your own " + ("e-mail." if mail else "WhatsApp.") if not over
                else f"Approved by {r['approved_by']}. Opened on {db.show_date(r['opened_at'][:10])} by {r['opened_by']}.", 700).pack(anchor="w", padx=20, pady=(14, 6))
        foot = ctk.CTkFrame(w, fg_color="transparent")
        foot.pack(side="bottom", anchor="w", padx=20, pady=12)
        f = ctk.CTkFrame(w, fg_color="transparent")
        f.pack(fill="x", padx=20)
        f.grid_columnconfigure(1, weight=1)
        to, subject = ctk.CTkEntry(f), ctk.CTkEntry(f)
        label(f, "E-mail address" if mail else "Mobile number").grid(row=0, column=0, sticky="w", pady=3)
        to.insert(0, (r["email"] if mail else r["phone"]) or "")
        to.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=3)
        subject.insert(0, r["subject"] or "")
        if mail:
            label(f, "Subject").grid(row=1, column=0, sticky="w", pady=3)
            subject.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=3)
        text = ctk.CTkTextbox(w, font=("Segoe UI", 13), wrap="word", border_width=1)
        text.insert("1.0", r["body"])
        text.pack(fill="both", expand=True, padx=20, pady=(8, 0))

        def keep():
            return remind.save(self.client, rid, to.get(), subject.get(), text.get("1.0", "end"), self.user["name"])

        def copy():
            self.clipboard_clear()
            self.clipboard_append(text.get("1.0", "end").strip())
            look.toast(w, "The message was copied.")

        def go():
            keep()
            remind.approve(self.client, rid, self.user["name"], self.user["role"])
            url, long = remind.link(remind.one(self.client, rid))
            if long:
                copy()
                messagebox.showinfo("Paste the message", "This message is too long to hand over by itself, so it was copied. When " + ("your e-mail" if mail else "WhatsApp") + " opens, press Ctrl+V to paste it.", parent=w)
            self.open_link(url)
            remind.opened(self.client, rid, self.user["name"])
            done()
            w.destroy()
            if messagebox.askyesno("Was it sent?", ("Your e-mail program" if mail else "WhatsApp") + " was opened with this message. Press Send there.\n\nAfter that, press Yes here to mark it as sent. Press No if you did not send it.", parent=self):
                mark(True)

        def mark(yes):
            remind.sent(self.client, rid, yes, self.user["name"])
            done()
            if w.winfo_exists():
                w.destroy()

        def save():
            keep()
            done()
            look.toast(w, "Draft saved.")
        if over:
            to.configure(state="disabled")
            subject.configure(state="disabled")
            text.configure(state="disabled")
            button(foot, "Mark as not sent" if r["state"] == "Sent" else "Mark as sent", lambda: mark(r["state"] != "Sent")).pack(side="left", padx=(0, 8))
        else:
            button(foot, f"Approve and open {'e-mail' if mail else 'WhatsApp'}", go, width=210).pack(side="left", padx=(0, 8))
            button(foot, "Save draft", save, False, 110).pack(side="left", padx=(0, 8))
        button(foot, "Copy text", copy, False, 100).pack(side="left", padx=(0, 8))
        button(foot, "Close", w.destroy, False, 90).pack(side="left")

    @staticmethod
    def open_link(url):
        os.startfile(url) if hasattr(os, "startfile") else webbrowser.open(url)

    def dues_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        today = db.date.today().isoformat()
        upto = checks.data_date(self.client)
        heading(head, "Dues", f"As on {db.show_date(today)}, best tax saving first. Double-click a bill to see its working.").pack(side="left")
        if self.no_data(a):
            return
        fy = db.fy_of(today)
        rules, book = self.figures(True)
        rate, known = calc.tax_rate(self.client, fy)
        every = calc.dues(book, rules, today, rate)
        button(head, "Save to Excel", lambda: self.save_as(f"Dues {today}", lambda p: calc.export_dues(self.client, every, today, rate, fy, self.user["name"], p)), False, 120).pack(side="right")
        button(head, "What-if", lambda: self.whatif_popup(fy), width=100).pack(side="right", padx=8)
        c = calc.dues_cards(every)
        self.cards(a, [("Due in 7 days (Rs.)", c["week"], NAVY), ("Due in 15 days (Rs.)", c["fortnight"], NAVY), ("Overdue (Rs.)", c["overdue"], RED if c["overdue"] else GREEN),
                       ("Disallowed if unpaid on 31 March (Rs.)", c["risk"], RED if c["risk"] else GREEN)])
        notes = []
        if today > upto:
            notes.append(f"Tally data is up to {db.show_date(upto)}, so later payments are not seen.")
        if c["earlier"]:
            notes.append(f"Rs. {db.rupees(c['earlier'])} disallowed in earlier years can be claimed when paid.")
        if not known:
            notes.append(f"Tax rate {rate}% is assumed. Enter yours on the Tax result page.")
        label(a, " ".join(notes), text_color=AMBER, wraplength=900, justify="left").pack(anchor="w")
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x", pady=8)
        mine = lambda x: x["r"]["cls"] in (calc.COUNTED, calc.OLD)
        pick = {"Pay first: all MSME dues": mine, "Overdue": lambda x: mine(x) and x["late"] is not None and x["late"] > 0,
                "Due in 7 days": lambda x: mine(x) and x["late"] is not None and -7 <= x["late"] <= 0, "Due in 15 days": lambda x: mine(x) and x["late"] is not None and -15 <= x["late"] <= 0,
                "To decide (status pending and others)": lambda x: x["r"]["cls"] == calc.DECIDE, "Left out (not covered)": lambda x: x["r"]["cls"] == calc.LEFT}
        label(row, "Show").pack(side="left")
        show = ctk.CTkOptionMenu(row, values=list(pick), width=290)
        show.pack(side="left", padx=8)
        foot = label(row, "")
        foot.pack(side="left", padx=8)
        t = Table(a, [("Vendor", 210, "w"), ("Bill no.", 120, "w"), ("Due date", 105, "w"), ("Days late", 80, "e"), ("Unpaid (Rs.)", 120, "e"), ("Tax saved (Rs.)", 125, "e"), ("Interest so far (Rs.)", 145, "e"), ("Remarks", 150, "w")],
                  lambda x: self.working_popup(self.year_row(book, rules, x["b"], fy), fy, rules))
        t.pack(fill="both", expand=True)

        def fill(_=None):
            rows = [x for x in every if pick[show.get()](x)]
            t.fill([((x["b"]["vendor"], x["b"]["bill_no"], db.show_date(x["due"]) or "Not started", x["late"] if x["late"] is not None and x["late"] > 0 else "", db.rupees(x["unpaid"]), db.rupees(x["saved"], True),
                      db.rupees(x["interest"], True), x["r"]["why"] or ("Agreement assumed" if x["r"]["assumed"] else "")), x, "red" if mine(x) and (x["late"] or 0) > 0 else None) for x in rows])
            foot.configure(text=f"{len(rows)} bill{'' if len(rows) == 1 else 's'}, Rs. {db.rupees(sum(x['unpaid'] for x in rows))} unpaid")
        show.configure(command=fill)
        fill()

    @staticmethod
    def year_row(book, rules, b, fy):
        r = calc.work_bill(book, b, rules)
        r.update(calc.year_figures(r, fy, rules, book.upto))
        return r

    def tax_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        rules, fy = calc.load_rules(self.common, self.client, self.fy), self.fy
        section = rules.at("TAX_SECTION", db.fy_start(fy))
        heading(head, "Tax result", f"{db.fy_label(fy)}, section {section}. Change the year at the top right.").pack(side="left")
        button(head, "Rules", self.rules_popup, False, 80).pack(side="right")
        if self.no_data(a):
            return
        book = calc.Book(self.client)
        res = calc.year_result(book, rules, fy)
        button(head, "Save to Excel", lambda: self.save_as(f"MSME tax working {fy}", lambda p: calc.export_working(self.client, book, rules, fy, self.user["name"], p)), False, 120).pack(side="right", padx=8)
        button(head, "What-if", lambda: self.whatif_popup(fy), width=100).pack(side="right")
        t = res["total"]
        self.cards(a, [("Brought forward (Rs.)", t["opening"], NAVY), ("Disallowed this year (Rs.)", t["added"], RED if t["added"] else GREEN), ("Allowed on payment (Rs.)", t["allowed"], GREEN),
                       ("Carried forward (Rs.)", t["closing"], NAVY), ("Interest, never deductible (Rs.)", t["interest"], RED if t["interest"] else GREEN)])
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x")
        rate, known = calc.tax_rate(self.client, fy)
        label(row, "Tax rate %").pack(side="left")
        box = ctk.CTkEntry(row, width=80)
        box.insert(0, f"{rate:g}")
        box.pack(side="left", padx=6)

        def set_rate(_=None):
            calc.save_tax_rate(self.client, fy, box.get(), self.user["name"])
            self.main_page("Tax result")
        box.bind("<Return>", set_rate)
        button(row, "Set", set_rate, False, 50).pack(side="left")
        net = t["added"] - t["allowed"]
        label(row, f"{'Extra' if net >= 0 else 'Less'} tax this year: Rs. {db.rupees(round(abs(net) * rate / 100))}" + ("" if known else "  (rate assumed, please set yours)"), font=("Segoe UI", 13, "bold")).pack(side="left", padx=12)
        notes = []
        if res["note"]:
            notes.append(f"{res['note']}: only this note is given, and no disallowance is worked out.")
        if res["projected"]:
            notes.append(f"Year not complete: figures assume nothing more is paid after {db.show_date(book.upto)}. Interest is up to that date.")
        if t["possible"]:
            notes.append(f"Rs. {db.rupees(t['possible'])} more may be disallowed, for vendors still to be decided.")
        if any(r["assumed"] and r["cls"] == calc.COUNTED for r in res["rows"]):
            less = next((x for x in calc.other_views(book, rules, fy) if "assumed" in x[0]), None)
            notes.append("Some vendors have only an assumed agreement. " + (f"At 15 days the disallowance would be Rs. {db.rupees(less[1])}." if less else "At 15 days the disallowance stays the same."))
        if notes:
            label(a, "\n".join(notes), text_color=AMBER, wraplength=900, justify="left").pack(anchor="w", pady=(6, 0))
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x", pady=8)
        label(row, "Show").pack(side="left")
        views = ["By vendor", "By bill", "Left out or to decide", "Year to year", "If a doubtful point goes the other way"]
        show = ctk.CTkOptionMenu(row, values=views, width=290)
        show.pack(side="left", padx=8)
        find = ctk.CTkEntry(row, width=190, placeholder_text="Search vendor or bill no.")
        find.pack(side="left")
        place = ctk.CTkFrame(a, fg_color="transparent")
        place.pack(fill="both", expand=True)
        m = db.rupees

        def to_vendor(v):
            show.set("By bill")
            find.delete(0, "end")
            find.insert(0, v["vendor"])
            draw()

        def draw(_=None):
            for w in place.winfo_children():
                w.destroy()
            k, s = show.get(), find.get().strip().lower()
            hit = lambda r: not s or s in r["b"]["vendor"].lower() or s in (r["b"]["bill_no"] or "").lower()
            figures = [("Brought forward", 135, "e"), ("Disallowed", 110, "e"), ("Allowed", 105, "e"), ("Carried forward", 135, "e"), ("Interest", 95, "e")]
            five = lambda x: [m(x[q], True) for q in calc.KEYS[:5]]
            if k == "By vendor":
                tb = Table(place, [("Vendor", 210, "w"), *figures, ("Remarks", 160, "w")], to_vendor)
                tb.fill([((v["vendor"], *five(v), "; ".join(sorted(v["why"]))), v, "red" if v["added"] else "grey" if v["why"] and not v["interest"] else None) for v in calc.by_vendor(res) if not s or s in v["vendor"].lower()])
            elif k == "By bill":
                tb = Table(place, [("Vendor", 180, "w"), ("Bill no.", 105, "w"), ("Due date", 100, "w"), ("Bill (Rs.)", 105, "e"), *figures, ("Remarks", 200, "w")], lambda r: self.working_popup(r, fy, rules))
                tb.fill([((r["b"]["vendor"], r["b"]["bill_no"], db.show_date(r["due"]), m(r["b"]["gross"]), *five(r), r["why"] or ("Estimated" if r["b"]["est"] else "")), r, "red" if r["added"] else None)
                         for r in res["rows"] if r["b"]["year"] <= fy and hit(r)])
            elif k == "Left out or to decide":
                tb = Table(place, [("Vendor", 210, "w"), ("Bill no.", 120, "w"), ("Bill date", 105, "w"), ("Bill (Rs.)", 120, "e"), ("Treatment", 150, "w"), ("Reason", 300, "w"), ("Possible (Rs.)", 110, "e")], lambda r: self.working_popup(r, fy, rules))
                tb.fill([((r["b"]["vendor"], r["b"]["bill_no"], db.show_date(r["b"]["bill_date"]), m(r["b"]["gross"]), r["cls"], r["why"], m(r["possible"], True)), r, "amber" if r["cls"] == calc.DECIDE else None)
                         for r in sorted(res["rows"], key=lambda r: r["cls"] != calc.DECIDE) if r["cls"] != calc.COUNTED and r["b"]["year"] <= fy and hit(r)])
            elif k == "Year to year":
                tb = Table(place, [("Year", 160, "w"), *[(n, 150, al) for n, _, al in figures]])
                tb.fill([((db.fy_label(y), *five(x)), y, None) for y, x in calc.register(book, rules, fy)])
            else:
                tb = Table(place, [("If", 460, "w"), ("Disallowed would be (Rs.)", 190, "e"), ("Change (Rs.)", 150, "e")])
                tb.fill([((x, m(y), m(z)), x, None) for x, y, z in calc.other_views(book, rules, fy)])
            tb.pack(fill="both", expand=True)
        show.configure(command=draw)
        find.bind("<KeyRelease>", draw)
        draw()

    def save_as(self, name, make):
        path = filedialog.asksaveasfilename(parent=self, title="Save as", defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")], initialfile=f"{name}.xlsx")
        if path:
            make(path)
            if messagebox.askyesno("Saved", f"Saved to:\n{path}\n\nOpen it now?", parent=self) and hasattr(os, "startfile"):
                os.startfile(path)

    def working_popup(self, r, fy, rules):
        b = r["b"]
        w = Popup(self, f"Working of bill {b['bill_no']}", "900x640")
        heading(w, f"{b['vendor']}, bill {b['bill_no']}").pack(anchor="w", padx=20, pady=(12, 2))
        label(w, "\n".join(calc.explain(r, fy, rules)), wraplength=850, justify="left").pack(anchor="w", padx=20)
        label(w, "Payments and what is unpaid (double-click to open the Tally voucher)", font=("Segoe UI", 13, "bold"), text_color=NAVY).pack(anchor="w", padx=20, pady=(8, 2))
        t = Table(w, [("Kind", 160, "w"), ("Date counted", 110, "w"), ("Amount (Rs.)", 120, "e"), ("Expense part (Rs.)", 150, "e"), ("Result", 190, "w"), ("Matching", 95, "w")], lambda p: p["voucher_id"] and self.voucher_popup(p["voucher_id"]), 4)
        t.pack(fill="both", expand=True, padx=20)
        t.fill([((p["kind"], db.show_date(p["on"]), db.rupees(p["amount"]), db.rupees(p["expense"]), p["result"] if r["cls"] == calc.COUNTED else r["cls"], p["basis"]), p, "red" if r["cls"] == calc.COUNTED and p["result"] == "Disallowed" else None) for p in r["parts"]])
        upto = min(db.fy_end(fy), checks.data_date(self.client))
        label(w, f"Interest month by month, up to {db.show_date(upto)}", font=("Segoe UI", 13, "bold"), text_color=NAVY).pack(anchor="w", padx=20, pady=(8, 2))
        t2 = Table(w, [("Late amount", 110, "e"), ("From", 100, "w"), ("To", 100, "w"), ("Days", 55, "e"), ("Rate %", 75, "e"), ("Opening", 110, "e"), ("Interest", 95, "e"), ("Closing", 110, "e")], height=6)
        t2.pack(fill="both", expand=True, padx=20)
        t2.fill([((db.rupees(x), db.show_date(f), db.show_date(z), d, f"{float(rt):.2f}", db.rupees(o), db.rupees(i), db.rupees(c)), n, None) for n, (x, f, z, d, rt, o, i, c) in enumerate(calc.interest_steps(r, rules, upto))])
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=20, pady=12)
        if b["voucher_id"]:
            button(row, "Open Tally voucher", lambda: self.voucher_popup(b["voucher_id"])).pack(side="left", padx=(0, 8))
        button(row, "Change treatment", lambda: self.treatment_popup(b, w), False).pack(side="left", padx=(0, 8))
        button(row, "Close", w.destroy, False, 90).pack(side="left")

    def treatment_popup(self, b, parent=None):
        old = self.client.one("SELECT * FROM bill_adjust WHERE bill_key=?", (b["bill_key"],))
        w = Popup(self, "Change treatment", "560x350")
        heading(w, f"Bill {b['bill_no']} of {db.rupees(b['gross'])}", "Tally is not changed. The change and your reason are recorded.").pack(anchor="w", padx=20, pady=(14, 8))
        label(w, "Amount charged to profit and loss. Leave blank for automatic.").pack(anchor="w", padx=20)
        e = ctk.CTkEntry(w, width=200)
        if old and old["expense"] is not None:
            e.insert(0, db.rupees(old["expense"]))
        e.pack(anchor="w", padx=20, pady=(2, 8))
        out = ctk.CTkCheckBox(w, text="Leave this bill out of the disallowance and interest")
        if old and old["leave_out"]:
            out.select()
        out.pack(anchor="w", padx=20, pady=4)
        why = ctk.CTkEntry(w, placeholder_text="Reason")
        why.pack(fill="x", padx=20, pady=10)

        def save():
            calc.adjust_bill(self.client, b, imp.paise(e.get()) if e.get().strip() else None, out.get(), why.get(), self.user["name"])
            w.destroy()
            if parent:
                parent.destroy()
            self.refresh("Tax result")
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=20, pady=6)
        button(row, "Save", save, width=100).pack(side="left")
        button(row, "Cancel", w.destroy, False, 90).pack(side="left", padx=8)

    def whatif_popup(self, fy):
        rules, book = self.figures(True)
        today = db.date.today().isoformat()
        rate, _ = calc.tax_rate(self.client, fy)
        day = min(max(today, book.upto), db.fy_end(fy))
        unpaid = calc.dues(book, rules, max(day, book.upto), rate)
        base = calc.year_result(book, rules, fy)["total"]
        w = Popup(self, "What-if", "960x560")
        heading(w, f"What if, {db.fy_label(fy)}", "Change anything on the left. The figures update at once, and nothing is saved.").pack(anchor="w", padx=20, pady=(14, 8))
        button(w, "Close", w.destroy, False, 90).pack(side="bottom", anchor="w", padx=20, pady=12)
        body = ctk.CTkFrame(w, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20)
        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE)
        left.pack(side="left", fill="y")
        label(left, "Pay", font=("Segoe UI", 14, "bold")).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 2))
        entries = {}
        names = sorted({x["b"]["vendor"] for x in unpaid}, key=str.lower)
        who = ctk.CTkOptionMenu(left, values=["All, in pay-first order"] + names, width=230, command=lambda _: soon())
        for i, (key, text, value) in enumerate((("amount", "Amount (Rs.)", "0"), ("on", "On", typed(day)), ("rate", "Tax rate %", f"{rate:g}")), 2):
            label(left, text).grid(row=i, column=0, sticky="w", padx=12, pady=3)
            e = ctk.CTkEntry(left, width=230)
            e.insert(0, value)
            e.grid(row=i, column=1, padx=12, pady=3)
            e.bind("<KeyRelease>", lambda _: soon())
            entries[key] = e
        label(left, "Vendor").grid(row=1, column=0, sticky="w", padx=12)
        who.grid(row=1, column=1, padx=12, pady=3)
        label(left, "Decide a doubtful point the other way", font=("Segoe UI", 14, "bold")).grid(row=5, column=0, columnspan=2, sticky="w", padx=12, pady=(14, 2))
        flip = lambda c: next(x for x in calc.SWITCHES[c][1] if x != rules.switch[c])
        ticks = {}
        for i, (key, text) in enumerate((("assumed_as_15", "Assumed agreements get only 15 days"), ("pending_as_micro", "Pending vendors are micro or small"), ("CHEQUE", f"Cheques count from: {flip('CHEQUE').lower()}"),
                                         ("TRADERS", f"Traders: {flip('TRADERS').lower()}"), ("BEFORE_UDYAM", f"Bills before Udyam registration: {flip('BEFORE_UDYAM').lower()}")), 6):
            ticks[key] = ctk.CTkCheckBox(left, text=text, command=lambda: soon())
            ticks[key].grid(row=i, column=0, columnspan=2, sticky="w", padx=12, pady=4)
        right = ctk.CTkFrame(body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        t = Table(right, [("Rs.", 180, "w"), ("Now", 105, "e"), ("What-if", 105, "e"), ("Change", 105, "e")], height=7)
        t.pack(fill="both", expand=True)
        say = label(right, "", text_color=AMBER, wraplength=480, justify="left")
        say.pack(anchor="w", pady=8)
        state = {"job": None}

        def soon():
            if state["job"]:
                w.after_cancel(state["job"])
            state["job"] = w.after(200, work)

        def work():
            state["job"] = None
            try:
                amount, r = imp.paise(entries["amount"].get() or "0"), float(entries["rate"].get() or 0)
                on = db.read_date(entries["on"].get())
                if amount < 0 or not on or not 0 <= r <= 60:
                    raise db.DeskError("Please check the amount, date and tax rate.")
                if amount and on < book.upto:
                    raise db.DeskError(f"Choose {db.show_date(book.upto)} or later. Payments before that are already in Tally.")
            except (db.DeskError, ValueError) as e:
                say.configure(text=str(e) if isinstance(e, db.DeskError) else "Please check the tax rate.")
                return
            new = rules.copy(**{k: (flip(k) if k in calc.SWITCHES else True) for k, x in ticks.items() if x.get()})
            rows = calc.dues(book, new, max(day, book.upto), r) if amount else []
            extra, rest = calc.plan_payment(rows, amount, on, None if who.get().startswith("All, in") else who.get())
            x = calc.year_result(book, new, fy, extra)["total"]
            lines = [(n, base[k], x[k]) for k, n in (("opening", "Brought forward"), ("added", "Disallowed this year"), ("allowed", "Allowed on payment"), ("closing", "Carried forward"), ("interest", "Interest for the year"))]
            lines.append(("Tax effect this year", round((base["added"] - base["allowed"]) * rate / 100), round((x["added"] - x["allowed"]) * r / 100)))
            t.fill([((n, db.rupees(p), db.rupees(q), db.rupees(q - p)), n, "green" if (q < p) != (n == "Allowed on payment") and q != p else "red" if q != p else None) for n, p, q in lines])
            text = f"{len(extra)} bill(s) would be paid." if extra else ""
            if extra and on > db.fy_end(fy):
                text += f" The date is after {db.show_date(db.fy_end(fy))}, so it helps a later year."
            if rest:
                text += f" Rs. {db.rupees(rest)} is more than what is unpaid."
            say.configure(text=text)
        work()

    def rules_popup(self):
        w = Popup(self, "Rules", "940x650")
        rules = calc.load_rules(self.common, self.client)
        heading(w, "Rules", "Double-click a row to change it. Every change needs a reason and is recorded.").pack(anchor="w", padx=20, pady=(14, 6))
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(side="bottom", anchor="w", padx=20, pady=12)
        button(row, "Add a new Bank Rate", lambda: self.rule_popup(None, w), False, 170).pack(side="left")
        button(row, "Run self-test", lambda: (w.destroy(), self.run_selftest()), False, 130).pack(side="left", padx=8)
        button(row, "Close", w.destroy, False, 90).pack(side="left")
        label(w, "Choices for this client", font=("Segoe UI", 14, "bold"), text_color=NAVY).pack(anchor="w", padx=20)
        t = Table(w, [("Point", 340, "w"), ("Choice", 210, "w"), ("Why it is a choice", 420, "w")], lambda c: self.switch_popup(c, rules, w), 5)
        t.pack(fill="x", padx=20, pady=(2, 10))
        t.fill([((x[0], rules.switch[c], x[2]), c, None) for c, x in calc.SWITCHES.items()])
        label(w, "Dates, days and rates for all clients", font=("Segoe UI", 14, "bold"), text_color=NAVY).pack(anchor="w", padx=20)
        t2 = Table(w, [("Rule", 290, "w"), ("From", 110, "w"), ("Value", 110, "w"), ("Source", 380, "w")], lambda r: self.rule_popup(r, w), 9)
        t2.pack(fill="both", expand=True, padx=20, pady=(2, 0))
        t2.fill([((calc.RULE_NAMES.get(r["code"], r["code"]), db.show_date(r["from_date"]), db.show_date(r["value"]) if r["code"] == "FIRST_DAY" else r["value"], r["note"]), r, None if r["confirmed"] else "amber")
                 for r in sorted(self.common.rules(), key=lambda r: (r["code"] != "BANK_RATE", r["code"], [-ord(c) for c in r["from_date"]]))])

    def switch_popup(self, code, rules, parent):
        title, choices, text = calc.SWITCHES[code]
        w = Popup(self, title, "560x300")
        heading(w, title, text, 510).pack(anchor="w", padx=20, pady=(14, 8))
        if len(choices) > 1:
            box = ctk.CTkOptionMenu(w, values=choices, width=300)
            box.set(rules.switch[code])
        else:
            box = ctk.CTkEntry(w, width=120)
            box.insert(0, rules.switch[code])
        box.pack(anchor="w", padx=20)
        why = ctk.CTkEntry(w, placeholder_text="Reason")
        why.pack(fill="x", padx=20, pady=12)

        def save():
            calc.save_switch(self.client, code, box.get().strip(), why.get(), self.user["name"])
            w.destroy()
            parent.destroy()
            self.refresh("Tax result")
        button(w, "Save", save, width=100).pack(anchor="w", padx=20)

    def rule_popup(self, r, parent):
        self.need_reviewer("change the rates and dates")
        code = r["code"] if r else "BANK_RATE"
        w = Popup(self, calc.RULE_NAMES[code], "520x330")
        heading(w, calc.RULE_NAMES[code], "This changes the result for all clients.").pack(anchor="w", padx=20, pady=(14, 8))
        box = ctk.CTkFrame(w, fg_color="transparent")
        box.pack(anchor="w", padx=20)
        entries = []
        for i, (text, value) in enumerate((("From", typed(r["from_date"]) if r else ""), ("Value", (typed(r["value"]) if code == "FIRST_DAY" else r["value"]) if r else ""), ("Source or reason", ""))):
            label(box, text).grid(row=i, column=0, sticky="w", pady=5)
            e = ctk.CTkEntry(box, width=300, placeholder_text="day-month-year" if text == "From" else "")
            if value:
                e.insert(0, value)
            e.grid(row=i, column=1, padx=12, pady=5)
            entries.append(e)

        def save():
            self.common.save_rule(code, entries[0].get(), entries[1].get(), entries[2].get(), self.user["name"])
            w.destroy()
            parent.destroy()
            self.refresh("Tax result")
        button(w, "Save", save, width=100).pack(anchor="w", padx=20, pady=12)

    def run_selftest(self):
        if self.busy:
            raise db.DeskError("Please wait until the present work has finished.")
        self.main_page("Add files")
        self.work(lambda c, say: (selftest.run(say),), self.show_selftest)

    def show_selftest(self, rows):
        self.main_page("Tax result")
        w = Popup(self, "Self-test", "1000x600")
        ok = sum(r[4] for r in rows)
        heading(w, f"Self-test: {ok} of {len(rows)} passed", "The dummy company was worked out afresh and compared with answers worked out by hand. Your clients were not touched.").pack(anchor="w", padx=20, pady=(14, 8))
        button(w, "Close", w.destroy, False, 90).pack(side="bottom", anchor="w", padx=20, pady=12)
        t = Table(w, [("Result", 70, "w"), ("Vendor", 200, "w"), ("What it tests", 320, "w"), ("Expected", 560, "w"), ("Found", 560, "w")], lambda r: messagebox.showinfo(r[0], f"{r[1]}\n\nExpected: {r[2]}\n\nFound: {r[3]}", parent=w), 16)
        t.pack(fill="both", expand=True, padx=20)
        t.fill([(("Pass" if r[4] else "FAIL", *r[:4]), r, "green" if r[4] else "red") for r in rows])

    # ---- payments and matching by hand
    def payments_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x", pady=(0, 10))
        heading(head, "Payments", "What was paid or adjusted, and the bills it cleared. Double-click to change it.").pack(side="left")
        find = ctk.CTkEntry(head, width=190, placeholder_text="Search vendor or bill no.")
        find.pack(side="right")
        only = ctk.CTkCheckBox(head, text="Estimated only")
        only.pack(side="right", padx=10)
        t = Table(a, [("Vendor", 180, "w"), ("Kind", 110, "w"), ("Voucher", 85, "w"), ("Date counted", 115, "w"), ("Amount (Rs.)", 115, "e"), ("Matching", 130, "w"), ("Bills cleared", 220, "w"), ("Not used (Rs.)", 110, "e")], self.match_popup)
        t.pack(fill="both", expand=True)

        def fill(_=None):
            t.fill([((s["party"], s["kind"], s["vno"], db.show_date(s["actual_date"]), db.rupees(s["amount"]), s["basis"].replace("Manual", "By hand").replace(",", ", "), s["bills"], db.rupees(s["unused"], True)), s["id"],
                     "amber" if "Estimated" in s["basis"] else None) for s in ven.settlement_rows(self.client, find.get(), only.get())])
        find.bind("<KeyRelease>", fill)
        only.configure(command=fill)
        fill()

    def match_popup(self, sid):
        s, choices = ven.match_choices(self.client, sid)
        w = Popup(self, "Match payment to bills", "820x600")
        heading(w, f"{s['party']}: {s['kind']} of {db.rupees(s['amount'])}", f"Date counted {db.show_date(s['actual_date'])}. Click a bill, type the amount, press Set. "
                "Bills in green are for exactly this amount.").pack(anchor="w", padx=20, pady=(14, 6))
        amounts = {b["id"]: x for b, x in choices if x}
        t = Table(w, [("Bill no.", 130, "w"), ("Bill date", 105, "w"), ("Bill (Rs.)", 120, "e"), ("Open now (Rs.)", 120, "e"), ("From this payment (Rs.)", 190, "e")], height=9)
        t.pack(fill="both", expand=True, padx=20)
        line = ctk.CTkFrame(w, fg_color="transparent")
        line.pack(fill="x", padx=20, pady=8)
        amt = ctk.CTkEntry(line, width=140, placeholder_text="Amount")
        amt.pack(side="left")
        left = label(w, "")

        def show():
            t.fill([((b["bill_no"], db.show_date(b["bill_date"]), db.rupees(b["gross"]), db.rupees(b["gross"] - b["paid"]), db.rupees(amounts.get(b["id"], 0), True)), b["id"],
                     "green" if b["gross"] == s["amount"] else None) for b, _ in choices])
            left.configure(text=f"Matched {db.rupees(sum(amounts.values()))} of {db.rupees(s['amount'])}. Any amount left over goes to the oldest bills.")

        def put():
            if t.selected() is None:
                raise db.DeskError("Click a bill first.")
            amounts[t.selected()] = imp.paise(amt.get())
            amt.delete(0, "end")
            show()

        def clear():
            amounts.clear()
            show()
        button(line, "Set", put, width=70).pack(side="left", padx=6)
        button(line, "Clear all", clear, False, 90).pack(side="left")
        left.pack(anchor="w", padx=22)
        why = ctk.CTkEntry(w, placeholder_text="Reason, for example: vendor statement of 31-03-2026")
        why.pack(fill="x", padx=20, pady=8)
        show()

        def save(auto=False):
            ven.save_manual_match(self.client, sid, {} if auto else amounts, why.get(), self.user["name"])
            w.destroy()
            self.refresh("Payments")
        if s["kind"] != "Debit note":
            def mark():
                lock.save_treds(self.client, sid, bool(tick.get()), self.user["name"])
            tick = ctk.CTkCheckBox(w, text="Paid through TReDS (shown separately in MSME-1)", command=mark)
            if lock.is_treds(self.client, sid):
                tick.select()
            tick.pack(anchor="w", padx=20, pady=(0, 10))
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(anchor="w", padx=20, pady=(0, 14))
        button(row, "Save matching", save).pack(side="left")
        button(row, "Back to automatic", lambda: save(True), False).pack(side="left", padx=8)
        if s["voucher_id"]:
            button(row, "Open Tally voucher", lambda: self.voucher_popup(s["voucher_id"]), False).pack(side="left", padx=(0, 8))
        button(row, "Cancel", w.destroy, False, 90).pack(side="left")

    # ---- reports
    def pack_(self):
        return reports.Pack(self.client, self.common, self.fy, self.user["name"])

    def reports_page(self, a):
        head = ctk.CTkFrame(a, fg_color="transparent")
        head.pack(fill="x")
        heading(head, "Reports", f"{db.fy_label(self.fy)}. View a report on screen, or save it. Change the year at the top right.").pack(side="left")
        if self.no_data(a):
            return
        y = lock.year(self.client, self.fy)
        button(head, "Download all", self.save_all, width=130).pack(side="right")
        button(head, "Unlock year" if y["locked"] else "Lock year", self.unlock_popup if y["locked"] else self.lock_year, False, 110).pack(side="right", padx=8)
        button(head, "Year details", self.year_popup, False, 120).pack(side="right")
        line = f"Prepared by {y['preparer'] or '(not entered)'}, reviewed by {y['reviewer'] or '(not yet)'}. " + (f"Locked by {y['locked_by']} on {db.show_date(y['locked_at'][:10])}." if y["locked"] else "Not locked.")
        row = ctk.CTkFrame(a, fg_color="transparent")
        row.pack(fill="x", pady=(8, 6))
        label(row, line, text_color=GREEN if y["locked"] else GREY).pack(side="left")
        button(row, "Reports issued", self.issued_popup, False, 120).pack(side="right")
        self.status = label(row, "", text_color=AMBER)
        self.status.pack(side="left", padx=12)
        box = ctk.CTkScrollableFrame(a, fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE)
        box.pack(fill="both", expand=True)
        box.grid_columnconfigure(0, weight=1)
        company = self.client.profile()["constitution"] == "Company"
        for i, (key, (title, text, kinds, fn)) in enumerate(reports.REPORTS.items()):
            if key == "clause26" and int(self.fy[:4]) >= 2026:
                continue
            label(box, title, font=("Segoe UI", 14, "bold")).grid(row=i * 2, column=0, sticky="sw", padx=12, pady=(7, 0))
            label(box, text, text_color=GREY, font=("Segoe UI", 12)).grid(row=i * 2 + 1, column=0, sticky="nw", padx=12, pady=(0, 7))
            if key.startswith("msme1") and not company:
                label(box, "Companies only", text_color=GREY).grid(row=i * 2, column=5, rowspan=2, padx=12)
                continue
            col = 5
            for kind in reversed(kinds):
                button(box, output.KINDS[kind], lambda k=key, t=kind: self.save_report(k, t), kind == "mca", 84).grid(row=i * 2, column=col, rowspan=2, padx=4)
                col -= 1
            if fn:
                button(box, "View", lambda k=key: self.report_popup(k), False, 70).grid(row=i * 2, column=col, rowspan=2, padx=4)
                col -= 1
            if key.startswith("msme1"):
                button(box, "Reasons", lambda k=key: self.reasons_popup(int(k[-1])), False, 80).grid(row=i * 2, column=col, rowspan=2, padx=4)

    def save_report(self, key, kind):
        p = self.pack_()
        name = output.file_name(p, key, kind)
        if kind == "csv":
            output.clause26_rows(p)
        if kind == "mca":
            output.mca_rows(p, int(key[-1]))
            h = p.half(int(key[-1]))
            if h["no_pan"] or h["no_reason"]:
                if not messagebox.askyesno("Before you file", "\n\n".join(x for x in reports.msme1_notes(p, h)) + "\n\nMake the file anyway?", parent=self):
                    return
        end = "." + name.rsplit(".", 1)[1]
        path = filedialog.asksaveasfilename(parent=self, title="Save as", defaultextension=end, filetypes=[(output.KINDS[kind], "*" + end)], initialfile=name)
        if not path:
            return
        output.issue(p, key, kind, path)
        extra = {"mca": "Open it in Excel, check it against the working, and save it once before you upload it.", "csv": "Unzip it. Each CSV goes to the matching table of the Department's utility."}.get(kind, "")
        self.saved(path, extra)

    def saved(self, path, extra=""):
        if messagebox.askyesno("Saved", f"Saved to:\n{path}\n\n" + (extra + "\n\n" if extra else "") + "Open it now?", parent=self) and hasattr(os, "startfile"):
            os.startfile(path)

    def save_all(self):
        if self.busy:
            raise db.DeskError("Please wait until the present work has finished.")
        name = "".join(x for x in self.client.profile()["name"] if x.isalnum() or x == " ")[:40].strip()
        path = filedialog.asksaveasfilename(parent=self, title="Save as", defaultextension=".zip", filetypes=[("Zip file", "*.zip")], initialfile=f"{name} {self.fy} MSME reports.zip")
        if not path:
            return
        fy, user = self.fy, self.user["name"]

        def job(c, say):
            common = db.Common()
            try:
                return output.issue_all(reports.Pack(c, common, fy, user), path, say)
            finally:
                common.con.close()

        def done(n, skipped):
            self.main_page("Reports")
            self.saved(path, f"{n} files are in the zip." + (f" {len(skipped)} could not be made. The READ ME file in the zip says why." if skipped else ""))
        self.main_page("Reports")
        self.work(job, done, "Reports")

    def report_popup(self, key):
        p = self.pack_()
        r = reports.build(p, key)
        w = Popup(self, r.title, "1120x660")
        y = p.year
        heading(w, r.title, f"{db.fy_label(self.fy)}, Tally data up to {db.show_date(p.book.upto)}. Prepared by {y['preparer'] or self.user['name']}, {'reviewed by ' + y['reviewer'] if y['reviewer'] else 'not yet reviewed'}.", 1060).pack(anchor="w", padx=20, pady=(12, 4))
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=4)
        label(row, "Show").pack(side="left")
        names = [s.name for s in r.sections]
        show = ctk.CTkOptionMenu(row, values=names, width=300)
        show.pack(side="left", padx=8)
        button(row, "Close", w.destroy, False, 80).pack(side="right")
        for kind in reversed(reports.REPORTS[key][2]):
            button(row, output.KINDS[kind], lambda t=kind: self.save_report(key, t), False, 84).pack(side="right", padx=(0, 8))
        place = ctk.CTkFrame(w, fg_color="transparent")
        place.pack(fill="both", expand=True, padx=20, pady=(4, 14))

        def open_(i, ref):
            if isinstance(ref, int):
                self.voucher_popup(ref)
            elif ref:
                self.working_popup(ref, self.fy, p.rules)
            else:           # no bill behind this line, so show its full text
                s = r.sections[names.index(show.get())]
                messagebox.showinfo(s.name, "\n\n".join(f"{h.strip()}: {db.rupees(v) if isinstance(v, reports.M) else v}" for h, v in zip(s.head, s.rows[i]) if v not in ("", None)), parent=w)

        def draw(_=None):
            for x in place.winfo_children():
                x.destroy()
            s = r.sections[names.index(show.get())]
            say = s.text + (["Double-click a line to see how it was worked out and to open the Tally voucher."] if s.refs else [])
            if say:
                label(place, "\n".join(say), wraplength=1060, justify="left", text_color=AMBER if s.text and s.text[0].startswith("PROV") else GREY).pack(anchor="w", pady=(0, 6))
            if not s.head:
                return
            right = [any(isinstance(x[i], (int, float)) for x in s.rows) for i in range(len(s.head))]
            seen, cols = set(), []
            for i, (h, e) in enumerate(zip(s.head, right)):
                longest = max((len(db.rupees(x[i]) if isinstance(x[i], reports.M) else str(x[i] or "")) for x in s.rows[:300]), default=0)
                while h in seen or not h:
                    h += " "
                seen.add(h)
                cols.append((h, max(min(longest * 9 + 16, 540), len(h.strip()) * 8 + 18), "e" if e else "w"))
            t = Table(place, cols, lambda x: open_(*x))
            t.pack(fill="both", expand=True)
            t.fill([([db.rupees(v) if isinstance(v, reports.M) else v for v in x], (i, s.refs[i] if s.refs else None), None) for i, x in enumerate(s.rows)])
        show.configure(command=draw)
        draw()

    def year_popup(self):
        fy, y, have = self.fy, lock.year(self.client, self.fy), lock.inputs(self.client, self.fy)
        w = Popup(self, "Year details", "640x640")
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(side="bottom", anchor="w", padx=20, pady=12)
        heading(w, f"Year details, {db.fy_label(fy)}", "These are printed on the reports. Leave an amount blank if you do not know it yet.", 590).pack(anchor="w", padx=20, pady=(14, 8))
        label(w, "Prepared by").pack(anchor="w", padx=20)
        who = ctk.CTkEntry(w, width=260)
        who.insert(0, y["preparer"] or "")
        who.pack(anchor="w", padx=20, pady=(0, 6))
        boxes = {}
        for k, (title, text) in lock.INPUTS.items():
            label(w, f"{title} (Rs.)").pack(anchor="w", padx=20)
            label(w, text, text_color=GREY, font=("Segoe UI", 12)).pack(anchor="w", padx=20)
            boxes[k] = ctk.CTkEntry(w, width=180)
            boxes[k].insert(0, db.rupees(have[k]) if have[k] is not None else "")
            boxes[k].pack(anchor="w", padx=20, pady=(0, 6))
        label(w, f"Reviewed by: {y['reviewer'] or 'not yet reviewed'}").pack(anchor="w", padx=20, pady=(4, 0))

        def save(review=None):
            if review is not None:
                self.need_reviewer("mark a year as reviewed")
            lock.save_inputs(self.client, fy, {k: b.get() for k, b in boxes.items()}, who.get(), self.user["name"])
            if review is not None:
                lock.mark_reviewed(self.client, fy, self.user["name"], review)
            w.destroy()
            self.main_page("Reports")
        button(row, "Save", save, width=90).pack(side="left")
        button(row, "Remove review mark" if y["reviewer"] else "Save and mark as reviewed", lambda: save(not y["reviewer"]), False, 200).pack(side="left", padx=8)
        button(row, "Cancel", w.destroy, False, 90).pack(side="left")

    def lock_year(self):
        self.need_reviewer("lock a year")
        if not messagebox.askyesno("Lock year", f"Lock {db.fy_label(self.fy)}?\n\nAfter this, any change that would alter its figures is refused. Work on later years can go on. A Reviewer can unlock it with a reason.", parent=self):
            return
        lock.lock(self.client, self.common, self.fy, self.user["name"], self.user["role"])
        self.main_page("Reports")
        messagebox.showinfo("Locked", f"{db.fy_label(self.fy)} is locked. Use 'Download all' to keep the final set of reports.", parent=self)

    def unlock_popup(self):
        self.need_reviewer("unlock a year")
        w = Popup(self, "Unlock year", "560x240")
        heading(w, f"Unlock {db.fy_label(self.fy)}", "The reason is recorded. The year must be reviewed again before it is locked.", 510).pack(anchor="w", padx=20, pady=(14, 8))
        why = ctk.CTkEntry(w, placeholder_text="Reason")
        why.pack(fill="x", padx=20, pady=8)

        def go():
            lock.unlock(self.client, self.fy, why.get(), self.user["name"], self.user["role"])
            w.destroy()
            self.main_page("Reports")
        button(w, "Unlock", go, width=100).pack(anchor="w", padx=20, pady=8)

    def reasons_popup(self, n):
        h = self.pack_().half(n)
        w = Popup(self, "Reasons for delay", "940x600")
        heading(w, f"Reasons for delay, {h['text']}", "MCA asks for a reason for each supplier here. Select one or more suppliers, choose or type a reason, and press Save.").pack(anchor="w", padx=20, pady=(14, 6))
        t = Table(w, [("Supplier", 240, "w"), ("PAN", 110, "w"), ("Paid after 45 days (Rs.)", 180, "e"), ("Unpaid over 45 days (Rs.)", 190, "e"), ("Reason", 330, "w")], height=13, many=True)
        t.pack(fill="both", expand=True, padx=20)

        def fill():
            t.fill([((g["name"], g["pan"] or "MISSING", db.rupees(g["a"][2], True), db.rupees(g["a"][4], True), g["reason"]), g, None if g["reason"] else "red") for g in self.pack_().half(n)["rows"]])
        row = ctk.CTkFrame(w, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=10)
        why = ctk.CTkComboBox(row, values=lock.REASONS, width=400)
        why.set("")
        why.pack(side="left")

        def save():
            lock.save_reason(self.client, h["half"], [v for g in t.selected_all() for v in g["vids"]], why.get(), self.user["name"])
            fill()
        button(row, "Save", save, width=80).pack(side="left", padx=8)
        button(row, "Select all", t.select_every_row, False, 90).pack(side="left")
        button(row, "Close", w.destroy, False, 80).pack(side="right")
        fill()

    def issued_popup(self):
        w = Popup(self, "Reports issued", "980x520")
        heading(w, f"Reports issued, {db.fy_label(self.fy)}", "Every file saved from this page. The fingerprint proves whether a file is still as the app made it.").pack(anchor="w", padx=20, pady=(14, 6))
        t = Table(w, [("When", 150, "w"), ("Report", 330, "w"), ("By", 130, "w"), ("File fingerprint (SHA-256)", 520, "w")])
        t.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        t.fill([((r["at"].replace("T", " "), r["report"], r["user"], r["sha256"]), r, None) for r in output.issued(self.client, self.fy)])

    # ---- the Ask box
    def ask(self, text):
        if self.busy:
            raise db.DeskError("Please wait until the present work has finished.")
        names = [r[0] for r in self.client.q("SELECT name FROM vendors")]
        a = ask.understand(text, self.fy, names, checks.data_date(self.client))
        what = a["what"]
        if what != "unknown" and not checks.data_date(self.client) and not (what == "page" and a["page"] in ("Home", "Add files")):
            raise db.DeskError("Add the files first. The Home page shows the steps.")
        if a["fy"] != self.fy:
            self.client.use_year(a["fy"])
            self.fy = a["fy"]
        if what == "page":
            self.main_page(a["page"])
        elif what == "vendor":
            self.main_page("Bills")
            self.find_bill.insert(0, a["vendor"])
            self.show_bills()
        elif what == "all":
            self.main_page("Reports")
            self.save_all()
        elif what == "lock":
            self.main_page("Reports")
        elif what == "report":
            self.main_page("Reports")
            title, _, kinds, fn = reports.REPORTS[a["key"]]
            if a["save"] or not fn:
                self.save_report(a["key"], a["kind"] if a["kind"] in kinds else kinds[0])
            else:
                self.report_popup(a["key"])
        elif what == "answer":
            self.answer(a["key"])
        else:
            messagebox.showinfo("Ask", "I did not understand that. You can ask, for example:\n\n" + "\n".join(ask.EXAMPLES), parent=self)

    def answer(self, key):
        rules, book = self.figures()
        t, y, m = calc.year_result(book, rules, self.fy)["total"], db.fy_label(self.fy), db.rupees
        today = db.date.today().isoformat()
        if key in ("overdue", "risk"):
            c = calc.dues_cards(calc.dues(book, self.figures(True)[0], today, 0))
            page, text = "Dues", f"Overdue to MSME suppliers on {db.show_date(today)}: Rs. {m(c['overdue'])}." if key == "overdue" else f"Rs. {m(c['risk'])} will be disallowed if it stays unpaid on 31 March."
        else:
            page = "Tax result"
            text = {"disallowed": f"{y}: Rs. {m(t['added'])} is disallowed.", "allowed": f"{y}: Rs. {m(t['allowed'])} disallowed earlier is allowed, as it was paid.",
                    "interest": f"{y}: interest under section 16 is Rs. {m(t['interest'])}. It is never deductible."}[key]
        self.main_page(page)
        messagebox.showinfo("Answer", text + f"\n\nTally data up to {db.show_date(book.upto)}. This page shows the details.", parent=self)


if __name__ == "__main__":
    App().mainloop()
