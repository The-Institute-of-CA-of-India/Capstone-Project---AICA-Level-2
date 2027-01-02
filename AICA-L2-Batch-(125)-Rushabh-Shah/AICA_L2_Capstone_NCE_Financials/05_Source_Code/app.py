import os, sys, threading, queue, datetime, traceback, re, shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import engine, tally, report, export_excel, export_pdf, extras, dash, mis_pdf, taxtab, taxaudit
import confirm
from export_pdf import inr

APP = "NCE Financials"
VERSION = "2.1"
CREDIT = "Software prepared by CA Rushabh Shah"

def app_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    p = os.path.join(base, "NCEFinancials"); os.makedirs(p, exist_ok=True)
    return p

def num(s):
    s = str(s).replace(",", "").strip()
    return float(s) if s else 0.0

class Form(tk.Toplevel):
    """Small modal editor. fields = [(key, label, value, choices|None)]"""
    def __init__(self, master, title, fields, note=""):
        super().__init__(master); self.title(title); self.result = None; self.resizable(False, False)
        self.vars = {}
        f = ttk.Frame(self, padding=12); f.pack(fill="both", expand=True)
        for i, (k, lab, val, ch) in enumerate(fields):
            ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            v = tk.StringVar(value=val); self.vars[k] = v
            w = ttk.Combobox(f, textvariable=v, values=ch, state="readonly", width=34) if ch else ttk.Entry(f, textvariable=v, width=37)
            w.grid(row=i, column=1, pady=3)
        if note: ttk.Label(f, text=note, wraplength=420, foreground="#555").grid(row=99, column=0, columnspan=2, sticky="w", pady=6)
        b = ttk.Frame(f); b.grid(row=100, column=0, columnspan=2, pady=(8, 0), sticky="e")
        ttk.Button(b, text="OK", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left")
        self.bind("<Return>", lambda e: self.ok()); self.bind("<Escape>", lambda e: self.destroy())
        self.transient(master); self.wait_visibility(); self.grab_set(); self.wait_window()

    def ok(self):
        self.result = {k: v.get() for k, v in self.vars.items()}; self.destroy()

def tree(parent, cols, widths, anchors=None, **kw):
    f = ttk.Frame(parent)
    t = ttk.Treeview(f, columns=[str(i) for i in range(len(cols))], show="headings", **kw)
    for i, (c, w) in enumerate(zip(cols, widths)):
        a = (anchors or [])[i] if anchors else ("w" if i == 0 else "e")
        t.heading(str(i), text=c); t.column(str(i), width=w, anchor=a, stretch=i == 0)
    y = ttk.Scrollbar(f, orient="vertical", command=t.yview); x = ttk.Scrollbar(f, orient="horizontal", command=t.xview)
    t.configure(yscrollcommand=y.set, xscrollcommand=x.set)
    t.grid(row=0, column=0, sticky="nsew"); y.grid(row=0, column=1, sticky="ns"); x.grid(row=1, column=0, sticky="ew")
    f.rowconfigure(0, weight=1); f.columnconfigure(0, weight=1)
    return f, t

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP} {VERSION}  |  {CREDIT}  |  ICAI format for Non-Corporate Entities")
        self.geometry("1280x760"); self.minsize(1000, 600)
        style = ttk.Style(self)
        if "vista" in style.theme_names(): style.theme_use("vista")
        import tkinter.font as tkfont
        for f_ in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"): tkfont.nametofont(f_).configure(size=10)
        style.configure("Treeview", rowheight=int(tkfont.nametofont("TkDefaultFont").metrics("linespace") * 1.45))
        self.d = engine.default_data(); self.path = None; self.model = None
        self.q = queue.Queue(); self.busy = False; self.timer = None
        self.auto_files = {}
        self._toolbar(); self._tabs()
        self.status = tk.StringVar(value="Open TallyPrime, then click 'Connect' - or use File > Import old workbook.")
        foot = ttk.Frame(self); foot.pack(side="bottom", fill="x", before=self.nb)
        tk.Label(foot, text=CREDIT, bg="#0b2545", fg="white", padx=12, pady=3, font=("Segoe UI", 10, "bold")).pack(side="right")
        ttk.Label(foot, textvariable=self.status, relief="sunken", anchor="w", padding=4).pack(side="left", fill="x", expand=True)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(150, self._poll_queue)
        self.after(200, self._open_last)

    @staticmethod
    def safe(name):
        return re.sub(r"[^\w .-]", "", name).strip() or "client"

    # ---------------- layout ----------------
    def _toolbar(self):
        m = tk.Menu(self); self.config(menu=m)
        fm = tk.Menu(m, tearoff=0); m.add_cascade(label="File", menu=fm)
        fm.add_command(label="Open client file...", command=self.open_file)
        fm.add_command(label="Save client file as...", command=self.save_as)
        fm.add_command(label="New client", command=self.new_client)
        fm.add_separator()
        fm.add_command(label="Import old workbook (.xlsm / .xlsx)...", command=self.import_old)
        fm.add_separator()
        fm.add_command(label="Exit", command=self.on_close)
        hm = tk.Menu(m, tearoff=0); m.add_cascade(label="Help", menu=hm)
        hm.add_command(label="How to use", command=self.help)
        hm.add_command(label="About", command=lambda: messagebox.showinfo("About", f"{APP} {VERSION}\n\n{CREDIT}"))

        a = ttk.Frame(self, padding=(8, 6, 8, 0)); a.pack(fill="x")
        self.v_host, self.v_port = tk.StringVar(value="localhost"), tk.StringVar(value="9000")
        self.v_company, self.v_fy = tk.StringVar(), tk.StringVar()
        y = engine.last_fy()
        self.v_fy.set(f"{y}-{(y+1)%100:02d}")
        for lab, var, w in (("Tally host", self.v_host, 12), ("Port", self.v_port, 6)):
            ttk.Label(a, text=lab).pack(side="left"); ttk.Entry(a, textvariable=var, width=w).pack(side="left", padx=(3, 8))
        ttk.Button(a, text="Connect", command=self.connect).pack(side="left")
        ttk.Label(a, text="Company").pack(side="left", padx=(10, 3))
        self.cb = ttk.Combobox(a, textvariable=self.v_company, width=32, state="readonly"); self.cb.pack(side="left")
        ttk.Label(a, text="Year").pack(side="left", padx=(10, 3))
        ttk.Combobox(a, textvariable=self.v_fy, width=8, state="readonly",
                     values=[f"{i}-{(i+1)%100:02d}" for i in range(y + 1, y - 8, -1)]).pack(side="left")
        ttk.Button(a, text="Refresh from Tally", command=self.refresh).pack(side="left", padx=10)

        b = ttk.Frame(self, padding=(8, 6)); b.pack(fill="x")
        self.v_auto = tk.BooleanVar(); self.v_secs = tk.StringVar(value="30"); self.v_pytally = tk.BooleanVar(value=True)
        ttk.Checkbutton(b, text="Auto refresh every", variable=self.v_auto, command=self.toggle_auto).pack(side="left")
        ttk.Entry(b, textvariable=self.v_secs, width=5).pack(side="left", padx=3); ttk.Label(b, text="sec").pack(side="left")
        ttk.Checkbutton(b, text="Previous year from Tally", variable=self.v_pytally).pack(side="left", padx=14)
        ttk.Button(b, text="Export PDF", command=self.export_pdf).pack(side="right")
        ttk.Button(b, text="Export Genius Import", command=self.export_genius).pack(side="right", padx=(6, 0))
        ttk.Button(b, text="Export Excel (with formulas)", command=self.export_excel).pack(side="right", padx=6)
        self.v_keep = tk.BooleanVar(value=True)
        ttk.Checkbutton(b, text="Keep exported files updated", variable=self.v_keep).pack(side="right", padx=8)

    def _tabs(self):
        self.nb = ttk.Notebook(self); self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        def page(title):
            f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text=title); return f

        self.dash = dash.Dashboard(self.nb, self.export_mis); self.nb.add(self.dash, text="Dashboard")
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.refresh_dash())

        self.taxtab = taxtab.TaxTab(self.nb, self); self.nb.add(self.taxtab, text="Tax Audit (3CD)")

        # statements preview
        f = page("Statements"); top = ttk.Frame(f); top.pack(fill="x")
        self.v_sheet = tk.StringVar(value="Balance Sheet")
        ttk.Label(top, text="Show").pack(side="left")
        self.cb_sheet = ttk.Combobox(top, textvariable=self.v_sheet, state="readonly", width=28); self.cb_sheet.pack(side="left", padx=6)
        self.cb_sheet.bind("<<ComboboxSelected>>", lambda e: self.show_sheet())
        ttk.Button(top, text="Balance confirmation letters (PDF)", command=self.export_confirm).pack(side="right")
        self.v_head = tk.StringVar(); ttk.Label(top, textvariable=self.v_head, font=("Segoe UI", 10, "bold")).pack(side="left", padx=12)
        self.prev_box = ttk.Frame(f); self.prev_box.pack(fill="both", expand=True, pady=(6, 0))

        # ledgers
        f = page("Ledgers / Mapping"); top = ttk.Frame(f); top.pack(fill="x", pady=(0, 6))
        self.v_find = tk.StringVar(); self.v_filter = tk.StringVar(value="All")
        ttk.Label(top, text="Search").pack(side="left")
        ttk.Entry(top, textvariable=self.v_find, width=22).pack(side="left", padx=4)
        ttk.Combobox(top, textvariable=self.v_filter, state="readonly", width=28,
                     values=["All", "Not mapped"] + list(engine.CLASSES)).pack(side="left", padx=4)
        self.v_find.trace_add("write", lambda *a: self.fill_ledgers()); self.v_filter.trace_add("write", lambda *a: self.fill_ledgers())
        ttk.Label(top, text="Map selected to").pack(side="left", padx=(14, 4))
        self.v_map = tk.StringVar()
        ttk.Combobox(top, textvariable=self.v_map, state="readonly", width=28, values=["(automatic)"] + list(engine.CLASSES)).pack(side="left")
        ttk.Button(top, text="Apply", command=self.apply_map).pack(side="left", padx=4)
        ttk.Button(top, text="Previous year...", command=self.edit_py).pack(side="left", padx=4)
        ttk.Button(top, text="MSME on/off", command=self.toggle_msme).pack(side="left")
        bar = ttk.Frame(f); bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Clubbing:").pack(side="left")
        ttk.Button(bar, text="Club selected ledgers...", command=self.club_selected).pack(side="left", padx=4)
        ttk.Button(bar, text="Club a whole Tally group...", command=self.club_group).pack(side="left", padx=4)
        ttk.Button(bar, text="Un-club selected", command=self.unclub).pack(side="left", padx=4)
        ttk.Label(bar, text="Details of clubbed ledgers: Statements tab > Clubbed Ledgers", foreground="#555").pack(side="left", padx=10)
        box, self.t_led = tree(f, ["Ledger", "Tally group", "Current year", "Previous year", "Classification", "MSME", "Clubbed as"],
                               [290, 150, 120, 120, 190, 50, 170], ["w", "w", "e", "e", "w", "center", "w"], selectmode="extended")
        box.pack(fill="both", expand=True)
        self.t_led.bind("<Double-1>", lambda e: self.edit_py())
        ttk.Label(f, text="Ctrl/Shift-click selects several ledgers. Double-click enters the previous-year figure. Dr / Cr shows the balance side.").pack(anchor="w")

        # stock & settings
        f = page("Stock & Settings")
        g = ttk.LabelFrame(f, text="Entity", padding=8); g.grid(row=0, column=0, sticky="nw", padx=4, pady=4)
        self.v_set = {}
        def field(box, r, key, lab, values=None, w=34):
            ttk.Label(box, text=lab).grid(row=r, column=0, sticky="w", pady=2, padx=(0, 8))
            v = tk.StringVar(); self.v_set[key] = v
            x = ttk.Combobox(box, textvariable=v, values=values, state="readonly", width=w - 3) if values else ttk.Entry(box, textvariable=v, width=w)
            x.grid(row=r, column=1, sticky="w", pady=2)
        field(g, 0, "entity", "Name on statements")
        field(g, 1, "constitution", "Constitution", ["Partnership Firm", "Proprietorship", "HUF", "AOP / BOI", "Trust / Society"])
        field(g, 2, "nature", "P&L presentation", ["Manufacturing", "Trading"])
        self.v_regroup = tk.BooleanVar(value=True)
        ttk.Checkbutton(g, text="Show debit creditors / credit debtors on the other side", variable=self.v_regroup).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
        s = ttk.LabelFrame(f, text="Stock values (blank = take from Tally)", padding=8); s.grid(row=1, column=0, sticky="nw", padx=4, pady=4)
        for r, (k, lab) in enumerate((("open", "Opening stock - current year"), ("close", "Closing stock - current year"),
                                     ("py_open", "Opening stock - previous year"), ("py_close", "Closing stock - previous year"))):
            field(s, r, "stock_" + k, lab, w=20)
            h = tk.StringVar(); self.v_set["hint_" + k] = h
            ttk.Label(s, textvariable=h, foreground="#666").grid(row=r, column=2, sticky="w", padx=8)
        a = ttk.LabelFrame(f, text="Signature block (printed under Balance Sheet and P&L)", padding=8)
        a.grid(row=0, column=1, rowspan=2, sticky="nw", padx=4, pady=4)
        for r, (k, lab) in enumerate((("firm", "Audit / CA firm"), ("frn", "Firm Regn. No."), ("member", "Member name"), ("mno", "Membership No."),
                                     ("udin", "UDIN"), ("partners", "Entity signatory names"), ("place", "Place"), ("date", "Date"))):
            field(a, r, "sign_" + k, lab)
        ttk.Button(f, text="Apply settings", command=self.apply_settings).grid(row=2, column=0, sticky="w", padx=4, pady=8)

        # fixed assets
        f = page("Fixed Assets")
        box, self.t_ppe = tree(f, ["Asset ledger", "Opening", "Closing", "Depreciation (this year)"], [360, 160, 160, 180])
        box.pack(fill="both", expand=True)
        self.t_ppe.bind("<Double-1>", lambda e: self.edit_ppe())
        ttk.Label(f, text="Depreciation booked in Tally is picked up automatically. Double-click only if it is not booked: enter the amount in Rs., not the rate.").pack(anchor="w")

        # policies
        f = page("Policies & Disclosures")
        ttk.Label(f, text="Significant accounting policies (one per line)").pack(anchor="w")
        self.x_pol = tk.Text(f, height=12, wrap="word", font=("Segoe UI", 9), undo=True); self.x_pol.pack(fill="both", expand=True)
        ttk.Label(f, text="Other disclosures").pack(anchor="w", pady=(6, 0))
        self.x_dis = tk.Text(f, height=7, wrap="word", font=("Segoe UI", 9), undo=True); self.x_dis.pack(fill="both", expand=True)
        ttk.Button(f, text="Apply", command=self.apply_text).pack(anchor="w", pady=6)

        # checks
        f = page("Checks"); self.checks_tab = f
        self.x_chk = tk.Text(f, wrap="word", font=("Segoe UI", 10)); self.x_chk.pack(fill="both", expand=True)
        self.x_chk.tag_configure("ERROR", foreground="#b00020"); self.x_chk.tag_configure("WARN", foreground="#9a5b00")

    # ---------------- rendering ----------------
    def rebuild(self, save=True, keep_inputs=False):
        self.model = report.build(self.d)
        names = [s.name for s in self.model["sheets"] if s.name != "Data"]
        self.cb_sheet["values"] = names
        if self.v_sheet.get() not in names: self.v_sheet.set(names[0])
        self.show_sheet(); self.fill_ledgers(); self.fill_ppe(); self.fill_checks()
        if not keep_inputs: self.fill_settings()        # don't wipe half-typed entries on auto refresh
        self.fill_text(); self.refresh_dash()
        if save and self.d["ledgers"]: self.autosave()

    def show_sheet(self):
        if not self.model: return
        sh = next((s for s in self.model["sheets"] if s.name == self.v_sheet.get()), None)
        if not sh: return
        for w in self.prev_box.winfo_children(): w.destroy()
        hdr = next(cells for st, cells in sh.rows if st == "head")
        cols = [str(c.v) for c in hdr]
        widths = [int(w * (7.2 if i == 0 else 8)) for i, w in enumerate(sh.widths)]
        anchors = ["w" if i == 0 or (sh.name == "Reverse Balances" and i < 3) else "e" for i in range(len(cols))]
        box, t = tree(self.prev_box, cols, widths, anchors); box.pack(fill="both", expand=True)
        t.tag_configure("bold", font=("Segoe UI", 9, "bold"))
        self.v_head.set(f"{sh.rows[0][1][0].v}  |  {sh.rows[1][1][0].v}")
        t.tag_configure("flag", background="#fff2ab")
        for rno, (style, cells) in enumerate(sh.rows[2:], 3):
            vals = []
            for c in cells:
                if c is None or c.v is None: vals.append("")
                elif c.fmt == "text": vals.append(c.v)
                elif c.fmt == "pct": vals.append(f"{c.v:g}%")
                else: vals.append(inr(c.v))
            if vals == cols: continue
            t.insert("", "end", values=vals, tags=("flag",) if rno in sh.flags else ("bold",) if style in ("total", "grand", "section", "note", "head") else ())

    @staticmethod
    def side(v):
        return "" if abs(v) < 0.005 else f"{inr(abs(v))} {'Dr' if v > 0 else 'Cr'}"

    def fill_ledgers(self):
        t = self.t_led; sel = set(t.selection()); pos = t.yview()[0]
        t.delete(*t.get_children())
        t.tag_configure("flag", background="#fff2ab")
        rev = (self.model or {}).get("reverse", {})
        q, flt, msme = self.v_find.get().lower(), self.v_filter.get(), set(self.d["msme"])
        for n in sorted(self.d["ledgers"], key=str.lower):
            L = self.d["ledgers"][n]; py = self.d["py"].get(n, 0.0)
            if not (L["cy"] or py or L.get("open")): continue
            c = engine.classify(self.d, n)
            if q and q not in n.lower() and q not in L["group"].lower(): continue
            if flt == "Not mapped" and c: continue
            if flt not in ("All", "Not mapped") and c != flt: continue
            t.insert("", "end", iid=n, tags=("flag",) if n in rev else (), values=(n, L["group"], self.side(L["cy"]), self.side(py),
                     (c or "NOT MAPPED") + (" *" if n in self.d["override"] else ""), "Yes" if n in msme else "", self.d["clubs"].get(n, "")))
        t.selection_set([i for i in sel if t.exists(i)]); t.yview_moveto(pos)

    def fill_settings(self):
        d = self.d
        for k in ("entity", "constitution", "nature"): self.v_set[k].set(d[k] or (d["company"] if k == "entity" else ""))
        for k in d["sign"]: self.v_set["sign_" + k].set(d["sign"][k])
        for k in ("open", "close", "py_open", "py_close"):
            v = d["stock"].get(k)
            self.v_set["stock_" + k].set("" if v is None else f"{v:.2f}")
            self.v_set["hint_" + k].set(f"Tally: {inr(d['tally_stock'].get(k, 0.0))}")
        self.v_regroup.set(d["regroup"])

    def fill_ppe(self):
        t = self.t_ppe; t.delete(*t.get_children())
        for n in sorted(self.d["ledgers"]):
            if engine.classify(self.d, n) in ("Property Plant & Equipment", "Intangible Assets"):
                L = self.d["ledgers"][n]
                t.insert("", "end", iid=n, values=(n, inr(L.get("open", 0)), inr(L["cy"]), inr(engine.depreciation(self.d, n)[0]) + ("  (from Tally)" if engine.depreciation(self.d, n)[1] else "")))

    def fill_text(self):
        for w, k, default in ((self.x_pol, "policies", engine.POLICY_DEFAULT), (self.x_dis, "disclosures", engine.DISCLOSURE_DEFAULT)):
            if w.edit_modified(): continue              # unapplied typing is kept
            w.delete("1.0", "end"); w.insert("1.0", self.d[k] or default); w.edit_modified(False)

    def fill_checks(self):
        x = self.x_chk; x.config(state="normal"); x.delete("1.0", "end")
        m = self.model
        diff = m["diff"][0]
        x.insert("end", f"Total assets: {inr(m['total_assets'])}\nTotal owners' funds and liabilities: {inr(m['total_liab'])}\n"
                        f"Difference: {inr(diff)}\nProfit for the year: {inr(m['pat'])}\n"
                        f"Last refresh from Tally: {self.d['last_refresh'] or 'never'}\n\n")
        for level, msg in m["checks"]: x.insert("end", f"{level}: {msg}\n\n", level)
        x.config(state="disabled")
        errs = sum(1 for l, _ in m["checks"] if l == "ERROR")
        self.nb.tab(self.checks_tab, text=f"Checks ({errs} error{'s' if errs > 1 else ''})" if errs else "Checks")

    # ---------------- dashboard, Genius, clubbing ----------------
    def refresh_dash(self):
        if self.nb.select() == str(self.dash): self.dash.show(self.d)
        elif self.nb.select() == str(self.taxtab): self.taxtab.show()

    def export_genius(self):
        if not self.d["ledgers"]: return messagebox.showinfo(APP, "Load data from Tally or import your workbook first.")
        self.rebuild()
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel workbook", "*.xlsx")],
                                         initialfile=self.default_name(".xlsx").replace("Financial Statements", "Genius Import"))
        if not p: return
        if p == self.auto_files.get(".xlsx"): return messagebox.showerror(APP, "Choose a different file name from the statements workbook.")
        try: r = extras.genius_export(self.d, p, self.model["pat"])
        except PermissionError: return messagebox.showerror(APP, "That file is open in another program. Close it and export again.")
        except Exception as e:
            traceback.print_exc(); return messagebox.showerror(APP, f"Genius file not created.\n\n{e}")
        self.status.set(f"Saved {p}")
        messagebox.showinfo(APP, f"Genius import file saved and tied.\n\nSources of funds: {inr(r['sources'])}\n"
                                 f"Application of funds: {inr(r['application'])}\nProfit: {inr(r['profit'])}\n\n{p}")

    def export_mis(self):
        if not self.d["ledgers"]: return messagebox.showinfo(APP, "Load data first.")
        self.rebuild()
        p = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                         initialfile=self.default_name(".pdf").replace("Financial Statements", "Auditor MIS"))
        if not p: return
        try:
            rv, m, py, cfg = extras.review(self.d)
            mis_pdf.export(p, m, py, cfg, rv)
        except PermissionError: return messagebox.showerror(APP, "That file is open in another program. Close it and export again.")
        except Exception as e:
            traceback.print_exc(); return messagebox.showerror(APP, f"Export failed: {e}")
        self.status.set(f"Saved {p}")
        if messagebox.askyesno(APP, "Saved. Open it now?"):
            try: os.startfile(p)
            except Exception: pass

    def can_club(self, names):
        classes = {engine.classify(self.d, n) for n in names}
        if len(classes) != 1 or not all(classes):
            messagebox.showinfo(APP, "Club ledgers of one classification at a time (see the Classification column)."); return False
        if classes & set(extras.NO_CLUB):
            messagebox.showinfo(APP, "Capital is already shown as totals. Stock and fixed assets are not clubbed."); return False
        return True

    def club_selected(self):
        sel = list(self.t_led.selection())
        if len(sel) < 2: return messagebox.showinfo(APP, "Select two or more ledgers (Ctrl or Shift + click).")
        if not self.can_club(sel): return
        r = Form(self, "Club ledgers", [("name", "Show as (name)", self.d["ledgers"][sel[0]]["group"], None)],
                 f"{len(sel)} ledgers will be shown as one line. Totals do not change.").result
        if not r or not r["name"].strip(): return
        for n in sel: self.d["clubs"][n] = r["name"].strip()[:80]
        self.rebuild()

    def club_group(self):
        groups = sorted({L["group"] for n, L in self.d["ledgers"].items()
                         if (L["cy"] or self.d["py"].get(n)) and engine.classify(self.d, n) not in ("",) + extras.NO_CLUB})
        if not groups: return messagebox.showinfo(APP, "No group is available for clubbing.")
        r = Form(self, "Club a whole Tally group", [("g", "Tally group", groups[0], groups)],
                 "All ledgers directly under this group are shown as one line under the group name.").result
        if not r: return
        names = [n for n, L in self.d["ledgers"].items() if L["group"] == r["g"] and engine.classify(self.d, n) not in ("",) + extras.NO_CLUB]
        for n in names: self.d["clubs"][n] = r["g"]
        self.rebuild(); self.status.set(f"Clubbed {len(names)} ledger(s) under '{r['g']}'.")

    def unclub(self):
        names = {self.d["clubs"].get(n) for n in self.t_led.selection()} - {None}
        if not names: return messagebox.showinfo(APP, "Select a clubbed ledger first.")
        self.d["clubs"] = {k: v for k, v in self.d["clubs"].items() if v not in names}
        self.rebuild()

    # ---------------- edits ----------------
    def apply_map(self):
        sel, c = self.t_led.selection(), self.v_map.get()
        if not sel or not c: return messagebox.showinfo(APP, "Select ledger(s) and a classification first.")
        for n in sel:
            if c == "(automatic)": self.d["override"].pop(n, None)
            else: self.d["override"][n] = c
        self.rebuild()

    def edit_py(self):
        sel = self.t_led.selection()
        if not sel: return
        n = sel[0]; v = self.d["py"].get(n, 0.0)
        cls = engine.classify(self.d, n)
        default = "Cr" if (v < 0 or (not v and engine.CLASSES.get(cls, ("A",))[0] in "LI")) else "Dr"
        r = Form(self, "Previous year figure", [("a", n[:45], f"{abs(v):.2f}" if v else "", None), ("s", "Balance side", default, ["Dr", "Cr"])]).result
        if not r: return
        try: a = abs(num(r["a"]))
        except ValueError: return messagebox.showerror(APP, "Enter a number.")
        if a: self.d["py"][n] = a if r["s"] == "Dr" else -a
        else: self.d["py"].pop(n, None)
        self.rebuild()

    def toggle_msme(self):
        s = set(self.d["msme"])
        for n in self.t_led.selection(): s ^= {n}
        self.d["msme"] = sorted(s); self.rebuild()

    def apply_settings(self):
        d = self.d
        try:
            stock = {k: num(self.v_set["stock_" + k].get()) for k in ("open", "close", "py_open", "py_close") if self.v_set["stock_" + k].get().strip()}
        except ValueError:
            return messagebox.showerror(APP, "Stock values must be numbers.")
        d["stock"] = stock
        for k in ("entity", "constitution", "nature"): d[k] = self.v_set[k].get().strip()
        for k in d["sign"]: d["sign"][k] = self.v_set["sign_" + k].get().strip()
        d["regroup"] = self.v_regroup.get()
        self.rebuild(); self.status.set("Settings applied.")

    def edit_ppe(self):
        sel = self.t_ppe.selection()
        if not sel: return
        n = sel[0]
        amount, booked = engine.depreciation(self.d, n)
        if booked: return messagebox.showinfo(APP, f"Depreciation of Rs. {inr(amount)} is booked in Tally for {n}. To change it, change the entry in Tally and refresh.")
        r = Form(self, "Fixed asset", [("dep", "Depreciation amount in Rs. (not the rate)", self.d["ppe"].get(n, {}).get("dep", ""), None)], n).result
        if not r: return
        try: self.d["ppe"][n] = {"dep": num(r["dep"])}
        except ValueError: return messagebox.showerror(APP, "Enter a number.")
        self.rebuild()

    def apply_text(self):
        for w, k, default in ((self.x_pol, "policies", engine.POLICY_DEFAULT), (self.x_dis, "disclosures", engine.DISCLOSURE_DEFAULT)):
            v = w.get("1.0", "end").strip()
            self.d[k] = "" if v == default.strip() else v
            w.edit_modified(False)
        self.rebuild()

    # ---------------- Tally ----------------
    def conn(self):
        return tally.Tally(self.v_host.get().strip() or "localhost", int(self.v_port.get() or 9000))

    def run_bg(self, kind, fn, *tag):
        if self.busy: return
        self.busy = True
        def work():
            try: self.q.put((kind, fn(), None, tag))
            except Exception as e: self.q.put((kind, None, e, tag))
        threading.Thread(target=work, daemon=True).start()

    def connect(self):
        try: c = self.conn()
        except ValueError: return messagebox.showerror(APP, "Port must be a number.")
        self.status.set("Connecting to Tally..."); self.run_bg("companies", c.companies)

    def refresh(self, silent=False):
        company = self.v_company.get()
        if not company:
            if not silent: messagebox.showinfo(APP, "Click 'Connect' and choose the company first.")
            return
        fy = int(self.v_fy.get()[:4])
        saved = os.path.join(app_dir(), f"{self.safe(company)} {fy}.ncefs")
        other = self.d["company"] and (self.d["company"] != company or self.d["fy_start"] != fy)
        if other or (not self.d["ledgers"] and os.path.exists(saved)):
            self.switch(company, fy)
            self.clear_edits(); self.rebuild(save=False)
        try: c = self.conn()
        except ValueError: return
        with_py = self.v_pytally.get()
        if not silent: self.status.set(f"Reading {company} from Tally...")
        self.run_bg("data", lambda: c.snapshot(company, fy, with_py, not silent), company, fy, silent)

    def _poll_queue(self):
        try:
            while True:
                kind, res, err, tag = self.q.get_nowait()
                self.busy = False
                try: self._handle(kind, res, err, tag)
                except Exception as e:
                    traceback.print_exc(); self.status.set(f"Error: {e}")
        except queue.Empty: pass
        self.after(150, self._poll_queue)

    def _handle(self, kind, res, err, tag):
        if err:
            self.status.set(str(err).splitlines()[0])
            if not (kind == "data" and tag[2]): messagebox.showerror(APP, str(err))
            return
        if kind == "companies":
            self.cb["values"] = res
            if not res: return self.status.set("Tally is running but no company is open.")
            if self.v_company.get() not in res: self.v_company.set(res[0])
            self.status.set(f"Connected. {len(res)} company(ies) open. Click 'Refresh from Tally'.")
        elif kind == "data":
            company, fy, silent = tag
            if company != self.v_company.get() or fy != int(self.v_fy.get()[:4]): return
            first = not self.d["ledgers"]
            if not self.d["company"] and self.d["ledgers"] and self.d["entity"] and not first:
                if not messagebox.askyesno(APP, f"Link the loaded data ('{self.d['entity']}') to Tally company '{company}'?\n\n"
                                                "Yes keeps its previous-year figures and mapping."):
                    self.d = engine.default_data(); self.path = None
            if not self.d["company"]:          # first link: file it under the Tally company name
                self.path = None
                saved = os.path.join(app_dir(), f"{self.safe(company)} {fy}.ncefs")
                if os.path.exists(saved): shutil.copy2(saved, saved + ".bak")
            self.d["company"], self.d["fy_start"] = company, fy
            self.d["conn"] = {"host": self.v_host.get(), "port": int(self.v_port.get() or 9000)}
            changed = tally.apply_snapshot(self.d, res)
            now = datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S")
            self.d["last_refresh"] = now
            if changed or not silent:
                self.rebuild(keep_inputs=silent)
                updated = self.write_auto() if changed else ""
                self.status.set(f"{'Updated' if changed else 'No change'} from Tally at {now}. {updated}")
            else:
                self.status.set(f"Checked Tally at {now} - no change.")

    def toggle_auto(self):
        if self.timer: self.after_cancel(self.timer); self.timer = None
        if self.v_auto.get():
            if not self.v_company.get():
                self.v_auto.set(False); return messagebox.showinfo(APP, "Connect and choose a company first.")
            self.tick()

    def tick(self):
        if not self.v_auto.get(): return
        try: secs = max(5, int(self.v_secs.get()))
        except ValueError: secs = 30
        self.refresh(silent=True)
        self.timer = self.after(secs * 1000, self.tick)

    # ---------------- export ----------------
    def default_name(self, ext):
        n = re.sub(r"[^\w .-]", "", self.d["entity"] or self.d["company"] or "Financials").strip()
        fy = self.d["fy_start"]
        return f"{n} Financial Statements {fy}-{(fy+1)%100:02d}{ext}"

    def ready(self):
        if not self.d["ledgers"]:
            messagebox.showinfo(APP, "Load data from Tally or import your workbook first."); return False
        self.rebuild()
        if any(abs(x) > 0.5 for x in self.model["diff"]):
            return messagebox.askyesno(APP, "The Balance Sheet does not tally (see Checks).\nExport a draft anyway?")
        return True

    def _export(self, ext, label, fn):
        if not self.ready(): return
        p = filedialog.asksaveasfilename(defaultextension=ext, filetypes=[(label, "*" + ext)], initialfile=self.default_name(ext))
        if not p: return
        try: fn(self.model, self.d, p)
        except PermissionError: return messagebox.showerror(APP, "That file is open in another program. Close it and export again.")
        except Exception as e:
            traceback.print_exc(); return messagebox.showerror(APP, f"Export failed: {e}")
        self.auto_files[ext] = p
        self.status.set(f"Saved {p}")
        if messagebox.askyesno(APP, "Saved. Open it now?"):
            try: os.startfile(p)
            except Exception: pass

    def export_excel(self): self._export(".xlsx", "Excel workbook", export_excel.export)
    def export_pdf(self): self._export(".pdf", "PDF", export_pdf.export)

    def export_confirm(self):
        if not self.ready(): return
        p = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile="Balance_Confirmation_Letters.pdf")
        if not p: return
        try: n = confirm.export(self.model, self.d, p)
        except PermissionError: return messagebox.showerror(APP, "That file is open in another program. Close it and export again.")
        except Exception as e:
            traceback.print_exc(); return messagebox.showerror(APP, f"Export failed: {e}")
        self.status.set(f"Saved {n} letters to {p}")
        if messagebox.askyesno(APP, f"{n} letters saved. Open the file now?"):
            try: os.startfile(p)
            except Exception: pass

    def write_auto(self):
        if not self.v_keep.get() or not self.auto_files: return ""
        done, failed = [], []
        for ext, p in self.auto_files.items():
            try:
                (export_excel.export if ext == ".xlsx" else export_pdf.export)(self.model, self.d, p); done.append(ext[1:].upper())
            except Exception:
                failed.append(ext[1:].upper())
        msg = f"Re-exported {', '.join(done)}." if done else ""
        if failed: msg += f" Could not update {', '.join(failed)} (close the file)."
        return msg

    # ---------------- files ----------------
    def client_path(self):
        if not self.path:
            n = self.safe(self.d["company"] or self.d["entity"] or "client")
            self.path = os.path.join(app_dir(), f"{n} {self.d['fy_start']}.ncefs")
        return self.path

    def autosave(self):
        try:
            engine.save(self.d, self.client_path())
            with open(os.path.join(app_dir(), "last.txt"), "w", encoding="utf-8") as f: f.write(self.path)
        except OSError as e:
            self.status.set(f"Could not save client file: {e}")

    def switch(self, company, fy):
        """Another company or year was picked: load its own saved file, never mix clients."""
        n = self.safe(company)
        p = os.path.join(app_dir(), f"{n} {fy}.ncefs")
        old = self.d
        self.auto_files = {}
        if os.path.exists(p):
            self.d = engine.load(p)
        else:
            self.d = engine.default_data(); self.d["company"], self.d["fy_start"] = company, fy
            if old["company"] == company:      # same client, new year: carry the set-up forward
                for k in ("entity", "constitution", "nature", "override", "msme", "clubs", "partners", "policies", "disclosures", "sign", "regroup"):
                    self.d[k] = old[k]
        self.path = p

    def clear_edits(self):
        self.x_pol.edit_modified(False); self.x_dis.edit_modified(False)

    def load(self, p):
        self.clear_edits()
        self.d = engine.load(p); self.path = p; self.auto_files = {}
        c = self.d["conn"]; self.v_host.set(c["host"]); self.v_port.set(c["port"])
        fy = self.d["fy_start"]; self.v_fy.set(f"{fy}-{(fy+1)%100:02d}")
        self.cb["values"] = [self.d["company"]] if self.d["company"] else []
        self.v_company.set(self.d["company"])
        self.rebuild(save=False)
        self.status.set(f"Opened saved data for {self.d['entity'] or self.d['company']} (last refresh: {self.d['last_refresh'] or 'never'}).")

    def _open_last(self):
        try:
            with open(os.path.join(app_dir(), "last.txt"), encoding="utf-8") as f: p = f.read().strip()
            if os.path.exists(p): return self.load(p)
        except (OSError, ValueError): pass
        self.rebuild(save=False)

    def open_file(self):
        p = filedialog.askopenfilename(filetypes=[("Client file", "*.ncefs")], initialdir=app_dir())
        if p:
            try: self.load(p)
            except Exception as e: messagebox.showerror(APP, f"Cannot open: {e}")

    def save_as(self):
        p = filedialog.asksaveasfilename(defaultextension=".ncefs", filetypes=[("Client file", "*.ncefs")])
        if p: self.path = p; self.autosave(); self.status.set(f"Saved {p}")

    def new_client(self):
        self.d = engine.default_data(); self.path = None; self.auto_files = {}; self.clear_edits()
        self.v_company.set(""); self.v_auto.set(False); self.rebuild(save=False)
        self.status.set("New client. Click Connect, choose the company and refresh.")

    def import_old(self):
        p = filedialog.askopenfilename(filetypes=[("Excel workbook", "*.xlsm *.xlsx")])
        if not p: return
        d = engine.default_data()
        try: n = engine.import_workbook(d, p)
        except Exception as e: return messagebox.showerror(APP, f"Import failed: {e}")
        cur = self.d
        same = cur["ledgers"] and messagebox.askyesno(APP, "Merge the mapping and previous-year figures into the data now open?\n\n"
                                                          "Yes: keep current balances.\nNo: load the workbook as a new client.")
        if same:
            cur["override"].update(d["override"]); cur["py"].update(d["py"])
        else:
            self.clear_edits()
            self.d = d; self.path = None; self.auto_files = {}
            self.v_company.set(""); fy = d["fy_start"]; self.v_fy.set(f"{fy}-{(fy+1)%100:02d}")
        self.rebuild()
        self.status.set(f"Imported {n} ledgers from the workbook. See the Checks tab.")

    def help(self):
        messagebox.showinfo(APP, "1. In TallyPrime: F1 > Settings > Connectivity: acts as 'Both', port 9000. Keep the company open.\n"
            "2. Connect, choose company and year, Refresh from Tally.\n3. Check the Checks tab. Map any ledger on the Ledgers tab.\n"
            "4. Enter previous-year figures (double-click a ledger), or import your old workbook.\n"
            "5. Set depreciation and signature details.\n6. Club ledgers on the Ledgers tab if wanted.\n7. Export Excel / PDF / Genius Import. The Dashboard tab gives the audit view.\n\n"
            "Auto refresh re-reads Tally and updates the screen and any files exported in this session.\n"
            f"Client files are saved in: {app_dir()}\n\nThis program only reads from Tally.")

    def on_close(self):
        if self.d["ledgers"]: self.autosave()
        self.destroy()

def selftest(out):
    """NCEFinancials.exe --selftest <folder> [port]: headless check of Tally import and exports."""
    os.makedirs(out, exist_ok=True)
    try:
        t = tally.Tally("127.0.0.1", int(sys.argv[3]))
        comp = t.companies()[0]
        d = engine.default_data(); d["company"] = comp; d["fy_start"] = 2025
        tally.apply_snapshot(d, t.snapshot(comp, 2025, False))
        m = report.build(d)
        export_excel.export(m, d, os.path.join(out, "selftest.xlsx")); export_pdf.export(m, d, os.path.join(out, "selftest.pdf"))
        extras.genius_export(d, os.path.join(out, "selftest_genius.xlsx"), m["pat"])
        rv, em, epy, cfg = extras.review(d); mis_pdf.export(os.path.join(out, "selftest_mis.pdf"), em, epy, cfg, rv)
        App._open_last = lambda self: None     # do not open a saved client during the test
        app = App(); app.d = d; app.geometry("1280x800"); app.rebuild(save=False); app.nb.select(app.dash); app.update(); app.refresh_dash(); app.update()
        drawn = len(app.dash.c.find_all()); app.destroy()
        w = taxaudit.build(d, m); taxaudit.export_excel(w, os.path.join(out, "selftest_taxaudit.xlsx")); taxaudit.export_pdf(w, os.path.join(out, "selftest_taxaudit.pdf"))
        letters = confirm.export(m, d, os.path.join(out, "selftest_confirm.pdf"))
        msg = f"OK letters={letters} drawn={drawn} sheets={[s.name for s in m['sheets']]} company={comp} ledgers={len(d['ledgers'])} assets={m['total_assets']:.2f} liab={m['total_liab']:.2f}"
    except Exception:
        msg = traceback.format_exc()
    with open(os.path.join(out, "selftest.txt"), "w") as f: f.write(msg)

def main():
    if len(sys.argv) > 3 and sys.argv[1] == "--selftest": return selftest(sys.argv[2])
    try:
        import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception: pass
    App().mainloop()

if __name__ == "__main__":
    main()
