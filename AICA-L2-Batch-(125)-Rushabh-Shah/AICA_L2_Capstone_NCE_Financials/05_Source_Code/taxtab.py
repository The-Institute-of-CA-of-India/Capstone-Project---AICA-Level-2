"""Tax Audit tab: key points, Form 3CD clause-wise draft with the auditor's own text, exports."""
import os, traceback
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import taxaudit

class TaxTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=6)
        self.app, self.w, self.cur = app, None, None
        top = ttk.Frame(self); top.pack(fill="x")
        ttk.Label(top, text="Report in Form").pack(side="left")
        self.v_form = tk.StringVar(value="3CB")
        cb = ttk.Combobox(top, textvariable=self.v_form, values=["3CB", "3CA"], width=5, state="readonly"); cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.set_form())
        ttk.Button(top, text="PAN / GSTIN / address...", command=self.edit_info).pack(side="left", padx=4)
        ttk.Button(top, text="Export audit working (Excel)", command=lambda: self.export(".xlsx")).pack(side="right")
        ttk.Button(top, text="Export (PDF)", command=lambda: self.export(".pdf")).pack(side="right", padx=4)
        self.points = tk.Text(self, height=7, wrap="word", relief="solid", borderwidth=1, font=("Segoe UI", 10), padx=8, pady=6)
        self.points.pack(fill="x", pady=6)
        mid = ttk.Frame(self); mid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(mid, columns=("c", "p", "t", "s"), show="headings", selectmode="browse")
        for col, title, width in (("c", "Clause", 80), ("p", "Particulars", 300), ("t", "Reporting detail (draft)", 640), ("s", "Status", 130)):
            self.tree.heading(col, text=title); self.tree.column(col, width=width, anchor="w", stretch=col == "t")
        sb = ttk.Scrollbar(mid, command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("fill", background="#fff2ab")
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        low = ttk.Frame(self); low.pack(fill="x", pady=(6, 0))
        self.edit = tk.Text(low, height=4, wrap="word", font=("Segoe UI", 10), relief="solid", borderwidth=1)
        self.edit.pack(side="left", fill="x", expand=True)
        side = ttk.Frame(low); side.pack(side="left", padx=(6, 0))
        ttk.Button(side, text="Save my text", command=self.save_text).pack(fill="x")
        ttk.Button(side, text="Back to draft", command=lambda: self.save_text(reset=True)).pack(fill="x", pady=4)

    def show(self):
        d = self.app.d
        self.points.configure(state="normal"); self.points.delete("1.0", "end")
        self.tree.delete(*self.tree.get_children()); self.edit.delete("1.0", "end")
        if not d["ledgers"]:
            self.points.insert("end", "Load data from Tally first."); self.points.configure(state="disabled"); return
        self.v_form.set(d.get("tax", {}).get("form", "3CB"))
        try: self.w = w = taxaudit.build(d, self.app.model)
        except Exception as e:
            traceback.print_exc(); self.points.insert("end", f"The tax audit working could not be prepared: {e}"); return
        note = taxaudit.note_for_year(w["fy"])
        if note: self.points.insert("end", note + "\n")
        for i, (title, text, level) in enumerate(w["points"], 1):
            self.points.insert("end", f"{i}. [{level}] {title}: {text}\n")
        self.points.configure(state="disabled")
        for c in w["clauses"]:
            self.tree.insert("", "end", iid=c[0], values=(c[0], c[1], c[2], c[4]), tags=("fill",) if c[4] == taxaudit.FILL else ())
        if self.cur and self.tree.exists(self.cur): self.tree.selection_set(self.cur); self.tree.see(self.cur)

    def pick(self, _=None):
        sel = self.tree.selection()
        if not sel: return
        self.cur = sel[0]
        self.edit.delete("1.0", "end"); self.edit.insert("end", next(c[2] for c in self.w["clauses"] if c[0] == self.cur))

    def save_text(self, reset=False):
        if not self.cur or not self.tree.exists(self.cur): return messagebox.showinfo("Tax audit", "Select a clause first.")
        clauses = self.app.d.setdefault("tax", {}).setdefault("clauses", {})
        if reset: clauses.pop(self.cur, None)
        else: clauses[self.cur] = self.edit.get("1.0", "end").strip()
        self.app.autosave(); self.show()

    def set_form(self):
        self.app.d.setdefault("tax", {})["form"] = self.v_form.get(); self.app.autosave(); self.show()

    def edit_info(self):
        info = self.app.d.setdefault("tax", {}).setdefault("info", {})
        win = tk.Toplevel(self); win.title("Assessee details"); win.transient(self.app); win.grab_set()
        vars_ = {}
        for i, (key, label) in enumerate((("pan", "PAN"), ("gstin", "GSTIN"), ("address", "Address"), ("business", "Nature of business"))):
            ttk.Label(win, text=label).grid(row=i, column=0, sticky="w", padx=8, pady=4)
            vars_[key] = tk.StringVar(value=info.get(key, ""))
            ttk.Entry(win, textvariable=vars_[key], width=60).grid(row=i, column=1, padx=8, pady=4)
        def ok():
            info.update({k: v.get().strip() for k, v in vars_.items()}); win.destroy(); self.app.autosave(); self.show()
        ttk.Button(win, text="Save", command=ok).grid(row=5, column=1, sticky="e", padx=8, pady=8)

    def export(self, ext):
        a = self.app
        if not a.d["ledgers"]: return messagebox.showinfo("Tax audit", "Load data first.")
        a.rebuild()
        p = filedialog.asksaveasfilename(defaultextension=ext, filetypes=[("Excel workbook" if ext == ".xlsx" else "PDF", "*" + ext)],
                                         initialfile=a.default_name(ext).replace("Financial Statements", "Tax Audit Working"))
        if not p: return
        if p in a.auto_files.values(): return messagebox.showerror("Tax audit", "Choose a different file name from the statements.")
        try: (taxaudit.export_excel if ext == ".xlsx" else taxaudit.export_pdf)(taxaudit.build(a.d, a.model), p)
        except PermissionError: return messagebox.showerror("Tax audit", "That file is open in another program. Close it and export again.")
        except Exception as e:
            traceback.print_exc(); return messagebox.showerror("Tax audit", f"Export failed: {e}")
        a.status.set(f"Saved {p}")
        if messagebox.askyesno("Tax audit", "Saved. Open it now?"):
            try: os.startfile(p)
            except Exception: pass
