"""IDS Refund Desk: Statement 1A preparation, checks and refund computation.
Run:  python ids_refund_checker.py     Needs: customtkinter, openpyxl
All processing is local. Nothing is sent over the network.
"""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

import ids_engine as eng
import certificate as cert
import guide
import stmt1a
import tally_import

# Change these lines to recolour the tool.
SIDE, SIDE_HOVER, SIDE_TEXT, SIDE_ACTIVE = "#3B1F6B", "#57338F", "#CDBDEB", "#F5A623"   # left menu
NAVY, ACCENT, BG, CARD = "#3B1F6B", "#C2571A", "#FFF6E9", "#FFFFFF"                     # pages
MUTED, RED, GREEN, AMBER = "#6B7A8C", "#C0392B", "#1E8449", "#B9770E"
FONT = "Segoe UI"
# reconciliation status: (strong colour for cards, soft colour for rows)
STATUS = {"Matched": ("#1E8449", "#E3F4E8"), "Amount differs": ("#D35400", "#FDEBD6"),
          "Not in GSTR-2B": ("#C0392B", "#FBE0DD"), "Not in books": ("#7D3C98", "#EFE3F6"),
          "2B period differs": ("#2471A3", "#DFEEFA"), "2B: ITC not available": ("#8D6E63", "#F0E6E1"),
          "Not expected in 2B": ("#607080", "#ECEFF3")}
SAMPLE_LEDGER = {("end", "i"): "3000000", ("end", "c"): "1200000", ("end", "s"): "1200000",
                 ("filing", "i"): "2900000", ("filing", "c"): "1175000", ("filing", "s"): "1175000"}

P_KEYS, S_KEYS, B_KEYS = eng.P_KEYS, eng.S_KEYS, eng.B_KEYS
BLOCKED, EFI, AMT, P2 = eng.BL, eng.EFI, eng.AMT, eng.P2


def rupees(x):
    """Indian digit grouping, e.g. 12,34,567.89"""
    sign, x = ("-" if x < 0 else ""), abs(eng.r2(x))
    whole, paise = f"{x:.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ",".join(groups + [tail]) + "." + paise


def font(size=13, weight="normal"):
    return ctk.CTkFont(FONT, size, weight)


def button(parent, label, command, kind="primary", width=150):
    colors = {"primary": (ACCENT, "#9E4512", "white"), "dark": (NAVY, "#57338F", "white"),
              "light": ("#F3E8D7", "#EAD9BF", NAVY), "danger": ("#FBE9E7", "#F5D5D1", RED)}
    fg, hover, tx = colors[kind]
    return ctk.CTkButton(parent, text=label, command=command, fg_color=fg, hover_color=hover,
                         text_color=tx, width=width, height=34, corner_radius=8,
                         font=font(13, "bold"))


def card(parent, **grid):
    frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
    if grid:
        frame.grid(**grid)
    return frame


def table(parent, columns, widths, numeric=()):
    holder = tk.Frame(parent, bg=CARD)
    tree = ttk.Treeview(holder, columns=columns, show="headings", style="Desk.Treeview")
    for col, width in zip(columns, widths):
        side = "e" if col in numeric else "w"
        tree.heading(col, text=col, anchor=side)
        tree.column(col, width=width, minwidth=width, anchor=side, stretch=True)
    ys = ctk.CTkScrollbar(holder, orientation="vertical", command=tree.yview, height=40)
    xs = ctk.CTkScrollbar(holder, orientation="horizontal", command=tree.xview, width=40)
    tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    tree.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    xs.grid(row=1, column=0, sticky="ew")
    holder.rowconfigure(0, weight=1)
    holder.columnconfigure(0, weight=1)
    tree.tag_configure("odd", background="#F7F9FC")
    tree.tag_configure("Excluded", foreground=RED)
    tree.tag_configure("Check", foreground=AMBER)
    for name, (_, soft) in STATUS.items():
        tree.tag_configure(name, background=soft)
    return holder, tree


def fill(tree, rows, tag_col=None):
    tree.delete(*tree.get_children())
    for n, row in enumerate(rows):
        tag = row[tag_col] if tag_col is not None else None
        tags = [tag] if tag in STATUS else (["odd"] if n % 2 else []) + ([tag] if tag else [])
        tree.insert("", "end", iid=str(n), values=row, tags=tags)


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        ctk.set_appearance_mode("light")
        self.title("IDS Refund Desk")
        self.geometry("1280x760")
        self.minsize(1100, 680)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Desk.Treeview", rowheight=27, font=(FONT, 10), background=CARD,
                        fieldbackground=CARD, borderwidth=0)
        style.configure("Desk.Treeview.Heading", font=(FONT, 10, "bold"), background=NAVY,
                        foreground="white", relief="flat", padding=6)
        style.map("Desk.Treeview.Heading", background=[("active", NAVY)])
        style.map("Desk.Treeview", background=[("selected", "#FBE3C4")],
                  foreground=[("selected", NAVY)])

        self.data = {"Purchases": [], "GSTR2B": [], "Sales": [], "about": {}}
        self.result = None
        self.import_notes = []
        self.portal_refund_value = None
        self.gstin = tk.StringVar()
        self.from_p = tk.StringVar(value="112026")
        self.to_p = tk.StringVar(value="112026")

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        side = ctk.CTkFrame(self, fg_color=SIDE, corner_radius=0, width=210)
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)
        side.pack_propagate(False)
        ctk.CTkLabel(side, text="IDS Refund Desk", text_color="white",
                     font=font(19, "bold")).pack(anchor="w", padx=18, pady=(22, 0))
        ctk.CTkLabel(side, text="GST inverted duty structure", text_color=SIDE_TEXT,
                     font=font(11)).pack(anchor="w", padx=18, pady=(0, 22))
        self.pages, self.nav = {}, {}
        for name, builder in (("How to use", self.build_help),
                              ("Dashboard", self.build_dashboard),
                              ("Reconciliation", self.build_recon),
                              ("Inward invoices", self.build_inward),
                              ("Outward invoices", self.build_outward),
                              ("Checks", self.build_checks),
                              ("Statement 1A", self.build_stmt),
                              ("Refund working", self.build_working),
                              ("Portal calculator", self.build_portal),
                              ("CA certificate", self.build_certificate)):
            self.nav[name] = ctk.CTkButton(
                side, text=name, anchor="w", height=40, corner_radius=8, fg_color="transparent",
                hover_color=SIDE_HOVER, font=font(14), command=lambda n=name: self.show(n))
            self.nav[name].pack(fill="x", padx=10, pady=2)
            page = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
            page.grid(row=0, column=1, sticky="nsew", padx=18, pady=14)
            self.pages[name] = page
            builder(page)
        ctk.CTkLabel(side, text="Files stay on this computer", text_color=SIDE_TEXT,
                     font=font(11)).pack(side="bottom", pady=14)
        self.show("How to use")

    def show(self, name):
        for key, btn in self.nav.items():
            on = key == name
            btn.configure(fg_color=SIDE_ACTIVE if on else "transparent",
                          hover_color=SIDE_ACTIVE if on else SIDE_HOVER,
                          text_color="#24103F" if on else "white")
        self.pages[name].tkraise()

    def title_bar(self, page, title, subtitle):
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 10))
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side="left")
        ctk.CTkLabel(left, text=title, text_color=NAVY, font=font(22, "bold")).pack(anchor="w")
        ctk.CTkLabel(left, text=subtitle, text_color=MUTED, font=font(12)).pack(anchor="w")
        return bar

    # ---------------- how to use ----------------
    def build_help(self, page):
        self.title_bar(page, "How to use", "Pick where your data comes from, then follow the steps")
        self.help_tab = ctk.CTkSegmentedButton(
            page, values=list(guide.TOPICS), command=self.show_help, height=36, font=font(13, "bold"),
            fg_color="#F3E8D7", unselected_color="#F3E8D7", unselected_hover_color="#EAD9BF",
            selected_color=NAVY, selected_hover_color=NAVY, text_color="#24103F",
            text_color_disabled="#24103F")
        self.help_tab.pack(fill="x", pady=(0, 8))
        self.help_box = ctk.CTkScrollableFrame(page, fg_color=BG)
        self.help_box.pack(fill="both", expand=True)
        self.show_help(next(iter(guide.TOPICS)))

    def show_help(self, topic):
        self.help_tab.set(topic)
        # the chosen button is dark, so its text must be white
        for value, btn in self.help_tab._buttons_dict.items():
            btn.configure(text_color="white" if value == topic else "#24103F")
        for child in self.help_box.winfo_children():
            child.destroy()
        for n, (title, body) in enumerate(guide.TOPICS[topic], 1):
            box = card(self.help_box)
            box.pack(fill="x", pady=(0, 8))
            box.columnconfigure(1, weight=1)
            ctk.CTkLabel(box, text=str(n), width=30, height=30, corner_radius=15, fg_color=ACCENT,
                         text_color="white", font=font(13, "bold")).grid(
                row=0, column=0, rowspan=2, sticky="n", padx=12, pady=12)
            ctk.CTkLabel(box, text=title, text_color=NAVY, font=font(14, "bold"), anchor="w").grid(
                row=0, column=1, sticky="w", pady=(10, 0))
            ctk.CTkLabel(box, text=body, text_color="#2F2A3A", font=font(13), justify="left",
                         anchor="w", wraplength=760).grid(row=1, column=1, sticky="w", pady=(0, 10))
        self.help_box._parent_canvas.yview_moveto(0)

    # ---------------- dashboard ----------------
    def build_dashboard(self, page):
        bar = self.title_bar(page, "Dashboard", "Load data, run the checks, export Statement 1A")
        button(bar, "Run checks", self.run, "primary").pack(side="right", padx=4)
        button(bar, "Save blank templates", self.save_templates, "light", 170).pack(side="right", padx=4)

        box = card(page)
        box.pack(fill="x")
        for col, (label, var, width) in enumerate((("Applicant GSTIN", self.gstin, 190),
                                                   ("From (mmyyyy)", self.from_p, 100),
                                                   ("To (mmyyyy)", self.to_p, 100))):
            ctk.CTkLabel(box, text=label, text_color=MUTED, font=font(11)).grid(
                row=0, column=col, sticky="w", padx=14, pady=(8, 0))
            ctk.CTkEntry(box, textvariable=var, width=width).grid(
                row=1, column=col, sticky="w", padx=14, pady=(0, 12))

        files = card(page)
        files.pack(fill="x", pady=(12, 0))
        self.file_labels = {}
        for col, (kind, (name, _)) in enumerate(eng.FILES.items()):
            files.columnconfigure(col, weight=1, uniform="f")
            button(files, f"{col + 1}. Open {name}", lambda k=kind: self.open_file(k), "dark", 230).grid(
                row=0, column=col, sticky="w", padx=14, pady=(12, 2))
            self.file_labels[kind] = ctk.CTkLabel(files, text="Not loaded", text_color=MUTED, font=font(12))
            self.file_labels[kind].grid(row=1, column=col, sticky="w", padx=14, pady=(0, 8))
        button(files, "Or import books from Tally", self.import_tally, "primary", 230).grid(
            row=2, column=0, sticky="w", padx=14, pady=(0, 12))
        self.company = tk.StringVar()
        ctk.CTkEntry(files, textvariable=self.company, width=320).grid(
            row=2, column=1, sticky="w", padx=14, pady=(0, 12))
        ctk.CTkLabel(files, text="Tally company name (blank = the active one). GSTR-2B is still opened from Excel.",
                     text_color=MUTED, font=font(11), wraplength=300, justify="left").grid(
            row=2, column=2, sticky="w", padx=14, pady=(0, 12))

        tiles = ctk.CTkFrame(page, fg_color="transparent")
        tiles.pack(fill="x", pady=12)
        self.tiles = {}
        for col, (key, label, color) in enumerate((
                ("refund", "Refund as per formula (Rs.)", ACCENT), ("net", "Net ITC (Rs.)", NAVY),
                ("ready", "Rows ready: inward / outward", GREEN),
                ("excl", "Lines excluded", RED))):
            tiles.columnconfigure(col, weight=1, uniform="t")
            tile = card(tiles, row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
            ctk.CTkFrame(tile, fg_color=color, height=5, corner_radius=3).pack(
                fill="x", padx=14, pady=(12, 6))
            ctk.CTkLabel(tile, text=label, text_color=MUTED, font=font(11)).pack(anchor="w", padx=14)
            self.tiles[key] = ctk.CTkLabel(tile, text="-", text_color=color, font=font(24, "bold"))
            self.tiles[key].pack(anchor="w", padx=14, pady=(0, 12))

        low = ctk.CTkFrame(page, fg_color="transparent")
        low.pack(fill="both", expand=True)
        low.columnconfigure((0, 1), weight=1, uniform="c")
        low.rowconfigure(0, weight=1)
        self.charts = []
        for col, title in enumerate(("Tax on eligible lines by category",
                                     "Tax on excluded lines by reason")):
            panel = card(low, row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
            ctk.CTkLabel(panel, text=title, text_color=NAVY, font=font(14, "bold")).pack(
                anchor="w", padx=14, pady=(10, 0))
            canvas = tk.Canvas(panel, bg=CARD, highlightthickness=0, height=150)
            canvas.pack(fill="both", expand=True, padx=14, pady=10)
            canvas.bind("<Configure>", lambda e: self.draw_charts())
            self.charts.append(canvas)

        foot = ctk.CTkFrame(page, fg_color="transparent")
        foot.pack(fill="x", pady=(10, 0))
        button(foot, "Export Statement 1A rows", lambda: self.export("rows"), "dark", 220).pack(side="left")
        button(foot, "Export working and checks", lambda: self.export("work"), "light", 220).pack(
            side="left", padx=8)
        button(foot, "Save edited data", self.save_data, "light").pack(side="left")

    def chart_data(self):
        if not self.result:
            return [], []
        cats = {c: 0.0 for c in eng.CATEGORIES[:2]}
        for row in self.result["rows"]:
            if row[10] in cats:
                sign = -1 if row[4] == "Credit Note" else 1
                cats[row[10]] += sign * eng.num(row[19])
        reasons = {}
        for x in self.result["log"]:
            if x[3] == "Excluded" and x[0] == "Purchases":
                key = x[4].split(" (")[0]
                reasons[key] = reasons.get(key, 0) + x[5]
        return list(cats.items()), sorted(reasons.items(), key=lambda kv: -kv[1])[:5]

    def draw_charts(self):
        for canvas, items, color in zip(self.charts, self.chart_data(), (ACCENT, "#E07A5F")):
            canvas.delete("all")
            width = canvas.winfo_width()
            if not items:
                canvas.create_text(width / 2, 90, text="Run checks to see this", fill=MUTED,
                                   font=(FONT, 11))
                continue
            top = max(v for _, v in items) or 1
            for n, (label, value) in enumerate(items):
                y = 4 + n * 32
                canvas.create_text(0, y, anchor="nw", text=label[:62], fill=NAVY, font=(FONT, 9))
                length = max(2, (width - 130) * value / top)
                canvas.create_rectangle(0, y + 17, length, y + 26, fill=color, width=0)
                canvas.create_text(length + 8, y + 21, anchor="w", text=rupees(value),
                                   fill=MUTED, font=(FONT, 9))

    # ---------------- invoice entry ----------------
    def build_form(self, page, sheet, keys, spec, columns, widths):
        """spec: (key, label, choices or None). Returns the widgets and the table."""
        box = card(page)
        box.pack(fill="x")
        variables, widgets = {}, {}
        for n, (key, label, choices) in enumerate(spec):
            row, col = divmod(n, 4 if sheet == "Sales" else 5)
            box.columnconfigure(col, weight=1)
            ctk.CTkLabel(box, text=label, text_color=MUTED, font=font(11), height=16).grid(
                row=row * 2, column=col, sticky="w", padx=8, pady=(4, 0))
            var = tk.StringVar(value=choices[0] if choices else "")
            if choices:
                w = ctk.CTkComboBox(box, values=choices, variable=var, state="readonly", height=28)
            else:
                w = ctk.CTkEntry(box, textvariable=var, height=28)
            w.grid(row=row * 2 + 1, column=col, sticky="ew", padx=8)
            variables[key], widgets[key] = var, w
        actions = ctk.CTkFrame(box, fg_color="transparent")
        actions.grid(row=40, column=0, columnspan=5, sticky="ew", padx=8, pady=8)
        note = ctk.CTkLabel(actions, text="", text_color=MUTED, font=font(12))
        holder, tree = table(page, columns, widths, numeric=("Taxable", "IGST", "CGST", "SGST"))
        holder.pack(fill="both", expand=True, pady=(10, 0))
        form = dict(sheet=sheet, keys=keys, vars=variables, widgets=widgets, tree=tree,
                    note=note, edit=None)
        button(actions, "Add as new", lambda: self.save_line(form, False), "primary", 120).pack(side="left")
        button(actions, "Update selected", lambda: self.save_line(form, True), "dark", 140).pack(
            side="left", padx=6)
        button(actions, "Delete selected", lambda: self.delete_line(form), "danger", 140).pack(side="left")
        button(actions, "Clear form", lambda: self.clear_form(form), "light", 110).pack(side="left", padx=6)
        note.pack(side="left", padx=8)
        tree.bind("<<TreeviewSelect>>", lambda e: self.pick_line(form))
        return form

    def build_inward(self, page):
        self.title_bar(page, "Inward invoices",
                       "Fields lock as in the offline utility. Select a row to edit it. Dates: dd-mm-yyyy")
        choices = {"Type of inward supply": eng.INWARD_TYPES, "Document type": eng.DOC_TYPES,
                   "Category": eng.CATEGORIES, BLOCKED: ["No", "Yes", "Partially"],
                   EFI: ["Yes", "No", "Partially"]}
        labels = {BLOCKED: "ITC not available u/s 17(5)?", P2: "GSTR-2B period (mm-yyyy)"}
        spec = [(k, labels.get(k, k), choices.get(k)) for k in P_KEYS if k != "Total tax"]
        self.in_form = self.build_form(
            page, "Purchases", [k for k in P_KEYS if k != "Total tax"], spec,
            ("Row", "Type", "Supplier", "Document", "Date", "Category", "Taxable", "IGST", "CGST",
             "SGST", "17(5)", "Eligible", "Eligible ITC", "2B period"),
            (50, 200, 170, 100, 90, 100, 90, 75, 75, 75, 55, 70, 100, 80))
        def follow(*_):
            answer = {"Yes": "No", "Partially": "Partially"}.get(self.in_form["vars"][BLOCKED].get(), "Yes")
            self.in_form["vars"][EFI].set(answer)

        self.in_form["vars"][BLOCKED].trace_add("write", follow)
        for key in ("Type of inward supply", "Category", BLOCKED, EFI):
            self.in_form["vars"][key].trace_add("write", lambda *a: self.apply_locks())
        self.apply_locks()

    def apply_locks(self):
        v, w = self.in_form["vars"], self.in_form["widgets"]
        kind = v["Type of inward supply"].get()
        locked = eng.locked_fields(kind)
        if v[EFI].get() != "Partially":
            locked.add(AMT)
        if kind in eng.NO_2B_TYPES:
            locked.add(P2)
        for key, widget in w.items():
            if isinstance(widget, ctk.CTkComboBox):
                continue
            off = key in locked
            if off:
                v[key].set("")
            widget.configure(state="disabled" if off else "normal",
                             fg_color="#DDE2E9" if off else "white")
        hint = []
        if kind in eng.GOODS_IMPORTS:
            hint.append("Import of goods: port code required")
        if kind in eng.IGST_ONLY_TYPES:
            hint.append("IGST only")
        if v["Category"].get() == "Input Services":
            hint.append("Input services are eligible if ITC is availed on or after 01-11-2026")
        if v["Category"].get() == "Capital Goods":
            hint.append("Capital goods are not eligible before 01-04-2027")
        self.in_form["note"].configure(text=" | ".join(hint))

    def build_outward(self, page):
        self.title_bar(page, "Outward invoices", "Select a row to edit it. Dates: dd-mm-yyyy")
        choices = {"Outward type": eng.OUTWARD_TYPES, "Document type": eng.DOC_TYPES}
        spec = [(k, k, choices.get(k)) for k in S_KEYS]
        self.out_form = self.build_form(
            page, "Sales", S_KEYS, spec,
            ("Row", "Type", "Document type", "Document", "Date", "HSN", "Taxable", "IGST",
             "CGST", "SGST"), (55, 110, 150, 140, 100, 100, 120, 100, 100, 100))

    def cell(self, rec, key):
        value = rec.get(key)
        if "date" in key.lower() and eng.parse_date(value):
            return eng.parse_date(value).strftime("%d-%m-%Y")
        return eng.text(value)

    def refresh_tables(self):
        for form, keys in ((self.in_form, ["_row", "Type of inward supply", "Supplier name",
                            "Document no", "Document date", "Category", "Taxable value",
                            "IGST", "CGST", "SGST", BLOCKED, EFI, AMT, P2]),
                           (self.out_form, ["_row", "Outward type", "Document type",
                            "Document no", "Document date", "HSN/SAC", "Taxable value",
                            "IGST", "CGST", "SGST"])):
            fill(form["tree"], [[self.cell(r, k) for k in keys] for r in self.data[form["sheet"]]])
            form["edit"] = None

    def pick_line(self, form):
        sel = form["tree"].selection()
        if not sel:
            return
        rec = self.data[form["sheet"]][int(sel[0])]
        form["edit"] = int(sel[0])
        # dropdowns first, so the right boxes are unlocked before they are filled
        order = sorted(form["keys"], key=lambda k: not isinstance(form["widgets"][k], ctk.CTkComboBox))
        for key in order:
            value = self.cell(rec, key)
            if key == BLOCKED and not value:
                value = "No"
            form["vars"][key].set(value)

    def clear_form(self, form):
        form["edit"] = None
        form["tree"].selection_remove(*form["tree"].selection())
        for key, var in form["vars"].items():
            w = form["widgets"][key]
            var.set(w.cget("values")[0] if isinstance(w, ctk.CTkComboBox) else "")

    def save_line(self, form, update):
        sheet = self.data[form["sheet"]]
        if update and form["edit"] is None:
            messagebox.showinfo("Select a row", "Select the row to update first.")
            return
        rec = {k: form["vars"][k].get().strip() for k in form["keys"]}
        if not rec["Document no"] or not rec["Taxable value"]:
            messagebox.showinfo("Missing details", "Enter at least the document number and taxable value.")
            return
        rec["_row"] = sheet[form["edit"]]["_row"] if update else max(
            [r["_row"] for r in sheet], default=1) + 1
        if form["sheet"] == "Purchases":
            parts = [eng.num(rec[k]) for k in ("IGST", "CGST", "SGST", "Cess")]
            total = sum(parts)
            rec["Total tax"] = f"{total:.2f}" if total == total else ""
            if rec[EFI] == "Yes":
                rec[AMT] = rec["Total tax"]
            elif rec[EFI] == "No":
                rec[AMT] = "0"
        if update:
            sheet[form["edit"]] = rec
        else:
            sheet.append(rec)
        row, name = rec["_row"], form["sheet"]
        self.result = None
        self.portal_refund_value = None
        self.refresh_tables()
        self.clear_form(form)
        if eng.gstin_ok(self.gstin.get().strip().upper()) and self.run(quiet=True):
            hits = [x for x in self.result["log"] if x[0] == name and x[1] == row]
            form["note"].configure(
                text=f"Row {row}: {hits[0][3]}: {hits[0][4]}" if hits else f"Row {row} saved and accepted",
                text_color=RED if hits else GREEN)
        else:
            form["note"].configure(text=f"Row {row} saved", text_color=MUTED)

    def delete_line(self, form):
        if form["edit"] is None:
            messagebox.showinfo("Select a row", "Select the row to delete first.")
            return
        if not messagebox.askyesno("Delete", "Delete the selected row?"):
            return
        del self.data[form["sheet"]][form["edit"]]
        self.result = None
        self.portal_refund_value = None
        self.refresh_tables()
        self.clear_form(form)
        self.show_result()

    # ---------------- checks and working ----------------
    def build_checks(self, page):
        bar = self.title_bar(page, "Checks", "Lines left out of the statement, and lines to look at")
        self.filter = tk.StringVar(value="All")
        ctk.CTkSegmentedButton(bar, values=["All", "Excluded", "Check"], variable=self.filter,
                               selected_color=ACCENT, command=lambda v: self.show_log()).pack(side="right")
        holder, self.log_tree = table(page, tuple(eng.LOG_HEAD), (100, 60, 130, 90, 520, 110),
                                      numeric=("Tax amount",))
        holder.pack(fill="both", expand=True)

    def show_log(self):
        log = (self.result["log"] if self.result else []) + self.import_notes
        want = self.filter.get()
        fill(self.log_tree, [x[:5] + [rupees(x[5])] for x in log if want in ("All", x[3])], tag_col=3)

    def build_working(self, page):
        self.title_bar(page, "Refund working", "Rule 89(5) formula and the figures to enter in the offline utility")
        holder, self.work_tree = table(page, ("Particulars", "Amount"), (620, 300), numeric=("Amount",))
        self.work_tree.configure(height=12)
        holder.pack(fill="x")
        ctk.CTkLabel(page, text="Offline utility figures", text_color=NAVY, font=font(15, "bold")).pack(
            anchor="w", pady=(12, 4))
        holder, self.util_tree = table(page, ("Utility row", "IGST", "CGST", "SGST"),
                                       (420, 170, 170, 170), numeric=("IGST", "CGST", "SGST"))
        self.util_tree.configure(height=3)
        holder.pack(fill="x")
        box = card(page)
        box.pack(fill="x", pady=12)
        ctk.CTkLabel(box, text="GSTR-3B reversals (17(5) is picked up from the invoices)",
                     text_color=NAVY, font=font(13, "bold")).grid(row=0, column=0, columnspan=4,
                                                                  sticky="w", padx=12, pady=6)
        self.rev = {}
        for col, name in enumerate(("IGST", "CGST", "SGST")):
            ctk.CTkLabel(box, text=name, text_color=MUTED).grid(row=1, column=col + 1)
        for r, (key, label) in enumerate((("rev", "Rules 38, 42, 43"), ("oth", "Others, Table 4(B)(2)")), 2):
            ctk.CTkLabel(box, text=label).grid(row=r, column=0, sticky="w", padx=12)
            for col, h in enumerate(eng.HEADS):
                self.rev[key, h] = tk.StringVar(value="0")
                ctk.CTkEntry(box, textvariable=self.rev[key, h], width=140).grid(
                    row=r, column=col + 1, padx=8, pady=4)
        button(box, "Recalculate", self.run, "primary", 130).grid(row=2, column=4, rowspan=2, padx=16)

    # ---------------- portal calculator ----------------
    def build_portal(self, outer):
        page = ctk.CTkScrollableFrame(outer, fg_color=BG)
        page.pack(fill="both", expand=True)
        bar = self.title_bar(page, "Portal calculator",
                             "Enter the figures you will feed in RFD-01 to see the refund before filing")
        button(bar, "Fill from my data", self.fill_portal, "dark", 160).pack(side="right")
        self.portal = {}
        top = card(page)
        top.pack(fill="x")
        for col, (key, label) in enumerate((("turnover", "1. Turnover of inverted rated supply"),
                                            ("tax", "2. Tax payable on that supply"),
                                            ("adjusted", "3. Adjusted total turnover"),
                                            ("net", "4. Net input tax credit"))):
            top.columnconfigure(col, weight=1)
            ctk.CTkLabel(top, text=label, text_color=MUTED, font=font(12)).grid(
                row=0, column=col, sticky="w", padx=10, pady=(8, 0))
            self.portal[key] = tk.StringVar()
            ctk.CTkEntry(top, textvariable=self.portal[key], height=34).grid(
                row=1, column=col, sticky="ew", padx=10, pady=(0, 12))
        led = card(page)
        led.pack(fill="x", pady=10)
        ctk.CTkLabel(led, text="Electronic credit ledger balance", text_color=NAVY,
                     font=font(14, "bold")).grid(row=0, column=0, sticky="w", padx=12, pady=8)
        for col, name in enumerate(("IGST", "CGST", "SGST"), 1):
            ctk.CTkLabel(led, text=name, text_color=MUTED).grid(row=0, column=col)
        for r, (key, label) in enumerate((("end", "At the end of the tax period"),
                                          ("filing", "At the time of filing")), 1):
            ctk.CTkLabel(led, text=label).grid(row=r, column=0, sticky="w", padx=12)
            for col, h in enumerate(eng.HEADS, 1):
                self.portal[key, h] = tk.StringVar()
                ctk.CTkEntry(led, textvariable=self.portal[key, h], width=170, height=32).grid(
                    row=r, column=col, padx=8, pady=5)
        act = ctk.CTkFrame(page, fg_color="transparent")
        act.pack(fill="x")
        button(act, "Compute refund", self.compute_portal, "primary", 200).pack(side="left")
        button(act, "Use sample balances", self.sample_ledger, "light", 180).pack(side="left", padx=8)
        self.sample_note = ctk.CTkLabel(act, text="", text_color=RED, font=font(12, "bold"))
        self.sample_note.pack(side="left", padx=8)
        out = card(page)
        out.pack(fill="both", expand=True, pady=10)
        ctk.CTkLabel(out, text="Refund you can claim (Rs.)", text_color=MUTED, font=font(12)).pack(
            anchor="w", padx=16, pady=(12, 0))
        self.portal_total = ctk.CTkLabel(out, text="-", text_color=ACCENT, font=font(36, "bold"))
        self.portal_total.pack(anchor="w", padx=16)
        self.portal_note = ctk.CTkLabel(out, text="", text_color=NAVY, font=font(13), justify="left")
        self.portal_note.pack(anchor="w", padx=16)
        holder, self.portal_tree = table(out, ("Head", "Accumulated (at filing)", "Refund / debit",
                                               "Balance left"), (160, 220, 220, 220),
                                         numeric=("Accumulated (at filing)", "Refund / debit", "Balance left"))
        self.portal_tree.configure(height=3)
        holder.pack(fill="x", padx=16, pady=10)
        steps = card(page)
        steps.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(steps, text="What to do next", text_color=NAVY, font=font(16, "bold")).pack(
            anchor="w", padx=16, pady=(12, 4))
        self.steps_box = ctk.CTkFrame(steps, fg_color="transparent")
        self.steps_box.pack(fill="x", padx=16, pady=(0, 12))
        self.show_steps(None)

    def show_steps(self, res):
        for child in self.steps_box.winfo_children():
            child.destroy()
        if not res:
            steps = [("Start", "Fill the figures and click Compute refund to see the steps.")]
        elif res["refund"] <= 0:
            steps = [("No claim", "These figures give no refund. Check the turnover, Net ITC and ledger "
                                  "balances. Unused credit stays in the ledger.")]
        else:
            steps = [
                ("Before filing", "File GSTR-1 and GSTR-3B that are due, including the claim period. "
                                  "Clear the reconciliation differences. File within two years of the relevant date."),
                ("Statement 1A", "Export the rows, import them into the offline utility, click Validate & "
                                 "Calculate and create the JSON file."),
                ("Open RFD-01", "gst.gov.in > Services > Refunds > Application for Refund > ITC accumulated "
                                "due to Inverted Tax Structure > choose the period > Create."),
                ("Upload", "Upload the Statement 1A JSON, then Validate Statement. Complete the other "
                           "statements and declarations the portal asks for."),
                ("Enter figures", f"Enter turnover, tax payable and adjusted turnover. Compare the portal's "
                                  f"refund with Rs. {rupees(res['refund'])} and check each head."),
                ("Submit", "Choose the bank account, attach documents, Save, Preview, then Submit with DSC "
                           "or EVC. The amount is debited from the credit ledger."),
                ("Note the ARN", "Download the receipt and follow it under Track Application Status."),
                ("Follow up", f"Expect an acknowledgement (RFD-02) or deficiency memo (RFD-03), usually within "
                              f"15 days. A 90% provisional refund (about Rs. {rupees(res['refund'] * 0.9)}) may "
                              f"follow if the claim qualifies. Final order: RFD-06, normally within 60 days."),
                ("If deficient", "Correct the points in RFD-03 and file a fresh application.")]
        self.steps_box.columnconfigure(1, weight=1)
        for n, (title, body) in enumerate(steps):
            ctk.CTkLabel(self.steps_box, text=str(n + 1), width=26, height=26, corner_radius=13,
                         fg_color=ACCENT, text_color="white", font=font(12, "bold")).grid(
                row=n, column=0, sticky="n", pady=4)
            ctk.CTkLabel(self.steps_box, text=f"{title}: {body}", text_color=NAVY, font=font(13),
                         justify="left", anchor="w", wraplength=820).grid(
                row=n, column=1, sticky="w", padx=10, pady=4)

    def sample_ledger(self):
        for key, value in SAMPLE_LEDGER.items():
            self.portal[key].set(value)
        self.sample_note.configure(text="SAMPLE balances. Replace with your credit ledger figures.")
        if self.portal["turnover"].get():
            self.compute_portal()

    def fill_portal(self):
        if not self.result and not self.run():
            return
        w = dict(self.result["working"])
        for key, name in (("turnover", "Turnover of inverted rated supply"),
                          ("tax", "Less: tax payable on inverted supplies"),
                          ("adjusted", "Adjusted total turnover"), ("net", "Net ITC")):
            self.portal[key].set(f"{w[name]:.2f}")
        if not any(self.portal[key].get() for key in SAMPLE_LEDGER):
            self.sample_ledger()

    def compute_portal(self):
        def read(key):
            t = self.portal[key].get().strip()
            x = eng.num(t)
            if not t or x != x or x < 0:
                raise ValueError
            return x
        try:
            res = eng.portal_refund(
                read("turnover"), read("tax"), read("adjusted"), read("net"),
                {h: read(("end", h)) for h in eng.HEADS}, {h: read(("filing", h)) for h in eng.HEADS})
        except ValueError:
            messagebox.showinfo("Check the figures", "Fill every box with a number (0 if nil).")
            return
        self.portal_refund_value = res["refund"]
        self.portal_total.configure(text=rupees(res["refund"]))
        lowest = min((("formula amount", res["formula"]), ("ledger balance at period end", res["at_end"]),
                      ("ledger balance at filing", res["at_filing"])), key=lambda x: x[1])[0]
        self.portal_note.configure(text=(
            f"A. Maximum refund as per Rule 89(5): {rupees(res['formula'])}\n"
            f"B. Ledger balance at end of period: {rupees(res['at_end'])}\n"
            f"C. Ledger balance at time of filing: {rupees(res['at_filing'])}\n"
            f"Limited by the {lowest}. Debit order: IGST first, then CGST and SGST equally."))
        fill(self.portal_tree, [[n, rupees(eng.num(self.portal["filing", h].get())), rupees(res["split"][h]),
                                 rupees(eng.num(self.portal["filing", h].get()) - res["split"][h])]
                                for h, n in zip(eng.HEADS, ("IGST", "CGST", "SGST"))])
        self.show_steps(res)

    # ---------------- reconciliation ----------------
    # ---------------- CA certificate ----------------
    def build_certificate(self, outer):
        page = ctk.CTkScrollableFrame(outer, fg_color=BG)
        page.pack(fill="both", expand=True)
        bar = self.title_bar(page, "CA certificate",
                             "Unjust enrichment certificate in your firm's format (Word)")
        button(bar, "Create certificate", self.make_certificate, "primary", 170).pack(side="right")
        button(bar, "Fill from my data", self.fill_certificate, "dark", 150).pack(side="right", padx=8)
        button(bar, "Demo details", self.demo_certificate, "light", 130).pack(side="right")
        ctk.CTkLabel(page, text=(
            "Rule 89(2)(m): no certificate is required for an inverted duty refund (section 54(8)(b)), "
            "even above Rs. 2,00,000.\nCircular 125/44/2019, Annexure-A still lists it, so use this "
            "when the Proper Officer asks for it."), text_color=RED, font=font(12, "bold"),
            justify="left").pack(anchor="w", padx=4, pady=(0, 8))
        self.cert = {key: tk.StringVar() for key, _ in cert.FIELDS}
        self.cert["designation"].set("Partner")
        labels = dict(cert.FIELDS)
        for title, keys in (("Applicant and refund", ("applicant", "address", "state", "sgst",
                                                      "engagement", "amount")),
                            ("Signing firm", ("firm", "frn", "partner", "designation", "memno",
                                              "place", "date", "udin"))):
            box = card(page)
            box.pack(fill="x", pady=(0, 10))
            box.columnconfigure((0, 1), weight=1, uniform="k")
            ctk.CTkLabel(box, text=title, text_color=NAVY, font=font(14, "bold")).grid(
                row=0, column=0, sticky="w", padx=12, pady=(8, 0))
            for n, key in enumerate(keys):
                row, col = divmod(n, 2)
                ctk.CTkLabel(box, text=labels[key], text_color=MUTED, font=font(11)).grid(
                    row=2 * row + 1, column=col, sticky="w", padx=12)
                ctk.CTkEntry(box, textvariable=self.cert[key]).grid(
                    row=2 * row + 2, column=col, sticky="ew", padx=12, pady=(0, 8))
        box = card(page)
        box.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(box, text="Confirm before creating", text_color=NAVY, font=font(14, "bold")).pack(
            anchor="w", padx=12, pady=(8, 4))
        self.cert_ok = {}
        for key, label in cert.CONFIRM:
            self.cert_ok[key] = tk.BooleanVar(value=False)
            ctk.CTkCheckBox(box, text=label, variable=self.cert_ok[key], font=font(12),
                            fg_color=ACCENT).pack(anchor="w", padx=14, pady=4)
        self.cert_evidence = ctk.CTkLabel(box, text="", text_color=MUTED, font=font(12),
                                          justify="left", wraplength=900)
        self.cert_evidence.pack(anchor="w", padx=14, pady=(6, 4))
        button(box, "Show what the sales data says", self.show_evidence, "light", 230).pack(
            anchor="w", padx=14, pady=(0, 12))

    def show_evidence(self):
        self.cert_evidence.configure(text=cert.evidence(self.data["Sales"], self.from_p.get().strip(),
                                                        self.to_p.get().strip()))

    def fill_certificate(self):
        state = cert.STATE_ACTS.get(self.gstin.get().strip()[:2])
        if state:
            self.cert["state"].set(state[0])
            self.cert["sgst"].set(state[1])
        amount = self.portal_refund_value
        if amount is None:
            messagebox.showinfo(
                "Refund amount", "Press Compute refund on the Portal calculator first. The amount "
                "claimed is the portal figure, which the ledger balance can limit.")
        else:
            self.cert["amount"].set(str(int(amount)))
            if amount <= cert.LIMIT:
                messagebox.showinfo("Below Rs. 2,00,000",
                                    "A self-declaration covers claims up to Rs. 2,00,000.")
        self.show_evidence()

    def demo_certificate(self):
        demo = {"applicant": "Demo Footwear Industries", "state": "Tamil Nadu", "sgst": "TNGST",
                "address": "Plot 1, Demo Industrial Estate, Chennai - 600 000, Tamil Nadu",
                "engagement": "15-12-2026", "firm": "Demo & Associates", "frn": "000000S",
                "partner": "DEMO PARTNER", "designation": "Partner", "memno": "000000",
                "place": "Chennai", "date": "28-12-2026", "udin": ""}
        for key, value in demo.items():
            self.cert[key].set(value)

    def make_certificate(self):
        try:
            mapping = cert.build({k: v.get() for k, v in self.cert.items()},
                                 {k: v.get() for k, v in self.cert_ok.items()},
                                 self.gstin.get(), self.from_p.get().strip(), self.to_p.get().strip())
        except ValueError as e:
            messagebox.showinfo("Certificate not created", str(e))
            return
        path = filedialog.asksaveasfilename(defaultextension=".docx", initialfile="CA Certificate.docx",
                                            filetypes=[("Word", "*.docx")])
        if not path:
            return
        try:
            cert.write(path, mapping)
        except Exception as e:
            messagebox.showerror("Could not save", str(e))
            return
        messagebox.showinfo("Saved", "Certificate saved. Read it in full before signing."
                            + ("" if self.cert["udin"].get().strip() else
                               "\nGenerate the UDIN on the ICAI portal and enter it."))

    # ---------------- Statement 1A ----------------
    def build_stmt(self, page):
        self.title_bar(page, "Statement 1A",
                       "Round to 2 decimals, check as the offline utility does, create the upload JSON")
        self.stmt = None
        box = card(page)
        box.pack(fill="x")
        ctk.CTkLabel(box, text="Step 1. Choose the rows", text_color=NAVY, font=font(13, "bold")).pack(
            side="left", padx=12, pady=10)
        button(box, "Check my loaded data", self.stmt_from_data, "primary", 190).pack(side="left", padx=6)
        button(box, "Open a Statement 1A file", self.stmt_open, "dark", 210).pack(side="left", padx=6)
        box = card(page)
        box.pack(fill="x", pady=8)
        ctk.CTkLabel(box, text="Step 2. Take the output", text_color=NAVY, font=font(13, "bold")).pack(
            side="left", padx=12, pady=10)
        button(box, "Download checked sheet", self.stmt_sheet, "light", 190).pack(side="left", padx=6)
        button(box, "Create JSON", self.stmt_json, "primary", 140).pack(side="left", padx=6)
        button(box, "Compare with utility JSON", self.stmt_compare, "light", 200).pack(
            side="left", padx=6)
        self.stmt_status = ctk.CTkLabel(page, text="Nothing checked yet.", text_color=MUTED,
                                        font=font(13, "bold"), justify="left")
        self.stmt_status.pack(anchor="w", padx=4, pady=(0, 6))
        ctk.CTkLabel(page, text=(
            "Upload: GST portal > RFD-01 inverted duty refund > Statement 1A > Click here to upload > "
            "tick Declaration > Validate Statement.\nThe portal's validation is final. If it rejects "
            "documents, use Download Invalid Document to see why."), text_color=MUTED, font=font(11),
            justify="left").pack(side="bottom", anchor="w", padx=4)
        holder, self.stmt_tree = table(page, ("Row", "Document or column", "Result", "Detail"),
                                       (70, 180, 90, 640))
        holder.pack(fill="both", expand=True, pady=(0, 6))

    def stmt_check(self, rows, reversal, source):
        rows, changes = stmt1a.clean_rows(rows)
        errors = stmt1a.validate(rows, self.gstin.get(), self.from_p.get().strip(),
                                 self.to_p.get().strip(), reversal)
        self.stmt = dict(rows=rows, changes=changes, errors=errors, reversal=reversal,
                         key=(self.gstin.get(), self.from_p.get(), self.to_p.get()))
        shown = [[n or "-", doc, "Error", msg] for n, doc, msg in errors]
        shown += [[n, col, "Rounded", f"{old} changed to {new}"] for n, col, old, new in changes]
        fill(self.stmt_tree, shown[:2000])
        self.stmt_status.configure(
            text=f"{source}: {len(rows)} rows, {len(changes)} values rounded, {len(errors)} errors."
            + ("  Ready to create the JSON." if not errors else "  Fix the errors first."),
            text_color=RED if errors else GREEN)

    def stmt_from_data(self):
        if not self.run():
            return
        res = self.result
        self.stmt_check(res["rows"], stmt1a.reversals(res), "Your loaded data")
        excluded = sum(1 for x in res["log"] if x[3] == "Excluded")
        if excluded:
            self.stmt_status.configure(text=self.stmt_status.cget("text")
                                       + f"\n{excluded} lines were left out earlier; see Checks.")

    def stmt_open(self):
        path = filedialog.askopenfilename(title="Choose the Statement 1A file",
                                          filetypes=[("Statement 1A", "*.xlsb *.xlsx *.xlsm")])
        if not path:
            return
        try:
            head, rows = stmt1a.read_file(path)
        except Exception as e:
            messagebox.showerror("Could not read the file", str(e))
            return
        for var, key in ((self.gstin, "gstin"), (self.from_p, "from"), (self.to_p, "to")):
            value = stmt1a.cell(head.get(key), 0)
            if value:
                var.set(value.zfill(6) if key != "gstin" else value.upper())
        if "reversal" in head:
            reversal = [[stmt1a.cell(v, 0) for v in line] for line in head["reversal"]]
        else:
            typed = [[self.rev[key, h].get() for h in eng.HEADS] for key in ("rev", "oth")]
            reversal = stmt1a.reversals_from_rows(stmt1a.clean_rows(rows)[0], *typed)
            messagebox.showinfo("Reversals", "This file has no reversal rows. Ineligible tax in its "
                                "rows, plus the figures on the Refund working page, is used.")
        self.stmt_check(rows, reversal, path.replace("\\", "/").split("/")[-1])

    def stmt_ready(self, need_clean=True):
        if not self.stmt:
            messagebox.showinfo("Nothing checked", "Do step 1 first.")
        elif self.stmt["key"] != (self.gstin.get(), self.from_p.get(), self.to_p.get()):
            messagebox.showinfo("Check again", "The GSTIN or period changed. Do step 1 again.")
        elif need_clean and self.stmt["errors"]:
            messagebox.showinfo("Errors remain", "Fix the errors listed, then check again.")
        else:
            return True
        return False

    def stmt_sheet(self):
        if not self.stmt_ready(need_clean=False):
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                            initialfile="Statement 1A checked.xlsx")
        if path:
            self.write(path, [("Rows", [eng.ROW_HEAD] + self.stmt["rows"]),
                              ("Errors", [["Row", "Document", "Error"]] + self.stmt["errors"]),
                              ("Rounded", [["Row", "Column", "Was", "Now"]] + self.stmt["changes"]),
                              ("Reversals", [["IGST", "CGST", "SGST", "Cess"]] + self.stmt["reversal"])])

    def stmt_data(self):
        return stmt1a.build_json(self.stmt["rows"], self.gstin.get(), self.from_p.get().strip(),
                                 self.to_p.get().strip(), self.stmt["reversal"])

    def stmt_json(self):
        if not self.stmt_ready():
            return
        name = f"Statement1A_{self.gstin.get().strip().upper()}_{self.to_p.get().strip()}.json"
        path = filedialog.asksaveasfilename(defaultextension=".json", initialfile=name,
                                            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            data = self.stmt_data()
            stmt1a.write_json(path, data)
        except Exception as e:
            messagebox.showerror("Could not save", str(e))
            return
        messagebox.showinfo("JSON created", f"{len(data['stmt01A'])} documents written.")

    def stmt_compare(self):
        if not self.stmt_ready():
            return
        path = filedialog.askopenfilename(title="JSON made by the offline utility",
                                          filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            diff = stmt1a.compare(self.stmt_data(), path)
        except Exception as e:
            messagebox.showerror("Could not compare", str(e))
            return
        fill(self.stmt_tree, [["-", k, "Differs", f"tool: {a}   |   utility: {b}"]
                              for k, a, b in diff[:2000]])
        self.stmt_status.configure(
            text="The two JSON files carry the same data." if not diff
            else f"{len(diff)} differences from the utility's JSON.",
            text_color=GREEN if not diff else RED)

    def build_recon(self, page):
        bar = self.title_bar(page, "Reconciliation", "Purchase books against GSTR-2B, document by document")
        button(bar, "Export reconciliation", self.export_recon, "dark", 190).pack(side="right")
        self.recon_filter = ctk.CTkComboBox(
            bar, state="readonly", width=200, command=lambda v: self.show_recon(),
            values=["All", "Differences only", "Matched", "Not in GSTR-2B", "Not in books",
                    "Amount differs", "2B period differs", "2B: ITC not available",
                    "Not expected in 2B"])
        self.recon_filter.set("Differences only")
        self.recon_filter.pack(side="right", padx=8)
        cards = ctk.CTkFrame(page, fg_color="transparent")
        cards.pack(fill="x")
        self.recon_cards = {}
        for n, (status, (strong, soft)) in enumerate(STATUS.items()):
            row, col = divmod(n, 4)
            cards.columnconfigure(col, weight=1, uniform="r")
            tile = ctk.CTkButton(cards, text=status, height=66, corner_radius=10, fg_color=soft,
                                 hover_color=soft, text_color=strong, border_color=strong,
                                 border_width=0, font=font(12, "bold"), anchor="w",
                                 command=lambda st=status: self.pick_status(st))
            tile.grid(row=row, column=col, sticky="ew", padx=4, pady=4)
            self.recon_cards[status] = tile
        holder, self.recon_tree = table(page, tuple(eng.RECON_HEAD),
                                        (160, 160, 190, 150, 120, 110, 100, 110, 100, 110, 110, 90),
                                        numeric=("Books taxable", "Books tax", "2B taxable", "2B tax",
                                                 "Tax difference"))
        holder.pack(fill="both", expand=True, pady=(10, 0))
        self.recon = []

    def pick_status(self, status):
        self.recon_filter.set("Differences only" if self.recon_filter.get() == status else status)
        self.show_recon()

    def summarise(self):
        out = {}
        for r in self.recon:
            a = out.setdefault(r[0], [0, 0.0, 0.0, 0.0])
            a[0] += 1
            for i, col in enumerate((6, 8, 9), 1):
                a[i] += r[col]
        return [[k] + [v[0]] + [eng.r2(x) for x in v[1:]] for k, v in out.items()]

    def show_recon(self):
        have = self.data["Purchases"] and self.data["GSTR2B"]
        self.recon = eng.reconcile(self.data, self.gstin.get()) if have else []
        totals = {r[0]: r for r in self.summarise()}
        want = self.recon_filter.get()
        for status, tile in self.recon_cards.items():
            _, count, books, twob, _ = totals.get(status, [status, 0, 0.0, 0.0, 0.0])
            amount = twob if status == "Not in books" else books
            tile.configure(text=f"{status}\n{count} documents  |  tax Rs. {rupees(amount)}",
                           border_width=2 if want == status else 0)
        shown = [r for r in self.recon if want == "All" or r[0] == want or
                 want == "Differences only" and r[0] not in ("Matched", "Not expected in 2B")]
        shown.sort(key=lambda r: list(STATUS).index(r[0]) if r[0] != "Matched" else 99)
        fill(self.recon_tree, [r[:5] + [rupees(x) for x in r[5:10]] + r[10:] for r in shown], tag_col=0)

    def export_recon(self):
        if not self.recon:
            messagebox.showinfo("Nothing to export", "Open the Purchase Books and GSTR-2B files first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="Reconciliation.xlsx",
                                            filetypes=[("Excel", "*.xlsx")])
        if path:
            self.write(path, [("Summary", [["Status", "Documents", "Books tax", "2B tax", "Difference"]]
                               + self.summarise()),
                              ("Detail", [eng.RECON_HEAD] + self.recon)],
                       {name: soft for name, (_, soft) in STATUS.items()})

    # ---------------- actions ----------------
    def open_file(self, kind):
        path = filedialog.askopenfilename(title=f"Choose the {eng.FILES[kind][0]} file",
                                          filetypes=[("Excel", "*.xlsx *.xlsm")])
        if not path:
            return
        try:
            rows, about = eng.load_table(path, kind)
        except Exception as e:
            messagebox.showerror("Could not read the file", str(e))
            return
        self.data[kind] = rows
        if kind != "GSTR2B":
            self.import_notes = [x for x in self.import_notes if x[0] not in (kind, "Tally")]
        if about.get("Applicant GSTIN"):
            self.gstin.set(about["Applicant GSTIN"])
        name = path.replace("\\", "/").split("/")[-1]
        what = "documents (portal file)" if about.get("portal") else "lines"
        self.file_labels[kind].configure(text=f"{name}: {len(rows)} {what}", text_color=GREEN)
        self.result = None
        self.portal_refund_value = None
        self.refresh_tables()
        self.show_result()

    def import_tally(self):
        me = self.gstin.get().strip().upper()
        if not eng.gstin_ok(me):
            messagebox.showinfo("Applicant GSTIN needed",
                                "Type the applicant GSTIN first, then import from Tally.")
            return
        month = self.from_p.get().strip()
        if not (len(month) == 6 and month.isdigit() and 1 <= int(month[:2]) <= 12):
            messagebox.showerror("Check the period", "Enter the From period as mmyyyy, e.g. 112026.")
            return
        year = int(month[2:]) - (1 if int(month[:2]) < 4 else 0)
        self.configure(cursor="watch")
        self.update()
        try:
            xml, masters = tally_import.fetch(self.company.get().strip(), f"{year}0401",
                                              f"{year + 1}0331")
            purchases, sales, notes, skipped = tally_import.parse(xml, me, masters)
        except Exception as e:
            messagebox.showerror("Could not import from Tally", str(e))
            return
        finally:
            self.configure(cursor="")
        if not purchases and not sales:
            messagebox.showinfo("Nothing imported",
                                f"No vouchers with GST found for {year}-{(year + 1) % 100:02d}. "
                                f"Vouchers read without GST: {skipped}.")
            return
        self.data["Purchases"], self.data["Sales"] = purchases, sales
        for kind, rows in (("Purchases", purchases), ("Sales", sales)):
            self.file_labels[kind].configure(text=f"From Tally: {len(rows)} lines", text_color=GREEN)
        self.result = None
        self.portal_refund_value = None
        self.import_notes = notes
        self.refresh_tables()
        self.show_result()
        months = sorted({(d.year, d.month) for d in (eng.parse_date(r.get("Document date"))
                                                     for r in purchases + sales) if d})
        span = (f"Documents dated {months[0][1]:02d}-{months[0][0]} to "
                f"{months[-1][1]:02d}-{months[-1][0]}.\n" if months else "")
        chosen = (self.from_p.get().strip(), self.to_p.get().strip())
        first, last = [(int(p[2:]), int(p[:2])) if len(p) == 6 and p.isdigit() else None
                       for p in chosen]
        if months and first and last and not any(first <= m <= last for m in months):
            span += "NONE fall in your From and To period: change it before Run checks.\n"
        messagebox.showinfo("Imported from Tally",
                            f"{len(purchases)} purchase and {len(sales)} sales lines imported.\n"
                            f"Vouchers without GST left out: {skipped}.\n"
                            f"Points to review: {len(notes)} (listed in Checks).\n" + span + "\n"
                            "17(5) is taken as No unless a narration says otherwise. Review it.\n"
                            "Now open the GSTR-2B file and press Run checks.")

    def save_templates(self):
        folder = filedialog.askdirectory(title="Folder for the three blank files")
        if not folder:
            return
        import os
        paths = {k: os.path.join(folder, f"{eng.FILES[k][0]} - blank.xlsx") for k in eng.FILES}
        if any(os.path.exists(p) for p in paths.values()) and not messagebox.askyesno(
                "Replace files?", "Blank files already exist there. Replace them?"):
            return
        try:
            for kind, path in paths.items():
                eng.save_input(path, kind, [], self.gstin.get())
        except Exception as e:
            messagebox.showerror("Could not save", str(e))
            return
        messagebox.showinfo("Saved", "Three blank files saved in " + folder)

    def run(self, quiet=False):
        try:
            def money(var):
                x = eng.num(var.get())
                if x != x:
                    raise ValueError("Reversal boxes must be numbers.")
                return x
            self.result = eng.process(
                self.data, self.gstin.get(), self.from_p.get(), self.to_p.get(),
                {h: money(self.rev["rev", h]) for h in eng.HEADS},
                {h: money(self.rev["oth", h]) for h in eng.HEADS})
        except Exception as e:
            if not quiet:
                messagebox.showerror("Cannot run", str(e))
            return False
        self.show_result()
        return True

    def show_result(self):
        res = self.result
        if res:
            w = dict(res["working"])
            self.tiles["refund"].configure(text=rupees(res["refund"]))
            self.tiles["net"].configure(text=rupees(w["Net ITC"]))
            self.tiles["ready"].configure(text=f"{res['inward']} / {res['outward']}")
            self.tiles["excl"].configure(text=str(sum(1 for x in res["log"] if x[3] == "Excluded")))
            fill(self.work_tree, [[n, rupees(a)] for n, a in res["working"]])
            fill(self.util_tree, [[label] + [rupees(res[key][h]) for h in eng.HEADS] for label, key in (
                ("Row 9: total ITC (the utility computes this)", "total"),
                ("Row 10: rules 38, 42, 43 and 17(5)", "rev38"),
                ("Row 11: other reversals", "rev_other"))])
        else:
            for tile in self.tiles.values():
                tile.configure(text="-")
            fill(self.work_tree, [])
            fill(self.util_tree, [])
        self.show_log()
        self.show_recon()
        self.draw_charts()

    def export(self, kind):
        if not self.result and not self.run():
            return
        res = self.result
        name = "Statement 1A Rows.xlsx" if kind == "rows" else "Refund Working.xlsx"
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=name,
                                            filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        sheets = ([("Rows", [eng.ROW_HEAD] + res["rows"])] if kind == "rows" else
                  [("Working", [["Particulars", "Amount"]] + res["working"]),
                   ("Exceptions", [eng.LOG_HEAD] + res["log"])])
        self.write(path, sheets)

    def save_data(self):
        folder = filedialog.askdirectory(title="Folder for the edited files")
        if not folder:
            return
        import os
        try:
            for kind in eng.FILES:
                path = os.path.join(folder, f"{eng.FILES[kind][0]} - edited.xlsx")
                eng.save_input(path, kind, self.data[kind], self.gstin.get())
        except Exception as e:
            messagebox.showerror("Could not save", f"{e}\nClose the files if they are open in Excel.")
            return
        messagebox.showinfo("Saved", "Saved three files with '- edited' in the name.")

    def write(self, path, sheets, colours=None):
        try:
            eng.save_book(path, sheets, colours)
        except Exception as e:
            messagebox.showerror("Could not save", f"{e}\nClose the file if it is open in Excel.")
            return
        messagebox.showinfo("Saved", path)


if __name__ == "__main__":
    App().mainloop()
