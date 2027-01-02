"""Dashboard drawn on a scrollable canvas: key figures, red flags, charts and audit observations."""
import tkinter as tk
from tkinter import ttk
import core, extras, misbase

NAVY, INK, MUTE, LINE, BG = "#0b2545", "#14213d", "#55627a", "#dbe2ec", "#eef2f8"
PAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
SEV = {"High": "#c62828", "Medium": "#b26a00", "Low": "#546e7a"}
TILES = [("Revenue", "Revenue from operations", "#1d5fb0"), ("Gross profit", "Gross profit", "#0b6e69"),
         ("Net profit", "Net profit", "#1f6b3a"), ("Owners' funds", "Owners' funds", NAVY),
         ("Cash and bank", "Cash and bank balances", "#4d3f99"), ("Trade receivables", "Trade receivables", "#9a5b00"),
         ("Trade payables", "Trade payables", "#9c3d27"), ("Total borrowings", "Total borrowings", "#7b2d55")]

def short(v):
    a = abs(v or 0)
    t = f"{a/1e7:.2f} Cr" if a >= 1e7 else f"{a/1e5:.2f} L" if a >= 1e5 else f"{a:,.0f}"
    return f"({t})" if v < -0.004 else t

class Dashboard(ttk.Frame):
    def __init__(self, master, on_export):
        super().__init__(master)
        top = ttk.Frame(self); top.pack(fill="x", pady=(0, 4))
        ttk.Button(top, text="Export Auditor MIS report (PDF)", command=on_export).pack(side="right")
        self.v_note = tk.StringVar(); ttk.Label(top, textvariable=self.v_note, font=("Segoe UI", 10, "bold")).pack(side="left")
        box = ttk.Frame(self); box.pack(fill="both", expand=True)
        self.c = tk.Canvas(box, background=BG, highlightthickness=0)
        y = ttk.Scrollbar(box, orient="vertical", command=self.c.yview); self.c.configure(yscrollcommand=y.set)
        y.pack(side="right", fill="y"); self.c.pack(side="left", fill="both", expand=True)
        self.d, self.width, self.pending = None, 0, None
        self.c.bind("<Configure>", self._resize)
        self.c.bind_all("<MouseWheel>", self._wheel, add="+")

    def _wheel(self, e):
        if str(e.widget) == str(self.c): self.c.yview_scroll(int(-e.delta / 60) or (-1 if e.delta > 0 else 1), "units")

    def _resize(self, e):
        if abs(e.width - self.width) < 20: return
        self.width = e.width
        if self.pending: self.after_cancel(self.pending)
        self.pending = self.after(120, self.draw)

    def show(self, d):
        self.d = d; self.draw()

    # ---- drawing helpers ----
    def text(self, x, y, s, size=10, bold=False, fill=INK, anchor="nw", width=0):
        i = self.c.create_text(x, y, text=s, anchor=anchor, fill=fill, width=width,
                               font=("Segoe UI", size, "bold" if bold else "normal"))
        return self.c.bbox(i)[3]

    def rect(self, x, y, w, h, fill, outline=""):
        self.c.create_rectangle(x, y, x + w, y + h, fill=fill, outline=outline)

    def card(self, x, y, w, h, title):
        self.rect(x, y, w, h, "white", LINE); self.text(x + 14, y + 10, title, 12, True, NAVY)

    def band(self, y, title):
        self.rect(10, y, self.W - 20, 32, NAVY); self.text(22, y + 16, title, 12, True, "white", "w")
        return y + 42

    def donut(self, x, y, w, title, items):
        self.card(x, y, w, 210, title)
        items = sorted(items, key=lambda i: -i[1])
        if len(items) > 6: items = items[:5] + [("Others", sum(v for _, v in items[5:]))]
        total = sum(v for _, v in items) or 1; start = 90.0
        box = (x + 16, y + 48, x + 156, y + 188)
        for i, (_, v) in enumerate(items):
            ext = min(v / total * 360, 359.9)
            self.c.create_arc(*box, start=start - ext, extent=ext, fill=PAL[i], outline="white", width=2)
            start -= v / total * 360
        self.c.create_oval(x + 50, y + 82, x + 122, y + 154, fill="white", outline="")
        self.text(x + 86, y + 118, short(total), 10, True, anchor="center")
        for i, (n, v) in enumerate(items):
            yy = y + 54 + i * 24
            self.rect(x + 172, yy + 3, 11, 11, PAL[i])
            self.text(x + 190, yy, f"{n}  {v/total*100:.0f}%", 9, width=max(w - 196, 80))

    def waterfall(self, y, steps):
        x, w, h = 10, self.W - 20, 300
        self.card(x, y, w, h, "Profit bridge: how revenue becomes net profit")
        levels, run = [], 0.0
        for i, (n, v) in enumerate(steps):
            if i == len(steps) - 1: levels.append((n, v, 0.0, v, PAL[0]))
            else:
                levels.append((n, v, run, run + v, PAL[0] if i == 0 else PAL[2] if v > 0 else "#e34948")); run += v
        hi = max([0.0] + [max(a, b) for _, _, a, b, _ in levels]); lo = min([0.0] + [min(a, b) for _, _, a, b, _ in levels])
        Y = lambda v: y + 245 - (v - lo) / ((hi - lo) or 1) * 180
        slot = (w - 20) / max(len(levels), 1)
        self.c.create_line(x + 10, Y(0), x + w - 10, Y(0), fill=LINE)
        for i, (n, v, a, b, col) in enumerate(levels):
            cx = x + 10 + i * slot + slot / 2
            top, bot = Y(max(a, b)), Y(min(a, b))
            self.rect(cx - slot * .3, top, slot * .6, max(bot - top, 2), col)
            self.text(cx, top - 4, short(v), 9, True, anchor="s")
            self.text(cx, y + 252, n, 9, anchor="n", width=slot - 4)

    def columns(self, x, y, w, title, items, has_py):
        self.card(x, y, w, 270, title)
        if has_py:
            for j, t in enumerate(("Current year", "Previous year")):
                self.rect(x + 16 + j * 120, y + 40, 11, 11, PAL[j]); self.text(x + 32 + j * 120, y + 37, t, 9, fill=MUTE)
        mx = max([1.0] + [abs(v or 0) for _, a, b in items for v in (a, b)])
        slot, base = (w - 20) / len(items), y + 238
        self.c.create_line(x + 10, base, x + w - 10, base, fill=LINE)
        for i, (n, a, b) in enumerate(items):
            for j, v in enumerate((a, b) if has_py else (a,)):
                bx = x + 10 + i * slot + slot * .12 + j * slot * .39
                bh = abs(v or 0) / mx * 155
                self.rect(bx, base - bh, slot * .36, bh, PAL[j])
                self.text(bx + slot * .18, base - bh - 2, short(v or 0), 8, anchor="s")
            self.text(x + 10 + i * slot + slot / 2, base + 6, n, 9, anchor="n")

    def ranked(self, x, y, w, title, items, colour):
        self.card(x, y, w, 210, title)
        mx = max([1.0] + [v for _, v in items])
        for i, (n, v) in enumerate(items[:5]):
            yy = y + 44 + i * 32
            self.text(x + 14, yy, n[:34], 9)
            self.rect(x + 14, yy + 18, (w - 130) * v / mx, 8, colour)
            self.text(x + w - 14, yy + 14, short(v), 9, True, anchor="ne")
        if not items: self.text(x + 14, y + 48, "No balances.", 10, fill=MUTE)

    # ---- the page ----
    def draw(self):
        self.pending = None
        c = self.c; c.delete("all")
        d = self.d
        if not d or not d["ledgers"]:
            self.v_note.set(""); self.text(20, 20, "Load data from Tally (or import a workbook) to see the dashboard.", 12); return
        try:
            rv, m, py, cfg = extras.review(d)
        except Exception as e:
            self.text(20, 20, f"The dashboard could not be prepared: {e}", 11, width=700); return
        self.W = W = max(c.winfo_width(), 900)
        A = {n: (a or 0, b or 0) for n, a, b in misbase.analysis(m, py)}
        n = rv["count"]
        self.v_note.set(f"Overall: {rv['rating']}    High {n['High']}   Medium {n['Medium']}   Low {n['Low']}")
        y = 10
        tw = (W - 20 - 30) / 4
        for i, (label, key, colour) in enumerate(TILES):
            x = 10 + (i % 4) * (tw + 10); yy = y + (i // 4) * 96
            a, b = A[key]
            self.rect(x, yy, tw, 86, colour)
            self.text(x + 14, yy + 8, label, 10, fill="white")
            self.text(x + 14, yy + 28, "Rs. " + short(a), 18, True, "white")
            if py and b:
                p = (a - b) / abs(b) * 100
                self.text(x + 14, yy + 62, f"{'▲' if p > 0 else '▼'} {abs(p):.1f}% on last year", 9, fill="white")
            else: self.text(x + 14, yy + 62, "No previous year figure", 9, fill="white")
        y += 200
        y = self.band(y, "Red flags")
        flags = [o for o in rv["observations"] if o["sev"] == "High"]
        if not flags: y = self.text(20, y, "No high-rated point arises from the loaded figures.", 10) + 14
        for o in flags:
            top = y
            yy = self.text(28, y + 8, o["title"], 11, True)
            yy = self.text(28, yy + 2, o["finding"], 10, width=W - 60)
            yy = self.text(28, yy + 2, f"{o['role']} · {o['area']} · {o['action']}", 9, fill=MUTE, width=W - 60) + 8
            back = c.create_rectangle(10, top, W - 10, yy, fill="white", outline=LINE)
            c.tag_lower(back); self.rect(10, top, 7, yy - top, SEV["High"]); y = yy + 8
        if rv["highlights"]:
            top = y
            yy = self.text(24, y + 8, "Positive highlights", 11, True)
            for h in rv["highlights"]: yy = self.text(24, yy + 2, "✔  " + h, 10, width=W - 60)
            back = c.create_rectangle(10, top, W - 10, yy + 8, fill="#e9f6ef", outline="#bfe3cd")
            c.tag_lower(back); y = yy + 18
        y = self.band(y, "Performance and position")
        ch = rv["charts"]
        self.waterfall(y, ch["bridge"]); y += 310
        half = (W - 30) / 2
        pick = lambda label, key: (label, A[key][0], A[key][1])
        self.columns(10, y, half, "Performance", [pick("Revenue", "Revenue from operations"), pick("Gross profit", "Gross profit"), pick("Net profit", "Net profit")], bool(py))
        self.columns(20 + half, y, half, "Working capital", [pick("Inventory", "Inventories"), pick("Receivables", "Trade receivables"),
                     pick("Payables", "Trade payables"), pick("Cash", "Cash and bank balances")], bool(py))
        y += 280
        third = (W - 40) / 3
        for i, (title, key) in enumerate((("Expense mix", "expense"), ("Asset composition", "assets"), ("Source of funds", "funding"))):
            self.donut(10 + i * (third + 10), y, third, title, ch[key])
        y += 220
        self.ranked(10, y, third, "Largest receivables", ch["debtors"], PAL[0])
        self.ranked(20 + third, y, third, "Largest payables", ch["creditors"], PAL[1])
        rx = 30 + 2 * third
        self.card(rx, y, third, 300, "Key ratios")
        prev = dict(misbase.ratios(py)) if py else {}
        for i, (name, v) in enumerate(misbase.ratios(m)):
            yy = y + 44 + i * 24
            self.text(rx + 14, yy, name, 9)
            self.text(rx + third - 80, yy, v, 9, True, anchor="ne")
            self.text(rx + third - 12, yy, prev.get(name, ""), 9, fill=MUTE, anchor="ne")
        y += 310
        for role in ("Statutory audit", "Internal audit"):
            rows = [o for o in rv["observations"] if o["role"] == role]
            y = self.band(y, f"{role} observations ({len(rows)})")
            for o in rows:
                top = y
                self.rect(18, y + 10, 70, 22, SEV[o["sev"]]); self.text(53, y + 21, o["sev"], 9, True, "white", "center")
                mid = 100 + (W - 130) * .55
                a = self.text(100, y + 8, f"{o['area']}: {o['title']}", 10, True, width=mid - 110)
                a = self.text(100, a + 2, o["finding"], 10, width=mid - 110)
                b = self.text(mid, y + 8, o["action"], 10, width=W - mid - 22)
                y = max(a, b, y + 34) + 8
                back = c.create_rectangle(10, top, W - 10, y, fill="white", outline=LINE); c.tag_lower(back)
                y += 4
            y += 8
        y = self.text(14, y, "Points are generated from ledger balances by fixed rules. They are to be verified and are not an audit opinion.", 9, fill=MUTE) + 20
        c.configure(scrollregion=(0, 0, W, y))
