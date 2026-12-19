"""Reusable CustomTkinter widgets: summary cards, sortable tables, FY x quarter matrix."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Iterable, Optional

import customtkinter as ctk

from .. import years
from ..selection import Selection

ACCENT = "#1F4E78"
STATUS_COLORS = {
    "COMPLETED": "#E2EFDA", "FAILED": "#F8CBAD", "MANUAL": "#FFE699", "REQUESTED": "#DDEBF7",
    "AVAILABLE": "#DDEBF7", "DOWNLOADED": "#DDEBF7", "QUEUED": "#F2F2F2", "NO_DATA": "#EDEDED",
}


def style_treeview(root: tk.Misc) -> None:
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure("Treeview", rowheight=26, font=("Segoe UI", 10), background="#FFFFFF",
                 fieldbackground="#FFFFFF", bordercolor="#D9D9D9")
    st.configure("Treeview.Heading", font=("Segoe UI Semibold", 10), background="#E9EEF5",
                 foreground="#1F2D3D", relief="flat")
    st.map("Treeview", background=[("selected", "#BDD7EE")], foreground=[("selected", "#000000")])


class Card(ctk.CTkFrame):
    def __init__(self, master, title: str, color: str = ACCENT, **kw):
        super().__init__(master, corner_radius=10, height=80, fg_color=("#FFFFFF", "#2B2B2B"),
                         border_width=1, border_color=("#E1E5EA", "#3A3A3A"), **kw)
        bar = ctk.CTkFrame(self, width=5, height=10, fg_color=color, corner_radius=3)
        bar.pack(side="left", fill="y", padx=(8, 0), pady=10)
        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(side="left", fill="both", expand=True, padx=10, pady=8)
        self.value = ctk.CTkLabel(inner, text="0", font=ctk.CTkFont(size=26, weight="bold"),
                                  text_color=color, anchor="w")
        self.value.pack(anchor="w")
        ctk.CTkLabel(inner, text=title, font=ctk.CTkFont(size=12), text_color=("#5A6270", "#B0B0B0"),
                     anchor="w").pack(anchor="w")

    def set(self, v) -> None:
        self.value.configure(text=f"{v:,}" if isinstance(v, int) else str(v))


class Table(ctk.CTkFrame):
    """ttk.Treeview with scrollbars, click-to-sort and optional status colouring."""

    def __init__(self, master, columns: list[tuple[str, str, int]], status_key: Optional[str] = None,
                 selectmode: str = "extended", height: int = 12, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.keys = [c[0] for c in columns]
        self.status_key = status_key
        self.tree = ttk.Treeview(self, columns=self.keys, show="headings", selectmode=selectmode, height=height)
        for key, title, width in columns:
            self.tree.heading(key, text=title, command=lambda k=key: self._sort(k))
            self.tree.column(key, width=width, minwidth=40, stretch=True, anchor="w")
        vs = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        for st, color in STATUS_COLORS.items():
            self.tree.tag_configure(st, background=color)
        self._sort_state: dict[str, bool] = {}

    def load(self, rows: Iterable[dict], iid_key: Optional[str] = None) -> None:
        sel = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(rows):
            iid = str(r[iid_key]) if iid_key else str(i)
            raw = {"No data": "NO_DATA", "Requested": "REQUESTED", "Ready": "AVAILABLE",
                   "Downloaded": "DOWNLOADED", "Completed": "COMPLETED", "Failed": "FAILED",
                   "Needs attention": "MANUAL", "Queued": "QUEUED"}
            st = str(r.get(self.status_key)) if self.status_key else ""
            tags = (raw.get(st, st),) if self.status_key else ()
            self.tree.insert("", "end", iid=iid, values=[("" if r.get(k) is None else r.get(k)) for k in self.keys],
                             tags=tags)
        keep = [s for s in sel if self.tree.exists(s)]
        if keep:
            self.tree.selection_set(keep)

    def selected(self) -> list[str]:
        return list(self.tree.selection())

    def bind_double(self, fn: Callable) -> None:
        self.tree.bind("<Double-1>", lambda e: fn())

    def _sort(self, key: str) -> None:
        rev = not self._sort_state.get(key, False)
        self._sort_state[key] = rev
        items = [(self.tree.set(i, key), i) for i in self.tree.get_children("")]

        def k(v):
            s = v[0]
            try:
                return (0, float(str(s).replace(",", "")))
            except ValueError:
                return (1, str(s).lower())

        items.sort(key=k, reverse=rev)
        for idx, (_, iid) in enumerate(items):
            self.tree.move(iid, "", idx)


class YearQuarterMatrix(ctk.CTkFrame):
    """Visual FY x Q1..Q4 checkbox matrix with row / column / all shortcuts."""

    def __init__(self, master, year_list: list[str], on_change: Optional[Callable[[], None]] = None,
                 term_for: Optional[Callable[[str], str]] = None, **kw):
        super().__init__(master, fg_color=("#FFFFFF", "#2B2B2B"), corner_radius=8, **kw)
        self.on_change = on_change
        self.term_for = term_for or (lambda fy: "FY")
        self.vars: dict[tuple[str, str], tk.BooleanVar] = {}
        self._suspend = False
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent", height=230)
        self.body.pack(fill="both", expand=True, padx=4, pady=4)
        self.set_years(year_list)

    def set_years(self, year_list: list[str]) -> None:
        keep = {k: v.get() for k, v in self.vars.items()}
        for w in self.body.winfo_children():
            w.destroy()
        self.vars.clear()
        self.years = list(year_list)
        hdr_font = ctk.CTkFont(weight="bold")
        ctk.CTkLabel(self.body, text="Year", font=hdr_font, width=120, anchor="w").grid(row=0, column=0, padx=4,
                                                                                       pady=(2, 6), sticky="w")
        for j, q in enumerate(years.QUARTERS, start=1):
            ctk.CTkButton(self.body, text=q, width=56, height=24, fg_color=("#E9EEF5", "#3A3A3A"),
                          text_color=("#1F2D3D", "#EEEEEE"), hover_color=("#D6E0EC", "#4A4A4A"),
                          command=lambda qq=q: self.toggle_column(qq)).grid(row=0, column=j, padx=4, pady=(2, 6))
        ctk.CTkLabel(self.body, text="Row", font=hdr_font).grid(row=0, column=5, columnspan=2, padx=4)
        for i, fy in enumerate(self.years, start=1):
            ctk.CTkLabel(self.body, text=f"{self.term_for(fy)} {fy}", width=120, anchor="w").grid(
                row=i, column=0, padx=4, pady=2, sticky="w")
            for j, q in enumerate(years.QUARTERS, start=1):
                v = tk.BooleanVar(value=keep.get((fy, q), False))
                self.vars[(fy, q)] = v
                ctk.CTkCheckBox(self.body, text="", width=56, variable=v, command=self._changed).grid(
                    row=i, column=j, padx=(20, 4), pady=2)
            ctk.CTkButton(self.body, text="All", width=40, height=22,
                          command=lambda f=fy: self.set_row(f, True)).grid(row=i, column=5, padx=2)
            ctk.CTkButton(self.body, text="None", width=46, height=22, fg_color="gray60",
                          command=lambda f=fy: self.set_row(f, False)).grid(row=i, column=6, padx=2)

    def _changed(self) -> None:
        if not self._suspend and self.on_change:
            self.on_change()

    def set_row(self, fy: str, on: bool) -> None:
        self._suspend = True
        for q in years.QUARTERS:
            self.vars[(fy, q)].set(on)
        self._suspend = False
        self._changed()

    def toggle_column(self, q: str) -> None:
        on = not all(self.vars[(fy, q)].get() for fy in self.years)
        self._suspend = True
        for fy in self.years:
            self.vars[(fy, q)].set(on)
        self._suspend = False
        self._changed()

    def set_all(self, on: bool, quarters: Iterable[str] = years.QUARTERS, only_years: Optional[list[str]] = None) -> None:
        self._suspend = True
        for fy in self.years:
            if only_years is not None and fy not in only_years:
                continue
            for q in quarters:
                self.vars[(fy, q)].set(on)
        self._suspend = False
        self._changed()

    def get_matrix(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for (fy, q), v in self.vars.items():
            if v.get():
                out.setdefault(fy, []).append(q)
        return {k: sorted(v) for k, v in out.items()}

    def set_matrix(self, matrix: dict[str, list[str]]) -> None:
        extra = [fy for fy in matrix if fy not in self.years]
        if extra:
            self.set_years(sorted(set(self.years) | set(extra), key=years.parse_year))
        self._suspend = True
        for (fy, q), v in self.vars.items():
            v.set(q in matrix.get(fy, []))
        self._suspend = False


class FormPicker(ctk.CTkFrame):
    def __init__(self, master, on_change: Optional[Callable[[], None]] = None, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.on_change = on_change
        self.v130 = tk.BooleanVar(value=True)
        self.v131 = tk.BooleanVar(value=True)
        self.v133 = tk.BooleanVar(value=True)
        self.vboth = tk.BooleanVar(value=True)
        ctk.CTkLabel(self, text="Forms:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 8))
        ctk.CTkCheckBox(self, text="Form 130 (Salary · old Form 16)", variable=self.v130,
                        command=self._single).pack(side="left", padx=6)
        ctk.CTkCheckBox(self, text="Form 131 (Non-salary · old 16A)", variable=self.v131,
                        command=self._single).pack(side="left", padx=6)
        ctk.CTkCheckBox(self, text="Form 133 (TCS · old 27D)", variable=self.v133,
                        command=self._single).pack(side="left", padx=6)
        ctk.CTkCheckBox(self, text="All", variable=self.vboth, command=self._both).pack(side="left", padx=6)

    def _single(self) -> None:
        self.vboth.set(self.v130.get() and self.v131.get() and self.v133.get())
        if self.on_change:
            self.on_change()

    def _both(self) -> None:
        self.v130.set(self.vboth.get())
        self.v131.set(self.vboth.get())
        self.v133.set(self.vboth.get())
        if self.on_change:
            self.on_change()

    def get(self) -> list[str]:
        return [f for f, v in (("130", self.v130), ("131", self.v131), ("133", self.v133)) if v.get()]

    def set(self, forms: list[str]) -> None:
        self.v130.set("130" in forms)
        self.v131.set("131" in forms)
        self.v133.set("133" in forms)
        self.vboth.set(self.v130.get() and self.v131.get() and self.v133.get())


def selection_from(matrix: YearQuarterMatrix, forms: FormPicker, override: bool = False) -> Selection:
    return Selection(matrix=matrix.get_matrix(), forms=forms.get(), override=override)
