"""Tkinter desktop application."""
import datetime as dt
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from openpyxl.utils import get_column_letter

from . import __version__, store
from .calc import compute
from .importer import (auto_map, detect_header, import_budget, import_table, read_grid, sheet_names, write_template)
from .outputs import generate
from .sample import build_vilayadu
from .schema import (SECTIONS, TABLES, SYNONYMS, blank_project)
from .util import fdate, inr, is_number, iso, to_date

PAD = dict(padx=6, pady=3)
STATUS_COLOURS = {"PASS": "#d9ead3", "FAIL": "#f4cccc", "WARN": "#fff2cc", "INFO": "#eeeeee"}


# ----------------------------------------------------------------------------------------------
class Scrollable(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def bind_wheel(self):
        def walk(w):
            w.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"), add="+")
            for c in w.winfo_children():
                walk(c)
        walk(self)


def make_input(parent, typ, choices, var, on_text=None, width=50):
    """Create the widget for a field type. Returns (widget, getter, setter)."""
    if typ == "bool":
        w = ttk.Checkbutton(parent, variable=var, text="Yes")
        return w
    if typ == "choice":
        return ttk.Combobox(parent, textvariable=var, values=[""] + list(choices or []), state="readonly", width=width)
    if typ == "file":
        f = ttk.Frame(parent)
        e = ttk.Entry(f, textvariable=var, width=width - 10)
        e.pack(side="left", fill="x", expand=True)
        ttk.Button(f, text="Browse...", command=lambda: var.set(filedialog.askopenfilename() or var.get())).pack(
            side="left", padx=(4, 0))
        return f
    return ttk.Entry(parent, textvariable=var, width=width)


def var_for(typ):
    return tk.BooleanVar() if typ == "bool" else tk.StringVar()


def watch_validity(entry, var, typ):
    """Red text for numbers / dates that cannot be read."""
    def chk(*_):
        s = var.get().strip()
        bad = bool(s) and ((typ == "num" and not is_number(s)) or (typ == "date" and not to_date(s)))
        try:
            entry.configure(foreground="red" if bad else "black")
        except tk.TclError:
            pass
    var.trace_add("write", chk)
    if typ == "date":
        entry.bind("<FocusOut>", lambda e: var.set(iso(var.get()) or var.get()))


class Form(Scrollable):
    def __init__(self, parent, app, section):
        super().__init__(parent)
        self.app, self.section = app, section
        self.fields = SECTIONS[section][1]
        self.vars, self.texts, self.loading = {}, {}, False
        f = self.inner
        f.columnconfigure(1, weight=1)
        for r, (key, label, typ, choices, req) in enumerate(self.fields):
            ttk.Label(f, text=label + (" *" if req is True else ""), wraplength=360, justify="left").grid(
                row=r, column=0, sticky="nw", padx=(10, 6), pady=3)
            if typ == "long":
                t = tk.Text(f, height=3, width=52, wrap="word", font=("Segoe UI", 9))
                t.grid(row=r, column=1, sticky="we", padx=6, pady=3)
                t.bind("<KeyRelease>", lambda e, k=key, t=t: self._set(k, t.get("1.0", "end").strip()))
                self.texts[key] = t
                continue
            var = var_for(typ)
            self.vars[key] = var
            w = make_input(f, typ, choices, var)
            w.grid(row=r, column=1, sticky="w", padx=6, pady=3)
            if typ in ("num", "date"):
                watch_validity(w, var, typ)
            var.trace_add("write", lambda *a, k=key, v=var: self._set(k, v.get()))
        ttk.Label(f, text="* required for issue.  Dates: YYYY-MM-DD or DD/MM/YYYY.",
                  foreground="#666").grid(row=len(self.fields), column=0, columnspan=2, sticky="w", padx=10, pady=8)
        self.bind_wheel()

    def _set(self, key, value):
        if self.loading:
            return
        self.app.project[self.section][key] = value
        self.app.mark_dirty()

    def load(self):
        self.loading = True
        data = self.app.project[self.section]
        for key, var in self.vars.items():
            val = data.get(key, "")
            var.set(bool(val) if isinstance(var, tk.BooleanVar) else ("" if val is None else str(val)))
        for key, t in self.texts.items():
            t.delete("1.0", "end")
            t.insert("1.0", str(data.get(key, "") or ""))
        self.loading = False


# ----------------------------------------------------------------------------------------------
class RowDialog(tk.Toplevel):
    def __init__(self, parent, cols, row, title):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.result = None
        self.cols = cols
        self.vars = {}
        body = Scrollable(self)
        body.pack(fill="both", expand=True)
        f = body.inner
        for i, (key, label, _w, typ, choices) in enumerate(cols):
            r, c = divmod(i, 2)
            ttk.Label(f, text=label).grid(row=r, column=c * 2, sticky="e", padx=(10, 4), pady=3)
            var = var_for(typ)
            val = row.get(key, "")
            var.set(bool(val) if typ == "bool" else ("" if val is None else str(val)))
            self.vars[key] = var
            w = make_input(f, typ, choices, var, width=26)
            w.grid(row=r, column=c * 2 + 1, sticky="w", padx=(0, 10), pady=3)
            if typ in ("num", "date"):
                watch_validity(w, var, typ)
        btn = ttk.Frame(self)
        btn.pack(fill="x", pady=6)
        ttk.Button(btn, text="OK", command=self._ok).pack(side="right", padx=6)
        ttk.Button(btn, text="Cancel", command=self.destroy).pack(side="right")
        body.bind_wheel()
        self.geometry(f"{min(900, 260 * 2 + 180)}x{min(620, 60 + 32 * ((len(cols) + 1) // 2) + 50)}")
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.wait_window()

    def _ok(self):
        out = {}
        for key, _l, _w, typ, _c in self.cols:
            v = self.vars[key].get()
            if typ == "date":
                v = iso(v) or v
            out[key] = v
        self.result = out
        self.destroy()


class TableEditor(ttk.Frame):
    def __init__(self, parent, app, key, extra=None, import_kind=None, title=None):
        super().__init__(parent)
        self.app, self.key, self.cols = app, key, TABLES[key]
        self.import_kind = import_kind
        top = ttk.Frame(self)
        top.pack(fill="x", padx=6, pady=4)
        for txt, cmd in (("Add", self.add), ("Edit", self.edit), ("Duplicate", self.dup), ("Delete", self.delete)):
            ttk.Button(top, text=txt, command=cmd).pack(side="left", padx=2)
        if import_kind:
            ttk.Button(top, text="Import from Excel...", command=lambda: app.import_excel(import_kind, self)).pack(
                side="left", padx=(14, 2))
        for txt, cmd in (extra or []):
            ttk.Button(top, text=txt, command=lambda c=cmd: c(self)).pack(side="left", padx=2)
        self.count = ttk.Label(top, text="")
        self.count.pack(side="right", padx=6)
        self.filter = tk.StringVar()
        ttk.Entry(top, textvariable=self.filter, width=22).pack(side="right")
        ttk.Label(top, text="Filter:").pack(side="right")
        self.filter.trace_add("write", lambda *a: self.reload())
        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(mid, columns=[c[0] for c in self.cols], show="headings", selectmode="extended")
        for k, label, w, _t, _c in self.cols:
            self.tree.heading(k, text=label)
            self.tree.column(k, width=w, anchor="e" if _t == "num" else "w", stretch=False)
        ys = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(mid, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.edit())
        self.tree.bind("<Delete>", lambda e: self.delete())
        self.tree.tag_configure("excl", foreground="#999999")

    @property
    def rows(self):
        return self.app.project[self.key]

    def _disp(self, row):
        out = []
        for k, _l, _w, typ, _c in self.cols:
            v = row.get(k, "")
            out.append(("Yes" if v else "") if typ == "bool" else ("" if v is None else str(v)))
        return out

    def reload(self):
        self.tree.delete(*self.tree.get_children())
        q = self.filter.get().strip().lower()
        shown = 0
        for i, row in enumerate(self.rows):
            vals = self._disp(row)
            if q and not any(q in s.lower() for s in vals):
                continue
            self.tree.insert("", "end", iid=str(i), values=vals, tags=("excl",) if row.get("excluded") else ())
            shown += 1
        self.count.config(text=f"{shown} of {len(self.rows)} rows")

    def _sel(self):
        return [int(i) for i in self.tree.selection()]

    def add(self, preset=None):
        row = {k: ("" if t != "bool" else False) for k, _l, _w, t, _c in self.cols}
        row.update(preset or {})
        res = RowDialog(self, self.cols, row, "Add row").result
        if res is not None:
            self.rows.append(res)
            self.app.mark_dirty()
            self.reload()

    def edit(self):
        sel = self._sel()
        if not sel:
            return
        res = RowDialog(self, self.cols, self.rows[sel[0]], "Edit row").result
        if res is not None:
            self.rows[sel[0]].update(res)
            self.app.mark_dirty()
            self.reload()

    def dup(self):
        for i in self._sel():
            self.rows.append(dict(self.rows[i]))
        self.app.mark_dirty()
        self.reload()

    def delete(self):
        sel = self._sel()
        if sel and messagebox.askyesno("Delete", f"Delete {len(sel)} row(s)?", parent=self):
            for i in sorted(sel, reverse=True):
                del self.rows[i]
            self.app.mark_dirty()
            self.reload()


# ----------------------------------------------------------------------------------------------
class MapDialog(tk.Toplevel):
    """Pick sheet, header row and column mapping for an Excel import."""

    def __init__(self, parent, kind, path):
        super().__init__(parent)
        self.title(f"Import {kind} - column mapping")
        self.transient(parent)
        self.kind, self.path, self.result = kind, path, None
        self.grid_data, self.report = [], []
        names = sheet_names(path)
        hint = {"vouching": "vouch", "receipts": "receipt", "budget": "budget"}[kind]
        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=8)
        ttk.Label(top, text="Sheet:").pack(side="left")
        self.sheet = tk.StringVar(value=next((n for n in names if hint in n.lower()), names[0]))
        cb = ttk.Combobox(top, textvariable=self.sheet, values=names, state="readonly", width=32)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.load_sheet())
        self.hdr = tk.IntVar(value=1)
        if kind != "budget":
            ttk.Label(top, text="Header row:").pack(side="left", padx=(12, 0))
            sp = ttk.Spinbox(top, from_=1, to=200, textvariable=self.hdr, width=5, command=self.remap)
            sp.pack(side="left", padx=4)
            sp.bind("<Return>", lambda e: self.remap())
        self.box = ttk.Frame(self)
        self.box.pack(fill="both", expand=True, padx=10)
        self.msg = ttk.Label(self, text="", foreground="#555", wraplength=520)
        self.msg.pack(fill="x", padx=10, pady=4)
        bt = ttk.Frame(self)
        bt.pack(fill="x", pady=8)
        ttk.Button(bt, text="Import", command=self.go).pack(side="right", padx=10)
        ttk.Button(bt, text="Cancel", command=self.destroy).pack(side="right")
        self.combos = {}
        self.load_sheet()
        self.grab_set()
        self.wait_window()

    def load_sheet(self):
        try:
            self.grid_data = read_grid(self.path, self.sheet.get())
        except Exception as ex:
            messagebox.showerror("Import", f"Cannot read sheet: {ex}", parent=self)
            return
        for w in self.box.winfo_children():
            w.destroy()
        self.combos = {}
        if self.kind == "budget":
            ttk.Label(self.box, text="The sheet is read for rows whose first cell is a budget code (A.1, B.2, ...)\n"
                                     "using the 'Total Budget' and 'Q1..Q4' columns.").pack(pady=20)
            return
        hr, mp = detect_header(self.grid_data, self.kind)
        self.hdr.set(max(hr, 0) + 1)
        self.build_map(mp)

    def remap(self):
        hr = max(0, int(self.hdr.get()) - 1)
        row = self.grid_data[hr] if hr < len(self.grid_data) else []
        self.build_map(auto_map(row, self.kind))

    def build_map(self, mp):
        for w in self.box.winfo_children():
            w.destroy()
        hr = max(0, int(self.hdr.get()) - 1)
        row = self.grid_data[hr] if hr < len(self.grid_data) else []
        opts = ["(not mapped)"] + [f"{get_column_letter(i + 1)}: {str(v).strip()[:30]}" for i, v in enumerate(row)
                                    if v not in (None, "")]
        idx = [None] + [i for i, v in enumerate(row) if v not in (None, "")]
        self.idx = idx
        self.combos = {}
        for r, col in enumerate(TABLES[self.kind]):
            if col[0] not in SYNONYMS[self.kind]:
                continue
            ttk.Label(self.box, text=col[1]).grid(row=r, column=0, sticky="e", padx=4, pady=1)
            cb = ttk.Combobox(self.box, values=opts, state="readonly", width=36)
            cb.grid(row=r, column=1, sticky="w", pady=1)
            cb.current(idx.index(mp[col[0]]) if col[0] in mp and mp[col[0]] in idx else 0)
            self.combos[col[0]] = cb
        self.msg.config(text=f"{len(mp)} columns recognised automatically; adjust any that are wrong.")

    def go(self):
        try:
            if self.kind == "budget":
                rows, report = import_budget(self.grid_data)
            else:
                mapping = {k: self.idx[cb.current()] for k, cb in self.combos.items() if cb.current() > 0}
                hr = max(0, int(self.hdr.get()) - 1)
                rows, report = import_table(self.kind, self.grid_data, hr, mapping)
        except Exception as ex:
            messagebox.showerror("Import", str(ex), parent=self)
            return
        self.result = (rows, report)
        self.destroy()


# ----------------------------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.geometry("1280x800")
        self.minsize(1000, 640)
        ttk.Style(self).theme_use("clam")
        self.project, self.path, self.is_dirty = blank_project(), None, False
        self.project["_snapshot"] = {}
        self.result = None
        self.forms, self.tables = {}, {}
        self._menu()
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self._tabs()
        self.status = ttk.Label(self, text="", anchor="w", relief="sunken")
        self.status.pack(fill="x", side="bottom")
        self.nb.bind("<<NotebookTabChanged>>", self.on_tab)
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.refresh_all()

    # ---- chrome -------------------------------------------------------------------------------
    def _menu(self):
        m = tk.Menu(self)
        fm = tk.Menu(m, tearoff=0)
        for lab, cmd in (("New project", self.new), ("Open...", self.open), ("Save", self.save),
                         ("Save as...", self.save_as), (None, None),
                         ("Load Vilayadu reference case...", self.load_sample),
                         ("Export blank Excel import template...", self.export_template), (None, None),
                         ("Exit", self.quit_app)):
            fm.add_separator() if lab is None else fm.add_command(label=lab, command=cmd)
        m.add_cascade(label="File", menu=fm)
        gm = tk.Menu(m, tearoff=0)
        for lab, cmd in (("Annexure A (Excel + PDF)", lambda: self.gen(("annexure",))),
                         ("MRL (Word + PDF)", lambda: self.gen(("mrl",))),
                         ("Report / UC (Word + PDF)", lambda: self.gen(("uc",))),
                         ("Generate all drafts", lambda: self.gen(("annexure", "mrl", "uc"))), (None, None),
                         ("Issue & lock version...", self.issue)):
            gm.add_separator() if lab is None else gm.add_command(label=lab, command=cmd)
        m.add_cascade(label="Generate", menu=gm)
        hm = tk.Menu(m, tearoff=0)
        hm.add_command(label="How it works", command=self.help)
        m.add_cascade(label="Help", menu=hm)
        self.config(menu=m)

    def _tabs(self):
        nb = self.nb
        for sec, title in (("entity", "Entity"), ("donor", "Donor & agreement"), ("project", "Project")):
            self.forms[sec] = Form(nb, self, sec)
            nb.add(self.forms[sec], text=title)
        self.tables["budget"] = TableEditor(nb, self, "budget", import_kind="budget")
        nb.add(self.tables["budget"], text="Budget")
        funds = ttk.Notebook(nb)
        nb.add(funds, text="Funds & bank")
        self.forms["funds"] = Form(funds, self, "funds")
        funds.add(self.forms["funds"], text="Bank, admin & basis")
        for key, title, ik in (("receipts", "Receipts (Statement C)", "receipts"), ("opening", "Opening balance", None),
                               ("phasing", "Budget phasing (4b)", None), ("commitments", "Commitments & advances", None)):
            self.tables[key] = TableEditor(funds, self, key, import_kind=ik)
            funds.add(self.tables[key], text=title)
        self.tables["vouching"] = TableEditor(
            nb, self, "vouching", import_kind="vouching",
            extra=[("Exclude / include", self.toggle_exclude), ("Raise query", self.raise_query)])
        nb.add(self.tables["vouching"], text="Vouching")
        self.forms["mgmt"] = Form(nb, self, "mgmt")
        nb.add(self.forms["mgmt"], text="Management decisions")
        self.forms["engagement"] = Form(nb, self, "engagement")
        nb.add(self.forms["engagement"], text="Firm & engagement")
        self.tables["queries"] = TableEditor(nb, self, "queries")
        nb.add(self.tables["queries"], text="Queries")
        self.audit = ttk.Frame(nb)
        nb.add(self.audit, text="Audit trail")
        cols = ("when", "who", "field", "old", "new")
        self.audit_tree = ttk.Treeview(self.audit, columns=cols, show="headings")
        for c, w in zip(cols, (140, 80, 280, 230, 230)):
            self.audit_tree.heading(c, text=c.title())
            self.audit_tree.column(c, width=w, anchor="w")
        self.audit_tree.pack(fill="both", expand=True)
        ttk.Label(self.audit, text="Changes are recorded each time the project is saved.", foreground="#666").pack(
            anchor="w", padx=6, pady=4)

    # ---- state ----------------------------------------------------------------------------------
    def mark_dirty(self):
        if not self.is_dirty:
            self.is_dirty = True
            self.update_title()

    def update_title(self):
        name = os.path.basename(self.path) if self.path else "Untitled"
        self.title(f"Funds Utilisation Certificate - {name}{' *' if self.is_dirty else ''}")

    def refresh_all(self):
        for f in self.forms.values():
            f.load()
        for t in self.tables.values():
            t.reload()
        self.recalc()
        self.refresh_audit()
        self.update_title()

    def on_tab(self, _e=None):
        if self.nb.select() == str(self.audit):
            self.refresh_audit()

    def recalc(self):
        try:
            r = compute(self.project)
        except Exception as ex:  # a bad value somewhere should not kill the app
            messagebox.showerror("Calculation error", str(ex))
            return
        self.result = r

    def refresh_audit(self):
        self.audit_tree.delete(*self.audit_tree.get_children())
        n = 0
        for entry in reversed(self.project.get("audit", [])):
            for ch in entry["changes"]:
                if ch["path"].endswith(".__count"):
                    continue
                self.audit_tree.insert("", "end", values=(entry["when"], entry["who"], ch["path"],
                                                          str(ch["old"])[:80], str(ch["new"])[:80]))
                n += 1
                if n >= 1500:
                    return

    # ---- file ops --------------------------------------------------------------------------------
    def confirm_discard(self):
        if not self.is_dirty:
            return True
        ans = messagebox.askyesnocancel("Unsaved changes", "Save changes first?")
        if ans is None:
            return False
        return self.save() if ans else True

    def new(self):
        if self.confirm_discard():
            self.project, self.path, self.is_dirty = blank_project(), None, False
            self.project["_snapshot"] = {}
            self.refresh_all()

    def open(self):
        if not self.confirm_discard():
            return
        f = filedialog.askopenfilename(filetypes=[("FUC project", "*.fuc.json"), ("JSON", "*.json")])
        if f:
            try:
                self.project = store.load(f)
            except Exception as ex:
                messagebox.showerror("Open", f"Cannot open file: {ex}")
                return
            self.path, self.is_dirty = f, False
            self.refresh_all()

    def save(self):
        if not self.path:
            return self.save_as()
        n = store.save(self.project, self.path)
        self.is_dirty = False
        self.update_title()
        self.status.config(text=f"Saved {self.path} ({n} change(s) logged)")
        return True

    def save_as(self):
        f = filedialog.asksaveasfilename(defaultextension=".fuc.json", filetypes=[("FUC project", "*.fuc.json")],
                                         initialfile=(self.project["entity"].get("name") or "project") + ".fuc.json")
        if not f:
            return False
        self.path = f
        return self.save()

    def load_sample(self):
        folder = filedialog.askdirectory(title="Folder containing 'Vilayadu Foundation.xlsx'",
                                         initialdir=os.getcwd())
        if not folder or not self.confirm_discard():
            return
        try:
            self.project = build_vilayadu(folder)
        except Exception as ex:
            messagebox.showerror("Sample", f"Could not build the reference case: {ex}")
            return
        self.project["_snapshot"] = {}
        self.path, self.is_dirty = None, True
        self.refresh_all()

    def export_template(self):
        f = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="FUC_import_template.xlsx")
        if f:
            write_template(f)
            messagebox.showinfo("Template", f"Saved {f}")

    # ---- import ----------------------------------------------------------------------------------
    def import_excel(self, kind, editor):
        f = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx *.xlsm")])
        if not f:
            return
        try:
            res = MapDialog(self, kind, f).result
        except Exception as ex:
            messagebox.showerror("Import", str(ex))
            return
        if not res:
            return
        rows, report = res
        key = kind
        if self.project[key] and messagebox.askyesno(
                "Import", f"Replace the {len(self.project[key])} existing rows with the {len(rows)} imported rows?\n"
                          "(No = append)"):
            self.project[key] = rows
        else:
            self.project[key] += rows
        self.mark_dirty()
        editor.reload()
        self.status.config(text=f"Imported {len(rows)} {kind} rows; {len(report)} issue(s).")
        if report:
            self.show_report(report)
        else:
            messagebox.showinfo("Import", f"Imported {len(rows)} rows with no errors.")

    def show_report(self, report):
        w = tk.Toplevel(self)
        w.title("Import error report")
        t = tk.Text(w, width=100, height=24)
        t.pack(fill="both", expand=True)
        t.insert("1.0", "\n".join(f"Excel row {r}: {m}" for r, m in report))
        t.config(state="disabled")

    # ---- vouching helpers ---------------------------------------------------------------------------
    def toggle_exclude(self, ed):
        for i in ed._sel():
            row = self.project["vouching"][i]
            row["excluded"] = not row.get("excluded")
            if row["excluded"] and not row.get("excl_reason"):
                row["excl_reason"] = "Excluded by reviewer"
        self.mark_dirty()
        ed.reload()

    def raise_query(self, ed):
        sel = ed._sel()
        if not sel:
            messagebox.showinfo("Query", "Select a vouching line first.")
            return
        row = self.project["vouching"][sel[0]]
        self.tables["queries"].add({"ref": f"Line #{sel[0] + 1} {row.get('code', '')} {row.get('party', '')}",
                                    "raised_on": dt.date.today().isoformat(), "status": "Open",
                                    "raised_by": self.project["engagement"].get("prepared_by", "")})
        self.tables["queries"].reload()

    # ---- outputs -----------------------------------------------------------------------------------
    def outdir(self):
        if self.path:
            return os.path.join(os.path.dirname(self.path), "outputs")
        d = filedialog.askdirectory(title="Choose a folder for the generated files")
        return d or None

    def confirm_checks(self):
        """Pop-up with the reconciliation results; returns True if the user wants to carry on."""
        r = self.result
        if r is None:
            return False
        fails = r["fails"]
        warns = [c for c in r["checks"] if c["status"] == "WARN"]
        if not fails and not warns:
            messagebox.showinfo("Checks", "All reconciliation checks pass.")
            return True

        def lines(items):
            out = [f"- {c['title']}: {c['detail']}" for c in items[:12]]
            if len(items) > 12:
                out.append(f"... and {len(items) - 12} more")
            return "\n".join(out)

        parts = []
        if fails:
            parts.append(f"{len(fails)} check(s) FAILING:\n{lines(fails)}")
        if warns:
            parts.append(f"{len(warns)} warning(s):\n{lines(warns)}")
        head = "NOT READY TO ISSUE (drafts can still be generated)." if fails else "Ready to issue, with warnings."
        return messagebox.askyesno("Reconciliation checks", head + "\n\n" + "\n\n".join(parts) +
                                   "\n\nGenerate drafts anyway?")

    def gen(self, which):
        self.recalc()
        if not self.confirm_checks():
            return
        d = self.outdir()
        if not d:
            return
        try:
            files = generate(self.project, self.result, d, which, tag="DRAFT")
        except PermissionError as ex:
            messagebox.showerror("Generate", f"A file is open in another program. Close it and retry.\n{ex}")
            return
        except Exception as ex:
            messagebox.showerror("Generate", f"{type(ex).__name__}: {ex}")
            return
        self.status.config(text=f"Generated {len(files)} file(s) in {d}")
        if messagebox.askyesno("Generated", "\n".join(os.path.basename(f) for f in files) + "\n\nOpen the folder?"):
            os.startfile(d)

    def issue(self):
        self.recalc()
        if not self.result["ready"]:
            msg = "\n".join(f"- {c['title']}" for c in self.result["fails"][:15])
            messagebox.showwarning("Cannot issue", f"{len(self.result['fails'])} check(s) failing:\n\n{msg}")
            return
        if not self.path and not self.save_as():
            return
        if not messagebox.askyesno("Issue", "Generate the final Annexure A, MRL and Report and lock this version "
                                            "(files are hashed in a manifest)?"):
            return
        try:
            folder, man = store.issue(self.project, os.path.join(os.path.dirname(self.path), "outputs"))
        except Exception as ex:
            messagebox.showerror("Issue", str(ex))
            return
        self.mark_dirty()
        self.save()
        messagebox.showinfo("Issued", f"Version {man['version']} locked.\n{folder}")
        os.startfile(folder)

    # ---- misc -------------------------------------------------------------------------------------
    def help(self):
        messagebox.showinfo("How it works", (
            "1. Fill the Entity, Donor, Project, Funds, Management and Firm tabs (* = required).\n"
            "2. Import the Budget (Annexure 2), Receipts and Vouching from Excel, or type rows in.\n"
            "3. Use the Generate menu: it recalculates Statements A, B and C and runs the reconciliation checks.\n"
            "4. Fix failing checks. Drafts can be generated at any time; 'Issue & lock' needs every check to pass.\n"
            "5. Outputs: Annexure A (Excel + PDF), MRL and Report (Word + PDF) next to the project file.\n\n"
            "Double-click a row to edit it. Save regularly: every save is written to the audit trail."))

    def quit_app(self):
        if self.confirm_discard():
            self.destroy()


def main():
    App().mainloop()
