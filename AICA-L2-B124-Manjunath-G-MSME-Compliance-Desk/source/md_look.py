"""MSME Compliance Desk - colours, icons, lists and charts.

You do not need to open this file. Run app.py.
Each colour is a pair: (light look, dark look).
"""
import re
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import customtkinter as ctk
from PIL import Image, ImageDraw

PAGE, CARD, INK, GREY = ("#F3F5F9", "#11161D"), ("#FFFFFF", "#1B2129"), ("#1B2733", "#E8EDF3"), ("#5F6B76", "#9DAAB7")
NAVY, ACCENT, ACCENT_HOT = ("#1F4E78", "#9CC6F2"), ("#1F5FA8", "#2B6CB8"), ("#184C88", "#3A7FD0")
SOFT, SOFT_HOT, LINE = ("#E6ECF3", "#2A333E"), ("#D5DEE8", "#364150"), ("#DDE3EA", "#2E3843")
RED, AMBER, GREEN = ("#B3261E", "#F2867E"), ("#8A5A00", "#E5B04A"), ("#1B6E3C", "#63C88B")
DONE, PICKED = ("#DDF0E3", "#1F3D2C"), ("#CFE0F1", "#274868")
SIDE, SIDE_ON, SIDE_TEXT = ("#14283D", "#0B1016"), ("#25486B", "#1E3A57"), "#DCE6F0"
BLUE, ORANGE, CRITICAL = ("#257DE0", "#338CED"), ("#F47230", "#E76624"), ("#DC3C3D", "#DC3C3D")     # chart colours, checked for colour blindness
FONT = "Segoe UI"


def dark():
    return ctk.get_appearance_mode() == "Dark"


def pick(colour):
    return colour if isinstance(colour, str) else colour[dark()]


def theme():
    """Menus, boxes and switches of the whole app. Called once, before the first window."""
    t = ctk.ThemeManager.theme
    plain = lambda c: list(c)
    for name, new in {
        "CTkOptionMenu": dict(fg_color=plain(SOFT), button_color=plain(SOFT), button_hover_color=plain(SOFT_HOT), text_color=plain(INK), corner_radius=8),
        "CTkComboBox": dict(border_color=plain(LINE), button_color=plain(SOFT), button_hover_color=plain(SOFT_HOT), fg_color=plain(CARD), text_color=plain(INK), corner_radius=8),
        "CTkEntry": dict(border_width=1, border_color=["#C3CCD6", "#3B4653"], fg_color=["#FFFFFF", "#151B22"], text_color=plain(INK), placeholder_text_color=["#6F7B87", "#8492A0"], corner_radius=8),
        "CTkTextbox": dict(fg_color=["#FFFFFF", "#151B22"], text_color=plain(INK), border_color=["#C3CCD6", "#3B4653"], corner_radius=8),
        "DropdownMenu": dict(fg_color=plain(CARD), hover_color=plain(SOFT), text_color=plain(INK)),
        "CTkSegmentedButton": dict(fg_color=plain(SOFT), selected_color=plain(PICKED), selected_hover_color=plain(PICKED), unselected_color=plain(SOFT), unselected_hover_color=plain(SOFT_HOT), text_color=plain(INK), corner_radius=8),
        "CTkCheckBox": dict(fg_color=plain(ACCENT), hover_color=plain(ACCENT_HOT), text_color=plain(INK)),
        "CTkSwitch": dict(progress_color=plain(ACCENT), text_color=plain(INK)),
        "CTkSlider": dict(progress_color=plain(ACCENT), button_color=plain(ACCENT), button_hover_color=plain(ACCENT_HOT), fg_color=plain(SOFT)),
    }.items():
        t.get(name, {}).update(new)


def style(window):
    """Lists are drawn by Windows itself, so their colours are set here. Called again when the look changes."""
    s = ttk.Style(window)
    s.theme_use("clam")
    k = ctk.ScalingTracker.get_window_scaling(window)
    card, ink, soft = pick(CARD), pick(INK), pick(SOFT)
    s.configure("Treeview", rowheight=int(29 * k), font=(FONT, 10), background=card, fieldbackground=card, foreground=ink, borderwidth=0, relief="flat")
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.configure("Treeview.Heading", font=(FONT, 10, "bold"), background=soft, foreground=ink, relief="flat", padding=6, borderwidth=0)
    s.map("Treeview", background=[("selected", pick(PICKED))], foreground=[("selected", ink)])
    s.map("Treeview.Heading", background=[("active", pick(SOFT_HOT))])
    for way in ("Vertical", "Horizontal"):
        s.configure(f"{way}.TScrollbar", background=soft, troughcolor=card, bordercolor=card, lightcolor=soft, darkcolor=soft, arrowcolor=pick(GREY), relief="flat", borderwidth=0)
        s.map(f"{way}.TScrollbar", background=[("disabled", card), ("active", pick(SOFT_HOT))], arrowcolor=[("disabled", card)])


# ------------------------------------------------------------------ icons
_icons = {}


def icon(name, colour=SIDE_TEXT, size=18):
    """Small line drawings, so that they look the same on every computer."""
    key = (name, str(colour), size)
    if key not in _icons:
        both = (colour, colour) if isinstance(colour, str) else colour
        light, night = (_draw(name, c) for c in both)
        _icons[key] = ctk.CTkImage(light, night, (size, size))
    return _icons[key]


def _draw(name, colour):
    im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = 8
    line = lambda *p, close=False: d.line(list(p) + ([p[0]] if close else []), fill=colour, width=w, joint="curve")
    box = lambda *p, r=8: d.rounded_rectangle(p, r, outline=colour, width=w)
    ring = lambda *p: d.ellipse(p, outline=colour, width=w)
    if name == "Home":
        line((10, 48), (48, 14), (86, 48))
        line((22, 42), (22, 84), (74, 84), (74, 42))
    elif name == "Dashboard":
        for p in ((12, 12, 42, 52), (54, 12, 84, 34), (12, 64, 42, 84), (54, 46, 84, 84)):
            box(*p, r=5)
    elif name == "Add files":
        line((48, 62), (48, 14))
        line((28, 34), (48, 14), (68, 34))
        line((14, 62), (14, 84), (82, 84), (82, 62))
    elif name == "Vendors":
        ring(20, 12, 52, 44)
        d.arc((6, 54, 66, 114), 180, 360, fill=colour, width=w)
        d.arc((52, 14, 80, 42), 250, 110, fill=colour, width=w)
        d.arc((48, 56, 92, 112), 285, 360, fill=colour, width=w)
    elif name == "Bills":
        line((20, 10), (76, 10), (76, 86), (62, 76), (48, 86), (34, 76), (20, 86), (20, 10))
        line((34, 32), (62, 32))
        line((34, 52), (62, 52))
    elif name == "Payments":
        box(8, 20, 88, 76)
        line((8, 40), (88, 40))
        line((22, 60), (42, 60))
    elif name == "Problems":
        line((48, 12), (88, 82), (8, 82), (48, 12), (60, 33))
        line((48, 38), (48, 58))
        d.ellipse((43, 65, 53, 75), fill=colour)
    elif name == "Dues":
        box(12, 18, 84, 84)
        line((12, 40), (84, 40))
        line((32, 8), (32, 26))
        line((64, 8), (64, 26))
        line((34, 62), (44, 70), (62, 52))
    elif name == "Tax result":
        box(18, 10, 78, 86)
        line((32, 30), (64, 30))
        for x in (34, 48, 62):
            for y in (50, 68):
                d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=colour)
    elif name == "Reports":
        line((18, 10), (58, 10), (78, 30), (78, 86), (18, 86), (18, 10), (30, 10))
        for x, y in ((34, 56), (48, 44), (62, 62)):
            line((x, 72), (x, y))
    elif name == "Reminders":
        box(8, 20, 88, 76)
        line((12, 26), (48, 54), (84, 26))
    elif name == "Help":
        ring(10, 10, 86, 86)
        d.arc((34, 24, 62, 52), 180, 70, fill=colour, width=w)
        line((48, 50), (48, 60))
        d.ellipse((43, 66, 53, 76), fill=colour)
    elif name == "Back":
        line((40, 22), (14, 48), (40, 74))
        line((14, 48), (84, 48))
    elif name == "Dark":
        d.ellipse((14, 12, 84, 82), fill=colour)
        d.ellipse((36, 2, 98, 64), fill=(0, 0, 0, 0))
    elif name == "Light":
        ring(30, 30, 66, 66)
        for a, b in (((48, 6), (48, 18)), ((48, 78), (48, 90)), ((6, 48), (18, 48)), ((78, 48), (90, 48)), ((18, 18), (26, 26)), ((70, 70), (78, 78)), ((18, 78), (26, 70)), ((70, 26), (78, 18))):
            line(a, b)
    return im


# ------------------------------------------------------------------ small parts
def label(master, text, **kw):
    kw.setdefault("font", (FONT, 13))
    kw.setdefault("text_color", INK)
    return ctk.CTkLabel(master, text=text, **kw)


def button(master, text, command, main=True, width=150, **kw):
    return ctk.CTkButton(master, text=text, command=command, width=width, height=34, font=(FONT, 13), corner_radius=8, fg_color=ACCENT if main else SOFT,
                         hover_color=ACCENT_HOT if main else SOFT_HOT, text_color="white" if main else INK, **kw)


def heading(master, text, sub="", wrap=900):
    box = ctk.CTkFrame(master, fg_color="transparent")
    label(box, text, font=(FONT, 22, "bold"), text_color=NAVY).pack(anchor="w")
    if sub:
        label(box, sub, text_color=GREY, justify="left", wraplength=wrap).pack(anchor="w")
    return box


def card(master, **kw):
    kw.setdefault("corner_radius", 12)
    return ctk.CTkFrame(master, fg_color=CARD, border_width=1, border_color=LINE, **kw)


class Tile(ctk.CTkFrame):
    """A figure that can be clicked. It lights up under the mouse."""

    def __init__(self, master, title, value, colour=INK, command=None, note=""):
        super().__init__(master, fg_color=CARD, border_width=1, border_color=LINE, corner_radius=12)
        self.command, self.on = command, False
        self.title = label(self, title, text_color=GREY, font=(FONT, 12))
        self.title.pack(anchor="w", padx=14, pady=(9, 0))
        self.value = label(self, value, font=(FONT, 19, "bold"), text_color=colour)
        self.value.pack(anchor="w", padx=14, pady=(0, 0 if note else 10))
        if note:
            label(self, note, text_color=GREY, font=(FONT, 11)).pack(anchor="w", padx=14, pady=(0, 8))
        if command:
            for w in (self, *self.winfo_children()):
                w.bind("<Enter>", lambda e: self.configure(border_color=ACCENT))
                w.bind("<Leave>", lambda e: self.configure(border_color=ACCENT if self.on else LINE))
                w.bind("<Button-1>", lambda e: command())
                w.configure(cursor="hand2")

    def light(self, on):
        self.on = on
        self.configure(border_color=ACCENT if on else LINE, border_width=2 if on else 1)


def toast(window, text, colour=GREEN):
    """A short message at the bottom that goes away by itself."""
    old = getattr(window, "_toast", None)
    if old is not None and old.winfo_exists():
        old.destroy()
    box = ctk.CTkFrame(window, fg_color=CARD, border_width=2, border_color=colour, corner_radius=10)
    label(box, text, wraplength=600, justify="left").pack(padx=18, pady=10)
    box.place(relx=.5, rely=.96, anchor="s")
    box.lift()
    window._toast = box
    window.after(4500, lambda: box.winfo_exists() and box.destroy())


def sort_key(x):
    """Dates, amounts and names each sort in their own way."""
    x = str(x).strip()
    if not x:
        return 2, 0, ""
    try:
        return 0, datetime.strptime(x, "%d-%b-%Y").toordinal(), ""
    except ValueError:
        pass
    n = re.fullmatch(r"-?[\d,]*\.?\d+%?", x)
    return (0, float(x.replace(",", "").rstrip("%")), "") if n else (1, 0, x.lower())


class Table(ctk.CTkFrame):
    """A list with scroll bars. Double-click a row to open it. Click a heading to sort."""

    def __init__(self, master, columns, on_open=None, height=12, many=False):
        super().__init__(master, fg_color=CARD, corner_radius=10, border_width=1, border_color=LINE)
        self.columns, self.rows, self.sorted = columns, {}, (None, False)
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings", height=height, selectmode="extended" if many else "browse")
        scale = ctk.ScalingTracker.get_window_scaling(master)
        for name, width, align in columns:
            width = int(width * scale)
            self.tree.heading(name, text=name, anchor=align, command=lambda n=name: self.sort(n))
            self.tree.column(name, width=width, minwidth=50, anchor=align, stretch=align == "w" and width >= 200)
        y = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        x = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=lambda a, b: self._bar(y, a, b), xscrollcommand=lambda a, b: self._bar(x, a, b))
        self.tree.grid(row=0, column=0, sticky="nsew", padx=7, pady=7)
        self.corner = {y: dict(row=0, column=1, sticky="ns", pady=(7, 0), padx=(0, 5)), x: dict(row=1, column=0, sticky="ew", padx=(7, 0), pady=(0, 5))}
        for b, place in self.corner.items():
            b.grid(**place)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        for tag, colour in (("red", RED), ("amber", AMBER), ("green", GREEN), ("grey", GREY)):
            self.tree.tag_configure(tag, foreground=pick(colour))
        self.tree.tag_configure("hot", background=pick(SOFT))
        self.hot = None
        self.tree.bind("<Motion>", self._move)
        self.tree.bind("<Leave>", lambda e: self._move(None))
        if on_open:
            self.tree.bind("<Double-1>", lambda e: self.tree.identify_region(e.x, e.y) == "cell" and self._open(on_open))
            self.tree.bind("<Return>", lambda e: self._open(on_open))

    def _bar(self, bar, a, b):
        """A scroll bar is shown only when there is something to scroll."""
        bar.set(a, b)
        need = float(a) > 0 or float(b) < 1
        if need != bool(bar.winfo_manager()):
            bar.grid(**self.corner[bar]) if need else bar.grid_remove()

    def _move(self, e):
        now = self.tree.identify_row(e.y) if e else ""
        if now != self.hot:
            for i, on in ((self.hot, False), (now, True)):
                if i and self.tree.exists(i):
                    tags = [t for t in self.tree.item(i, "tags") if t != "hot"]
                    self.tree.item(i, tags=tags + ["hot"] if on else tags)
            self.hot = now

    def _open(self, fn):
        if self.selected() is not None:
            fn(self.selected())

    def fill(self, rows):
        """rows = list of (values, record, colour)."""
        self.tree.delete(*self.tree.get_children())
        self.rows, self.hot = {}, None
        for values, record, tag in rows:
            clean = ["" if v is None else str(v).replace("\n", " ") for v in values]
            self.rows[self.tree.insert("", "end", values=clean, tags=(tag,) if tag else ())] = record
        name, down = self.sorted
        if name:
            self.sorted = (None, False)
            self.sort(name, down)

    def sort(self, name, down=None):
        old, was = self.sorted
        down = down if down is not None else (not was if old == name else False)
        at = [c[0] for c in self.columns].index(name)
        rows = [(i, self.tree.item(i, "values")) for i in self.tree.get_children()]
        total = [i for i, v in rows if str(v[0]).strip().lower().startswith("total")]        # a total stays at the bottom
        rows = [(sort_key(v[at]), i) for i, v in rows if i not in total]
        empty = [i for k, i in rows if k[0] == 2]
        rows = sorted([r for r in rows if r[0][0] != 2], key=lambda r: r[0], reverse=down)
        for n, i in enumerate([i for _, i in rows] + empty + total):
            self.tree.move(i, "", n)
        for c in self.columns:
            self.tree.heading(c[0], text=c[0] + ("" if c[0] != name else "  \u25BE" if down else "  \u25B4"))
        self.sorted = (name, down)

    def selected(self):
        chosen = self.tree.selection()
        return self.rows.get(chosen[0]) if chosen else None

    def selected_all(self):
        return [self.rows[i] for i in self.tree.selection()]

    def select_every_row(self):
        self.tree.selection_set(self.tree.get_children())


# ------------------------------------------------------------------ charts
def short(paise):
    """12,34,567 -> 12.3 L. Exact figures are shown when the mouse is on the bar."""
    n = abs(paise) / 100
    s = f"{n / 1e7:.2f}".rstrip("0").rstrip(".") + " Cr" if n >= 1e7 else f"{n / 1e5:.1f}".replace(".0", "") + " L" if n >= 1e5 else f"{n / 1e3:.0f} K" if n >= 1e4 else f"{n:,.0f}"
    return ("-" if paise < 0 else "") + s


def nice(top):
    """A round number just above the highest bar, in paise."""
    if top <= 0:
        return 100
    step = 10 ** (len(str(int(top))) - 1)
    return next(int(step * m) for m in (1, 1.5, 2, 3, 4, 5, 6, 8, 10) if step * m >= top)


class Chart(tk.Canvas):
    """Bars that answer to the mouse: point to see the figure, click to filter.

    rows = [(key, name, [amount, ...], [text for the mouse, ...])]. flat = bars from left to right."""

    def __init__(self, master, rows=(), colours=(BLUE,), on_click=None, flat=False, show=short, empty="Nothing to show", height=170):
        super().__init__(master, highlightthickness=0, bd=0, bg=pick(CARD), height=height)
        self.rows, self.colours, self.on_click, self.flat, self.show, self.empty = list(rows), colours, on_click, flat, show, empty
        self.k = ctk.ScalingTracker.get_window_scaling(master)
        self.chosen, self.hits, self.over = set(), [], None
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self._move)
        self.bind("<Leave>", lambda e: self._point(None, 0, 0))
        self.bind("<Button-1>", self._click)

    def set(self, rows=None, chosen=None):
        if rows is not None:
            self.rows = list(rows)
        if chosen is not None:
            self.chosen = set(chosen)
        self.draw()

    def font(self, size=11, bold=False):
        return (FONT, -int(size * self.k), "bold") if bold else (FONT, -int(size * self.k))

    def _bar(self, x0, y0, x1, y1, colour, end):
        """A bar with a round far end and a flat base."""
        r = min(4 * self.k, abs(x1 - x0) / 2, abs(y1 - y0) / 2)
        if end == "top":
            p = [x0, y1, x0, y0 + r, x0, y0, x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1]
        elif end == "right":
            p = [x0, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0, y1]
        else:
            self.create_rectangle(x0, y0, x1, y1, fill=colour, width=0)
            return
        corners = {2, 5} if end == "top" else {2, 5}
        pts = []
        for i in range(0, len(p), 2):           # doubled points stay sharp, single ones are rounded
            pts += [p[i], p[i + 1]] * (1 if i // 2 in corners else 2)
        self.create_polygon(pts, smooth=True, fill=colour, width=0)

    def _shade(self, colour, key):
        c = pick(colour)
        if not self.chosen or key in self.chosen:
            return c
        a, b = (tuple(int(x[i:i + 2], 16) for i in (1, 3, 5)) for x in (c, pick(CARD)))
        return "#%02x%02x%02x" % tuple(int(p * .35 + q * .65) for p, q in zip(a, b))

    def draw(self):
        self.delete("all")
        self.hits = []
        self.configure(bg=pick(CARD))
        w, h, k = self.winfo_width(), self.winfo_height(), self.k
        if w < 40:
            return
        top = max((sum(r[2]) for r in self.rows), default=0)
        if top <= 0:
            self.create_text(w / 2, h / 2, text=self.empty, fill=pick(GREY), font=self.font(12), width=w - 20)
            return
        (self._flat if self.flat else self._tall)(w, h, k, top)

    def _tall(self, w, h, k, top):
        full, left, base, head = nice(top), int(48 * k), h - int(22 * k), int(20 * k)
        for part in (0, .5, 1):
            y = base - (base - head) * part
            self.create_line(left, y, w - 4, y, fill=pick(LINE))
            self.create_text(left - 6 * k, y, text=self.show(int(full * part)) if part else "0", anchor="e", fill=pick(GREY), font=self.font(10))
        slot = (w - left - 6) / len(self.rows)
        thick = min(24 * k, slot * .62)
        for i, (key, name, amounts, tips) in enumerate(self.rows):
            mid, y = left + slot * (i + .5), base
            last = max((j for j, a in enumerate(amounts) if a > 0), default=None)
            for j, a in enumerate(amounts):
                if a <= 0:
                    continue
                size = max((base - head) * a / full, 2)
                colour = self.colours[j % len(self.colours)] if len(amounts) > 1 else self.colours[min(i, len(self.colours) - 1)]
                self._bar(mid - thick / 2, y - size, mid + thick / 2, y - (2 if j else 0), self._shade(colour, key), "top" if j == last else "")
                y -= size
            self.hits.append((mid - slot / 2, head - 12 * k, mid + slot / 2, h, key, tips))
            if sum(amounts) and len(self.rows) <= 6:
                self.create_text(mid, y - 8 * k, text=self.show(sum(amounts)), fill=pick(INK), font=self.font(11, True))
            self.create_text(mid, base + 11 * k, text=name, fill=pick(INK if key in self.chosen else GREY), font=self.font(10.5, key in self.chosen))

    def _flat(self, w, h, k, top):
        slot = min((h - 6) / max(len(self.rows), 1), 34 * k)
        left, right = w * .36, w - 58 * k
        for i, (key, name, amounts, tips) in enumerate(self.rows):
            mid, a = 4 + slot * (i + .5), sum(amounts)
            text = name
            f = tk.font.Font(font=self.font(11.5, key in self.chosen))
            while f.measure(text) > left - 14 * k and len(text) > 4:
                text = text[:-2].rstrip(" .") + "\u2026"
            self.create_text(4, mid, text=text, anchor="w", fill=pick(INK), font=self.font(11.5, key in self.chosen))
            size = max((right - left) * a / top, 2 if a else 0)
            thick = min(16 * k, slot * .6)
            if a:
                self._bar(left, mid - thick / 2, left + size, mid + thick / 2, self._shade(self.colours[min(i, len(self.colours) - 1)], key), "right")
            self.create_text(left + size + 6 * k, mid, text=self.show(a), anchor="w", fill=pick(INK), font=self.font(11, True))
            self.hits.append((0, mid - slot / 2, w, mid + slot / 2, key, tips))

    def _at(self, x, y):
        return next((t for t in self.hits if t[0] <= x < t[2] and t[1] <= y < t[3]), None)

    def _move(self, e):
        t = self._at(e.x, e.y)
        self.configure(cursor="hand2" if t and self.on_click else "")
        self._point(t, e.x, e.y)

    def _point(self, t, x, y):
        self.delete("tip")
        if not t:
            return
        k = self.k
        i = self.create_text(0, 0, text="\n".join(t[5]), anchor="nw", fill="#FFFFFF", font=self.font(11.5), tags="tip")
        a = self.bbox(i)
        wide, high = a[2] - a[0] + 18 * k, a[3] - a[1] + 12 * k
        px = min(max(x + 12, 2), self.winfo_width() - wide - 2)
        py = y - high - 8 if y - high - 8 > 0 else min(y + 16, self.winfo_height() - high - 2)
        py = max(py, 0)
        self.create_rectangle(px, py, px + wide, py + high, fill="#1B2733" if not dark() else "#3A4654", width=0, tags="tip")
        self.coords(i, px + 9 * k, py + 6 * k)
        self.tag_raise(i)

    def _click(self, e):
        t = self._at(e.x, e.y)
        if t and self.on_click:
            self.on_click(t[4])


def legend(master, items):
    row = ctk.CTkFrame(master, fg_color="transparent")
    for colour, text in items:
        ctk.CTkFrame(row, width=11, height=11, corner_radius=3, fg_color=colour).pack(side="left", padx=(0, 5))
        label(row, text, font=(FONT, 11), text_color=GREY).pack(side="left", padx=(0, 12))
    return row
