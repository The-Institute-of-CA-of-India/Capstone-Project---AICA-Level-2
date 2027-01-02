"""Builds the statements once; the screen, Excel and PDF all render this same model."""
import re
import engine, extras, ageing
from engine import CLASSES

class C:
    """A cell: computed value + optional Excel formula made of strings and other cells."""
    def __init__(self, v=None, f=None, fmt="num"):
        self.v, self.f, self.fmt, self.addr, self.sheet = v, f, fmt, None, None

    def formula(self, here):
        out = "="
        for p in self.f:
            if isinstance(p, tuple):                      # contiguous range
                a, b = p
                pre = "" if a.sheet == here else f"'{a.sheet}'!"
                out += f"{pre}{a.addr}:{b.addr}"
            elif isinstance(p, C) and p.addr is None:      # not placed on a sheet: inline it
                out += "(" + p.formula(here)[1:] + ")" if p.f else repr(float(p.v))
            elif isinstance(p, C):
                out += p.addr if p.sheet == here else f"'{p.sheet}'!{p.addr}"
            else: out += p
        return out

def T(s): return C(s, fmt="text")
def ref(c): return C(c.v, [c])
def neg(c): return C(-c.v, ["-", c])
def total(cells):
    cells = [c for c in cells if c is not None]
    if not cells: return C(0.0)
    if len(cells) > 1 and all(c.addr for c in cells):
        a = cells[0]
        col, first = a.addr[0], int(a.addr[1:])
        if all(c.sheet == a.sheet and c.addr == f"{col}{first+i}" for i, c in enumerate(cells)):
            return C(sum(c.v for c in cells), ["SUM(", (a, cells[-1]), ")"])
    f = ["SUM("]
    for i, c in enumerate(cells):
        if i: f.append(",")
        f.append(c)
    if len(cells) > 200:   # Excel limits SUM arguments
        return C(sum(c.v for c in cells), sum([["+", c] for c in cells], [])[1:])
    return C(sum(c.v for c in cells), f + [")"])
def calc(*parts):
    """calc(a, '+', b, '-', c)"""
    v = eval("".join(f"({p.v!r})" if isinstance(p, C) else p for p in parts)) if parts else 0
    return C(v, list(parts))

class Sheet:
    def __init__(self, name, widths, title="", sub="", landscape=False, pdf=True):
        self.name, self.widths, self.landscape, self.pdf = name, widths, landscape, pdf
        self.rows, self.header_row, self.sign = [], None, False
        self.flags = set()          # row numbers highlighted as reverse balances
        if title:
            self.row([T(title)], "title"); self.row([T(sub)], "subtitle")

    def row(self, cells, style="item"):
        r = len(self.rows) + 1
        for i, c in enumerate(cells):
            if isinstance(c, C):
                c.addr, c.sheet = f"{chr(65+i)}{r}", self.name
        self.rows.append((style, cells))
        return cells

    def blank(self): self.row([], "blank")

def fdate(y): return f"31 March {y}"

def build(d):
    fy = d["fy_start"]
    cyl, pyl = fdate(fy + 1), fdate(fy)
    entity = d["entity"] or d["company"] or "Entity"
    checks = []
    trading = d["nature"] == "Trading"

    # ---------------- Data sheet ----------------
    data = Sheet("Data", [46, 24, 16, 16, 16, 28, 16], entity, "Ledger balances (Debit +, Credit -). Source of every formula.", pdf=False)
    stock = engine.stock_values(d)
    data.row([T("Stock value"), T(""), T(""), T(cyl), T(pyl)], "head")
    so = data.row([T("Opening stock"), T(""), T(""), C(stock["open"]), C(stock["py_open"])])
    sc = data.row([T("Closing stock"), T(""), T(""), C(stock["close"]), C(stock["py_close"])])
    data.blank()
    data.row([T("Ledger"), T("Tally group"), T("Opening " + cyl[-4:]), T(cyl), T(pyl), T("Classification"), T("Opening " + pyl[-4:])], "head")
    data.header_row = len(data.rows)
    cells, unmapped, items = {}, [], {k: [] for k in CLASSES}
    tb = [0.0, 0.0]
    for name in sorted(d["ledgers"], key=str.lower):
        L = d["ledgers"][name]
        cy, py, op = (round(x, 2) for x in (L["cy"], d["py"].get(name, 0.0), L.get("open", 0.0)))
        if not (cy or py or op): continue
        cls = engine.classify(d, name)
        row = data.row([T(name), T(L.get("group", "")), C(op), C(cy), C(py), T(cls or "** NOT MAPPED **"), C(round(d.get("py_open", {}).get(name, 0.0), 2))])
        cells[name] = row
        if cls == "Inventories":       # value comes from the stock figures above
            continue
        tb[0] += cy; tb[1] += py
        if not cls:
            unmapped.append(name); continue
        items[cls].append(name)
    if unmapped:
        checks.append(("ERROR", f"{len(unmapped)} ledger(s) not mapped: " + ", ".join(unmapped[:8])))

    # ---------------- where each balance is presented ----------------
    # entry: (label, ledger, sign, clip) ; clip=True -> MAX(0, sign*balance)
    pres = {k: [] for k in CLASSES}
    flip = {"Trade Receivables": ("Other Current Liabilities", "Advances from customers: "),
            "Trade Payables": ("Loans & Advances", "Advances to suppliers: "),
            "Cash & Bank": ("Short-term Borrowings", "Overdrawn balance: "),
            "Short-term Borrowings": ("Cash & Bank", "Debit balance: "),
            "Other Current Liabilities": ("Other Current Assets", "Debit balance: "),
            "Short-term Provisions": ("Other Current Assets", "Debit balance: ")}
    regrouped = []
    for cls, names in items.items():
        sign = -1 if CLASSES[cls][0] in "LI" else 1
        for n in names:
            if engine.is_suspense(d, n):           # each year goes by its own balance side
                dr = (d["ledgers"][n]["cy"], d["py"].get(n, 0.0))
                if max(dr) > 0.004: pres["Trade Receivables"].append((n, n, 1, True))
                if min(dr) < -0.004: pres["Trade Payables"].append((n, n, -1, True))
                continue
            vals = (sign * d["ledgers"][n]["cy"], sign * d["py"].get(n, 0.0))
            if d["regroup"] and cls in flip and min(vals) < -0.004:
                other, prefix = flip[cls]
                if max(vals) > 0.004: pres[cls].append((n, n, sign, True))
                pres[other].append((prefix + n, n, -sign, True))
                regrouped.append(n)
            else:
                pres[cls].append((n, n, sign, False))
    if regrouped:
        checks.append(("INFO", f"{len(regrouped)} opposite-side balance(s) shown under the other side (debtors in credit, creditors in debit etc.): "
                       + ", ".join(regrouped[:6]) + ("..." if len(regrouped) > 6 else "")))

    raw = {k: list(v) for k, v in pres.items()}       # ledger-wise, before clubbing and merging
    ADV_C, ADV_S = "Advances from customers: ", "Advances to suppliers: "

    # ---------------- balances opposite to their normal nature ----------------
    reverse = {}                                      # ledger -> (expected side, reverse now, reverse last year)
    for n, row in cells.items():
        cls = engine.classify(d, n)
        low = n.lower()
        if not cls or cls in ("Reserves and Surplus", "Deferred Tax Liability", "Deferred Tax Asset", "Inventories"): continue
        if extras.is_pl(n) or "drawing" in low or engine.is_suspense(d, n): continue
        side = CLASSES[cls][0]
        if cls == "Other Current Liabilities" and re.search(r"input|\bitc\b|credit ledger|receivable|refund", low): continue
        if side in "IE" and re.search(r"return|discount|round|rebate|reversal|closing|difference", low): continue
        want = -1 if side in "LI" else 1
        now, last = want * row[3].v < -0.004, want * row[4].v < -0.004
        if now or last: reverse[n] = ("Credit" if want < 0 else "Debit", now, last)

    def amount(entry, yr):
        if len(entry) > 4: return ref(entry[4][yr])          # clubbed line: subtotal on the Clubbed Ledgers sheet
        label, n, sign, clip = entry
        src = cells[n][3 + yr]
        v = sign * src.v
        s = [src] if sign > 0 else ["-", src]
        return C(max(0.0, v), ["MAX(0,"] + s + [")"]) if clip else C(v, s)

    # ---------------- Clubbing of ledgers ----------------
    clubs = d.get("clubs", {})
    club_sheet = Sheet("Clubbed Ledgers", [62, 18, 18], entity, f"Details of ledgers clubbed in the statements - year ended {cyl}")
    club_sheet.row([T("Shown as / ledger clubbed in it"), T(cyl), T(pyl)], "head")
    club_sheet.header_row = len(club_sheet.rows)
    msme_set = set(d["msme"])
    def cash_ledger(n):
        L = d["ledgers"][n]
        return any("CASH" in g.upper() for g in L.get("chain", [L.get("group", "")])[:1]) or n.strip().lower() == "cash"
    for cls in list(pres):
        if cls in extras.NO_CLUB: continue
        buckets, order = {}, []
        for e in pres[cls]:
            if e[1] not in clubs: order.append(("one", e)); continue
            key = (e[0][:len(e[0]) - len(e[1])], clubs[e[1]], cls == "Trade Payables" and e[1] in msme_set,
                   cls == "Cash & Bank" and cash_ledger(e[1]))
            if key not in buckets: buckets[key] = []; order.append(("club", key))
            buckets[key].append(e)
        out = []
        for kind, x in order:
            if kind == "one": out.append(x); continue
            members = buckets[x]
            label = x[0] + x[1]
            club_sheet.blank(); club_sheet.row([T(f"{CLASSES[cls][1]}: {label}")], "note")
            rows = [club_sheet.row([T(e[1]), amount(e, 0), amount(e, 1)]) for e in members]
            t = club_sheet.row([T("Total"), total([r[1] for r in rows]), total([r[2] for r in rows])], "total")
            out.append((label, members[0][1], members[0][2], False, (t[1], t[2])))
        pres[cls] = out

    # ---------------- Fixed asset schedule ----------------
    ppe = Sheet("PPE Schedule", [34, 14, 13, 13, 13, 14, 14], entity,
                f"Property, Plant and Equipment - for the year ended {cyl}", landscape=True)
    ppe.row([T("Asset"), T(f"Opening WDV 1 April {fy}"), T("Additions"), T("Deductions"), T("Depreciation"),
             T(f"WDV {cyl}"), T(f"WDV {pyl}")], "head")
    ppe.header_row = len(ppe.rows)
    ppe_rows, dep_sched = [], 0.0
    for cls in ("Property Plant & Equipment", "Intangible Assets"):
        for e in pres[cls]:
            n = e[1]
            op, close = cells[n][2], cells[n][3]
            dep = engine.depreciation(d, n)[0]
            move = close.v - op.v + dep
            dp = C(dep)
            add = C(max(0.0, move))
            ded = C(max(0.0, -move))
            add.f = ["MAX(0,", close, "-", op, "+", dp, ")"]
            ded.f = ["MAX(0,", op, "-", dp, "-", close, ")"]
            r = ppe.row([T(n), ref(op), add, ded, dp, ref(close), ref(cells[n][4])])
            ppe_rows.append(r); dep_sched += dep
    ppe_tot = [T("Total")] + [total([r[i] for r in ppe_rows]) for i in range(1, 7)]
    ppe.row(ppe_tot, "grand")
    ppe.blank()
    ppe.row([T("Additions/Deductions are derived from the movement in each ledger after its depreciation (as booked in Tally, otherwise as entered).")], "text")

    charged = sum(d["ledgers"][n]["cy"] for n in d["ledgers"] if re.search(r"deprec|amorti[sz]", n, re.I)
                  and d["ledgers"][n]["cy"] > 0 and engine.classify(d, n) not in ("Property Plant & Equipment", "Intangible Assets"))
    if ppe_rows and abs(charged - dep_sched) > 1:
        checks.append(("WARN", f"Depreciation in the PPE Schedule ({dep_sched:,.2f}) differs from depreciation charged in the books ({charged:,.2f}). "
                               "Press Refresh from Tally, or check the Fixed Assets tab: enter the amount, not the rate."))

    # ---------------- Annexure: ledger-wise / party-wise ----------------
    an = Sheet("Annexure", [62, 18, 18], entity, f"Annexure to the Notes - ledger-wise and party-wise details as at {cyl}")
    an.row([T("Ledger / party"), T(cyl), T(pyl)], "head")
    an.header_row = len(an.rows)
    msme = set(d["msme"])
    party, annex_no = {}, [0]

    def annex(key, label, entries, strip=""):
        if not entries: return
        annex_no[0] += 1
        an.blank(); an.row([T(f"Annexure {annex_no[0]}: {label}")], "note")
        rows = []
        for e in entries:
            name = e[0][len(strip):] if strip and e[0].startswith(strip) else e[0]
            rows.append(an.row([T(name), amount(e, 0), amount(e, 1)]))
            if any(reverse.get(e[1], ("", False, False))[1:]): an.flags.add(len(an.rows))
        t = an.row([T("Total"), total([r[1] for r in rows]), total([r[2] for r in rows])], "total")
        party[key] = t[1:]

    def revenue_kind(e):
        low = (e[1] + " " + d["ledgers"][e[1]].get("group", "")).lower()
        if re.search(r"service|labour|job ?work|making charge|commission|consult|professional|\bfees?\b|repair", low): return "ser"
        if re.search(r"scrap|incentive|drawback|duty credit|other operating", low): return "oop"
        return "sal"

    SALES = (("sal", "Sale of products"), ("ser", "Sale of services"), ("oop", "Other operating revenues"))
    for key, label in SALES:
        annex(key, label, [e for e in raw["Revenue from Operations"] if revenue_kind(e) == key])
    annex("pur", "Purchases", raw["Purchases"])
    annex("rec", "Trade receivables", pres["Trade Receivables"])
    annex("msme", "Trade payables - micro and small enterprises", [e for e in pres["Trade Payables"] if e[1] in msme])
    annex("oth", "Trade payables - others", [e for e in pres["Trade Payables"] if e[1] not in msme])
    # ---------------- Ageing of trade receivables and payables ----------------
    age_sheet = None
    if "party" in d.get("scan", {}):
        groups = [("Trade receivables", pres["Trade Receivables"]),
                  ("Trade payables - micro and small enterprises", [e for e in pres["Trade Payables"] if e[1] in msme]),
                  ("Trade payables - others", [e for e in pres["Trade Payables"] if e[1] not in msme])]
        groups = [(label, [(e, ageing.age(d, e[1])) for e in es]) for label, es in groups if es]
        unexplained = [e[1] for _, es in groups for e, (_, rest) in es if rest]
        cols = ageing.BUCKETS + (["Not aged"] if unexplained else [])
        age_sheet = Sheet("Ageing", [40] + [16] * (len(cols) + 1), entity, f"Ageing of trade receivables and payables as at {cyl}", landscape=True)
        age_sheet.row([T("Party")] + [T(c) for c in cols] + [T("Total")], "head")
        age_sheet.header_row = len(age_sheet.rows)
        for label, es in groups:
            if not es: continue
            age_sheet.blank(); age_sheet.row([T(label)], "note")
            rows = []
            for e, (vals, rest) in es:
                cells_ = [C(v) for v in vals + ([rest] if unexplained else [])]
                rows.append(age_sheet.row([T(e[0])] + cells_ + [total(cells_)]))
            age_sheet.row([T("Total")] + [total([r[i] for r in rows]) for i in range(1, len(cols) + 2)], "total")
        age_sheet.blank()
        age_sheet.row([T("Age is counted from the voucher date, not the due date. Receipts and payments are set off against the oldest "
                         "bills first. Balances brought forward and still unpaid are shown under 1 year or more.")], "text")
        if unexplained:
            checks.append(("WARN", f"Ageing: vouchers do not explain the balance of {len(unexplained)} party ledger(s). Press Refresh from Tally."))
        if not groups: age_sheet = None
    elif pres["Trade Receivables"] or pres["Trade Payables"]:
        checks.append(("INFO", "Ageing not prepared: it needs Tally vouchers. Press Refresh from Tally."))

    def is_adv(e, prefix, words):
        grp = d["ledgers"][e[1]].get("group", "").lower()
        return e[0].startswith(prefix) or ("advance" in grp and any(w in grp for w in words))
    adv_c = [e for e in raw["Other Current Liabilities"] if is_adv(e, ADV_C, ("customer", "debtor", "received"))]
    adv_s = [e for e in raw["Loans & Advances"] if is_adv(e, ADV_S, ("supplier", "creditor", "vendor"))]
    annex("advc", "Advances from customers", adv_c, ADV_C)
    annex("advs", "Advances to suppliers", adv_s, ADV_S)
    merged = {"Other Current Liabilities": ("advc", "Advances from customers", {e[1] for e in adv_c}),
              "Loans & Advances": ("advs", "Advances to suppliers", {e[1] for e in adv_s})}

    def from_annex(key):
        return [ref(c) for c in party[key]] if key in party else [C(0.0), C(0.0)]

    # ---------------- Notes ----------------
    notes = Sheet("Notes", [62, 18, 18], entity, f"Notes forming part of the financial statements for the year ended {cyl}")
    notes.row([T("Particulars"), T(cyl), T(pyl)], "head")
    notes.header_row = len(notes.rows)
    note_no = [0]
    refs = {}      # key -> (note no, cy cell, py cell)

    def head(title):
        note_no[0] += 1
        notes.blank()
        notes.row([T(f"Note {note_no[0]}: {title}")], "note")
        return note_no[0]

    def para(text):
        for line in text.splitlines():
            if line.strip(): notes.row([T(line.strip())], "text")

    head("Entity information")
    para(f"{entity} is a {d['constitution'].lower()}.")
    head("Significant accounting policies")
    para(d["policies"] or engine.POLICY_DEFAULT)

    def finish(key, no, lines):
        t = notes.row([T("Total"), total([l[1] for l in lines]), total([l[2] for l in lines])], "total")
        refs[key] = (no, t[1], t[2])

    def simple(cls, subtotals=None):
        es = pres[cls]
        if not es: return
        adv = merged.get(cls)
        if adv: es = [e for e in es if e[1] not in adv[2]]
        no = head(CLASSES[cls][1])
        lines = []
        if subtotals:
            for sub, test in subtotals:
                grp = [e for e in es if test(e)]
                if not grp: continue
                notes.row([T(sub)], "section")
                for e in grp:
                    lines.append(notes.row([T("   " + e[0]), amount(e, 0), amount(e, 1)]))
        else:
            for e in es:
                lines.append(notes.row([T(e[0]), amount(e, 0), amount(e, 1)]))
        if adv and adv[0] in party:
            lines.append(notes.row([T(adv[1] + " (party-wise details in Annexure)")] + from_annex(adv[0])))
        finish(cls, no, lines)

    # capital schedule is filled after profit is known; reserve its note number here
    cap_no = head("Owners' Capital Account") if items["Owners Capital"] else None
    cap_at = len(notes.rows)

    BS_ORDER = ["Reserves and Surplus", "Long-term Borrowings", "Deferred Tax Liability", "Other Long-term Liabilities",
                "Long-term Provisions", "Short-term Borrowings"]
    for k in BS_ORDER: simple(k)

    if pres["Trade Payables"]:
        no = head("Trade Payables")
        lines = [notes.row([T("Total outstanding dues of micro and small enterprises")] + from_annex("msme")),
                 notes.row([T("Total outstanding dues of creditors other than micro and small enterprises")] + from_annex("oth"))]
        finish("Trade Payables", no, lines)
        para("Party-wise details are given in the Annexure. MSME status is as identified from information available with the entity.")

    for k in ["Other Current Liabilities", "Short-term Provisions"]: simple(k)

    for cls in ("Property Plant & Equipment", "Intangible Assets"):
        if pres[cls]:
            no = head(CLASSES[cls][1])
            lines = [notes.row([T(e[0]), amount(e, 0), amount(e, 1)]) for e in pres[cls]]
            finish(cls, no, lines)
            para("Refer the PPE Schedule for the movement during the year.")

    for k in ["Capital Work-in-Progress", "Investment", "Deferred Tax Asset", "Long-term Loans & Advances",
              "Other Non-current Assets", "Current Investments"]:
        simple(k)

    if stock["close"] or stock["py_close"]:
        no = head("Inventories (valued at lower of cost and net realisable value)")
        l = [notes.row([T("Stock-in-trade" if trading else "Inventories on hand"), ref(sc[3]), ref(sc[4])])]
        finish("Inventories", no, l)

    if pres["Trade Receivables"]:
        no = head("Trade Receivables (unsecured, considered good)")
        l = [notes.row([T("Trade receivables (party-wise details in Annexure)")] + from_annex("rec"))]
        finish("Trade Receivables", no, l)

    def is_cash(e):
        L = d["ledgers"][e[1]]
        return any("CASH" in g.upper() for g in L.get("chain", [L.get("group", "")])[:1]) or e[1].strip().lower() == "cash"
    simple("Cash & Bank", [("Cash on hand", is_cash), ("Balances with banks", lambda e: not is_cash(e))])
    for k in ["Loans & Advances", "Other Current Assets"]: simple(k)
    if raw["Revenue from Operations"]:
        no = head("Revenue from Operations")
        finish("Revenue from Operations", no, [notes.row([T(label)] + from_annex(key)) for key, label in SALES if key in party])
        para("Ledger-wise details are given in the Annexure.")
    simple("Other Income")

    # purchases / consumption / change in inventory
    has_cogs = pres["Purchases"] or stock["open"] or stock["close"] or stock["py_open"] or stock["py_close"]
    if has_cogs and trading:
        if raw["Purchases"]:
            no = head("Purchases of Stock-in-Trade")
            finish("Purchases", no, [notes.row([T("Purchases")] + from_annex("pur"))])
            para("Ledger-wise details are given in the Annexure.")
        no = head("Changes in Inventories of Stock-in-Trade")
        a = notes.row([T("Inventories at the beginning of the year"), ref(so[3]), ref(so[4])])
        b = notes.row([T("Less: Inventories at the end of the year"), neg(sc[3]), neg(sc[4])])
        finish("Changes", no, [a, b])
    elif has_cogs:
        no = head("Cost of Materials Consumed")
        lines = [notes.row([T("Inventories at the beginning of the year"), ref(so[3]), ref(so[4])]),
                 notes.row([T("Add: Purchases")] + from_annex("pur")),
                 notes.row([T("Less: Inventories at the end of the year"), neg(sc[3]), neg(sc[4])])]
        finish("Materials", no, lines)
        para("Ledger-wise details of purchases are given in the Annexure.")

    for k in ["Direct Expenses", "Employee Benefits", "Finance Costs", "Depreciation", "Other Expenses",
              "Exceptional Items", "Extraordinary Items", "Prior Period Items", "Interest to Partners",
              "Partners Remuneration", "Tax Expense"]:
        simple(k)
    dep_pl = refs["Depreciation"][1].v if "Depreciation" in refs else 0.0
    if ppe_rows and abs(dep_sched - dep_pl) > 0.5:
        checks.append(("WARN", f"Depreciation in PPE Schedule ({dep_sched:,.2f}) differs from Profit & Loss ({dep_pl:,.2f}). Enter it on the Fixed Assets tab."))
    for n, chosen in d["override"].items():
        if n not in cells: continue
        L = d["ledgers"][n]
        usual = engine.auto_class(n, L.get("chain") or [L.get("group", "")])
        if usual in ("Depreciation", "Interest to Partners", "Partners Remuneration", "Tax Expense") and usual != chosen:
            checks.append(("WARN", f"'{n}' is mapped to {chosen}; by its name it belongs in {usual}. Change it on the Ledgers tab if so."))

    # ---------------- Profit and Loss ----------------
    pl = Sheet("Statement of P&L", [58, 8, 18, 18], entity, f"Statement of Profit and Loss for the year ended {cyl}")
    pl.sign = True
    pl.row([T("Particulars"), T("Note"), T(cyl), T(pyl)], "head")
    pl.header_row = len(pl.rows)

    def line(sh, label, key, style="item", always=False):
        if key in refs:
            no, a, b = refs[key]
            return sh.row([T(label), T(str(no)), ref(a), ref(b)], style)
        if always: return sh.row([T(label), T(""), C(0.0), C(0.0)], style)
        return None

    def tot(sh, label, rows, style="total"):
        rows = [r for r in rows if r]
        return sh.row([T(label), T(""), total([r[2] for r in rows]), total([r[3] for r in rows])], style)

    def minus(sh, label, a, rows, style="total"):
        rows = [r for r in rows if r]
        out = []
        for i in (2, 3):
            parts = [a[i]]
            for r in rows: parts += ["-", r[i]]
            out.append(calc(*parts))
        return sh.row([T(label), T("")] + out, style)

    inc = [line(pl, "I.  Revenue from operations", "Revenue from Operations", always=True),
           line(pl, "II. Other income", "Other Income", always=True)]
    ti = tot(pl, "III. Total Income (I + II)", inc)
    pl.row([T("IV. Expenses")], "section")
    ex = []
    if trading:
        ex += [line(pl, "    Purchases of stock-in-trade", "Purchases"),
               line(pl, "    Changes in inventories of stock-in-trade", "Changes")]
    else:
        ex.append(line(pl, "    Cost of materials consumed", "Materials"))
    for lab, k in (("    Direct / manufacturing expenses", "Direct Expenses"), ("    Employee benefit expenses", "Employee Benefits"),
                   ("    Finance costs", "Finance Costs"), ("    Depreciation and amortisation expense", "Depreciation"),
                   ("    Other expenses", "Other Expenses")):
        ex.append(line(pl, lab, k))
    te = tot(pl, "Total Expenses", ex)
    p1 = minus(pl, "V.  Profit/(Loss) before exceptional and extraordinary items and tax", ti, [te])
    exc = line(pl, "VI. Exceptional items", "Exceptional Items", always=True)
    p2 = minus(pl, "VII. Profit/(Loss) before extraordinary items and tax", p1, [exc])
    eo = line(pl, "VIII. Extraordinary items", "Extraordinary Items", always=True)
    pp = line(pl, "IX. Prior period items", "Prior Period Items", always=True)
    p3 = minus(pl, "X.  Profit before partners' remuneration, interest and tax", p2, [eo, pp])
    partner = d["constitution"] not in ("Proprietorship", "HUF", "Trust / Society")
    ip = line(pl, "XI. Interest to partners", "Interest to Partners", always=partner)
    pr = line(pl, "XII. Partners' remuneration", "Partners Remuneration", always=partner)
    p4 = minus(pl, "XIII. Profit/(Loss) before tax", p3, [ip, pr])
    tx = line(pl, "XIV. Tax expense", "Tax Expense", always=True)
    pat = minus(pl, "XV. Profit/(Loss) for the year", p4, [tx], "grand")
    pl.blank(); pl.row([T("The accompanying notes form an integral part of the financial statements.")], "text")

    # ---------------- Owners' capital: closing balance schedule (ledgers + profit) ----------------
    caps = pres["Owners Capital"]
    capital_rows = []
    if cap_no:
        tail = notes.rows[cap_at:]
        del notes.rows[cap_at:]
        pl_acc = [e for e in caps if extras.is_pl(e[1])]
        own = [e for e in caps if not extras.is_pl(e[1])]
        # totals only: opening, additions, profit, withdrawals, closing
        rest = [ref(pat[2]), ref(pat[3])]            # profit not already inside the capital ledgers
        if pl_acc: rest = [calc(amount(pl_acc[0], yr), "+", rest[yr]) for yr in (0, 1)]
        have_py_open = any(d.get("py_open", {}).get(e[1]) for e in caps)
        values = []
        for yr in (0, 1):
            close = total([amount(e, yr) for e in own] + [rest[yr]])
            if yr == 1 and not have_py_open:
                values.append((T("-"), T("-"), ref(pat[3]), T("-"), close)); continue
            col = 2 if yr == 0 else 6
            opening = total([neg(cells[e[1]][col]) for e in caps])
            profit = ref(pat[2 + yr])
            mv = d.get("moves", {})
            gross = yr == 0 and own and all(
                abs(-d["ledgers"][e[1]].get("open", 0.0) + mv[e[1]]["cr"] - mv[e[1]]["dr"] + d["ledgers"][e[1]]["cy"]) < 0.01
                if e[1] in mv else abs(d["ledgers"][e[1]]["cy"] - d["ledgers"][e[1]].get("open", 0.0)) < 0.01 for e in own)
            add = None
            if gross:
                v = sum(mv[e[1]]["cr"] - max(mv[e[1]]["share"], 0.0) for e in own if e[1] in mv)
                if opening.v + v + profit.v - close.v > -0.005:
                    add = C(round(v, 2))
                    wd = calc(opening, "+", add, "+", profit, "-", close)
            if add is None:
                net = close.v - opening.v - profit.v
                add = C(max(0.0, net), ["MAX(0,", close, "-", opening, "-", profit, ")"])
                wd = C(max(0.0, -net), ["MAX(0,", opening, "+", profit, "-", close, ")"])
            values.append((opening, add, profit, wd, close))
        labels = ("Opening balance", "Add: Additions during the year", "Add: Profit/(Loss) for the year",
                  "Less: Withdrawals during the year", "Closing balance of capital account")
        rows = [notes.row([T(lab), values[0][i], values[1][i]], "total" if i == 4 else "item") for i, lab in enumerate(labels)]
        t = rows[-1]
        refs["Owners Capital"] = (cap_no, t[1], t[2])
        capital_rows = rows
        for style, cs in tail: notes.row(cs, style)
    elif abs(pat[2].v) > 0.004 or abs(pat[3].v) > 0.004:    # no capital ledger at all
        refs["Owners Capital"] = ("", ref(pat[2]), ref(pat[3]))

    head("Other disclosures")
    para(d["disclosures"] or engine.DISCLOSURE_DEFAULT)

    # ---------------- Balance Sheet ----------------
    bs = Sheet("Balance Sheet", [58, 8, 18, 18], entity, f"Balance Sheet as at {cyl}")
    bs.sign = True
    bs.row([T("Particulars"), T("Note"), T(cyl), T(pyl)], "head")
    bs.header_row = len(bs.rows)

    def block(title, entries):
        present = [(lab, k) for lab, k in entries if k in refs]
        if not present: return None
        bs.row([T(title)], "section")
        rows = [line(bs, "    " + lab, k) for lab, k in present]
        return tot(bs, "    Sub-total", rows)

    bs.row([T("I. OWNERS' FUNDS AND LIABILITIES")], "section")
    L = [block("(1) Owners' funds", [("(a) Owners' capital account", "Owners Capital"), ("(b) Reserves and surplus", "Reserves and Surplus")]),
         block("(2) Non-current liabilities", [("(a) Long-term borrowings", "Long-term Borrowings"), ("(b) Deferred tax liabilities (net)", "Deferred Tax Liability"),
                                              ("(c) Other long-term liabilities", "Other Long-term Liabilities"), ("(d) Long-term provisions", "Long-term Provisions")]),
         block("(3) Current liabilities", [("(a) Short-term borrowings", "Short-term Borrowings"), ("(b) Trade payables", "Trade Payables"),
                                          ("(c) Other current liabilities", "Other Current Liabilities"), ("(d) Short-term provisions", "Short-term Provisions")])]
    tl = tot(bs, "TOTAL", L, "grand")
    bs.blank()
    bs.row([T("II. ASSETS")], "section")
    A = [block("(1) Non-current assets", [("(a) Property, plant and equipment", "Property Plant & Equipment"), ("(b) Intangible assets", "Intangible Assets"),
                                         ("(c) Capital work-in-progress", "Capital Work-in-Progress"), ("(d) Non-current investments", "Investment"),
                                         ("(e) Deferred tax assets (net)", "Deferred Tax Asset"), ("(f) Long-term loans and advances", "Long-term Loans & Advances"),
                                         ("(g) Other non-current assets", "Other Non-current Assets")]),
         block("(2) Current assets", [("(a) Current investments", "Current Investments"), ("(b) Inventories", "Inventories"),
                                     ("(c) Trade receivables", "Trade Receivables"), ("(d) Cash and bank balances", "Cash & Bank"),
                                     ("(e) Short-term loans and advances", "Loans & Advances"), ("(f) Other current assets", "Other Current Assets")])]
    ta = tot(bs, "TOTAL", A, "grand")
    bs.blank(); bs.row([T("The accompanying notes form an integral part of the financial statements.")], "text")

    diff = [ta[2].v - tl[2].v, ta[3].v - tl[3].v]
    opening = [stock["open"], stock["py_open"]]
    for y, lab in enumerate((cyl, pyl)):
        if abs(diff[y]) > 0.5:
            tbd = tb[y] + opening[y]
            checks.append(("ERROR", f"Balance Sheet of {lab} does not tally: Assets minus Liabilities = {diff[y]:,.2f}. "
                           f"Ledger balances with opening stock are out by {abs(tbd):,.2f} ({'excess Credit' if tbd < 0 else 'excess Debit'}). "
                           + ("Check opening stock on the Stock & Settings tab, unmapped ledgers, or Tally's difference in opening balances." )))
    if not d["py"]:
        checks.append(("INFO", "No previous-year figures yet. Enter them on the Ledgers tab, import your workbook, or tick 'Previous year from Tally'."))
    if not stock["close"]:
        checks.append(("WARN", "Closing stock is NIL. If the entity holds stock, check Stock & Settings."))

    cap_sheet = None
    if capital_rows:
        cap_sheet = Sheet("Capital Account", [62, 18, 18], entity, f"Owners' Capital Account for the year ended {cyl}")
        cap_sheet.row([T("Particulars"), T(cyl), T(pyl)], "head")
        cap_sheet.header_row = len(cap_sheet.rows)
        for i, r in enumerate(capital_rows):
            cap_sheet.row([T(r[0].v)] + [T("-") if c.fmt == "text" else ref(c) for c in r[1:]], "grand" if i == 4 else "item")

    # ---------------- Trial balance of both years ----------------
    two_years = bool(d["py"])
    tbs = Sheet("Trial Balance", [46, 16, 16, 16, 16] if two_years else [58, 20, 20], entity,
                f"Trial Balance as at {cyl}" + (f" and {pyl}" if two_years else ""))
    tbs.row([T("Ledger"), T("Debit " + cyl[-4:]), T("Credit " + cyl[-4:])] + ([T("Debit " + pyl[-4:]), T("Credit " + pyl[-4:])] if two_years else []), "head")
    tbs.header_row = len(tbs.rows)
    years = (0, 1) if two_years else (0,)
    cols = [[] for _ in range(2 * len(years))]
    sums = [0.0, 0.0]
    def tb_line(label, sources, flag=False):
        """sources[yr] = signed cells (Debit +) making up this line."""
        out = []
        for yr in years:
            inner = total([ref(c) for c in sources[yr]])
            sums[yr] += inner.v
            out.append(C(max(0.0, inner.v), ["MAX(0,", inner, ")"]))
            out.append(C(max(0.0, -inner.v), ["MAX(0,-", inner, ")"]))
        if not any(abs(c.v) > 0.004 for c in out): return
        row = tbs.row([T(label)] + out)
        if flag: tbs.flags.add(len(tbs.rows))
        for i, c in enumerate(row[1:]): cols[i].append(c)
    for k in CLASSES:
        names = [n for n in cells if engine.classify(d, n) == k]
        if k == "Inventories":
            if stock["open"] or stock["py_open"]:
                tbs.row([T("Inventories (opening stock)")], "section")
                tb_line("Opening stock", [[so[3]], [so[4]]])
            continue
        if not names: continue
        tbs.row([T(CLASSES[k][1])], "section")
        if k == "Owners Capital":
            tb_line("Owners' capital account (total)", [[cells[n][3] for n in names], [cells[n][4] for n in names]])
            continue
        done = set()
        for n in names:
            club = clubs.get(n) if k not in extras.NO_CLUB else None
            members = [x for x in names if club and clubs.get(x) == club] or [n]
            if club:
                if club in done: continue
                done.add(club)
            tb_line(club or n, [[cells[x][3] for x in members], [cells[x][4] for x in members]], any(x in reverse for x in members))
    left = [n for n in unmapped if n in cells]
    if left:
        tbs.row([T("Not mapped")], "section")
        for n in left: tb_line(n, [[cells[n][3]], [cells[n][4]]])
    tbs.row([T("TOTAL")] + [total([ref(c) for c in col]) for col in cols], "grand")
    if any(abs(sums[yr]) > 0.5 for yr in years):
        tbs.row([T("The two sides do not agree. See the Checks tab.")], "text")

    sheets = [bs, pl, notes]
    if cap_sheet: sheets.append(cap_sheet)
    sheets.append(tbs)
    if len(club_sheet.rows) > 3: sheets.append(club_sheet)
    if ppe_rows: sheets.append(ppe)
    sheets.append(an)
    if age_sheet: sheets.append(age_sheet)
    if reverse:
        rs = Sheet("Reverse Balances", [42, 24, 10, 16, 6, 16, 6], entity,
                   f"Balances opposite to their normal nature as at {cyl}", landscape=True, pdf=False)
        rs.row([T("Ledger"), T("Tally group"), T("Normal"), T(cyl), T("Dr/Cr"), T(pyl), T("Dr/Cr")], "head")
        rs.header_row = len(rs.rows)
        for n in sorted(reverse, key=str.lower):
            vals = []
            for yr in (0, 1):
                src = cells[n][3 + yr]
                vals += [C(abs(src.v), ["ABS(", src, ")"]), T("" if abs(src.v) < 0.005 else "Dr" if src.v > 0 else "Cr")]
            rs.row([T(n), T(d["ledgers"][n].get("group", "")), T(reverse[n][0])] + vals)
            rs.flags.add(len(rs.rows))
        sheets.append(rs)
        checks.append(("WARN", f"{len(reverse)} ledger(s) carry a balance opposite to their normal nature (highlighted; see Reverse Balances): "
                       + ", ".join(list(reverse)[:6]) + ("..." if len(reverse) > 6 else "")))
    sheets.append(data)
    return {"sheets": sheets, "checks": checks, "diff": diff, "entity": entity, "pat": pat[2].v,
            "total_assets": ta[2].v, "total_liab": tl[2].v, "reverse": reverse}
