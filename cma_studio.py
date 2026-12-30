# -*- coding: utf-8 -*-
"""
CMA Studio - CMA data, financial projections and project reports
For chartered accountants and bank loan proposals

Run:   python cma_studio.py
Needs: Python 3.10 or later on Windows. Missing libraries are installed on the first run.
"""
# =====================================================================
#  SECTION 1 - LIBRARIES
# =====================================================================
import sys, os, re, json, copy, csv, math, time, sqlite3, datetime, hashlib, difflib, subprocess, importlib.util, tempfile, traceback, webbrowser, io
import urllib.parse, urllib.robotparser

APP, VERSION = "CMA Studio", "1.2"
NEEDS = {"PySide6": "PySide6", "openpyxl": "openpyxl", "docx": "python-docx", "reportlab": "reportlab", "pdfplumber": "pdfplumber",
         "requests": "requests", "bs4": "beautifulsoup4", "matplotlib": "matplotlib", "xlrd": "xlrd"}


def ensure_libraries():
    if getattr(sys, "frozen", False): return
    miss = [p for m, p in NEEDS.items() if importlib.util.find_spec(m) is None]
    if miss:
        print("Installing required libraries (first run only):", ", ".join(miss), flush=True)
        try: subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", *miss])
        except Exception as e:
            input(f"\nLibraries could not be installed: {e}\nCheck the internet connection and run again. Press Enter to close.")
            sys.exit(1)


ensure_libraries()
import openpyxl, docx, pdfplumber, requests
from bs4 import BeautifulSoup
import logging
logging.getLogger("pdfminer").setLevel(logging.ERROR)
# =====================================================================
#  SECTION 2 - CALCULATION ENGINE
#  Every line is one formula, used both by the app and by the Excel file.
# =====================================================================
UNITS = {"Rupees": 1.0, "Thousands": 1e3, "Lakhs": 1e5, "Crores": 1e7}
CLASSES = [("land", "Land & site development", 0.0), ("bldg", "Building / shed", 10.0),
           ("pm", "Plant & machinery", 15.0), ("furn", "Furniture & electrical fittings", 10.0),
           ("veh", "Vehicles", 15.0), ("comp", "Computers & software", 40.0),
           ("oth", "Other / pre-operative (capitalised)", 15.0)]
CONSTITUTIONS = ["Proprietorship", "Partnership Firm", "LLP", "Private Limited Company",
                 "Public Limited Company", "HUF", "Trust / Society / Other"]

# (key, label, nature)   nature: P = profit & loss, L = liability, A = asset, M = memo
HEADS = [
    ("sales_dom", "Sales - domestic (net of GST)", "P"), ("sales_exp", "Sales - export", "P"),
    ("oth_op", "Other operating income", "P"),
    ("rm", "Raw material consumed / purchases", "P"), ("spares", "Stores, spares & packing", "P"),
    ("power", "Power & fuel", "P"), ("wages", "Direct wages / employee cost", "P"),
    ("othmfg", "Other manufacturing / direct expenses", "P"), ("dep", "Depreciation", "P"),
    ("op_wip", "Opening stock - work-in-process", "P"), ("op_fg", "Opening stock - finished / traded goods", "P"),
    ("admin", "Selling, general & administrative expenses", "P"),
    ("int_tl", "Interest on term loans", "P"), ("int_wc", "Interest on working capital", "P"),
    ("int_oth", "Other finance cost / bank charges", "P"),
    ("nonop_inc", "Non-operating income", "P"), ("nonop_exp", "Non-operating expenses", "P"),
    ("tax", "Income tax", "P"), ("dtax", "Deferred tax charge / (credit)", "P"),
    ("drawings", "Dividend / drawings", "P"), ("rep_pat", "Net profit as per audited accounts (for checking)", "M"),
    ("bank_wc", "Bank borrowing - cash credit / OD", "L"), ("oth_stb", "Other short-term borrowings", "L"),
    ("creditors", "Sundry creditors / trade payables", "L"), ("adv_cust", "Advances from customers", "L"),
    ("stat_dues", "Statutory dues payable", "L"), ("prov_tax", "Provision for income tax", "L"),
    ("cm_tl", "Term loan instalments due within 1 year", "L"), ("oth_cl", "Other current liabilities & provisions", "L"),
    ("tl", "Term loans (net of 1-year instalments)", "L"), ("unsec", "Unsecured loans (promoters / relatives)", "L"),
    ("oth_tl", "Other long-term liabilities", "L"), ("dtl", "Deferred tax liability (net)", "L"),
    ("capital", "Capital", "L"), ("reserves", "Reserves & surplus", "L"), ("subsidy", "Capital subsidy / grant reserve", "L"),
    ("cash", "Cash & bank balances", "A"), ("fd", "Current investments / fixed deposits", "A"),
    ("debtors", "Sundry debtors - domestic", "A"), ("debtors_exp", "Sundry debtors - export", "A"),
    ("st_rm", "Stock - raw material", "A"), ("st_wip", "Stock - work-in-process", "A"),
    ("st_fg", "Stock - finished / traded goods", "A"), ("st_stores", "Stock - stores & spares", "A"),
    ("adv_supp", "Advances to suppliers", "A"), ("adv_tax", "Advance tax / TDS", "A"),
    ("oth_ca", "Other current assets, loans & advances", "A"),
    ("gross", "Fixed assets - gross block", "A"), ("accdep", "Less: accumulated depreciation", "A"),
    ("cwip", "Capital work-in-progress", "A"), ("invest", "Non-current investments", "A"),
    ("lt_dep", "Long-term deposits & advances", "A"), ("oth_nca", "Other non-current assets", "A"),
    ("intang", "Intangible assets / misc. expenditure", "A"),
]
HEAD_LABEL = {k: l for k, l, _ in HEADS}
HEAD_NATURE = {k: n for k, _, n in HEADS}

# assumption rows: key, label, kind, mode ('A' existing business, 'B' new project, 'AB'), section
ASM = [
    ("a_growth", "Growth in sales", "pct", "A", "Sales"),
    ("a_util", "Capacity utilisation", "pct", "B", "Sales"),
    ("a_price", "Increase in selling price over previous year", "pct", "B", "Sales"),
    ("a_nonop", "Non-operating income", "amt", "AB", "Sales"),
    ("a_rm", "Material cost after stock change (% of net sales)", "pct", "AB", "Costs"),
    ("a_spares", "Stores, spares & packing (% of net sales)", "pct", "AB", "Costs"),
    ("a_power", "Power & fuel (% of net sales)", "pct", "AB", "Costs"),
    ("a_othmfg", "Other manufacturing exp. (% of net sales)", "pct", "AB", "Costs"),
    ("a_wages_g", "Increase in wages / employee cost", "pct", "AB", "Costs"),
    ("a_admin_g", "Increase in selling & admin expenses", "pct", "AB", "Costs"),
    ("a_taxrate", "Income tax rate (when slab option is off)", "pct", "AB", "Tax & owners"),
    ("a_cap", "Capital introduced", "amt", "AB", "Tax & owners"),
    ("a_subsidy", "Capital subsidy received", "amt", "AB", "Tax & owners"),
    ("a_draw", "Dividend / drawings", "amt", "AB", "Tax & owners"),
    ("a_rm_days", "Raw material holding (days of consumption)", "days", "AB", "Working capital"),
    ("a_wip_days", "Work-in-process holding (days of mfg. cost)", "days", "AB", "Working capital"),
    ("a_fg_days", "Finished goods holding (days of mfg. cost)", "days", "AB", "Working capital"),
    ("a_deb_days", "Debtors collection period (days of sales)", "days", "AB", "Working capital"),
    ("a_cred_days", "Creditors payment period (days of material)", "days", "AB", "Working capital"),
    ("a_oca_g", "Increase in other current assets", "pct", "A", "Working capital"),
    ("a_ocl_g", "Increase in other current liabilities", "pct", "A", "Working capital"),
    ("a_limit", "Working capital limit from bank", "amt", "AB", "Bank finance"),
    ("a_wcutil", "Utilisation of the limit", "pct", "AB", "Bank finance"),
    ("a_wc_rate", "Interest rate - working capital", "pct", "AB", "Bank finance"),
    ("a_ex_rep", "Existing term loans - repayment in the year", "amt", "A", "Bank finance"),
    ("a_ex_rate", "Interest rate - existing term loans", "pct", "A", "Bank finance"),
    ("a_unsec", "Unsecured loans - received / (repaid)", "amt", "AB", "Bank finance"),
    ("a_unsec_rate", "Interest rate - unsecured loans", "pct", "AB", "Bank finance"),
    ("a_othfin", "Bank charges & other finance cost", "amt", "AB", "Bank finance"),
    ("a_ostb", "Other short-term borrowings - received / (repaid)", "amt", "A", "Bank finance"),
] + [("a_add_" + c, "Additions - " + l, "amt", "AB", "Capital expenditure") for c, l, _ in CLASSES] + [
    ("a_cwip", "Capital work-in-progress - increase / (decrease)", "amt", "A", "Capital expenditure"),
    ("a_fd", "Fixed deposits / current investments - increase / (decrease)", "amt", "AB", "Capital expenditure"),
    ("a_inv", "Non-current investments - increase / (decrease)", "amt", "A", "Capital expenditure"),
    ("a_dep", "Long-term deposits - increase / (decrease)", "amt", "AB", "Capital expenditure"),
]
DEFAULT_BENCH = {"cr": 1.33, "dscr_avg": 1.50, "dscr_min": 1.20, "tol": 4.0, "de": 3.0, "icr": 2.0, "facr": 1.25,
                 "growth": 25.0}


class Row:
    __slots__ = ("key", "label", "hist", "p0", "proj", "kind", "style", "no", "nf", "ext")

    def __init__(s, key, label, proj=None, hist=None, p0=None, kind="amt", style="", no="", nf=False, ext=None):
        s.key, s.label, s.proj, s.kind, s.style, s.no, s.nf, s.ext = key, label, proj, kind, style, no, nf, ext
        s.hist = hist          # None -> input
        s.p0 = p0 if p0 is not None else proj


def _F(key, label, expr, **k):            # same formula in every year
    return Row(key, label, expr, hist=expr, **k)


def _H(label):
    return Row(None, label, style="head")


REF = re.compile(r"\{(#?)(\w+)(@[+-]1)?\}")


def _split_args(s, i):
    """s[i] is just after '('; returns (args, index after ')')"""
    depth, start, args = 0, i, []
    while i < len(s):
        c = s[i]
        if c == "(":
            depth += 1
        elif c == ")":
            if depth == 0:
                args.append(s[start:i]); return args, i + 1
            depth -= 1
        elif c == "," and depth == 0:
            args.append(s[start:i]); start = i + 1
        i += 1
    raise ValueError("bad formula " + s)


def _xl_macro(s):
    for name, other in (("DIVNA(", '"NA"'), ("DIV(", "0")):
        while name in s:
            i = s.index(name)
            (a, b), j = _split_args(s, i + len(name))
            s = f"{s[:i]}IF(ABS({b})<0.0000001,{other},({a})/({b})){s[j:]}"
    return s


def _div(a, b): return 0.0 if abs(b) < 1e-7 else a / b
def _divna(a, b): return None if abs(b) < 1e-7 else a / b


FUNCS = {"MAX": max, "MIN": min, "ABS": abs, "DIV": _div, "DIVNA": _divna, "IF": lambda c, a, b: a if c else b}


def loan_schedule(L):
    """monthly schedule: list of (k, fy offset from drawal year, opening, interest, principal, closing)"""
    amt, r = float(L["amount"]), float(L["rate"]) / 1200.0
    n, m = max(1, int(L["tenure"])), max(0, int(L["morat"]))
    m = min(m, n - 1)
    k1 = n - m
    emi = amt / k1 if r == 0 else amt * r / (1 - (1 + r) ** -k1)
    out, bal = [], amt
    for k in range(1, n + 1):
        i = bal * r
        p = 0.0 if k <= m else (amt / k1 if L.get("type", "Equal principal") == "Equal principal" else emi - i)
        out.append((k, (int(L["month"]) + k - 1) // 12, bal, i, p, bal - p))
        bal -= p
    return out


def new_case(mode="A"):
    c = {"version": 1, "mode": mode, "client": {"name": "", "constitution": "Proprietorship", "pan": "", "gstin": "",
         "address": "", "business": "", "promoters": "", "bank": "", "branch": "", "location": ""},
         "hist_n": 0 if mode == "B" else 2, "base_fy": 0, "proj_n": 5, "est_year": mode == "A", "unit": "Lakhs",
         "tax_mode": "Rate", "hist": {}, "hist_type": [], "asm": {}, "loans": [], "facilities": [], "fa_split": {},
         "dep_rates": {k: r for k, _, r in CLASSES}, "params": {"first_fac": 50.0, "var_wages": 40.0, "var_admin": 25.0,
         "var_power": 100.0, "disc": 12.0}, "project": {}, "base": {"cap_sales": 0.0, "wages": 0.0, "admin": 0.0},
         "narr": {}}
    t = datetime.date.today()
    c["base_fy"] = t.year if t.month >= 10 else t.year - 1        # last completed (likely audited) FY end
    if mode == "B":
        c["base_fy"] = t.year + 1 if t.month >= 10 else t.year     # first project year = next year after this
    return c


def is_company(case): return "Company" in case["client"]["constitution"]


class Model:
    def __init__(self, case):
        self.case = case
        self.B = case["mode"] == "B"
        self.H = 0 if self.B else max(1, int(case["hist_n"]))
        self.est = bool(case.get("est_year")) and not self.B
        self.P = int(case["proj_n"]) + (1 if self.est else 0)
        self.N = self.H + self.P
        self.u = UNITS[case["unit"]]
        self.memo, self.stack = {}, set()
        fy0 = int(case["base_fy"]) - self.H + 1
        if self.B: fy0 = int(case["base_fy"]) + 1
        self.fy = [fy0 + i for i in range(self.N)]
        self.years = [f"{y-1}-{str(y)[2:]}" for y in self.fy]
        ht = case.get("hist_type") or []
        self.types = [(ht[i] if i < len(ht) else "Audited") for i in range(self.H)]
        self.types += (["Estimated"] if self.est else []) + ["Projected"] * int(case["proj_n"])
        self.loans = [L for L in case["loans"] if float(L.get("amount") or 0) > 0]
        self.sched = [loan_schedule(L) for L in self.loans]
        self.params = {"unit": self.u, "ff": case["params"]["first_fac"] / 100, "vw": case["params"]["var_wages"] / 100,
                       "va": case["params"]["var_admin"] / 100, "vp": case["params"]["var_power"] / 100,
                       "disc": case["params"]["disc"] / 100}
        for k, _, _ in CLASSES: self.params["r_" + k] = float(case["dep_rates"].get(k, 0)) / 100
        self.param_labels = {"unit": "Rupees per unit shown", "ff": "Depreciation in the year of addition (share of full year)",
                             "vw": "Wages treated as variable (break-even)", "va": "Selling & admin treated as variable (break-even)",
                             "vp": "Power treated as variable (break-even)", "disc": "Discount rate for NPV"}
        for k, l, _ in CLASSES: self.param_labels["r_" + k] = "Depreciation rate (WDV) - " + l
        self.sheets = self._define()
        self.rows, self.where = {}, {}
        for sh, rows in self.sheets.items():
            for i, r in enumerate(rows):
                if r.key:
                    assert r.key not in self.rows, r.key
                    self.rows[r.key] = r; self.where[r.key] = (sh, i)

    # ---------- evaluation ----------
    def expr(self, r, y):
        if y < self.H: return r.hist
        return r.p0 if y == self.H else r.proj

    def inp(self, key, y):
        if key.startswith("a_"):
            v = self.case["asm"].get(key) or []
            j = y - self.H
            x = float(v[j]) if 0 <= j < len(v) else (float(v[-1]) if v and j >= 0 and self.rows[key].kind != "amt" else 0.0)
            k = self.rows[key].kind
            return x / 100 if k == "pct" else x / self.u if k == "amt" else x
        v = self.case["hist"].get(key) or []
        return (float(v[y]) if y < len(v) else 0.0) / self.u

    def v(self, key, y):
        if y < 0: return 0.0
        y = min(y, self.N - 1)
        m = (key, y)
        if m in self.memo: return self.memo[m]
        r = self.rows[key]
        if r.nf and y == 0 and self.H: return None
        if m in self.stack: raise RecursionError("circular formula: " + key)
        self.stack.add(m)
        if r.ext: x = r.ext(y, False)
        else:
            e = self.expr(r, y)
            if e is None: x = self.inp(key, y)
            elif isinstance(e, (int, float)): x = float(e)
            else:
                code = REF.sub(lambda g: f"P[{g[2]!r}]" if g[1] else f"V({g[2]!r},{y + int(g[3][1:]) if g[3] else y})", e)
                x = eval(code, {"__builtins__": {}}, {**FUNCS, "V": self.v, "P": self.params})
        self.stack.discard(m)
        self.memo[m] = x
        return x

    def series(self, key): return [self.v(key, y) for y in range(self.N)]

    # ---------- definition of all statements ----------
    def _define(self):
        B, co = self.B, is_company(self.case)
        S = {}
        cap_l = "Share capital" if co else "Capital account"
        res_l = "Reserves & surplus" if co else "Profit retained / current accounts"
        dr_l = "Dividend" if co else "Drawings"
        # Assumptions: for audited years the implied actual is shown
        implied = {"a_growth": ("DIV({net_sales}-{net_sales@-1},{net_sales@-1})"), "a_rm": "DIV({rm}+{op_wip}+{op_fg}-{st_wip}-{st_fg},{net_sales})",
                   "a_spares": "DIV({spares},{net_sales})", "a_power": "DIV({power},{net_sales})",
                   "a_othmfg": "DIV({othmfg},{net_sales})", "a_wages_g": "DIV({wages}-{wages@-1},{wages@-1})",
                   "a_admin_g": "DIV({admin}-{admin@-1},{admin@-1})", "a_taxrate": "DIV({tax},{pbt})", "a_draw": "{drawings}",
                   "a_nonop": "{nonop_inc}", "a_rm_days": "DIV({st_rm}*365,{rm})", "a_wip_days": "DIV({st_wip}*365,{mfg_cost})",
                   "a_fg_days": "DIV({st_fg}*365,{mfg_cost})", "a_deb_days": "DIV(({debtors}+{debtors_exp})*365,{net_sales})",
                   "a_cred_days": "DIV({creditors}*365,{rm})"}
        rows, sec = [], None
        for k, l, kind, md, sc in ASM:
            if ("B" if B else "A") not in md: continue
            if sc != sec: rows.append(_H(sc)); sec = sc
            h = implied.get(k, "")
            rows.append(Row(k, l, None, hist=h if h else 0, kind=kind, nf=k in ("a_growth", "a_wages_g", "a_admin_g") and not B))
        if B:
            rows += [_H("Base figures (first year)"),
                     Row("b_cap", "Sales value at 100% capacity", "{b_cap@-1}*(1+{a_price})", p0=self.case["base"]["cap_sales"] / self.u),
                     ]
        S["Assumptions"] = rows

        # Depreciation / fixed assets
        rows, split = [], dict(self.case.get("fa_split") or {})
        for k, l, _ in CLASSES:
            if B: base = 0
            else: base = "{net}-(" + "+".join(str(float(split.get(c, 0)) / self.u) for c, _, _ in CLASSES if c != "pm") + ")" \
                    if k == "pm" else float(split.get(k, 0)) / self.u
            # closing for the last audited year carries the class split
            last = self.H - 1
            rows += [_H(l),
                     Row(f"fo_{k}", "Opening written down value", f"{{fc_{k}@-1}}", hist=0),
                     Row(f"fa_{k}", "Add: additions", f"{{a_add_{k}}}", hist=0),
                     Row(f"fd_{k}", "Less: depreciation", f"{{fo_{k}}}*{{#r_{k}}}+{{fa_{k}}}*{{#r_{k}}}*{{#ff}}", hist=0),
                     Row(f"fc_{k}", "Closing written down value", f"{{fo_{k}}}+{{fa_{k}}}-{{fd_{k}}}", hist=base, style="sub")]
        allc = [c for c, _, _ in CLASSES]
        rows += [_H("Total"),
                 Row("fa_add", "Total additions", "+".join(f"{{fa_{c}}}" for c in allc), hist=0),
                 Row("fa_dep", "Total depreciation", "+".join(f"{{fd_{c}}}" for c in allc), hist="{dep}"),
                 _F("fa_close", "Total written down value", "+".join(f"{{fc_{c}}}" for c in allc), style="total")]
        S["Depreciation"] = rows

        # Term loans
        rows = [_H("Existing term loans"),
                Row("ex_open", "Opening balance", "{ex_close@-1}", hist=0),
                Row("ex_rep", "Repayment", "0" if B else "MIN({a_ex_rep},{ex_open})", hist=0),
                Row("ex_close", "Closing balance", "{ex_open}-{ex_rep}", hist="{tl}+{cm_tl}", style="sub"),
                Row("ex_int", "Interest", "0" if B else "({ex_open}+{ex_close})/2*{a_ex_rate}", hist="{int_tl}"),
                Row("ex_cm", "Instalments due within next year", "0" if B else "MIN({a_ex_rep@+1},{ex_close})", hist="{cm_tl}")]
        for j, L in enumerate(self.loans):
            sch, dc = self.sched[j], self.H + int(L["year"])
            sn = f"TL {j+1}"
            def ext(field, off=0, j=j, sch=sch, dc=dc, sn=sn):
                ci, col = {"int": (3, "D"), "prin": (4, "E")}[field]
                def f(y, xl):
                    if xl: return f"SUMIFS('{sn}'!${col}$12:${col}${11+len(sch)},'{sn}'!$B$12:$B${11+len(sch)},{y+off+1})"
                    return sum(s[ci] for s in sch if dc + s[1] == y + off) / self.u
                return f
            def draw(y, xl, dc=dc, L=L, sn=sn):
                if xl: return f"IF('{sn}'!$C$8={y+1},'{sn}'!$C$3,0)"
                return float(L["amount"]) / self.u if y == dc else 0.0
            nm = L.get("name") or f"New term loan {j+1}"
            rows += [_H(nm), Row(f"n{j}_draw", "Disbursed", "", ext=draw), Row(f"n{j}_prin", "Repayment", "", ext=ext("prin")),
                     _F(f"n{j}_close", "Closing balance", f"{{n{j}_close@-1}}+{{n{j}_draw}}-{{n{j}_prin}}", style="sub"),
                     Row(f"n{j}_int", "Interest", "", ext=ext("int")),
                     Row(f"n{j}_cm", "Instalments due within next year", "", ext=ext("prin", 1))]
        J = range(len(self.loans))
        plus = lambda f: "".join(f"+{{n{j}_{f}}}" for j in J)
        rows += [_H("Total term loans"),
                 _F("t_draw", "Fresh disbursement", "0" + plus("draw")), _F("t_prin", "Repayment", "{ex_rep}" + plus("prin")),
                 _F("t_int", "Interest", "{ex_int}" + plus("int")),
                 _F("t_close", "Closing balance", "{ex_close}" + plus("close"), style="total"),
                 _F("t_cm", "Of which due within next year", "{ex_cm}" + plus("cm"))]
        S["Term Loans"] = rows

        g = lambda k: f"{{{k}@-1}}*(1+{{a_growth}})"
        slab = "(" + "+".join(f"0.05*MAX(0,{{taxable}}-{t}/{{#unit}})" for t in (400000, 800000, 1200000, 1600000, 2000000, 2400000)) + ")"
        slab_tax = f"IF({{taxable}}<=1200000/{{#unit}},0,MIN({slab},{{taxable}}-1200000/{{#unit}}))*1.04"
        S["Profit & Loss"] = [
            _H("Income"),
            Row("sales_dom", "Sales - domestic (net of GST)", "{b_cap}*{a_util}" if B else g("sales_dom")),
            Row("sales_exp", "Sales - export", "0" if B else g("sales_exp")),
            Row("oth_op", "Other operating income", "0" if B else g("oth_op")),
            _F("net_sales", "Net sales / revenue from operations", "{sales_dom}+{sales_exp}+{oth_op}", style="total"),
            _H("Cost of sales"),
            Row("rm", "Raw material consumed / purchases", "{net_sales}*{a_rm}"),
            Row("spares", "Stores, spares & packing", "{net_sales}*{a_spares}"),
            Row("power", "Power & fuel", "{net_sales}*{a_power}"),
            Row("wages", "Direct wages / employee cost", "{wages@-1}*(1+{a_wages_g})", p0=self.case["base"]["wages"] / self.u if B else None),
            Row("othmfg", "Other manufacturing / direct expenses", "{net_sales}*{a_othmfg}"),
            Row("dep", "Depreciation", "{fa_dep}"),
            _F("mfg_cost", "Manufacturing cost", "{rm}+{spares}+{power}+{wages}+{othmfg}+{dep}", style="sub"),
            Row("op_wip", "Add: opening work-in-process", "{st_wip@-1}"),
            _F("cl_wip", "Less: closing work-in-process", "{st_wip}"),
            _F("cost_prod", "Cost of production", "{mfg_cost}+{op_wip}-{cl_wip}", style="sub"),
            Row("op_fg", "Add: opening finished goods", "{st_fg@-1}"),
            _F("cl_fg", "Less: closing finished goods", "{st_fg}"),
            _F("cost_sales", "Cost of sales", "{cost_prod}+{op_fg}-{cl_fg}", style="sub"),
            _F("gp", "Gross profit", "{net_sales}-{cost_sales}", style="total"),
            Row("admin", "Selling, general & administrative expenses", "{admin@-1}*(1+{a_admin_g})", p0=self.case["base"]["admin"] / self.u if B else None),
            _F("ebit_op", "Operating profit before interest", "{gp}-{admin}", style="sub"),
            Row("int_tl", "Interest on term loans", "{t_int}"),
            Row("int_wc", "Interest on working capital", "{bank_wc}*{a_wc_rate}"),
            Row("int_oth", "Other finance cost", "({unsec@-1}+{unsec})/2*{a_unsec_rate}+{a_othfin}"),
            _F("op_after", "Operating profit after interest", "{ebit_op}-{int_tl}-{int_wc}-{int_oth}", style="sub"),
            Row("nonop_inc", "Add: non-operating income", "{a_nonop}"),
            Row("nonop_exp", "Less: non-operating expenses", "0"),
            _F("pbt", "Profit before tax", "{op_after}+{nonop_inc}-{nonop_exp}", style="total"),
            Row("taxable", "Taxable profit after set-off of earlier projected losses", "MAX(0,{pbt}-{loss_cf@-1})", hist="MAX(0,{pbt})", style="memo"),
            Row("loss_cf", "Loss carried forward", "MAX(0,{loss_cf@-1}-{pbt})", hist=0, style="memo"),
            Row("tax", "Income tax", slab_tax if self.case.get("tax_mode") == "Slab" else "{taxable}*{a_taxrate}"),
            Row("dtax", "Deferred tax", "0"),
            _F("pat", "Net profit after tax", "{pbt}-{tax}-{dtax}", style="total"),
            Row("drawings", dr_l, "{a_draw}"),
            _F("retained", "Profit retained in business", "{pat}-{drawings}", style="sub"),
            _F("cash_acc", "Cash accruals (net profit + depreciation)", "{pat}+{dep}", style="memo"),
        ]
        chg = lambda k, a: f"{{{k}@-1}}+{{{a}}}"
        ocl = lambda k: "0" if B else f"{{{k}@-1}}*(1+{{a_ocl_g}})"
        oca = lambda k: "0" if B else f"{{{k}@-1}}*(1+{{a_oca_g}})"
        same = lambda k: "0" if B else f"{{{k}@-1}}"
        S["Balance Sheet"] = [
            _H("LIABILITIES"), _H("Net worth"),
            Row("capital", cap_l, "{capital@-1}+{a_cap}"),
            Row("reserves", res_l, "{reserves@-1}+{retained}"),
            Row("subsidy", "Capital subsidy / grant reserve", "{subsidy@-1}+{a_subsidy}"),
            _F("nw", "Net worth", "{capital}+{reserves}+{subsidy}", style="sub"),
            _H("Long-term liabilities"),
            Row("tl", "Term loans (net of 1-year instalments)", "{t_close}-{t_cm}"),
            Row("unsec", "Unsecured loans (promoters / relatives)", "{unsec@-1}+{a_unsec}"),
            Row("oth_tl", "Other long-term liabilities", same("oth_tl")), Row("dtl", "Deferred tax liability (net)", same("dtl")),
            _F("tot_ltl", "Total long-term liabilities", "{tl}+{unsec}+{oth_tl}+{dtl}", style="sub"),
            _H("Current liabilities"),
            Row("bank_wc", "Bank borrowing - cash credit / OD", "{a_limit}*{a_wcutil}"),
            Row("oth_stb", "Other short-term borrowings", "0" if B else chg("oth_stb", "a_ostb")),
            Row("creditors", "Sundry creditors", "{rm}*{a_cred_days}/365"),
            Row("adv_cust", "Advances from customers", ocl("adv_cust")), Row("stat_dues", "Statutory dues payable", ocl("stat_dues")),
            Row("prov_tax", "Provision for income tax", same("prov_tax")),
            Row("cm_tl", "Term loan instalments due within 1 year", "{t_cm}"),
            Row("oth_cl", "Other current liabilities & provisions", ocl("oth_cl")),
            _F("tot_cl", "Total current liabilities", "{bank_wc}+{oth_stb}+{creditors}+{adv_cust}+{stat_dues}+{prov_tax}+{cm_tl}+{oth_cl}", style="sub"),
            _F("tot_liab", "TOTAL LIABILITIES", "{nw}+{tot_ltl}+{tot_cl}", style="total"),
            _H("ASSETS"), _H("Fixed assets"),
            Row("gross", "Gross block", "{gross@-1}+{fa_add}"), Row("accdep", "Less: accumulated depreciation", "{accdep@-1}+{fa_dep}"),
            _F("net", "Net block", "{gross}-{accdep}", style="sub"),
            Row("cwip", "Capital work-in-progress", "0" if B else chg("cwip", "a_cwip")),
            _H("Other non-current assets"),
            Row("invest", "Non-current investments", "0" if B else chg("invest", "a_inv")),
            Row("lt_dep", "Long-term deposits & advances", chg("lt_dep", "a_dep")),
            Row("oth_nca", "Other non-current assets", same("oth_nca")),
            Row("intang", "Intangible assets / misc. expenditure", same("intang")),
            _H("Current assets"),
            Row("cash", "Cash & bank balances", "{cash@-1}+{cf_net}"),
            Row("fd", "Current investments / fixed deposits", chg("fd", "a_fd")),
            Row("debtors", "Sundry debtors - domestic", "({sales_dom}+{oth_op})*{a_deb_days}/365"),
            Row("debtors_exp", "Sundry debtors - export", "{sales_exp}*{a_deb_days}/365"),
            Row("st_rm", "Stock - raw material", "{rm}*{a_rm_days}/365"),
            Row("st_wip", "Stock - work-in-process", "{mfg_cost}*{a_wip_days}/365"),
            Row("st_fg", "Stock - finished / traded goods", "{mfg_cost}*{a_fg_days}/365"),
            Row("st_stores", "Stock - stores & spares", same("st_stores")),
            Row("adv_supp", "Advances to suppliers", oca("adv_supp")), Row("adv_tax", "Advance tax / TDS", same("adv_tax")),
            Row("oth_ca", "Other current assets, loans & advances", oca("oth_ca")),
            _F("inv", "Total inventory (included above)", "{st_rm}+{st_wip}+{st_fg}+{st_stores}", style="memo"),
            _F("tot_ca", "Total current assets", "{cash}+{fd}+{debtors}+{debtors_exp}+{inv}+{adv_supp}+{adv_tax}+{oth_ca}", style="sub"),
            _F("tot_ast", "TOTAL ASSETS", "{net}+{cwip}+{invest}+{lt_dep}+{oth_nca}+{intang}+{tot_ca}", style="total"),
        ]
        d = lambda *ks: "(" + "+".join(f"{{{k}}}-{{{k}@-1}}" for k in ks) + ")"
        N = dict(nf=True)
        S["Cash Flow"] = [
            _H("A. Cash flow from operating activities"),
            _F("cf_pbt", "Profit before tax", "{pbt}", **N), _F("cf_dep", "Add: depreciation", "{dep}", **N),
            _F("cf_int", "Add: finance cost", "{int_tl}+{int_wc}+{int_oth}", **N),
            _F("cf_noi", "Less: non-operating income", "-{nonop_inc}", **N),
            _F("cf_opbwc", "Operating profit before working capital changes", "{cf_pbt}+{cf_dep}+{cf_int}+{cf_noi}", style="sub", **N),
            _F("cf_deb", "(Increase) / decrease in debtors", "-" + d("debtors", "debtors_exp"), **N),
            _F("cf_inv", "(Increase) / decrease in inventory", "-" + d("st_rm", "st_wip", "st_fg", "st_stores"), **N),
            _F("cf_oca", "(Increase) / decrease in other current assets", "-" + d("adv_supp", "oth_ca"), **N),
            _F("cf_cred", "Increase / (decrease) in creditors", d("creditors"), **N),
            _F("cf_ocl", "Increase / (decrease) in other current liabilities", d("adv_cust", "stat_dues", "oth_cl"), **N),
            _F("cf_tax", "Income tax paid", "-{tax}-{dtax}+" + d("prov_tax", "dtl") + "-" + d("adv_tax"), **N),
            _F("cfo", "Net cash from operating activities (A)", "{cf_opbwc}+{cf_deb}+{cf_inv}+{cf_oca}+{cf_cred}+{cf_ocl}+{cf_tax}", style="total", **N),
            _H("B. Cash flow from investing activities"),
            _F("cf_fa", "Purchase of fixed assets (net)", "-(" + d("net", "cwip") + "+{dep})", **N),
            _F("cf_invs", "(Increase) / decrease in investments & deposits", "-" + d("invest", "lt_dep", "oth_nca", "intang", "fd"), **N),
            _F("cf_noi2", "Non-operating income received", "{nonop_inc}", **N),
            _F("cfi", "Net cash from investing activities (B)", "{cf_fa}+{cf_invs}+{cf_noi2}", style="total", **N),
            _H("C. Cash flow from financing activities"),
            _F("cf_cap", f"Capital / subsidy received, net of {dr_l.lower()}", d("capital", "reserves", "subsidy") + "-{pat}", **N),
            _F("cf_tl", "Term loans received / (repaid)", d("tl", "cm_tl"), **N),
            _F("cf_un", "Unsecured & other long-term loans", d("unsec", "oth_tl"), **N),
            _F("cf_wc", "Working capital & other short-term borrowings", d("bank_wc", "oth_stb"), **N),
            _F("cf_fin", "Finance cost paid", "-{cf_int}", **N),
            _F("cff", "Net cash from financing activities (C)", "{cf_cap}+{cf_tl}+{cf_un}+{cf_wc}+{cf_fin}", style="total", **N),
            _F("cf_net", "Net increase / (decrease) in cash (A+B+C)", "{cfo}+{cfi}+{cff}", style="total", **N),
            _F("cf_open", "Opening cash & bank", "{cash@-1}", **N), _F("cf_close", "Closing cash & bank", "{cf_open}+{cf_net}", style="total", **N),
        ]
        # ------------------- CMA forms -------------------
        S["Form II"] = [
            _H("Gross sales"),
            _F("f2_1", "(i) Domestic sales", "{sales_dom}", no="1"), _F("f2_1b", "(ii) Export sales", "{sales_exp}"),
            _F("f2_1c", "(iii) Other operating income", "{oth_op}"), _F("f2_1t", "Total", "{f2_1}+{f2_1b}+{f2_1c}", style="sub"),
            _F("f2_2", "Less: excise / GST included above (sales are shown net)", "0", no="2"),
            _F("f2_3", "Net sales", "{f2_1t}-{f2_2}", no="3", style="total"),
            _F("f2_4", "% rise (+) or fall (-) in net sales over previous year", "DIVNA({f2_3}-{f2_3@-1},{f2_3@-1})", no="4", kind="pct", **N),
            _H("Cost of sales"),
            _F("f2_5i", "(i) Raw materials (including stores used in manufacture)", "{rm}", no="5"), _F("f2_5ii", "(ii) Other spares & packing", "{spares}"),
            _F("f2_5iii", "(iii) Power and fuel", "{power}"), _F("f2_5iv", "(iv) Direct labour (factory wages & salaries)", "{wages}"),
            _F("f2_5v", "(v) Other manufacturing expenses", "{othmfg}"), _F("f2_5vi", "(vi) Depreciation", "{dep}"),
            _F("f2_5vii", "(vii) Sub-total (i to vi)", "{f2_5i}+{f2_5ii}+{f2_5iii}+{f2_5iv}+{f2_5v}+{f2_5vi}", style="sub"),
            _F("f2_5viii", "(viii) Add: opening stock-in-process", "{op_wip}"), _F("f2_5ix", "(ix) Deduct: closing stock-in-process", "{cl_wip}"),
            _F("f2_5x", "(x) Cost of production", "{f2_5vii}+{f2_5viii}-{f2_5ix}", style="sub"),
            _F("f2_5xi", "(xi) Add: opening stock of finished goods", "{op_fg}"), _F("f2_5xii", "(xii) Deduct: closing stock of finished goods", "{cl_fg}"),
            _F("f2_5t", "(xiii) Total cost of sales", "{f2_5x}+{f2_5xi}-{f2_5xii}", style="total"),
            _F("f2_6", "Selling, general and administrative expenses", "{admin}", no="6"),
            _F("f2_7", "Sub-total (5+6)", "{f2_5t}+{f2_6}", no="7", style="sub"),
            _F("f2_8", "Operating profit before interest (3-7)", "{f2_3}-{f2_7}", no="8", style="sub"),
            _F("f2_9", "Interest & finance charges", "{int_tl}+{int_wc}+{int_oth}", no="9"),
            _F("f2_10", "Operating profit after interest (8-9)", "{f2_8}-{f2_9}", no="10", style="sub"),
            _F("f2_11a", "(i) Add: other non-operating income", "{nonop_inc}", no="11"), _F("f2_11b", "(ii) Deduct: other non-operating expenses", "{nonop_exp}"),
            _F("f2_11c", "(iii) Net of other non-operating income / expenses", "{f2_11a}-{f2_11b}", style="sub"),
            _F("f2_12", "Profit before tax / (loss)", "{f2_10}+{f2_11c}", no="12", style="total"),
            _F("f2_13", "Provision for taxes (including deferred tax)", "{tax}+{dtax}", no="13"),
            _F("f2_14", "Net profit / (loss)", "{f2_12}-{f2_13}", no="14", style="total"),
            _F("f2_15", f"{dr_l} paid / payable", "{drawings}", no="15"),
            _F("f2_16", "Retained profit (14-15)", "{f2_14}-{f2_15}", no="16", style="sub"),
            _F("f2_17", "Retained profit / net profit", "DIVNA({f2_16},{f2_14})", no="17", kind="pct"),
        ]
        S["Form III"] = [
            _H("CURRENT LIABILITIES"),
            _F("f3_1", "Short-term borrowings from banks (cash credit / OD / bills)", "{bank_wc}", no="1"),
            _F("f3_2", "Short-term borrowings from others", "{oth_stb}", no="2"), _F("f3_3", "Sundry creditors (trade)", "{creditors}", no="3"),
            _F("f3_4", "Advance payments from customers / deposits from dealers", "{adv_cust}", no="4"),
            _F("f3_5", "Provision for taxation", "{prov_tax}", no="5"), _F("f3_6", "Dividend payable", "0", no="6"),
            _F("f3_7", "Other statutory liabilities (due within one year)", "{stat_dues}", no="7"),
            _F("f3_8", "Instalments of term loans / deposits due within one year", "{cm_tl}", no="8"),
            _F("f3_9", "Other current liabilities & provisions", "{oth_cl}", no="9"),
            _F("f3_9s", "Sub-total (2 to 9)", "{f3_2}+{f3_3}+{f3_4}+{f3_5}+{f3_6}+{f3_7}+{f3_8}+{f3_9}", style="sub"),
            _F("f3_10", "Total current liabilities", "{f3_1}+{f3_9s}", no="10", style="total"),
            _H("TERM LIABILITIES"),
            _F("f3_13", "Term loans (excluding instalments due within one year)", "{tl}", no="13"),
            _F("f3_15", "Unsecured loans / term deposits", "{unsec}", no="15"),
            _F("f3_16", "Other term liabilities (including deferred tax)", "{oth_tl}+{dtl}", no="16"),
            _F("f3_17", "Total term liabilities", "{f3_13}+{f3_15}+{f3_16}", no="17", style="sub"),
            _F("f3_18", "Total outside liabilities (10+17)", "{f3_10}+{f3_17}", no="18", style="total"),
            _H("NET WORTH"),
            _F("f3_19", cap_l, "{capital}", no="19"), _F("f3_22", "Other reserves (capital subsidy)", "{subsidy}", no="22"),
            _F("f3_23", "Surplus (+) / deficit (-) in profit & loss account, reserves", "{reserves}", no="23"),
            _F("f3_24", "Net worth", "{f3_19}+{f3_22}+{f3_23}", no="24", style="sub"),
            _F("f3_25", "TOTAL LIABILITIES (18+24)", "{f3_18}+{f3_24}", no="25", style="total"),
            _H("CURRENT ASSETS"),
            _F("f3_26", "Cash and bank balances", "{cash}", no="26"), _F("f3_27", "Investments (other than long-term) / fixed deposits", "{fd}", no="27"),
            _F("f3_28", "Receivables other than export", "{debtors}", no="28"), _F("f3_28b", "Export receivables", "{debtors_exp}"),
            _F("f3_30", "Inventory: (i) raw materials", "{st_rm}", no="30"), _F("f3_30b", "(ii) Stock-in-process", "{st_wip}"),
            _F("f3_30c", "(iii) Finished goods", "{st_fg}"), _F("f3_30d", "(iv) Other consumable spares", "{st_stores}"),
            _F("f3_31", "Advances to suppliers of raw materials & stores", "{adv_supp}", no="31"),
            _F("f3_32", "Advance payment of taxes", "{adv_tax}", no="32"), _F("f3_33", "Other current assets", "{oth_ca}", no="33"),
            _F("f3_34", "Total current assets", "{f3_26}+{f3_27}+{f3_28}+{f3_28b}+{f3_30}+{f3_30b}+{f3_30c}+{f3_30d}+{f3_31}+{f3_32}+{f3_33}", no="34", style="total"),
            _H("FIXED ASSETS"),
            _F("f3_35", "Gross block (land, building, machinery)", "{gross}", no="35"), _F("f3_36", "Depreciation to date", "{accdep}", no="36"),
            _F("f3_37", "Net block (35-36)", "{f3_35}-{f3_36}", no="37", style="sub"),
            _H("OTHER NON-CURRENT ASSETS"),
            _F("f3_38", "Investments / deposits / advances which are not current", "{invest}+{lt_dep}", no="38"),
            _F("f3_39", "Capital work-in-progress", "{cwip}", no="39"), _F("f3_40", "Other non-current assets", "{oth_nca}", no="40"),
            _F("f3_41", "Total other non-current assets", "{f3_38}+{f3_39}+{f3_40}", no="41", style="sub"),
            _F("f3_42", "Intangible assets / miscellaneous expenditure", "{intang}", no="42"),
            _F("f3_43", "TOTAL ASSETS (34+37+41+42)", "{f3_34}+{f3_37}+{f3_41}+{f3_42}", no="43", style="total"),
            _H("KEY FIGURES"),
            _F("f3_44", "Tangible net worth (24-42)", "{f3_24}-{f3_42}", no="44"), _F("f3_45", "Net working capital (34-10)", "{f3_34}-{f3_10}", no="45"),
            _F("f3_46", "Current ratio (34/10)", "DIVNA({f3_34},{f3_10})", no="46", kind="ratio"),
            _F("f3_47", "Total outside liabilities / tangible net worth (18/44)", "DIVNA({f3_18},{f3_44})", no="47", kind="ratio"),
        ]
        cs = "({cost_sales})"
        S["Form IV"] = [
            _H("A. CURRENT ASSETS"),
            _F("f4_1", "Raw materials", "{st_rm}", no="1"), _F("f4_1d", "Days' consumption", "DIVNA({st_rm}*365,{rm})", kind="days", style="memo"),
            _F("f4_2", "Other consumable spares", "{st_stores}", no="2"), _F("f4_2d", "Days' consumption", "DIVNA({st_stores}*365,{spares})", kind="days", style="memo"),
            _F("f4_3", "Stock-in-process", "{st_wip}", no="3"), _F("f4_3d", "Days' cost of production", "DIVNA({st_wip}*365,{cost_prod})", kind="days", style="memo"),
            _F("f4_4", "Finished goods", "{st_fg}", no="4"), _F("f4_4d", "Days' cost of sales", f"DIVNA({{st_fg}}*365,{cs})", kind="days", style="memo"),
            _F("f4_5", "Receivables other than export", "{debtors}", no="5"), _F("f4_5d", "Days' domestic sales", "DIVNA({debtors}*365,{sales_dom}+{oth_op})", kind="days", style="memo"),
            _F("f4_6", "Export receivables", "{debtors_exp}", no="6"), _F("f4_6d", "Days' export sales", "DIVNA({debtors_exp}*365,{sales_exp})", kind="days", style="memo"),
            _F("f4_7", "Advances to suppliers", "{adv_supp}", no="7"),
            _F("f4_8", "Other current assets including cash & bank", "{cash}+{fd}+{adv_tax}+{oth_ca}", no="8"),
            _F("f4_9", "Total current assets", "{f4_1}+{f4_2}+{f4_3}+{f4_4}+{f4_5}+{f4_6}+{f4_7}+{f4_8}", no="9", style="total"),
            _H("B. CURRENT LIABILITIES (other than bank borrowings for working capital)"),
            _F("f4_10", "Creditors for purchases", "{creditors}", no="10"), _F("f4_10d", "Days' purchases", "DIVNA({creditors}*365,{rm})", kind="days", style="memo"),
            _F("f4_11", "Advances from customers", "{adv_cust}", no="11"), _F("f4_12", "Statutory liabilities & provision for tax", "{stat_dues}+{prov_tax}", no="12"),
            _F("f4_13", "Other current liabilities (incl. short-term loans & term loan instalments)", "{oth_stb}+{cm_tl}+{oth_cl}", no="13"),
            _F("f4_14", "Total", "{f4_10}+{f4_11}+{f4_12}+{f4_13}", no="14", style="total"),
        ]
        S["Form V"] = [
            _H("FIRST METHOD OF LENDING"),
            _F("f5_1", "Total current assets (Form IV-9)", "{f4_9}", no="1"),
            _F("f5_2", "Other current liabilities (other than bank borrowings) (Form IV-14)", "{f4_14}", no="2"),
            _F("f5_3", "Working capital gap (1-2)", "{f5_1}-{f5_2}", no="3", style="sub"),
            _F("f5_4", "Minimum stipulated net working capital (25% of working capital gap)", "0.25*({f5_3}-{debtors_exp})", no="4"),
            _F("f5_5", "Actual / projected net working capital", "{tot_ca}-{tot_cl}", no="5"),
            _F("f5_6", "Item 3 minus item 4", "{f5_3}-{f5_4}", no="6"), _F("f5_7", "Item 3 minus item 5", "{f5_3}-{f5_5}", no="7"),
            _F("f5_8", "Maximum permissible bank finance (lower of 6 and 7)", "MAX(0,MIN({f5_6},{f5_7}))", no="8", style="total"),
            _F("f5_9", "Excess borrowing representing shortfall in NWC (4-5)", "MAX(0,{f5_4}-{f5_5})", no="9"),
            _H("SECOND METHOD OF LENDING"),
            _F("f5b_1", "Total current assets", "{f4_9}", no="1"), _F("f5b_2", "Other current liabilities (other than bank borrowings)", "{f4_14}", no="2"),
            _F("f5b_3", "Working capital gap (1-2)", "{f5b_1}-{f5b_2}", no="3", style="sub"),
            _F("f5b_4", "Minimum stipulated net working capital (25% of current assets, excluding export receivables)", "0.25*({f5b_1}-{debtors_exp})", no="4"),
            _F("f5b_5", "Actual / projected net working capital", "{tot_ca}-{tot_cl}", no="5"),
            _F("f5b_6", "Item 3 minus item 4", "{f5b_3}-{f5b_4}", no="6"), _F("f5b_7", "Item 3 minus item 5", "{f5b_3}-{f5b_5}", no="7"),
            _F("f5b_8", "Maximum permissible bank finance (lower of 6 and 7)", "MAX(0,MIN({f5b_6},{f5b_7}))", no="8", style="total"),
            _F("f5b_9", "Excess borrowing representing shortfall in NWC (4-5)", "MAX(0,{f5b_4}-{f5b_5})", no="9"),
            _H("TURNOVER METHOD (micro & small enterprises, limits up to Rs 5 crore)"),
            _F("f5c_1", "Net sales", "{net_sales}", no="1"), _F("f5c_2", "Working capital requirement (25% of turnover)", "0.25*{f5c_1}", no="2"),
            _F("f5c_3", "Minimum margin by borrower (5% of turnover)", "0.05*{f5c_1}", no="3"), _F("f5c_4", "Actual / projected net working capital", "{tot_ca}-{tot_cl}", no="4"),
            _F("f5c_5", "Bank finance (2 less higher of 3 and 4)", "MAX(0,{f5c_2}-MAX({f5c_3},{f5c_4}))", no="5", style="total"),
            _F("f5c_6", "Minimum bank finance at 20% of turnover", "0.2*{f5c_1}", no="6"),
            _H("COMPARISON"), _F("f5_lim", "Bank borrowing considered in these statements", "{bank_wc}", style="sub"),
        ]
        S["Form VI"] = [
            _H("1. SOURCES"),
            _F("f6_1a", "a. Net profit after tax", "MAX(0,{pat})", **N), _F("f6_1b", "b. Depreciation", "{dep}", **N),
            _F("f6_1c", "c. Increase in capital / subsidy / reserves other than profit", "MAX(0,{f6_eq})", **N),
            _F("f6_1d", "d. Increase in term liabilities", "MAX(0,{f6_tl})", **N),
            _F("f6_1e", "e. Decrease in fixed assets", "MAX(0,-{f6_fa})", **N), _F("f6_1f", "f. Decrease in other non-current assets", "MAX(0,-{f6_nca})", **N),
            _F("f6_1", "Total sources", "{f6_1a}+{f6_1b}+{f6_1c}+{f6_1d}+{f6_1e}+{f6_1f}", style="total", **N),
            _H("2. USES"),
            _F("f6_2a", "a. Net loss", "MAX(0,-{pat})", **N), _F("f6_2b", "b. Decrease in term liabilities", "MAX(0,-{f6_tl})", **N),
            _F("f6_2c", "c. Increase in fixed assets (including capital work-in-progress)", "MAX(0,{f6_fa})", **N),
            _F("f6_2d", "d. Increase in other non-current assets", "MAX(0,{f6_nca})", **N), _F("f6_2e", f"e. {dr_l} / capital withdrawn", "MAX(0,-{f6_eq})", **N),
            _F("f6_2", "Total uses", "{f6_2a}+{f6_2b}+{f6_2c}+{f6_2d}+{f6_2e}", style="total", **N),
            _H("3. SUMMARY"),
            _F("f6_3", "Long-term surplus (+) / deficit (-) (1-2)", "{f6_1}-{f6_2}", style="sub", **N),
            _F("f6_4", "Increase / (decrease) in current assets", d("tot_ca"), **N),
            _F("f6_5", "Increase / (decrease) in current liabilities other than bank borrowings", d("tot_cl") + "-" + d("bank_wc"), **N),
            _F("f6_6", "Increase / (decrease) in working capital gap", "{f6_4}-{f6_5}", style="sub", **N),
            _F("f6_7", "Net surplus (+) / deficit (-)", "{f6_3}-{f6_6}", style="sub", **N),
            _F("f6_8", "Increase / (decrease) in bank borrowings", d("bank_wc"), style="total", **N),
            _H("Workings"),
            _F("f6_eq", "Movement in net worth other than net profit", d("nw") + "-{pat}", style="memo", **N),
            _F("f6_tl", "Movement in term liabilities", d("tot_ltl"), style="memo", **N),
            _F("f6_fa", "Movement in fixed assets before depreciation", d("net", "cwip") + "+{dep}", style="memo", **N),
            _F("f6_nca", "Movement in other non-current assets", d("invest", "lt_dep", "oth_nca", "intang"), style="memo", **N),
        ]
        R = dict(kind="ratio"); PC = dict(kind="pct"); D = dict(kind="days")
        S["DSCR"] = [
            _H("Cash available for debt service"),
            _F("ds_pat", "Net profit after tax", "{pat}"), _F("ds_dep", "Add: depreciation", "{dep}"), _F("ds_int", "Add: interest on term loans", "{int_tl}"),
            _F("ds_a", "Total (A)", "{ds_pat}+{ds_dep}+{ds_int}", style="total"),
            _H("Debt service obligation"),
            _F("ds_int2", "Interest on term loans", "{int_tl}"), Row("ds_prin", "Repayment of term loans", "{t_prin}", hist="{cm_tl@-1}"),
            _F("ds_b", "Total (B)", "{ds_int2}+{ds_prin}", style="total"),
            _F("dscr", "Debt service coverage ratio (A / B)", "DIVNA({ds_a},{ds_b})", style="total", **R),
        ]
        vc = "({rm}+{spares}+{othmfg}+{power}*{#vp}+{wages}*{#vw}+{admin}*{#va}+{op_wip}-{cl_wip}+{op_fg}-{cl_fg})"
        S["Break-even"] = [
            _F("be_s", "Net sales", "{net_sales}", style="sub"),
            _F("be_v", "Variable cost (after stock changes)", vc), _F("be_c", "Contribution", "{be_s}-{be_v}", style="sub"),
            _F("be_f", "Fixed cost (including depreciation & interest)", "{cost_sales}+{admin}+{int_tl}+{int_wc}+{int_oth}-{be_v}"),
            _F("be_p", "Operating profit after interest", "{be_c}-{be_f}", style="sub"),
            _F("be_pct", "Break-even point (% of projected sales)", "DIVNA({be_f},{be_c})", style="total", **PC),
            _F("be_sales", "Break-even sales", "IF({be_c}<=0,0,DIV({be_f}*{be_s},{be_c}))", style="total"),
            _F("be_ms", "Margin of safety", "DIVNA({be_p},{be_c})", **PC),
        ]
        ebitda = "({ebit_op}+{dep})"
        S["Ratios"] = [
            _H("Liquidity"),
            _F("r_cr", "Current ratio", "DIVNA({tot_ca},{tot_cl})", **R), _F("r_qr", "Quick ratio", "DIVNA({tot_ca}-{inv},{tot_cl})", **R),
            _F("r_nwc", "Net working capital", "{tot_ca}-{tot_cl}"), _F("r_nwcp", "Net working capital / current assets", "DIVNA({r_nwc},{tot_ca})", **PC),
            _H("Leverage"),
            _F("r_tnw", "Tangible net worth", "{nw}-{intang}"), _F("r_tol", "Total outside liabilities / tangible net worth", "DIVNA({tot_ltl}+{tot_cl},{r_tnw})", **R),
            _F("r_tolq", "TOL / TNW treating unsecured loans as quasi-equity", "DIVNA({tot_ltl}+{tot_cl}-{unsec},{r_tnw}+{unsec})", **R),
            _F("r_de", "Debt / equity (long-term debt / tangible net worth)", "DIVNA({tl}+{cm_tl}+{unsec}+{oth_tl},{r_tnw})", **R),
            _H("Coverage"),
            _F("r_dscr", "Debt service coverage ratio", "{dscr}", **R), _F("r_icr", "Interest coverage ratio", f"DIVNA({ebitda},{{int_tl}}+{{int_wc}}+{{int_oth}})", **R),
            _F("r_facr", "Fixed asset coverage ratio", "DIVNA({net}+{cwip},{tl}+{cm_tl})", **R),
            _H("Profitability"),
            _F("r_gp", "Gross profit / net sales", "DIVNA({gp},{net_sales})", **PC), _F("r_ebitda", "EBITDA / net sales", f"DIVNA({ebitda},{{net_sales}})", **PC),
            _F("r_op", "Operating profit after interest / net sales", "DIVNA({op_after},{net_sales})", **PC), _F("r_np", "Net profit / net sales", "DIVNA({pat},{net_sales})", **PC),
            _F("r_roce", "Return on capital employed (EBIT / TNW + long-term debt + bank borrowing)", "DIVNA({ebit_op}+{nonop_inc}-{nonop_exp},{r_tnw}+{tot_ltl}+{cm_tl}+{bank_wc})", **PC),
            _F("r_ronw", "Return on net worth", "DIVNA({pat},{r_tnw})", **PC),
            _H("Efficiency"),
            _F("r_g", "Growth in net sales", "DIVNA({net_sales}-{net_sales@-1},{net_sales@-1})", nf=True, **PC),
            _F("r_at", "Net sales / total tangible assets", "DIVNA({net_sales},{tot_ast}-{intang})", **R),
            _F("r_inv", "Inventory holding (days of cost of sales)", "DIVNA({inv}*365,{cost_sales})", **D),
            _F("r_deb", "Debtors (days of sales)", "DIVNA(({debtors}+{debtors_exp})*365,{net_sales})", **D),
            _F("r_cred", "Creditors (days of material)", "DIVNA({creditors}*365,{rm})", **D),
            _F("r_be", "Break-even point (% of sales)", "{be_pct}", **PC),
        ]
        S["Checks"] = [
            _F("c_bs", "Balance sheet difference (liabilities - assets)", "{tot_liab}-{tot_ast}"),
            _F("c_f3", "Form III difference", "{f3_25}-{f3_43}"),
            _F("c_cf", "Cash flow closing balance less balance sheet cash", "{cf_close}-{cash}", nf=True),
            _F("c_ff", "Fund flow: change in bank borrowing plus net surplus", "{f6_7}+{f6_8}", nf=True),
            _F("c_nb", "Net block less depreciation schedule", "{net}-{fa_close}", nf=True),
            _F("c_pl", "Form II net profit less profit & loss account", "{f2_14}-{pat}"),
        ]
        return S

    # ---------- summaries ----------
    @property
    def proj(self): return range(self.H, self.N)

    def dscr_summary(self):
        ys = [y for y in self.proj if self.v("ds_b", y) > 1e-7]
        if not ys: return None
        a, b = sum(self.v("ds_a", y) for y in ys), sum(self.v("ds_b", y) for y in ys)
        return {"avg": a / b, "min": min(self.v("dscr", y) for y in ys), "years": len(ys)}

    def project_cost(self):
        """rows for cost of project and means of finance, in rupees"""
        p = self.case.get("project") or {}
        cost = [(l, float((p.get("cost") or {}).get(k, 0))) for k, l, _ in CLASSES]
        cost.append(("Working capital requirement", float((p.get("cost") or {}).get("wc", 0))))
        cost = [(l, v) for l, v in cost if v]
        m = p.get("means") or {}
        means = [("Promoter's contribution", float(m.get("own", 0))), ("Capital subsidy", float(m.get("subsidy", 0))),
                 ("Unsecured loans", float(m.get("unsec", 0))), ("Term loan from bank", float(m.get("tl", 0))),
                 ("Working capital loan from bank", float(m.get("wc", 0)))]
        return cost, [(l, v) for l, v in means if v]

    def viability(self):
        cost, _ = self.project_cost()
        tot = sum(v for _, v in cost) / self.u
        if tot <= 0 or not self.B: return None
        fixed = self.v("fa_add", 0)
        if fixed <= 0: return None
        fl = [-fixed] + [self.v("cfo", y) + self.v("cfi", y) + (fixed if y == 0 else 0) for y in self.proj]
        z = self.N - 1
        term = self.v("net", z) + self.v("tot_ca", z) - self.v("cash", z) - (self.v("tot_cl", z) - self.v("bank_wc", z) - self.v("cm_tl", z))
        fl[-1] += term
        npv = lambda r: sum(f / (1 + r) ** t for t, f in enumerate(fl))
        lo, hi, irr = -0.9, 10.0, None
        if npv(lo) > 0 > npv(hi):
            for _ in range(200):
                mid = (lo + hi) / 2
                if npv(mid) > 0: lo = mid
                else: hi = mid
            irr = mid
        cum, pay = -fixed, None
        for t, f in enumerate(fl[1:], 1):
            g = f - (term if t == len(fl) - 1 else 0)
            if cum + g >= 0 and pay is None and g > 0: pay = t - 1 + (-cum) / g
            cum += g
        return {"flows": fl, "terminal": term, "npv": npv(self.params["disc"]), "irr": irr, "payback": pay, "cost": fixed}

    def scenario(self, sales=0.0, rm=0.0, rate=0.0):
        c = copy.deepcopy(self.case)
        n = self.P
        if sales:
            if self.B: c["asm"]["a_util"] = [x * (1 + sales) for x in _pad(c["asm"].get("a_util"), n)]
            else:
                g = _pad(c["asm"].get("a_growth"), n)
                g[0] = ((1 + g[0] / 100) * (1 + sales) - 1) * 100
                c["asm"]["a_growth"] = g
        if rm: c["asm"]["a_rm"] = [x * (1 + rm) for x in _pad(c["asm"].get("a_rm"), n)]
        if rate:
            for k in ("a_wc_rate", "a_ex_rate"): c["asm"][k] = [x + rate if x else 0 for x in _pad(c["asm"].get(k), n)]
            for L in c["loans"]: L["rate"] = float(L["rate"]) + rate
        return Model(c)

    def sensitivity(self):
        out = []
        for nm, kw in (("Base case", {}), ("Sales lower by 5%", {"sales": -.05}), ("Sales lower by 10%", {"sales": -.10}),
                       ("Material cost higher by 5%", {"rm": .05}), ("Interest rate higher by 1%", {"rate": 1.0})):
            m = self.scenario(**kw) if kw else self
            d = m.dscr_summary()
            out.append((nm, m.v("pat", m.H), m.v("pat", m.N - 1), d["avg"] if d else None, d["min"] if d else None,
                        min(m.v("cash", y) for y in m.proj)))
        return out

    def review(self, bench=None):
        """points for the CA's attention: (level, title, detail)"""
        b = {**DEFAULT_BENCH, **(bench or {})}; out = []
        lab = lambda y: self.years[y]
        eps = max(0.02, 100 / self.u)
        def yrs(key, bad, fmt="{:.2f}", rng=None):
            return ", ".join(f"{lab(y)}: {fmt.format(self.v(key, y))}" for y in (rng or self.proj)
                             if self.v(key, y) is not None and bad(self.v(key, y)))
        for y in range(self.H):
            if abs(self.v("c_bs", y)) > eps:
                out.append(("bad", "Audited balance sheet does not tally", f"{lab(y)}: difference {self.v('c_bs', y):,.2f}. The projections carry this difference, so correct the financial data first."))
            rp = self.case["hist"].get("rep_pat") or []
            if y < len(rp) and float(rp[y] or 0) and abs(self.v("pat", y) - float(rp[y]) / self.u) > eps:
                out.append(("bad", "Net profit differs from audited accounts", f"{lab(y)}: computed {self.v('pat', y):,.2f}, audited {float(rp[y])/self.u:,.2f}."))
            if y and abs(self.v("op_wip", y) + self.v("op_fg", y) - self.v("st_wip", y - 1) - self.v("st_fg", y - 1)) > eps:
                out.append(("warn", "Opening stock is not equal to last year's closing stock", f"{lab(y)}"))
        neg = yrs("cash", lambda x: x < -eps)
        if neg: out.append(("bad", "Cash balance is negative", neg + ". More funds are needed, or change drawings, repayment, holding periods or the limit."))
        for y in self.proj:
            if abs(self.v("c_bs", y)) > eps and all(abs(self.v("c_bs", h)) <= eps for h in range(self.H)):
                out.append(("bad", "Projected balance sheet does not tally", lab(y))); break
        t = yrs("r_cr", lambda x: x < b["cr"])
        out.append(("warn", f"Current ratio below {b['cr']}", t) if t else ("ok", f"Current ratio is {b['cr']} or more in all projected years", ""))
        d = self.dscr_summary()
        if d:
            good = d["avg"] >= b["dscr_avg"] and d["min"] >= b["dscr_min"]
            out.append(("ok" if good else "warn", f"DSCR: average {d['avg']:.2f}, minimum {d['min']:.2f}", f"Benchmark: average {b['dscr_avg']}, minimum {b['dscr_min']}"))
        for key, nm, lim, bad in (("r_tol", "TOL / TNW above {}", b["tol"], lambda x: x > b["tol"] or x < 0),
                                  ("r_de", "Debt / equity above {}", b["de"], lambda x: x > b["de"] or x < 0),
                                  ("r_icr", "Interest coverage below {}", b["icr"], lambda x: x < b["icr"])):
            t = yrs(key, bad)
            if t: out.append(("warn", nm.format(lim) + (" (or net worth negative)" if key != "r_icr" else ""), t))
        over = [y for y in self.proj if self.v("bank_wc", y) > max(self.v("f5b_8", y), self.v("f5c_5", y)) + eps]
        if over: out.append(("warn", "Bank borrowing is above MPBF", "; ".join(f"{lab(y)}: borrowing {self.v('bank_wc', y):,.2f}, second method {self.v('f5b_8', y):,.2f}, turnover method {self.v('f5c_5', y):,.2f}" for y in over)))
        else: out.append(("ok", "Bank borrowing is within MPBF (second method or turnover method)", ""))
        t = yrs("r_g", lambda x: x > b["growth"] / 100, "{:.1%}", [y for y in self.proj if y > 0 and not (self.B and y == 0)])
        if t: out.append(("warn", f"Sales growth above {b['growth']:g}% needs a justification for the bank", t))
        t = yrs("pat", lambda x: x < 0, "{:,.2f}")
        if t: out.append(("warn", "Net loss is projected", t))
        z = self.N - 1
        if self.v("tot_ast", z) > 0 and self.v("cash", z) > 0.35 * self.v("tot_ast", z):
            out.append(("warn", "Large idle cash builds up", f"{lab(z)}: {self.v('cash', z) / self.v('tot_ast', z):.0%} of total assets. The bank may ask why the limit is needed; review growth, drawings and capital expenditure."))
        if self.case.get("tax_mode") == "Slab" and max(self.v("taxable", y) for y in self.proj) * self.u > 5e6:
            out.append(("warn", "Surcharge is not included in slab tax", "Taxable profit is above Rs 50 lakh in some years. Use the tax rate option instead."))
        return out


def _pad(v, n):
    v = [float(x or 0) for x in (v or [])]
    return (v + [v[-1] if v else 0.0] * n)[:n]


def set_defaults(case, keep=False):
    """fill assumptions from the last audited year"""
    n = int(case["proj_n"]) + (1 if case.get("est_year") and case["mode"] == "A" else 0)
    A = case["asm"]
    def put(k, val, vary=None):
        if keep and A.get(k): return
        A[k] = vary or [val] * n
    for k, _, kind, _, _ in ASM:
        put(k, 0.0)
    comp = is_company(case)
    rate = {"Private Limited Company": 25.168, "Public Limited Company": 25.168, "Partnership Firm": 31.2, "LLP": 31.2}.get(case["client"]["constitution"], 15.0)
    put_f = lambda k, v: A.__setitem__(k, [round(v, 2)] * n) if not (keep and any(A.get(k) or [])) else None
    put_f("a_taxrate", rate); put_f("a_wc_rate", 10.0); put_f("a_wcutil", 100.0)
    if case["mode"] == "A":
        m = Model(case); L = m.H - 1
        g = m.v("a_growth", L) if m.H > 1 else None
        put_f("a_growth", min(10.0, max(5.0, g * 100)) if g else 10.0)
        for k in ("a_rm", "a_spares", "a_power", "a_othmfg"): put_f(k, m.v(k, L) * 100)
        for k in ("a_rm_days", "a_wip_days", "a_fg_days", "a_deb_days", "a_cred_days"): put_f(k, m.v(k, L))
        put_f("a_wages_g", 8.0); put_f("a_admin_g", 6.0); put_f("a_oca_g", 5.0); put_f("a_ocl_g", 5.0); put_f("a_ex_rate", 10.0)
        put_f("a_limit", m.v("bank_wc", L) * m.u); put_f("a_draw", m.v("drawings", L) * m.u); put_f("a_nonop", m.v("nonop_inc", L) * m.u)
        put_f("a_ex_rep", m.v("cm_tl", L) * m.u)
        if m.v("unsec", L) > 0 and m.v("int_oth", L) > 0: put_f("a_unsec_rate", 0.0)
    else:
        put("a_util", 0, [min(90.0, 70.0 + 5 * i) for i in range(n)])
        put_f("a_price", 3.0); put_f("a_wages_g", 5.0); put_f("a_admin_g", 5.0)
        for k, v in (("a_rm_days", 30), ("a_wip_days", 3), ("a_fg_days", 10), ("a_deb_days", 30), ("a_cred_days", 15)): put_f(k, v)
    return case


def resize_assumptions(case):
    """when the period changes, extend the rates from the last year; amounts continue only for recurring lines"""
    n = int(case["proj_n"]) + (1 if case.get("est_year") and case["mode"] == "A" else 0)
    rec = {"a_nonop", "a_draw", "a_limit", "a_ex_rep", "a_othfin"}
    for k, _, kind, _, _ in ASM:
        v = [float(x or 0) for x in (case["asm"].get(k) or [])]
        fill = v[-1] if v and (kind != "amt" or k in rec) else 0.0
        case["asm"][k] = (v + [fill] * n)[:n]
    if case["mode"] == "B" and len(case["asm"]["a_util"]) == n:
        pass
    for L in case["loans"]: L["year"] = min(int(L["year"]), n - 1)


def apply_project(case, prof, opt):
    """prof: project profile dict (rupees, annual). opt: financing options. Fills a new-project case."""
    k = 1 + opt.get("escal", 0) / 100.0
    sc = opt.get("scale", 1.0)
    cost = {c: float(prof["cost"].get(c, 0) or 0) * k * sc for c in [x[0] for x in CLASSES] + ["wc"]}
    fixed, wc = sum(v for c, v in cost.items() if c != "wc"), cost["wc"]
    tot = fixed + wc
    own, sub = opt["own"] / 100, opt.get("subsidy", 0) / 100
    bank = max(0.0, 1 - own - sub)
    basis = max(1.0, float(prof.get("basis_util") or 100)) / 100
    T = float(prof.get("turnover") or 0) * sc * k
    case["mode"], case["hist_n"], case["est_year"] = "B", 0, False
    case["asm"], case["hist"] = {}, {}
    set_defaults(case); A = case["asm"]; n = int(case["proj_n"])
    pct = lambda x: round(float(x or 0) * sc * k / T * 100, 2) if T else 0.0
    A["a_rm"] = [pct(prof.get("raw"))] * n; A["a_power"] = [pct(prof.get("util_cost"))] * n
    case["base"] = {"cap_sales": T / basis, "wages": float(prof.get("wages") or 0) * sc * k,
                    "admin": float(prof.get("rent") or 0) * k * sc + float(prof.get("other_exp") or 0) * k * sc}
    for c, _, _ in CLASSES: A["a_add_" + c] = [cost[c]] + [0.0] * (n - 1)
    A["a_cap"] = [tot * own] + [0.0] * (n - 1); A["a_subsidy"] = [tot * sub] + [0.0] * (n - 1)
    A["a_limit"] = [wc * bank] * n; A["a_wc_rate"] = [opt["rate"]] * n
    tl = fixed * bank
    case["loans"] = [{"name": "Term loan", "amount": tl, "rate": opt["rate"], "tenure": int(opt["tenure"]), "morat": int(opt["morat"]),
                      "year": 0, "month": 0, "type": "Equal principal"}] if tl else []
    case["facilities"] = ([{"facility": "Term loan", "bank": case["client"].get("bank", ""), "existing": 0, "outstanding": 0, "proposed": tl, "rate": opt["rate"], "security": "Hypothecation of assets created"}] if tl else []) + \
                         ([{"facility": "Cash credit", "bank": case["client"].get("bank", ""), "existing": 0, "outstanding": 0, "proposed": wc * bank, "rate": opt["rate"], "security": "Hypothecation of stock and book debts"}] if wc * bank else [])
    case["project"] = {"name": prof["name"], "category": prof.get("category", ""), "source": prof.get("source", ""), "url": prof.get("url", ""),
                       "capacity": prof.get("capacity", ""), "note": prof.get("note", ""), "cost": cost,
                       "means": {"own": tot * own, "subsidy": tot * sub, "tl": tl, "wc": wc * bank}}
    if not case["client"]["business"]: case["client"]["business"] = prof["name"]
    return case
# =====================================================================
#  SECTION 3 - IMPORT OF AUDITED DATA (Excel, PDF, Word, CSV)
# =====================================================================
RULES = [(re.compile(p, re.I), k) for p, k in [
    (r"^\s*(grand\s+)?total|^sub.?total|^gross (profit|loss)|^net (current|worth)|profit before|earning.* per|^(basic|diluted)\b", "#ignore"),
    (r"(net )?(profit|loss).*(after tax|for the (year|period))|^net (profit|loss)|^pat\b", "rep_pat"),
    (r"export.*(sale|revenue)|(sale|revenue).*export", "sales_exp"),
    (r"other operating (income|revenue)|job.?work (income|receipt|charges received)", "oth_op"),
    (r"revenue from operation|^(net |gross )?sales\b|^turnover|sale of (product|service|good)|domestic sale|sales? account", "sales_dom"),
    (r"accumulated depreciation|depreciation (fund|reserve|to date)|less.*depreciation", "accdep"),
    (r"depreciation", "dep"),
    (r"change.*(inventor|stock)", "#change"),
    (r"opening.*(wip|work.?in|process)", "op_wip"), (r"opening.*(raw|material)", "#op_rm"), (r"opening stock|opening inventor", "op_fg"),
    (r"raw material.*(consum)|cost of material|material consumed|purchase|cost of goods", "rm"),
    (r"(stores|spares).*(consum|expens)|packing|consumable", "spares"),
    (r"power|electric|fuel|\bdiesel|gas (charge|expense|bill)|coal\b", "power"),
    (r"director.*remuner|salar", "admin"), (r"wages|employee benefit|labou?r|staff", "wages"),
    (r"factory|manufacturing exp|direct exp|job.?work|freight inward|carriage inward|processing charge", "othmfg"),
    (r"interest.*(term loan|on loan|machinery|vehicle)", "int_tl"), (r"interest.*(late|\bgst\b|\btds\b|delayed|statutory)", "admin"), (r"interest.*(cash credit|\bcc\b|\bod\b|overdraft|working capital|bank)", "int_wc"),
    (r"finance cost|bank (charge|commission)|processing fee|interest (paid|expens|to)|interest on (unsecured|deposit|partner)|^interest( a/?c)?$|loan process", "int_oth"),
    (r"deferred tax liabilit", "dtl"), (r"deferred tax asset", "oth_nca"), (r"deferred tax", "dtax"),
    (r"provision for (income.?)?tax|income tax payable|current tax liab", "prov_tax"),
    (r"current tax|income tax(?!.*(refund|advance|receiv))|tax expense", "tax"),
    (r"other income|interest (received|income|on (fd|fixed|deposit|bank|income tax ref))|discount received|non.?operating income|commission received", "nonop_inc"),
    (r"loss on sale|exceptional|non.?operating exp", "nonop_exp"),
    (r"drawing|dividend", "drawings"),
    (r"advance.*tax|\btds\b.*(receiv|asset)|\btcs\b|income.?tax refund|tax.*receivable", "adv_tax"),
    (r"advance.*(customer|part(y|ies) .*cr)|customer.*advance", "adv_cust"), (r"advance.*supplier|supplier.*advance", "adv_supp"),
    (r"statutory|gst (payable|liab)|duties.*tax|tds payable|professional tax payable|provident fund payable", "stat_dues"),
    (r"current maturit|instal.*within|due within", "cm_tl"),
    (r"other short.?term borrow", "oth_stb"), (r"cash credit|bank.*\b(cc|od|occ)\b|overdraft|\bcc a/?c|\bod a/?c|working capital (loan|borrow)|short.?term borrow", "bank_wc"),
    (r"unsecured loan|loan.*(director|partner|relative|member|friend)", "unsec"),
    (r"long.?term loans? (and|&) advance", "lt_dep"), (r"short.?term loans? (and|&) advance", "oth_ca"),
    (r"finance.*(vehicle|car)|(vehicle|car|auto|machinery|equipment|housing|home) (loan|finance)|\bbank\b.*loan|loan.*\bbank\b|finance (ltd|limited|co)|finserv|\bnbfc\b", "tl"), (r"term loan|secured loan|long.?term borrow|vehicle loan|car loan|machinery loan", "tl"),
    (r"other long.?term liab|long.?term provision", "oth_tl"),
    (r"trade payable|sundry creditor|creditors?\b", "creditors"),
    (r"other current liab|short.?term provision|outstanding exp|provisions?$|expenses payable|audit fees? payable", "oth_cl"),
    (r"share capital|capital account|partner.*capital|proprietor.*capital|^capital$", "capital"),
    (r"subsid|grant", "subsidy"), (r"reserve|surplus|retained|current account.*partner|partner.*current", "reserves"),
    (r"capital work|\bcwip\b", "cwip"), (r"gross block|property, plant|fixed assets?|tangible assets?(?<!in)", "gross"), (r"intangible|goodwill|preliminary exp|miscellaneous expenditure", "intang"),
    (r"non.?current invest", "invest"), (r"current invest|fixed deposit|\bfdr?\b|term deposit", "fd"), (r"investment", "invest"),
    (r"trade receivable|sundry debtor|debtors?\b", "debtors"),
    (r"(stock|inventor).*(raw)|raw material", "st_rm"), (r"work.?in.?(progress|process)|\bwip\b", "st_wip"),
    (r"(stock|inventor).*(store|spare)|stores (and|&) spare", "st_stores"),
    (r"finished goods?|stock.?in.?(trade|hand)|closing stock|inventor(y|ies)", "st_fg"),
    (r"cash|\bbank\b|current account|\bupi\b|wallet", "cash"),
    (r"security deposit|long.?term (loan|advance)|deposit", "lt_dep"), (r"other non.?current asset", "oth_nca"),
    (r"loans? (and|&) advance|other current asset|prepaid|gst (receiv|input|credit)|balance with (rev|gov)|short.?term loan", "oth_ca"),
    (r"admin|selling|office|rent|telephone|travel|insurance|audit fee|legal|professional|printing|commission|advertis|repair|other expens|miscellaneous exp|conveyance|freight outward|discount allowed|rates", "admin"),
]]
NUM = re.compile(r"^\(?-?\s*(?:rs\.?|\u20b9)?\s*[\d,]*\.?\d+\)?\s*(?:cr|dr)?\.?$", re.I)


def to_num(x):
    if isinstance(x, bool) or x is None: return None
    if isinstance(x, (int, float)): return None if x != x else float(x)
    t = str(x).strip().replace("\u2212", "-")
    if t in ("-", "--", "\u2013", "\u2014", "nil", "Nil", "NIL"): return 0.0
    if not t or not NUM.match(t): return None
    neg = t.startswith("(") or "-" in t
    d = re.sub(r"[^\d.]", "", re.sub(r"rs\.", "", t, flags=re.I))
    try: return -float(d) if neg else float(d)
    except ValueError: return None


def detect_unit(text):
    t = text.lower()
    if re.search(r"(in|rs\.?|\u20b9|amount)[^a-z]{0,6}(in )?lakhs?|\blacs?\b", t): return "Lakhs"
    if re.search(r"in[^a-z]{0,6}crores?", t): return "Crores"
    if re.search(r"in[^a-z]{0,6}(thousands?|'?000)", t): return "Thousands"
    return "Rupees"


FYRX = re.compile(r"(?:31(?:st)?[\s./-]*(?:03|3|mar(?:ch)?)[\s.,/-]*(20\d\d|\d\d)\b)|(?:\b(20\d\d)\s*[-\u2013/]\s*(20\d\d|\d\d)\b)", re.I)


def fy_of(t):
    if isinstance(t, (datetime.datetime, datetime.date)): return t.year if t.month == 3 else None
    m = FYRX.search(str(t))
    if not m: return None
    if m[1]: return int(m[1]) if len(m[1]) == 4 else 2000 + int(m[1])
    e = int(m[3]) if len(m[3]) == 4 else 2000 + int(m[3])
    return e if e == int(m[2]) + 1 else None


# ---------- values of formulas that were never calculated in Excel ----------
class Sheets:
    """cell values of a workbook; works out simple formulas when Excel has not stored a result"""
    def __init__(s, path):
        s.v = openpyxl.load_workbook(path, data_only=True); s.f = openpyxl.load_workbook(path); s.memo, s.failed, s.busy = {}, 0, set()
    def get(s, sh, r, c):
        k = (sh, r, c)
        if k in s.memo: return s.memo[k]
        if sh not in s.f.sheetnames: raise ValueError(sh)
        a = s.v[sh].cell(r, c).value; b = s.f[sh].cell(r, c).value
        if a is None and isinstance(b, str) and b.startswith("="):
            if k in s.busy: raise ValueError("circular")
            s.busy.add(k)
            try: a = s.calc(b, sh)
            except RecursionError: raise
            except Exception: s.failed += 1; a = None
            finally: s.busy.discard(k)
        s.memo[k] = a; return a
    def rng(s, ref, sh):
        if "!" in ref: sh, ref = ref.rsplit("!", 1); sh = sh.strip("'").replace("''", "'")
        ref = ref.replace("$", ""); ws = s.f[sh]
        c1, r1, c2, r2 = openpyxl.utils.range_boundaries(ref)
        return [s.get(sh, r, c) for r in range(r1 or 1, min(r2 or ws.max_row, ws.max_row) + 1) for c in range(c1 or 1, min(c2 or ws.max_column, ws.max_column) + 1)] if ":" in ref else [s.get(sh, r1, c1)]
    def calc(s, f, sh):
        from openpyxl.formula import Tokenizer
        flat = lambda a: [z for x in a for z in (flat(x) if isinstance(x, list) else [x])]
        num = lambda a: [x for x in flat(a) if isinstance(x, (int, float)) and not isinstance(x, bool)]
        def crit(c):
            m = re.match(r"^(<=|>=|<>|<|>|=)?(.*)$", str(c), re.S); op, t = m[1] or "=", m[2]; n = to_num(t)
            def ok(x):
                if op in ("=", "<>"):
                    e = (x == n) if n is not None and isinstance(x, (int, float)) else re.fullmatch(re.escape(t).replace(r"\*", ".*").replace(r"\?", "."), str(x if x is not None else ""), re.I) is not None
                    return e if op == "=" else not e
                return isinstance(x, (int, float)) and n is not None and {"<": x < n, ">": x > n, "<=": x <= n, ">=": x >= n}[op]
            return ok
        def sumifs(t, *a):
            keep = [True] * len(t)
            for r, c in zip(a[::2], a[1::2]): o = crit(c); keep = [k and o(x) for k, x in zip(keep, r)]
            return sum(num([x for k, x in zip(keep, t) if k]))
        one = lambda x: (x[0] if len(x) == 1 else x) if isinstance(x, list) else x
        z = lambda x: 0 if x is None or x == "" else x
        F = {"SUM": lambda *a: sum(num(list(a))), "ABS": lambda x: abs(x), "MAX": lambda *a: max(num(list(a)) or [0]), "MIN": lambda *a: min(num(list(a)) or [0]), "ROUND": lambda x, d=0: round(x + (1e-9 if x > 0 else -1e-9), int(d)),
             "IF": lambda c, a=True, b=False: a if c else b, "AND": lambda *a: all(flat(list(a))), "OR": lambda *a: any(flat(list(a))), "SUBTOTAL": lambda n, *a: sum(num(list(a))) if n in (9, 109) else 1 / 0,
             "SUMIFS": sumifs, "SUMIF": lambda r, c, t=None: sumifs(t if t is not None else r, r, c), "N": lambda x: x if isinstance(x, (int, float)) else 0, "IFERROR": lambda a, b=0: a, "ROUNDUP": lambda x, d=0: math.copysign(math.ceil(abs(x) * 10 ** d) / 10 ** d, x), "ROUNDDOWN": lambda x, d=0: math.trunc(x * 10 ** d) / 10 ** d}
        out, depth = [], []
        for t in Tokenizer(f).items:
            if t.type == "OPERAND":
                if t.subtype == "RANGE": v = f"R({t.value!r})" if ":" in t.value else f"Z(R({t.value!r})[0])"
                elif t.subtype == "NUMBER": v = repr(float(t.value))
                elif t.subtype == "TEXT": v = repr(t.value[1:-1].replace('""', '"'))
                elif t.subtype == "LOGICAL": v = t.value.title()
                else: raise ValueError(t.value)
                out.append(v)
            elif t.type == "FUNC" and t.subtype == "OPEN":
                n = t.value[:-1].upper()
                if n not in F: raise ValueError(n)
                out.append(f"F[{n!r}](")
            elif t.type == "FUNC" or t.type == "PAREN": out.append(")" if t.subtype == "CLOSE" else "(")
            elif t.type == "SEP": out.append(",")
            elif t.type == "OPERATOR-INFIX":
                if t.value not in ("+", "-", "*", "/", "^", "=", "<>", "<", ">", "<=", ">="): raise ValueError(t.value)
                out.append({"^": "**", "=": "==", "<>": "!="}.get(t.value, t.value))
            elif t.type == "OPERATOR-PREFIX": out.append(t.value)
            elif t.type == "OPERATOR-POSTFIX": out.append("/100")
            elif t.type == "WHITE-SPACE": pass
            else: raise ValueError(t.type)
        return eval("".join(out), {"__builtins__": {}}, {"F": F, "R": lambda r: s.rng(r, sh), "Z": z})


def _pdf_columns(pdf):
    """rows of a text PDF, with every amount placed under its own column heading; None when no headings are found"""
    LAB = re.compile(r"^(particulars?|liabilit\w*|(capital|equity|funds?).{0,5} (and|&) liabilit\w*|assets?|expen[sc]es?|incomes?|expenditures?)$", re.I)
    AMT = re.compile(r"^(amount.*|rs\.?|rupees|total|(long|short|non).?(term|current)|current|debit|credit|(current|previous) year)$", re.I)
    out, cols, found = [], None, 0
    for pg in pdf.pages[:120]:
        lines = {}
        for w in pg.extract_words(use_text_flow=False, keep_blank_chars=False):
            k = next((k for k in lines if abs(k - w["bottom"]) < 2.5), w["bottom"]); lines.setdefault(k, []).append(w)
        for k in sorted(lines):
            ph = []; dated = bool(fy_of(" ".join(w["text"] for w in sorted(lines[k], key=lambda w: w["x0"]))))
            for w in sorted(lines[k], key=lambda w: w["x0"]):
                t, isn = w["text"], to_num(w["text"]) is not None and not re.fullmatch(r"[-\u2013\u2014]+", w["text"]) and not (dated and not re.search("[,.]", w["text"]))
                if ph and not isn and not ph[-1][3] and w["x0"] - ph[-1][2] < max(5.5, .62 * (w["bottom"] - w["top"])): ph[-1] = (ph[-1][0] + " " + t, ph[-1][1], w["x1"], False)
                else: ph.append((t, w["x0"], w["x1"], isn))
            txt = " ".join(p[0] for p in ph); mid = lambda p: (p[1] + p[2]) / 2
            years = [p for p in ph if not p[3] and fy_of(p[0]) and len(p[0]) < 45]; labs = [p for p in ph if LAB.match(p[0])]; amts = [p for p in ph if AMT.match(p[0]) and not p[3]]
            nn = [p for p in ph if p[3]]
            if NOTE1([txt]) and not len(nn) > 1: out.append([txt]); continue
            tm = [p for p in amts if re.match("(long|short|non)", p[0], re.I)]
            if not nn and cols and len(tm) >= 2 and len({re.sub(r"\W", "", p[0].lower()) for p in tm}) >= 2:       # long-term / short-term under each year
                yc = [c for c in cols if c[2]]
                if yc:
                    lab = [c for c in cols if c[3]][:1]; new = [(mid(p), p[1], min(yc, key=lambda c: abs(c[0] - mid(p)))[2], False, p[0]) for p in amts]
                    cols = lab + new; out.append([None] * len(lab) + [c[2] for c in new]); out.append([None] * len(lab) + [c[4] for c in new]); continue
            if not nn and (len({fy_of(p[0]) for p in years}) >= 2 or (labs and (amts or years)) or len(labs) >= 2):
                cols = [(mid(p), p[1], p[0] if p in years else None, p in labs, p[0]) for p in ph if p in years or p in labs or p in amts]
                if not any(c[3] for c in cols): cols = [(0.0, 0.0, None, True, "Particulars")] + cols
                if len({fy_of(c[2]) for c in cols if c[2]}) < 2:          # one year: keep a place for ledger amounts written in an inner column
                    cols = [z for c in cols for z in ([c] if c[3] else [(c[1] - 45, c[1] - 90, None, False, None), c])]
                found += 1; out.append([c[4] for c in cols]); continue
            if not cols or not nn: out.append([txt] if not cols or len(ph) < 2 or not any(c[3] for c in cols[1:]) else None)
            if out and out[-1] is None: out.pop()
            elif not cols or not nn: continue
            row = [None] * len(cols); num = [i for i, c in enumerate(cols) if not c[3]]; lc = [i for i, c in enumerate(cols) if c[3]]
            if not num: num = [i + 1 for i in lc if i + 1 < len(cols)] or [len(cols) - 1]
            for p in ph:
                if p[3]:
                    i = min(num, key=lambda i: abs(cols[i][0] - mid(p))); v = to_num(p[0])
                    if cols[i][4] is None and i + 1 < len(cols) and p[2] > cols[i + 1][1] - 2: i += 1
                    elif cols[i][4] is not None and i and cols[i - 1][4] is None and p[2] < cols[i][1] - 2: i -= 1
                    near = min(abs(cols[i][0] - mid(p)), abs(cols[i][0] - p[2]))
                    if abs(v) < 100 and v == int(v) and "." not in p[0] and near > 32: continue           # a note number
                    if row[i] is None: row[i] = p[0]
                else:
                    i = max([i for i in lc if cols[i][1] - 60 <= p[1]] or lc[:1], key=lambda i: (abs(cols[i][1] - p[1]) < 1e9, -abs(cols[i][1] - p[1])) if len(lc) > 1 else 0)
                    row[i] = (row[i] + " " + p[0]) if row[i] else p[0]
            out.append(row)
    return out if found else None


def _grids(path, info=None):
    ext = os.path.splitext(path)[1].lower(); info = info if info is not None else {}
    if ext in (".xlsx", ".xlsm"):
        wb = Sheets(path); out = []
        for ws in wb.f.worksheets:
            if ws.sheet_state != "visible": continue
            g = []
            for r in range(1, min(ws.max_row, 5000) + 1):
                row = []
                for c in range(1, min(ws.max_column, 40) + 1):
                    v = wb.get(ws.title, r, c)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        nf = str(ws.cell(r, c).number_format)                    # Tally writes Dr / Cr in the number format
                        if re.search(r'"?\s*Cr\b', nf): v = f"{v:.2f} Cr"
                        elif re.search(r'"?\s*Dr\b', nf): v = f"{v:.2f} Dr"
                    elif isinstance(v, str): v = v.replace("\u00a0", " ").strip() or None
                    row.append(v)
                g.append(row)
            for m in ws.merged_cells.ranges:
                if m.min_row == m.max_row <= len(g) and fy_of(g[m.min_row - 1][m.min_col - 1] or ""):
                    for c in range(m.min_col, min(m.max_col, len(g[m.min_row - 1]))): g[m.min_row - 1][c] = g[m.min_row - 1][m.min_col - 1]
            out.append((ws.title, g))
        info["failed"] = wb.failed
        return out
    if ext == ".xls":
        import xlrd
        wb = xlrd.open_workbook(path)
        return [(s.name, [[(c.value if c.value != "" else None) for c in s.row(i)] for i in range(s.nrows)]) for s in wb.sheets()]
    if ext == ".csv":
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            return [("CSV", [[(c or None) for c in r] for r in csv.reader(f)])]
    if ext == ".docx":
        d = docx.Document(path)
        out = []
        for i, t in enumerate(d.tables):
            g = []
            for r in t.rows:
                row, last = [], None
                for c in r.cells:                                  # a merged cell is repeated by Word: keep its text once, but a year heading over all its columns
                    v = re.sub(r"\s+", " ", c.text).strip() or None
                    row.append(None if c._tc is last and not (v and len(v) < 60 and fy_of(v)) else v); last = c._tc
                g.append(row)
            out.append((f"Table {i+1}", g))
        return out
    if ext == ".pdf":
        out, chars = [], 0
        with pdfplumber.open(path) as pdf:
            g = _pdf_columns(pdf)
            if g and sum(1 for r in g for c in r if to_num(c) is not None) >= 6: return [("PDF", g)]
            for n, pg in enumerate(pdf.pages[:80], 1):
                txt = pg.extract_text() or ""; chars += len(txt.strip()); g = []
                for line in txt.splitlines():
                    two = re.match(r"^(.*?[A-Za-z][^\d]*?)\s+(\(?[\d,]{4,}(?:\.\d+)?\)?)\s+((?!Cr\b|Dr\b)[A-Za-z].*?[A-Za-z).])\s+(\(?[\d,]{4,}(?:\.\d+)?\)?)$", line.strip())
                    if two and not fy_of(line): g.append([two[1], two[2], two[3], two[4]]); continue
                    tk = line.split(); nums = []
                    while tk and to_num(tk[-1]) is not None: nums.insert(0, tk.pop())
                    if fy_of(line) and not (tk and nums and len(nums) > 1 and max(abs(to_num(x)) for x in nums) > 9999):
                        ys = [m.group(0) for m in FYRX.finditer(line)]
                        g.append([re.sub(r"\d", "", line)]); g.append([None] + ys); continue
                    g.append([" ".join(tk) or None] + nums)
                top = " ".join(txt.splitlines()[:8]).lower()
                tag = "Notes" if re.search(r"notes? (to|forming|on)|schedules? (to|forming)", top) else "Balance Sheet" if "balance sheet" in top else "Profit & Loss" if re.search(r"profit (and|&) loss|trading|income (and|&) expend", top) else ""
                out.append((f"Page {n}" + (f" - {tag}" if tag else ""), g))
        if chars < 40:
            raise ValueError("This PDF is a scanned image, so it has no readable text. Use the Excel or a text PDF of the accounts, or type the figures in the grid.")
        return out
    raise ValueError("This file type is not supported. Use Excel, CSV, PDF or Word (.docx).")


_st = {"st_rm", "st_wip", "st_fg", "st_stores"}
_dir = {"rm", "spares", "power", "wages", "othmfg", "op_fg", "op_wip", "#op_rm"} | _st
_ind = {"admin", "int_tl", "int_wc", "int_oth", "dep", "nonop_exp", "tax", "dtax"}
_cl = {"creditors", "adv_cust", "stat_dues", "prov_tax", "cm_tl", "oth_cl", "bank_wc", "oth_stb"}
_ca = {"cash", "fd", "debtors", "debtors_exp", "adv_supp", "adv_tax", "oth_ca"} | _st
_inc = {"sales_dom", "sales_exp", "oth_op", "nonop_inc"} | _st
# groups: (name, default head, heads allowed for the ledgers inside, type)
SECTIONS = [(re.compile(r"^(?:" + p + r")\s*$", re.I), d, a, t) for p, d, a, t in [
    (r"(other )?direct expen[sc]es?|(other )?(manufacturing|factory|production|operating) expen[sc]es?|.*direct / manufacturing expenses?", "othmfg", _dir, "PL"),
    (r"in-?direct expen[sc]es?|other expen[sc]es?|(office|general|establishment|admin\w*|selling|sales|distribution|marketing|operating|other)( ?(,|and|&|/) ?(office|general|establishment|admin\w*|selling|distribution|marketing|other))* (expen[sc]es?|overheads?|costs?)", "admin", _ind, "PL"),
    (r"employees?.{0,3} (benefits?|remuneration|cost).*|payments? to (and provisions for )?employees", "wages", {"wages"}, "PL"),
    (r"(finance|financial|interest)( and finance)? (costs?|charges|expenses?)", "int_oth", {"int_tl", "int_wc", "int_oth"}, "PL"),
    (r"purchases?( accounts?| a/c)?|purchases? of (stock.?in.?trade|traded goods|goods)", "rm", {"rm"}, "PL"),
    (r"sales( accounts?| a/c)?|revenue from operations.*", "sales_dom", {"sales_dom", "sales_exp", "oth_op"}, "PL"),
    (r"direct incomes?", "oth_op", {"oth_op"}, "PL"), (r"(in-?direct|other|miscellaneous|non.?operating) incomes?", "nonop_inc", {"nonop_inc"}, "PL"),
    (r"(partners?'?s?'?|proprietor'?s?'?|members?'?s?'?|owners?'?s?'?)?\s*(fixed )?capital( accounts?| a/cs?)?|(proprietor|partner|owner)s?'?s? funds?", "capital", {"capital", "reserves", "#draw"}, "BS"),
    (r"reserves?( ?(and|&) ?surplus)?", "reserves", {"reserves", "subsidy"}, "BS"),
    (r"profit ?(and|&) ?loss( a/?c| account)?", "reserves", {"reserves"}, "BS"),
    (r"loans?( funds?)?( \(liabilit\w+\))?|borrowings?", "tl", {"tl", "bank_wc", "unsec", "oth_stb", "cm_tl"}, "BS"), (r"secured loans?", "tl", {"tl", "bank_wc", "cm_tl"}, "BS"), (r"(other )?un-?secured loans?", "unsec", {"unsec"}, "BS"),
    (r"bank (od|occ|cc)( a/?cs?| accounts?)?", "bank_wc", {"bank_wc"}, "BS"), (r"long.?term borrowings?", "tl", {"tl", "unsec"}, "BS"), (r"short.?term borrowings?", "bank_wc", {"bank_wc", "oth_stb", "unsec", "cm_tl"}, "BS"),
    (r"(sundry |trade )?(creditors?|payables?).{0,30}", "creditors", {"creditors"}, "BS"), (r"duties ?(and|&) ?taxes|statutory (dues|liabilities)( payable)?", "stat_dues", {"stat_dues"}, "BS"),
    (r"(other |short.?term )?provisions?", "oth_cl", {"prov_tax", "oth_cl", "stat_dues"}, "BS"), (r"(other )?current liabilit\w+( ?(and|&) ?provisions?)?", "oth_cl", _cl, "BS"),
    (r"(other )?non.?current liabilit\w+", "oth_tl", {"tl", "unsec", "oth_tl", "dtl"}, "BS"),
    (r"(tangible |net )?fixed assets?|property,? plant.*|tangible assets?", "gross", {"gross", "accdep", "cwip", "intang"}, "BS"), (r"(non.?current )?investments?", "invest", {"invest", "fd"}, "BS"),
    (r"(closing )?stock.?in.?(hand|trade)|closing stock|inventor(y|ies)", "st_fg", _st, "BS"), (r"(security |long.?term )?deposits?( \(asset\w*\))?|long.?term loans? (and|&) advances?", "lt_dep", {"lt_dep", "fd"}, "BS"),
    (r"(short.?term )?loans? ?(and|&) ?advances?( \(asset\w*\))?", "oth_ca", {"oth_ca", "adv_supp", "adv_tax", "lt_dep"}, "BS"), (r"(sundry |trade )?(debtors?|receivables?).{0,30}", "debtors", {"debtors", "debtors_exp"}, "BS"),
    (r"cash.?(in|on|at).?hand|cash (and|&) (cash equivalents?|bank.*)|bank (accounts?|balances?)|cash (and|&) bank balances?", "cash", {"cash", "fd"}, "BS"), (r"misc\w*\.? expen\w+ \(asset\)", "intang", {"intang"}, "BS"),
    (r"other current assets?", "oth_ca", _ca - _st, "BS"), (r"current assets?(,? loans? ?(and|&) ?advances?)?", "oth_ca", _ca, "BS"), (r"(other )?non.?current assets?", "oth_nca", {"gross", "accdep", "cwip", "invest", "lt_dep", "oth_nca", "intang"}, "BS"),
]]
EXACT = {re.sub(r"[^a-z0-9]", "", l.lower()): k for k, l, _ in HEADS}
PREFIX = re.compile(r"^\s*(to|by|less|add)\s*[:.\-]*\s*$", re.I)
TOTAL = re.compile(r"^\s*(grand |sub.?)?totals?\b(?! outstanding)|^gross (profit|loss)|^net current|profits? before|^profit.*before|\bearnings? per|^(basic|diluted)\b|^(grand|sub).?total|^difference in opening|^c/[fo]\b|^b/[fd]\b", re.I)
NETP = re.compile(r"^nett? ?(profit|loss|surplus)|(profit|loss|surplus).{0,12}(for the (year|period)|after tax)|^pat\b|excess of (income|expend)", re.I)
RETURN = re.compile(r"(sales?|purchases?).{0,6}returns?|returns? (in|out)ward|(credit|debit) notes?", re.I)
LABELS = {"#unmapped": "Choose a head", "#ignore": "Ignore", "#change": "Change in inventories (opening less closing)", "#op_rm": "Opening stock - raw material", "#draw": "Drawings (deducted from capital)"}


def clean_label(t):
    l = re.sub(r"^\s*(\(?(?:[a-z]|\d{1,3}|[ivx]{1,5})[).:]\s*|\(?(?:\d{1,3}|[ivx]{2,5})\)?\s+|[-\u2022*]\s*)+", "", str(t).strip(), flags=re.I)
    l = re.sub(r"^(to|by|less|add)\s*[:.\-]*\s+", "", l, flags=re.I)
    return re.sub(r"\s+", " ", l).strip(" :-")


def section_of(label):
    l = clean_label(re.sub(r"^notes?\s*(no\.?)?\s*\d*\w?\s*(\(\w+\))*\s*[:.\-]*\s*", "", clean_label(label), flags=re.I) if re.match(r"\s*note", str(label), re.I) else label)
    return next((s for s in SECTIONS if s[0].match(l)), None)


def _nature(k):
    return {"#change": "P", "#op_rm": "P", "#draw": "L"}.get(k) or HEAD_NATURE.get(k, "")


def guess_head(label, stype=None, side=None, sec=None, after_gp=False, signed=None):
    """side: 'exp' / 'inc' in the profit & loss account, 'L' / 'A' in the balance sheet"""
    l = clean_label(label); ex = EXACT.get(re.sub(r"[^a-z0-9]", "", l.lower()))
    if ex and stype != "BS" or ex and _nature(ex) in "LA": return ex
    if len(l) < 2 or TOTAL.search(l): return "#ignore"
    if stype != "BS" and re.search(r"opening.*(stock|inventor|material|wip|process|goods)", l, re.I) or stype is None and signed is not None and sec and sec[1] == "st_fg":
        return "#op_rm" if re.search("raw|material", l, re.I) else "op_wip" if re.search("wip|process|progress", l, re.I) else "op_fg"
    if NETP.search(l): return "reserves" if stype == "BS" else "rep_pat"
    if stype == "BS" and re.search(r"profit (and|&) loss|p ?& ?l\b|retained", l, re.I): return "reserves"
    s = section_of(label)
    if s and not sec and (stype is None or s[3] == stype or (s[1] == "st_fg")): return s[1]
    if sec and sec[1] == "capital" and re.search(r"drawing|withdraw|income tax|life insurance|\blic\b|household|personal", l, re.I): return "#draw"
    allow = sec[2] if sec else None
    if allow is None:
        if stype == "PL": allow = {"exp": _dir | _ind | {"#change", "drawings"}, "inc": _inc | {"#change"}}.get(side) or _dir | _ind | _inc | {"#change", "drawings"}
        elif stype == "BS": allow = {k for k, _, n in HEADS if n == side} if side in ("L", "A") else {k for k, _, n in HEADS if n in "LA"}
    if sec and len(sec[2]) == 1: return sec[1]
    if stype == "PL" and RETURN.search(l): return "sales_dom" if re.search("sale|inward|credit", l, re.I) else "rm"
    for rx, k in RULES:
        if k in ("#ignore", "rep_pat") or (allow is not None and k not in allow) or not rx.search(l): continue
        if k in _st and stype == "PL" and not re.search(r"clos|stock|inventor", l, re.I): continue
        if k == "sales_dom" and not re.search(r"^(net |gross )?(sales?|turnover|revenue)\b(?!.*(promot|commission|expen|incentive|tax|team|discount))|sales? account|sale of", l, re.I): continue
        if side == "inc" and k not in _inc: continue
        if signed is not None and _nature(k) == "P" and signed > 0 and k in _inc: continue        # a debit balance is not an income
        if signed is not None and _nature(k) == "P" and signed < 0 and k in _dir | _ind and not re.search("return", l, re.I): continue
        return k
    if sec: return sec[1]
    if stype == "PL": return {"exp": "admin" if after_gp else "othmfg", "inc": "nonop_inc" if after_gp else "oth_op"}.get(side) or ("nonop_inc" if re.search(r"income|received|receipt|written back", l, re.I) else "admin")
    if stype == "BS": return {"L": "oth_cl", "A": "oth_ca"}.get(side, "#unmapped")
    if signed is not None and signed < 0 and re.search(r"income|received", l, re.I): return "nonop_inc"
    return "#unmapped"


def _match(a, b, tol):
    ys = [y for y in b if abs(b[y]) > 0]
    return bool(ys) and all(abs(a.get(y, 0) - b[y]) <= tol for y in ys)


def NOTE1(r):
    """is this row the title of a note, such as 'Note No. 5 Trade payables'?"""
    c = next((c for c in r if c is not None and str(c).strip()), "")
    return isinstance(c, str) and bool(re.match(r"\s*notes?\s*(no\.?)?\s*\d+[\s:.\-(]*[a-z(]", c, re.I)) and not any(isinstance(x, (int, float)) and abs(x) > 99 for x in r)


def read_financials(path):
    """-> {'unit','years','lines':[{'sheet','label','vals','head','dup','why','tb'}],'tb','failed'}; latest year = 0 when no year is written"""
    info = {}; grids = _grids(path, info); text, recs, all_years, main_t = [], {}, set(), {}
    grids = [(t, g if t.startswith("Page ") else [list(r) + [None] * (max(map(len, g)) - len(r)) for r in g]) for t, g in grids if g]
    for title, g in grids:
        for r in g[:400]: text += [c for c in r if isinstance(c, str)]
    unit = detect_unit(" ".join(text[:6000])); carry = False; tol = 1.5 if unit == "Rupees" else 0.021
    for title, g in grids:
        pdf = title.startswith("Page "); st0 = " ".join([title] + [str(c) for r in g[:4] for c in r if isinstance(c, str) and len(c) < 120]).lower()
        notes = bool(re.search(r"\bnotes?\b(?! ?no)|\bschedules?\b(?! ?iii)|annexure|grouping", title.lower() if not pdf else title.lower() + (" notes" if re.search("notes (to|forming)", st0) else "")) or re.search(r"notes? (to|forming|on) |^schedules? (to|forming)", " ".join(str(c) for r in g[:4] for c in r if isinstance(c, str)).lower()))
        typ = lambda t: "BS" if re.search(r"balance ?sheet|\bbs\b", t) else "PL" if re.search(r"profit (and|&) loss|\bp ?& ?l\b|trading|income (and|&) expend|statement of profit|manufacturing a", t) else None
        stype = typ(title.lower()) or typ(st0); terms = {}; whole = notes
        if pdf and carry and not stype: notes = True
        cols, skip, drcr, split, tbbal, fas = {}, set(), None, None, False, False
        if not pdf:                                                       # two-sided account: find where the right side starts
            for r in g[:25]:
                h = [(i, c.strip().lower()) for i, c in enumerate(r) if isinstance(c, str)]
                p = [i for i, c in h if re.match(r"particulars?$|liabilit|assets?$|expen[sc]es?$|incomes?$|expenditure|equity", c)]
                if len(p) >= 2: split = p[1]; swap = next(c for i, c in h if i == p[0]).startswith("asset"); break
            else:
                cnt = {}
                for r in g[:next((i for i, r in enumerate(g) if NOTE1(r)), len(g))]:
                    k = None; seen = False
                    for i, c in enumerate(r):
                        if to_num(c) is not None and k is not None: seen = True
                        elif isinstance(c, str) and re.search("[A-Za-z]{3}", c) and to_num(c) is None:
                            if k is not None and seen and any(to_num(x) is not None for x in r[i:]): cnt[i] = cnt.get(i, 0) + 1; break
                            k = i
                if cnt and max(cnt.values()) >= 2: split = max(cnt, key=cnt.get); swap = False
            tbbal = sum(1 for r in g for c in r if isinstance(c, str) and to_num(c) is not None and re.search(r"\b[CD]r\.?$", c, re.I)) >= 4 and stype is None
        sides = {0: [], 1: []}; bside = None; pside = None
        for r in g:
            cells = [c for c in r if c is not None and str(c).strip() != ""]
            if not cells: sides[0].append(None); continue
            low = " ".join(str(c) for c in cells if isinstance(c, str)).lower(); nn = [c for c in r if to_num(c) is not None]
            hdr = {i: str(c).strip().lower() for i, c in enumerate(r) if isinstance(c, str)}
            if not pdf and not nn and len(cells) > 1:                       # the layout may change from one statement to the next in the same sheet
                p = [i for i, c in hdr.items() if re.match(r"particulars?$|(capital|equity|funds?).{0,5} (and|&) liabilit|liabilit\w*$|assets?$|expen[sc]es?$|incomes?$|expenditures?$", c)]
                if len(p) >= 2 and p[0] < p[1]: split, swap = p[1], hdr[p[0]].startswith("asset")
                elif len(p) == 1 and hdr[p[0]].startswith("particular") and any(fy_of(c) for c in r if c is not None): split = None
            if not nn and re.match(r"\s*notes?\s*(no\.?)?\s*(\d+|[a-z]{4,})", next(iter(hdr.values()), "")) and not re.match(r"\s*notes?\s*(no\.?s?)?\s*$", next(iter(hdr.values()), "")):
                notes, stype, terms, skip, split = True, None, {}, set(), None                       # a new note starts here
                for k in range(g.index(r) + 1, min(g.index(r) + 4, len(g))):
                    p = [i for i, c in enumerate(g[k]) if isinstance(c, str) and re.match("particulars?$", c.strip(), re.I)]
                    if len(p) > 1: split, swap = p[1], False
                for q in (0, 1): sides[q].append({"sheet": title, "label": next(c for c in r if isinstance(c, str)), "vals": {}, "less": False, "inner": None, "stype": None, "notes": True, "fas": False, "tb": False, "col": -1, "icol": -1, "sub": False, "side": q, "two": split is not None, "swap": False, "nt": True})
                continue
            tm = {i: "L" if re.match("(long|non).?(term|current)", c) else "S" if re.match("(short.?term|current$)", c) else "T" for i, c in hdr.items() if re.match(r"(long|non|short).?(term|current)$|current$|total$", c)}
            if not nn and {"L", "S"} <= set(tm.values()): terms = tm; continue
            db = [i for i, c in hdr.items() if re.match(r"debit|dr\.?$", c)]; cr = [i for i, c in hdr.items() if re.match(r"credit|cr\.?$", c)]
            if db and cr and not nn: drcr = (db[-1], cr[-1]); stype = "TB"; continue
            skip |= {i for i, c in hdr.items() if re.match(r"(note|sch|schedule|sr|s)\.? ?(no|nos)?\.?$|%|.*(variance|change %|growth)", c) and not nn}
            if notes and re.search(r"gross block|w\.?d\.?v|additions?", low) and re.search(r"deprec|net block|closing", low) and not nn: fas = True
            ys = [(i, fy_of(c)) for i, c in enumerate(r) if c is not None and to_num(c) is None and fy_of(c)]
            rel = [(i, 0 if re.search("current|this", c) else -1) for i, c in hdr.items() if re.match(r"(current|previous|last|this) year", c)]
            if not rel and any(re.search(r"\bp\.? ?y\b|previous year", c) for c in hdr.values()): rel = [(i, -1 if re.search(r"\bp\.? ?y\b|previous year", c) else 0) for i, c in hdr.items() if re.search(r"amount|rs\.?|\bc\.? ?y\b|\bp\.? ?y\b", c)]
            if any(EXACT.get(re.sub(r"[^a-z0-9]", "", c)) for c in hdr.values()) and nn: ys = []
            if (ys or rel) and not any(isinstance(c, (int, float)) and abs(c) > 9999 for c in r) and len(nn) <= 1:
                if not ys and len({y for _, y in rel}) > 1: b = max(all_years) if all_years else 0; ys = [(i, b + y) for i, y in rel]
                if ys and (len({y for _, y in ys}) >= 2 or len(set(cols.values())) < 2): cols = dict(ys); all_years |= set(cols.values())
                if not nn:
                    t = typ(low)
                    if t and not whole and not stype == "TB": stype, notes = t, False
                    for q in (0, 1): sides[q].append(None)
                    continue
            if not nn and typ(low) and re.search(r"sheet|account for|statement|for the (year|period)", low) and stype != "TB" and not whole: stype, notes = typ(low), False
            halves = [(0, r)]
            if pdf:
                seg = []
                for c in r:
                    if isinstance(c, str) and to_num(c) is None and re.search("[A-Za-z]{2}", c): seg.append([c])
                    elif seg and c is not None: seg[-1].append(c)
                halves = [(i, s) for i, s in enumerate(seg[:2])]
            elif split is not None:
                a = split - 1 if split and isinstance(r[split - 1], str) and PREFIX.match(r[split - 1]) else split
                halves = [(0, r[:a]), (1, [None] * a + list(r[a:]))]
            for q, h in halves:
                pre = next((c.strip().lower() for c in h if isinstance(c, str) and PREFIX.match(c)), ""); lab, li = "", -1
                for i, c in enumerate(h):
                    if isinstance(c, str) and to_num(c) is None and not PREFIX.match(c) and re.search(r"[A-Za-z]{2}", c): lab, li = c.strip(), i; break
                if lab and re.match(r"\s*(membership|m\.? ?no|frn|udin|pan\b|gstin|cin\b|din\b|phone|mobile no|date|place|pin ?code|page|firm reg|f\.?y\.?\b)", lab, re.I) and not re.search("charge|expen|bill", lab, re.I): lab = ""
                if not lab: 
                    if any(to_num(c) for c in h): sides[q].append(None)
                    continue
                less = pre.startswith("less") or bool(re.match(r"\s*(\(?\w{1,3}[).]\s*)?less\b", lab, re.I)); n = [(i, to_num(c), c) for i, c in enumerate(h) if i > li and i not in skip and to_num(c) is not None]; vals = {}; inner = None
                if drcr or tbbal:
                    if drcr: a, b = (to_num(r[i]) if i < len(r) else None for i in drcr); v = None if a is None and b is None else (a or 0) - (b or 0)
                    else: v = -abs(n[-1][1]) if n and re.search(r"cr\.?$", str(n[-1][2]), re.I) else n[-1][1] if n else None
                    if v is not None: vals = {max(cols.values()) if cols else 0: v}
                    stype = "TB"
                elif n:
                    hc = {i: y for i, y in cols.items() if i > li or pdf}; k = len(set(cols.values())) or (2 if len(n) > 1 and not pdf and split is None else 1)
                    if pdf:
                        order = [cols[i] for i in sorted(cols)] or ([0, -1] if len(n) > 1 else [0]); m = [v for _, v, _ in n]
                        if len(m) > 1 and len(m) > len(order) and abs(m[0]) < 100 and m[0] == int(m[0]): m = m[1:]
                        vals = dict(zip(order, m[-len(order):]))
                    elif len(set(hc.values())) >= 2 or (cols and len(set(cols.values())) >= 2):
                        for i, v, _ in n:
                            c = min((c for c in cols if c >= i), default=max(cols))
                            if i in cols or cols[c] not in vals: vals[cols[c]] = v
                        if not any(i in cols for i, _, _ in n) and all(abs(v) < 100 and v == int(v) for _, v, _ in n): vals = {}      # only a note number
                    else:
                        y = max(cols.values()) if cols else 0; m = [v for _, v, _ in n]
                        if len(m) > 1 and not cols and split is None and not drcr and not any(re.search("amount", c) for c in text[:60] if isinstance(c, str) and len(c) < 12): vals = {0: m[-2], -1: m[-1]}
                        elif len(m) > 1: inner, vals = m[-2], {y: m[-1]}
                        else: vals = {y: m[0]}
                if terms and n and not drcr:                          # long-term and short-term in separate columns
                    for z, tn in ((0, "L"), (1, "S")):
                        tv = {cols[i]: v for i, v, _ in n if terms.get(i) == tn and i in cols}
                        sides[z].append({"sheet": title, "label": lab, "vals": tv, "less": less, "inner": None, "stype": stype, "notes": notes, "fas": fas, "tb": False, "col": -1, "icol": -1, "sub": False, "side": z, "two": False, "swap": False})
                    continue
                sides[q].append({"sheet": title, "label": lab, "vals": vals, "less": less, "inner": inner, "stype": stype, "notes": notes, "fas": fas, "tb": stype == "TB", "col": n[-1][0] if n else -1, "icol": n[-2][0] if len(n) > 1 else -1, "sub": False, "side": q, "two": split is not None or (pdf and len(halves) > 1), "swap": split is not None and swap})
        recs[title] = [[x for x in sides[q]] for q in (0, 1)]; carry = notes
    # sub-totals written beside the last ledger of a group
    for ss in recs.values():
        for L in ss:
            run = 0.0
            for x in L:
                if x is None: continue
                if not x["vals"]: run = 0.0; continue
                y = next(iter(x["vals"])); sg = -1 if x["less"] else 1
                if x["inner"] is not None:
                    a, b = x["inner"], x["vals"][y]
                    if abs(run + sg * abs(a) - b) <= tol or abs(abs(a) - abs(b)) <= tol: x["vals"][y] = a; x["col"] = x["icol"]; x["sub"] = True
                    run = 0.0
                else: run += sg * abs(x["vals"][y]) if x["less"] else x["vals"][y]
    if all_years:                                # columns without a written year follow the latest year of the file
        top = max(all_years)
        for ss in recs.values():
            for L in ss:
                for x in L:
                    if x: x["vals"] = {(top + y if y <= 0 else y): v for y, v in x["vals"].items()}
    out = []
    sv = lambda x: {y: (-abs(v) if x["less"] else v) for y, v in x["vals"].items()}
    for title, ss in recs.items():
        for q, L in enumerate(ss):
            n = len(L); end = [None] * n; own = sum(1 for x in L if x and EXACT.get(re.sub(r"[^a-z0-9]", "", x["label"].lower()))) >= 25      # the app's blank format
            sec = [None if x is None else section_of(x["label"]) for x in L]
            for i in range(n - 1, -1, -1):                                # does a group equal the sum of the ledgers below it?
                x = L[i]
                if own or x is None or not x["vals"] or not sec[i]: continue
                for draw in (False, True):
                    cum, j, c = {}, i + 1, 0
                    while j < n and c < 1500:
                        z = L[j]
                        if z is None or (not z["vals"] and not z["tb"]): 
                            if z is not None and section_of(z["label"]): break
                            j += 1; continue
                        if TOTAL.search(clean_label(z["label"])): break
                        w = sv(z)
                        if draw and re.search("drawing|withdraw", z["label"], re.I): w = {y: -abs(v) for y, v in w.items()}
                        for y, v in w.items(): cum[y] = cum.get(y, 0) + v
                        c += 1; j = end[j] or j + 1
                        if _match(cum, sv(x), tol) and not (c == 1 and abs(list(sv(x).values())[0]) < 1): end[i] = j; break
                    if end[i]: break
            state = {"sec": None, "gp": False, "side": None, "col": None}; stack = []; hidden = (-1, "")
            for i, x in enumerate(L):
                if x is None: continue
                lab, s, tb = clean_label(x["label"]), sec[i], x["tb"]
                while stack and i >= stack[-1][0]: stack.pop()
                t = x["stype"]
                if x["two"]: side = (("exp", "inc") if t == "PL" else ("A", "L") if x["swap"] else ("L", "A"))[q] if t in ("PL", "BS") else None
                else:
                    if not x["vals"]:
                        if re.match(r"(total )?assets$|^(application of funds)", lab, re.I): state["side"] = "A"
                        elif re.match(r"(equity|liabilit|sources of funds|capital and liab)", lab, re.I): state["side"] = "L"
                        elif re.match(r"(incomes?|revenue|receipts?)$", lab, re.I): state["side"] = "inc"
                        elif re.match(r"(expen[sc]es?|expenditures?|cost of sales)$", lab, re.I): state["side"] = "exp"
                    elif re.match(r"total (income|revenue)", lab, re.I): state["side"] = "exp"
                    side = state["side"] if (state["side"] in ("inc", "exp")) == (t == "PL") else None
                if not x["vals"]:
                    if s and (t not in ("PL", "BS") or s[3] == t or s[1] in _st): state["sec"] = s; state["col"] = None
                    elif not stack and re.match(r"^(assets|liabilities|equity|income|expen)", lab, re.I): state["sec"] = None
                    if not x["two"] and s and s[3] == "BS" and t == "BS": state["side"] = _nature(s[1]) or state["side"]
                    continue
                if re.match(r"gross (profit|loss)", lab, re.I): state["gp"] = True
                if TOTAL.search(lab): state["sec"] = None
                if state["sec"] and not tb:                              # amounts back in the outer column: the group has ended
                    if state["col"] is None: state["col"] = x["col"]
                    elif x["col"] > state["col"]: state["sec"] = None
                cur = stack[-1][1] if stack else state["sec"]; why = ""
                if own: cur = s = None
                if i < hidden[0]: h, why = "#ignore", "included in " + hidden[1]
                else:
                    sg = list(x["vals"].values())[0] if tb else None
                    if end[i] and s: 
                        if len(s[2] - {"fd", "debtors_exp"}) <= 1: h = s[1]; hidden = (end[i], lab)
                        else: h, why = "#ignore", "group total, ledgers used"; stack.append((end[i], s))
                    else:
                        if s and not stack and state["sec"] and s is not state["sec"]: cur = None if s[1] not in (state["sec"][2] or ()) else cur
                        h = s[1] if s and (cur is None or s[1] in cur[2]) and not (t in ("PL", "BS") and s[3] != t and s[1] not in _st) else guess_head(x["label"], None if tb else t, side, cur, state["gp"], sg)
                        if cur and s is None and h == cur[1] and not stack: why = ""
                if x["fas"]: h, why = "#ignore", "fixed asset schedule"
                if re.match(r"net (block|fixed assets)", lab, re.I) and any(z and z["vals"] and re.match(r"gross block", clean_label(z["label"]), re.I) for z in L): h, why = "#ignore", "net of the lines above"
                v = dict(x["vals"])
                if not tb:
                    if h == "rep_pat": v = {y: (-abs(a) if re.search(r"nett? loss", lab, re.I) and not re.search("profit", lab, re.I) or side == "inc" else a) for y, a in v.items()}
                    elif h in ("sales_dom", "rm") and RETURN.search(lab): v = {y: -abs(a) for y, a in v.items()}
                    elif h == "reserves" and side == "A": v = {y: -abs(a) for y, a in v.items()}
                    elif t == "BS" and x["less"] and h not in ("accdep", "#draw"): v = {y: -abs(a) for y, a in v.items()}
                if any(v.values()): out.append({"sheet": title, "label": x["label"], "vals": v, "head": h, "tb": tb, "why": why, "dup": bool(why), "notes": x["notes"], "stype": t, "sec": s or cur, "side": side, "n": i, "own": s, "q": q})
                if s and not end[i] or x["sub"]: state["sec"] = None
    # statements first; the notes are used only to split a figure of the statement
    face = [L for L in out if not L["notes"] and L["head"] != "#ignore"]; taken = set()
    if face:
        for F in face:
            if F["head"] not in {"admin", "othmfg", "int_oth", "st_fg", "oth_cl", "oth_ca", "bank_wc", "tl", "oth_tl", "wages", "rm", "cash"} or F["tb"]: continue
            sc = F["own"] or F["sec"]
            if not sc: continue
            more = {"admin": {"power", "spares", "othmfg", "wages"}, "wages": {"admin"}, "rm": {"wages", "othmfg", "spares", "power"}}.get(F["head"], set()); sc = (sc[0], sc[1], sc[2] | more, sc[3]); best = None
            leaf = lambda z: z is not None and z["notes"] and z["vals"] and not TOTAL.search(clean_label(z["label"]))
            for title, ss in recs.items():
                for q, L in enumerate(ss):
                    if not any(x and x["notes"] for x in L): continue
                    cand = []; st = [i for i, x in enumerate(L) if x and x.get("nt")] or [0]
                    for i, a in enumerate(st):                     # the whole note
                        cand.append((section_of(L[a]["label"]) if L[a] else None, [z for z in range(a, st[i + 1] if i + 1 < len(st) else len(L)) if leaf(L[z])]))
                    a = 0
                    while a < len(L):                              # one group inside a note
                        if not leaf(L[a]): a += 1; continue
                        z = a
                        while z < len(L) and leaf(L[z]): z += 1
                        hd = next((L[y] for y in range(a - 1, max(-1, a - 4), -1) if L[y] and not L[y]["vals"]), None); cand.append((section_of(hd["label"]) if hd else None, list(range(a, z)))); a = z
                    for hs, ix in cand:
                        if not ix or any((title, q, i) in taken for i in ix): continue
                        same = bool(hs and hs[1] == sc[1])
                        if hs and not same or not same and len(ix) < 2: continue
                        cum = {}
                        for i in ix:
                            for y, v in sv(L[i]).items(): cum[y] = cum.get(y, 0) + v
                        if not _match(cum, F["vals"], tol) or any(abs(v) > tol and not F["vals"].get(y) for y, v in cum.items()): continue
                        labs = [L[i]["label"] for i in ix]; heads = [guess_head(l, F["stype"], None, sc, True) for l in labs]
                        if F["head"] == "rm" and any(re.search("stock|inventor|opening|closing", l, re.I) for l in labs): continue
                        if F["head"] == "wages":
                            dw = [bool(re.search(r"direct|factory|manufactur|production|labou?r|worker", l, re.I)) for l in labs]
                            heads = ["wages" if x or not any(dw) else "admin" for x in dw]
                        if F["head"] == "admin": heads = ["admin" if h == "wages" and not re.search("labou?r|wages", l, re.I) else h for h, l in zip(heads, labs)]
                        if "#ignore" in heads or "#unmapped" in heads: continue
                        sco = (same, len(set(heads)), len(ix))
                        if best is None or sco > best[0]: best = (sco, title, q, ix, heads)
            if not best or set(best[4]) == {F["head"]}: continue
            _, title, q, ix, heads = best; taken |= {(title, q, i) for i in ix}
            for i, h in zip(ix, heads):
                N = next(N for N in out if N["sheet"] == title and N["n"] == i and N["q"] == q); N.update(head=h, why="from the note to " + clean_label(F["label"]), dup=False, used=True)
            F.update(head="#ignore", why="split taken from the note", dup=True)
        for N in out:                                              # drawings are shown only in the capital account note
            if N["notes"] and not N.get("used") and N["head"] in ("#draw", "drawings") and not any(z["head"] in ("#draw", "drawings") and not z["notes"] for z in out): N.update(head="drawings", vals={y: abs(v) for y, v in N["vals"].items()}, why="from the capital note", dup=False, used=True)
        kinds = {F["stype"] for F in out if not F["notes"]}
        for N in out:
            if N["notes"] and not N.get("used") and N["head"] != "#ignore": N.update(head="#ignore", why="break-up, statement figure used", dup=True)
    bs_stock = {y for L in out if L["head"] in _st and L["stype"] == "BS" for y in L["vals"]}; pat = set()
    for L in out:
        if L["head"] in _st and L["stype"] == "PL" and set(L["vals"]) & bs_stock: L.update(head="#ignore", why="taken from balance sheet", dup=True)
        if L["head"] == "rep_pat":
            if pat & set(L["vals"]): L.update(head="#ignore", why="repeated", dup=True)
            pat |= set(L["vals"])
    yrs = sorted({y for L in out for y in L["vals"]})
    return {"unit": unit, "years": yrs, "lines": out, "tb": any(L["tb"] for L in out), "failed": info.get("failed", 0)}


CR_HEADS = {k for k, _, n in HEADS if n == "L"} | {"sales_dom", "sales_exp", "oth_op", "nonop_inc", "accdep"}


def apply_import(case, data, unit, year_map, clear=True):
    """year_map: {file year: index in audited years}. Mapped heads are overwritten, others are kept."""
    f = UNITS[unit]; H = max(1, int(case["hist_n"])); acc, change, oprm = {}, {}, {}
    def add(k, i, v): acc.setdefault(k, {}); acc[k][i] = acc[k].get(i, 0) + v * f
    for L in data["lines"]:
        k = L["head"]
        if k in ("#ignore", "#unmapped"): continue
        for y, v in L["vals"].items():
            if y not in year_map: continue
            i = year_map[y]
            if L.get("tb"): v = -v if k in CR_HEADS else v
            elif k == "accdep": v = abs(v)
            if k == "#change": change[i] = change.get(i, 0) + v * f
            elif k == "#op_rm": oprm[i] = oprm.get(i, 0) + v * f
            elif k == "#draw": add("drawings", i, abs(v)); add("reserves", i, -abs(v))
            elif k == "drawings" and L.get("tb"): add("drawings", i, abs(v)); add("reserves", i, -abs(v))
            else: add(k, i, v)
    if clear:                                   # remove earlier figures of the same statement, so that two files are never mixed
        has_p = bool(change or oprm) or any(_nature(k) in ("P", "M") and k != "drawings" for k in acc); has_b = any(_nature(k) in ("L", "A") and k not in _st for k in acc)
        for k, _, n in HEADS:
            if (n in "PM" and has_p) or (n in "LA" and (has_b or k in acc)):
                a = (list(case["hist"].get(k) or []) + [0.0] * H)[:H]
                for i in set(year_map.values()): a[i] = 0.0
                case["hist"][k] = a
    for k, d in acc.items():
        a = (list(case["hist"].get(k) or []) + [0.0] * H)[:H]
        for i, v in d.items(): a[i] = v
        case["hist"][k] = a
    g = lambda k, i: (case["hist"].get(k) or [0] * H)[i] if i < len(case["hist"].get(k) or []) else 0.0
    def put(k, i, v):
        a = (list(case["hist"].get(k) or []) + [0.0] * H)[:H]; a[i] = v; case["hist"][k] = a
    for i in set(year_map.values()):
        if i in oprm: put("rm", i, g("rm", i) + oprm[i] - g("st_rm", i))
        if i not in acc.get("op_fg", {}) and i not in acc.get("op_wip", {}):
            if i in change:           # change in inventories = opening - closing (as in Schedule III)
                w = g("st_wip", i - 1) if i > 0 else g("st_wip", i)
                put("op_wip", i, w); put("op_fg", i, change[i] + g("st_wip", i) + g("st_fg", i) - w)
            elif i > 0: put("op_wip", i, g("st_wip", i - 1)); put("op_fg", i, g("st_fg", i - 1))
    if data.get("tb"):                          # a trial balance is before closing the year's profit
        m = Model(case)
        for i in sorted(set(year_map.values())): put("reserves", i, g("reserves", i) + m.v("pat", i) * m.u)
    return sorted(acc)


# =====================================================================
#  SECTION 4 - PROJECT DATABASE (SQLite) AND WEB UPDATE
# =====================================================================
BIHAR = "https://udyami.bihar.gov.in/pdf/Project_profiles.pdf"
_b = "Bihar Udyami portal - Project Profiles"
def _p(name, cat, kw, cost, t=0, raw=0, w=0, u=0, rent=0, cap="", note="", basis=100, src=_b, url=BIHAR):
    return dict(name=name, category=cat, keywords=kw, cost=cost, turnover=t, raw=raw, wages=w, util_cost=u, rent=rent, capacity=cap,
                note=note, basis_util=basis, source=src, url=url)
X12 = "Monthly figures in the profile are multiplied by 12."
SEED = [
    _p("Flour Mill (Atta Chakki)", "Food processing", "wheat atta chakki flour grinding maida", dict(bldg=25000, pm=125000, wc=100000), 1380000, 600000, 468000, 132000, note=X12 + " The working capital items are treated as monthly expenses."),
    _p("Toilet Soap Manufacturing", "Chemicals & cosmetics", "bath soap cake sabun", dict(bldg=500000, pm=100000, wc=930000), 4739280, 3000000, 480000, 36000, cap="3,64,560 cakes per year", note=X12),
    _p("Tomato Sauce Manufacturing", "Food processing", "ketchup tomato puree sauce", dict(pm=200000, wc=582000), 2850000, 1290000, 684000, 222000, 120000, "30,000 kg per year", "Three-month figures in the profile are multiplied by 4. Fixed capital is shown under machinery."),
    _p("Roasted Rice Flakes (Poha)", "Food processing", "poha chivda beaten rice flakes", dict(land=125000, bldg=325000, pm=385000, oth=174000, wc=350000), cap="250 MT per year", note="Operating figures in the profile do not agree with each other, so enter sales and expenses yourself."),
    _p("Banana Fibre Extraction & Weaving", "Textiles & fibre", "banana fibre mats durries weaving", dict(pm=90000, wc=70000), 665000, 160000, 150000, 40000, cap="1,000 door mats, 1,000 floor coverings, 1,600 m screens, 1,500 durries", note="Profile prints project cost Rs 1,55,000; its items add up to Rs 1,60,000."),
    _p("Computer Assembling", "Electronics & IT", "computer hardware pc desktop assembly", dict(pm=100000, wc=799000), 10395000, 8568000, 720000, 24000, cap="900 units per year (630 produced)", basis=70, note="Turnover is misprinted in the profile as 10,39,5000 and read as Rs 1,03,95,000."),
    _p("Light Engineering - Nuts, Bolts, Washers, Rivets", "Engineering", "nut bolt fastener washer rivet hardware", dict(pm=300000, wc=329200), 2700000, 1951500, 342000, 24000, basis=60, note="Figures are at 60% capacity."),
    _p("Agricultural Implements, Cutlery & Hand Tools", "Engineering", "agriculture tools knife spade sickle metal", dict(pm=180000, wc=150000), 1320000, 720000, 192000, 168000, cap="20,000 implements, 40,000 cutlery, 20,000 hand tools", note=X12),
    _p("Paper Cups Manufacturing", "Paper products", "disposable paper cup glass tea cup", dict(pm=1060000, oth=10000, wc=1315500), 6600000, 4492368, 444000, 72000, 60000, "2,20,00,000 cups per year", X12),
    _p("Curry & Rice Powder (Masala)", "Food processing", "masala spice powder turmeric chilli spices", dict(pm=396400, oth=47000, wc=222100), 7880625, 7015560, 276000, 139200, cap="89,190 kg per year (53,514 kg at 60%)", basis=60),
    _p("Bakery Products", "Food processing", "bread biscuit cake bakery rusk toast", dict(pm=350000, wc=186000), 2038800, 981000, 366000, 33600, basis=73, note="Produced value Rs 20,38,800 against installed Rs 27,74,000."),
    _p("Steel Furniture", "Engineering", "almirah steel cupboard chair table rack furniture", dict(pm=258100, oth=31000, wc=171200), 2622240, 1780800, 432000, 24000, basis=60, note="Produced value Rs 27,31,500 against installed Rs 45,52,500."),
    _p("Desiccated Coconut Powder", "Food processing", "coconut nariyal copra powder", dict(bldg=440000, pm=495000, oth=25000, wc=934000), 12900000, 9588000, 1320000, 135600, cap="7.5 tonnes per month", note=X12),
    _p("Footwear Manufacturing", "Leather & footwear", "shoes chappal sandal slipper leather", dict(land=400000, bldg=800000, pm=1985990, oth=164610, wc=781450), 10890000, 8141400, 984000, 67200, note=X12),
    _p("Wooden Furniture", "Wood products", "carpentry wood table chair bed furniture", dict(pm=355000, oth=10000, wc=570750), 3010000, 1803000, 432000, 18000, 24000, note=X12),
    _p("Paper Napkins", "Paper products", "tissue paper napkin", dict(pm=440000, wc=754100), 9750000, 8556000, 331200, 30000, 48000, "1,50,000 kg per year", X12),
    _p("Papad Manufacturing", "Food processing", "pappad papadum", dict(pm=600250, oth=99750, wc=323000), 5906250, 3774780, 555000, 155250, 60000, "65,625 units per month at 100%"),
    _p("Readymade Garments", "Textiles & fibre", "garment clothes stitching tailoring churidar nighty dress", dict(pm=136500, wc=279200), cap="800 churidars and 800 nighties", note="Annual turnover and monthly material cost in the profile do not agree, so enter sales and expenses yourself."),
    _p("Pickle Unit", "Food processing", "achar pickles mango lemon", dict(pm=700000, oth=100000, wc=250000), 3360000, 1863000, 690000, cap="60,000 kg per year", basis=70, note="Figures are at 70% capacity. Power is not stated separately."),
    _p("Areca Palm Leaf Plates", "Paper products", "areca leaf plate disposable dona pattal", dict(pm=183750, oth=100000, wc=47000), 696000, 60000, 288000, 84000, cap="31,250 pieces per month"),
    _p("Note Book Manufacturing", "Paper products", "exercise book copy register stationery", dict(pm=394500, oth=94000, wc=1200000), 5900000, 4200000, 384000, 30000, 24000, "2,00,000 books, 40,000 record books, 40,000 note pads"),
    _p("Kinnow Juice", "Food processing", "orange juice fruit beverage kinnow", dict(bldg=500000, pm=2020000, furn=100000, oth=380000, wc=153000), 5939000, 2100000, 680000, 90000, cap="560 kg per day", basis=60,
       note="Figures are for the first operating year at 60% capacity. Working capital shown is the margin only.", src="NIFTEM-Thanjavur - PMFME model DPR", url="https://niftem-t.ac.in/pmfme/dpr-kjuice.pdf"),
]
_D = "https://www.dcmsme.gov.in/publications/pmryprof/"
LINKS = [(n, "Chemicals & plastics", _D + "chem/ch%d.pdf" % i, "DC-MSME project profiles") for n, i in [
    ("Air Freshener", 1), ("Adda Leaf Plates", 2), ("Agarbatti Sticks (Incense)", 3), ("Ammonia (Blue) Print", 4), ("Book Binding", 5), ("Bottle Caps", 6), ("Calcium Chloride", 7),
    ("Cattle Feed", 8), ("Chlorine Tablets", 9), ("Cement Paints", 10), ("Distilled Water", 11), ("Fibre Reinforced Plastics (FRP)", 12), ("Hollow Plastic Containers", 13), ("Herbal Shampoo", 14),
    ("Injection Moulded Plastic Items", 15), ("Latex Products", 16), ("Liquid Detergent", 17), ("Naphthalene Balls", 18), ("Phenyle", 19), ("Plastic Blow Moulded Containers", 20), ("Plastic Cane Chairs", 21),
    ("Plastic Folders", 22), ("Poultry Feeds", 23), ("Power Ghani (Oil Mill)", 24), ("Rubber Stamps", 26), ("Vermicompost from Biodegradable Waste", 28), ("Wax Candles", 30)]] + [
    (n, "Chemicals & plastics", _D + "chemical/ch%d.pdf" % i, "DC-MSME project profiles") for n, i in [("Reprocessed Plastic Granules", 25), ("Scouring Powder", 27), ("Washing Soap", 29)]] + [
    (n, "Food processing", u, "PMFME model DPR (NIFTEM)") for n, u in [
    ("Moringa Leaf Powder", "https://niftem-t.ac.in/pmfme/mgdpr.pdf"), ("Dehydrated Pear Slices", "https://niftem-t.ac.in/pmfme/dpeardpr.pdf"),
    ("Malt Food (Finger Millet / Ragi)", "https://niftem-t.ac.in/pmfme/maltdpr.pdf"), ("Strawberry Crush", "https://niftem-t.ac.in/pmfme/dpr-scrush.pdf"), ("Bajra Flour", "https://niftem-t.ac.in/pmfme/bajra.pdf"),
    ("Palm Oil Processing", "https://niftem.ac.in/newsite/wp-content/themes/niftm/assets/pmfme/dpr/palmoildpr.pdf"), ("Jaggery Powder", "https://niftem.ac.in/newsite/pmfme/wp-content/uploads/2022/08/jaggerydpr2.pdf"),
    ("Khoya Making", "https://niftem.ac.in/newsite/wp-content/themes/niftm/assets/pmfme/dpr/khoadpr.pdf"), ("Papad Making (Moth)", "https://niftem.ac.in/newsite/pmfme/wp-content/uploads/2022/07/mothdpr2.pdf")]]
SOURCES = [("KVIC - PMEGP model project profiles", "https://www.kviconline.gov.in/pmegpeportal/pmegphome/index.jsp"),
           ("NSIC - project profiles", "https://www.nsic.co.in/Info/ProjectProfiles"),
           ("DC-MSME - project profile volumes", "https://www.dcmsme.gov.in/publications/pmryprof/pjseries.html"),
           ("DC-MSME - PMRY profiles", "https://www.dcmsme.gov.in/publications/pmryprof/content.html"),
           ("Stand-Up Mitra (SIDBI) - project profiles", "https://www.standupmitra.in/ProjectProfiles"),
           ("Udyami portal - project reports", "https://www.udyami.org.in/project-reports"),
           ("Udyami portal - small business models", "https://www.udyami.org.in/industrial-solution/small-business-models"),
           ("NIFTEM - PMFME detailed project reports", "https://niftem.ac.in/newsite/?p=1275")]
SYN = {"atta": "flour wheat", "chakki": "flour mill", "namkeen": "snacks papad", "agarbatti": "incense", "sabun": "soap", "chappal": "footwear", "shoe": "footwear", "achar": "pickle", "masala": "spice curry",
       "almirah": "steel furniture", "kapda": "garment", "oil": "ghani", "dairy": "khoya milk", "khoa": "khoya", "candle": "wax", "mombatti": "candle", "ragi": "millet malt", "gud": "jaggery", "gur": "jaggery"}
BAD_LINK = re.compile(r"^(home|login|contact|about|click here|download|view|read more|more|next|previous|back|faq|help|english|hindi|sitemap|tender|rti|privacy|terms|gallery|news|feedback|register|apply)\b|circular|guideline|tender|recruit|notification|annual report|application form|policy|copyright|press", re.I)
UA = {"User-Agent": "CMA-Studio/1.0 (project profile index; desktop application)"}


class ProjectDB:
    def __init__(self, path):
        self.path = path; self.con = sqlite3.connect(path)
        self.con.executescript("""CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, name TEXT, category TEXT, keywords TEXT, source TEXT, url TEXT,
            data TEXT, kind TEXT, updated TEXT, UNIQUE(name, source));
            CREATE TABLE IF NOT EXISTS sources(id INTEGER PRIMARY KEY, name TEXT, url TEXT UNIQUE, enabled INTEGER DEFAULT 1, last_run TEXT, status TEXT);
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);""")
        if not self.con.execute("SELECT 1 FROM meta WHERE k='seed1'").fetchone():
            for p in SEED: self.save(p, "figures", commit=False)
            for n, c, u, s in LINKS: self.save({"name": n, "category": c, "keywords": "", "source": s, "url": u}, "link", commit=False)
            for n, u in SOURCES: self.con.execute("INSERT OR IGNORE INTO sources(name,url) VALUES(?,?)", (n, u))
            self.con.execute("INSERT INTO meta VALUES('seed1','1')"); self.con.commit()

    def save(self, p, kind, commit=True):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        self.con.execute("""INSERT INTO projects(name,category,keywords,source,url,data,kind,updated) VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(name,source) DO UPDATE SET category=excluded.category,keywords=excluded.keywords,url=excluded.url,data=excluded.data,kind=excluded.kind,updated=excluded.updated""",
            (p["name"], p.get("category", ""), p.get("keywords", ""), p.get("source", ""), p.get("url", ""), json.dumps(p), kind, now))
        if commit: self.con.commit()

    def add_link(self, name, url, source):
        cur = self.con.execute("INSERT OR IGNORE INTO projects(name,category,keywords,source,url,data,kind,updated) VALUES(?,?,?,?,?,?,?,?)",
                               (name, "From web update", "", source, url, json.dumps({"name": name, "source": source, "url": url, "category": "From web update"}), "link", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
        return cur.rowcount

    def delete(self, pid): self.con.execute("DELETE FROM projects WHERE id=?", (pid,)); self.con.commit()
    def meta(self, k, d=None):
        r = self.con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone(); return r[0] if r else d
    def set_meta(self, k, v): self.con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v))); self.con.commit()
    def counts(self):
        a = dict(self.con.execute("SELECT kind,COUNT(*) FROM projects GROUP BY kind").fetchall())
        return a.get("figures", 0) + a.get("user", 0), a.get("link", 0)
    def sources(self): return self.con.execute("SELECT id,name,url,enabled,last_run,status FROM sources ORDER BY id").fetchall()

    def search(self, q, limit=400):
        rows = self.con.execute("SELECT id,name,category,keywords,source,url,data,kind,updated FROM projects").fetchall()
        q = q.strip().lower()
        if not q: return sorted(rows, key=lambda r: (r[7] == "link", r[1]))[:limit]
        words = [w for w in re.findall(r"\w+", q) if w not in ("the", "of", "and", "unit", "making", "manufacturing", "project", "plant", "business")] or [q]
        out = []
        for r in rows:
            name, hay = r[1].lower(), (r[1] + " " + r[3] + " " + r[2]).lower()
            hw = re.findall(r"\w+", hay); s = 0.0
            for w in words:
                stem = w[:-1] if len(w) > 3 and w.endswith("s") else w
                if re.search(r"\b" + re.escape(stem), name): s += 3
                elif re.search(r"\b" + re.escape(stem), hay): s += 2
                elif any(re.search(r"\b" + re.escape(x), hay) for x in SYN.get(w, "").split()): s += 1.2
                elif len(w) > 3 and difflib.get_close_matches(w, hw, 1, .82): s += 1
            if s: out.append((s / len(words) + (.3 if r[7] != "link" else 0), r))
        out.sort(key=lambda t: (-t[0], t[1][1]))
        return [r for _, r in out][:limit]


def _allowed(url, cache={}):
    p = urllib.parse.urlparse(url); base = f"{p.scheme}://{p.netloc}"
    if base not in cache:
        cache[base] = None
        try:
            r = requests.get(base + "/robots.txt", headers=UA, timeout=10)
            if r.status_code == 200:
                rp = urllib.robotparser.RobotFileParser(); rp.parse(r.text.splitlines()); cache[base] = rp
        except requests.RequestException: pass
    return cache[base] is None or cache[base].can_fetch(UA["User-Agent"], url)


def harvest(url, max_pages=40, progress=None, stop=None):
    """collect project names and links from a listing page and the listing pages linked from it (same site)"""
    host = urllib.parse.urlparse(url).netloc.replace("www.", ""); found = {}; seen = {url}; queue = [(url, 0)]
    done = 0
    while queue and done < max_pages and not (stop and stop()):
        u, depth = queue.pop(0)
        if not _allowed(u):
            if depth == 0: raise RuntimeError("The site does not allow automatic reading of this page")
            continue
        try:
            r = requests.get(u, headers=UA, timeout=25); r.raise_for_status()
        except requests.RequestException:
            if depth == 0: raise
            continue
        done += 1
        if progress: progress(f"Reading page {done} of {host}")
        if "html" not in r.headers.get("Content-Type", "html"): continue
        soup = BeautifulSoup(r.content, "html.parser")
        for a in soup.find_all("a", href=True):
            href = urllib.parse.urljoin(u, a["href"].strip()).split("#")[0]
            if not href.startswith("http"): continue
            name = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            if len(name) < 4 or BAD_LINK.search(name):
                row = a.find_parent("tr")
                name = max((re.sub(r"\s+", " ", c.get_text(" ", strip=True)) for c in row.find_all("td")), key=len, default="") if row and len(row.find_all("td")) > 1 else name
            name = re.sub(r"^\W*\d+[\).:\s]+", "", name)
            name = re.sub(r"(?i)\s*\(?(pdf|download|view|\d+(\.\d+)? ?[km]b)\)?\s*$", "", name).strip(" -:.")
            is_doc = re.search(r"\.(pdf|docx?)($|\?)", href, re.I)
            if is_doc and 4 <= len(name) <= 90 and re.search(r"[A-Za-z]{3}", name) and not BAD_LINK.search(name):
                found.setdefault(name.title() if name.isupper() else name, href)
            elif not is_doc and depth < 2 and href not in seen and host in urllib.parse.urlparse(href).netloc \
                    and re.search(r"profile|project|vol\d|industr|categor|dpr|business-model|report", href + " " + name, re.I) and not re.search(r"login|register|logout", href, re.I):
                seen.add(href); queue.append((href, depth + 1))
        time.sleep(0.4)
    return found


def update_projects(db_path, progress=None, stop=None):
    db = ProjectDB(db_path); res = []
    for sid, name, url, en, _, _ in db.sources():
        if not en or (stop and stop()): continue
        if progress: progress(f"Checking {name}")
        try:
            f = harvest(url, progress=progress, stop=stop)
            new = sum(db.add_link(n, u, name) for n, u in f.items())
            st = f"{len(f)} projects found, {new} new" if f else "Page opened, but no project files are listed on it"
        except requests.exceptions.SSLError: st = "Failed: the site's security certificate could not be verified"
        except requests.RequestException as e: st = "Failed: site not reachable (" + type(e).__name__ + ")"
        except Exception as e: st = "Failed: " + str(e)[:120]
        db.con.execute("UPDATE sources SET last_run=?, status=? WHERE id=?", (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), st, sid)); db.con.commit()
        res.append((name, st))
    if any(not st.startswith("Failed") for _, st in res): db.set_meta("last_update", datetime.datetime.now().isoformat(timespec="seconds"))
    db.con.close()
    return res


def update_due(db):
    try: days = int(db.meta("interval", "30"))
    except ValueError: days = 0
    if days <= 0: return False
    last = db.meta("last_update")
    return not last or datetime.datetime.now() - datetime.datetime.fromisoformat(last) >= datetime.timedelta(days=days)


PROF_RULES = [("pm", r"(plant|machiner|equipment)"), ("bldg", r"(building|civil|shed|construction)"), ("land", r"\bland\b(?!.*(building|construct))"),
              ("furn", r"(furniture|fixture|electrif|electrical fitting)"), ("oth", r"(pre.?operative|contingenc|miscellaneous fixed|preliminary)"),
              ("wc", r"(working capital)"), ("turnover", r"(turn.?over|sales|sale proceeds|revenue|annual receipts)"), ("raw", r"(raw material)"),
              ("wages", r"(wages|salar|staff|employee|manpower cost|labou?r)"), ("util_cost", r"(power|electric|utilit|fuel)"), ("rent", r"\brent\b")]


def extract_profile(path):
    """suggest figures from a project profile PDF: {field: [(amount, line text)]}; the user confirms them"""
    out, text = {}, []
    with pdfplumber.open(path) as pdf:
        for pg in pdf.pages[:40]: text += (pg.extract_text() or "").splitlines()
    if sum(len(t) for t in text) < 40: raise ValueError("This PDF is a scanned image, so figures cannot be read from it. Open it and type the figures.")
    unit = 1.0
    if detect_unit(" ".join(text)) == "Lakhs": unit = 1e5
    for ln in text:
        nums = [to_num(x) for x in re.findall(r"\(?[\d,]+(?:\.\d+)?\)?", ln) if re.search(r"\d", x)]
        nums = [n for n in nums if n]
        if not nums: continue
        for k, rx in PROF_RULES:
            if re.search(rx, ln, re.I):
                m = nums[-1] if k not in ("turnover", "raw", "wages", "util_cost") or unit == 1 else nums[0]
                val = m * (unit if m < 5000 else 1)
                if val >= 1000: out.setdefault(k, []).append((val, ln.strip()[:140] + ("   [multiplied by 1,00,000]" if unit > 1 and m < 5000 else "")))
                break
    return out


def download_file(url, folder):
    r = requests.get(url, headers=UA, timeout=60); r.raise_for_status()
    if len(r.content) > 60e6: raise ValueError("The file is larger than 60 MB")
    fn = re.sub(r"[^\w.-]", "_", os.path.basename(urllib.parse.urlparse(url).path)) or "profile.pdf"
    p = os.path.join(folder, hashlib.md5(url.encode()).hexdigest()[:8] + "_" + fn)
    with open(p, "wb") as f: f.write(r.content)
    return p
# =====================================================================
#  SECTION 5 - EXCEL WORKBOOK (live formulas)
# =====================================================================
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as CL
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule

NAVY, TEAL, PALE, LINE = "17324D", "0F766E", "EEF3F7", "C9D3DC"
SHEET_TITLES = {"Assumptions": "Assumptions for projections", "Profit & Loss": "Profit and loss account", "Balance Sheet": "Balance sheet",
                "Cash Flow": "Cash flow statement (indirect method)", "Form II": "Form II - Operating statement", "Form III": "Form III - Analysis of balance sheet",
                "Form IV": "Form IV - Comparative statement of current assets and current liabilities", "Form V": "Form V - Computation of maximum permissible bank finance (MPBF)",
                "Form VI": "Form VI - Fund flow statement", "Ratios": "Ratio analysis", "DSCR": "Debt service coverage ratio", "Break-even": "Break-even analysis",
                "Term Loans": "Term loan statement", "Depreciation": "Fixed assets and depreciation", "Checks": "Checks (every figure should be zero)"}
ORDER = ["Form II", "Form III", "Form IV", "Form V", "Form VI", "Ratios", "DSCR", "Profit & Loss", "Balance Sheet", "Cash Flow", "Break-even", "Term Loans", "Depreciation", "Assumptions", "Checks"]
FIRST = 7
DISCLAIMER = ("The projections are based on the assumptions stated in this report and on information and explanations given by the management. "
              "Actual results may differ. The projected figures have not been audited.")


def unit_text(m): return "Amounts in rupees" if m.case["unit"] == "Rupees" else f"Rs in {m.case['unit'].lower()}"


def export_excel(case, path, firm=None):
    firm = firm or {}
    m = Model(case); wb = openpyxl.Workbook(); wb.remove(wb.active)
    c0 = 3; last = c0 + m.N - 1
    money = "#,##0;(#,##0);-" if case["unit"] == "Rupees" else "#,##0.00;(#,##0.00);-"
    FMT = {"amt": money, "pct": "0.00%", "ratio": "0.00", "days": "0"}
    thin = Side(style="thin", color=LINE); hair = Side(style="hair", color=LINE)
    F = lambda **k: Font(name="Calibri", size=k.pop("size", 10), **k)
    fill = lambda c: PatternFill("solid", fgColor=c)
    client = case["client"]["name"] or "Client"
    pcell = {}

    def head(ws, title, sub, ncol):
        ws["A1"] = client; ws["A1"].font = F(size=14, bold=True, color=NAVY)
        ws["A2"] = title; ws["A2"].font = F(size=11, bold=True, color=TEAL)
        ws["A3"] = sub; ws["A3"].font = F(size=9, italic=True, color="5B6B7A")
        ws.sheet_view.showGridLines = False
        ws.page_setup.orientation = "landscape"; ws.page_setup.paperSize = 9; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
        ws.page_margins.left = ws.page_margins.right = .4; ws.page_margins.top = .5; ws.page_margins.bottom = .6
        ws.oddFooter.left.text = client[:60].replace("&", "&&"); ws.oddFooter.right.text = "Page &P of &N"

    def hdr(ws, r, vals, c=1):
        for i, v in enumerate(vals):
            x = ws.cell(r, c + i, v); x.font = F(bold=True, color="FFFFFF"); x.fill = fill(NAVY)
            x.alignment = Alignment(horizontal="left" if i + c <= 2 else "center", vertical="center", wrap_text=True)

    names = ["Cover", "Form I"] + ORDER[:7] + ["Project Cost"] + ORDER[7:]
    if not m.project_cost()[0]: names.remove("Project Cost")
    for n in names: wb.create_sheet(n)
    for j in range(len(m.loans)): wb.create_sheet(f"TL {j+1}")
    if m.B: wb.create_sheet("Viability")
    wb.create_sheet("Sensitivity"); wb.create_sheet("Parameters")

    ws = wb["Parameters"]; head(ws, "Parameters", "Blue figures can be changed; all sheets recalculate", 3); hdr(ws, 5, ["", "Parameter", "Value"])
    for i, (k, v) in enumerate(m.params.items()):
        r = 6 + i; ws.cell(r, 2, m.param_labels[k]).font = F(); x = ws.cell(r, 3, v); x.font = F(color="0000FF" if k != "unit" else "000000")
        x.number_format = "#,##0" if k == "unit" else "0.00%"; pcell[k] = f"Parameters!$C${r}"
    ws.column_dimensions["A"].width = 3; ws.column_dimensions["B"].width = 62; ws.column_dimensions["C"].width = 16

    def ref(key, y):
        sh, i = m.where[key]; y = min(y, m.N - 1)
        return "0" if y < 0 else f"'{sh}'!{CL(c0 + y)}{FIRST + i}"

    def to_xl(e, y):
        s = REF.sub(lambda g: pcell[g[2]] if g[1] else ref(g[2], y + int(g[3][1:]) if g[3] else y), e)
        return "=" + _xl_macro(s)

    for sh, rows in m.sheets.items():
        ws = wb[sh]; head(ws, SHEET_TITLES[sh], unit_text(m), last)
        hdr(ws, 5, ["No.", "Particulars"] + m.years); hdr(ws, 6, ["", "Year ended 31 March"] + m.types)
        ws.freeze_panes = ws.cell(FIRST, c0); ws.print_title_rows = "1:6"
        ws.column_dimensions["A"].width = 5; ws.column_dimensions["B"].width = 58
        for y in range(m.N): ws.column_dimensions[CL(c0 + y)].width = 16 if case["unit"] == "Rupees" else 12.5
        for i, r in enumerate(rows):
            R = FIRST + i; a, b = ws.cell(R, 1, r.no or None), ws.cell(R, 2, r.label)
            b.alignment = Alignment(wrap_text=True, vertical="center", indent=0 if r.style in ("head", "total") else 1)
            bold = r.style in ("head", "total", "sub"); col = NAVY if r.style == "head" else "5B6B7A" if r.style == "memo" else "000000"
            a.font = F(color="5B6B7A"); b.font = F(bold=bold, color=col, italic=r.style == "memo")
            if r.style == "head":
                for c in range(1, last + 1): ws.cell(R, c).fill = fill(PALE)
                continue
            for y in range(m.N):
                x = ws.cell(R, c0 + y); x.number_format = FMT[r.kind]; blue = False
                x.border = Border(top=thin, bottom=thin) if r.style in ("total", "sub") else Border(bottom=hair)
                if r.nf and y == 0 and m.H: continue
                if r.ext: x.value = "=" + r.ext(y, True)
                else:
                    e = m.expr(r, y)
                    if e is None: x.value = round(m.inp(r.key, y), 6); blue = True
                    elif isinstance(e, (int, float)):
                        x.value = float(e); blue = y == m.H and m.B
                        if r.key and r.key.startswith("a_"): x.value = None          # no audited comparison for this line
                    elif e == "0": x.value = 0
                    else: x.value = to_xl(e, y)
                x.font = F(bold=bold, color="0000FF" if blue else col, italic=r.style == "memo"); x.alignment = Alignment(horizontal="right", vertical="center")
                if r.style == "total": x.fill = fill("F6F9FB")
            if r.style == "total": a.fill = b.fill = fill("F6F9FB")
    ws = wb["Checks"]
    rng = f"{CL(c0)}{FIRST}:{CL(last)}{FIRST + len(m.sheets['Checks']) - 1}"
    bad = dict(fill=fill("F8D7DA"), font=Font(color="B42318"))
    ws.conditional_formatting.add(rng, CellIsRule(operator="notBetween", formula=["-0.01", "0.01"], **bad))

    for j, L in enumerate(m.loans):
        ws = wb[f"TL {j+1}"]; head(ws, (L.get("name") or f"New term loan {j+1}") + " - repayment schedule", unit_text(m), 7); ws.freeze_panes = "A12"
        eq = L.get("type", "Equal principal") == "Equal principal"
        for r, (l, v, f) in enumerate([("Loan amount", float(L["amount"]) / m.u, money), ("Rate of interest", float(L["rate"]) / 100, "0.00%"), ("Tenure including moratorium (months)", max(1, int(L["tenure"])), "0"),
                                       ("Moratorium (months)", min(int(L["morat"]), max(1, int(L["tenure"])) - 1), "0"), ("Month of drawal (0 = April, 11 = March)", int(L["month"]), "0"), ("Column number of the drawal year", m.H + int(L["year"]) + 1, "0")]):
            ws.cell(3 + r, 5, None); ws.cell(3 + r, 1, unit_text(m) if r == 0 else None)
            ws.cell(3 + r, 2, l).font = F(); x = ws.cell(3 + r, 3, v); x.number_format = f; x.font = F(color="0000FF")
        if not eq:
            ws["B9"] = "Monthly instalment (EMI)"; ws["B9"].font = F(); ws["C9"] = "=IF(C4=0,C3/(C5-C6),PMT(C4/12,C5-C6,-C3))"; ws["C9"].number_format = money
        hdr(ws, 11, ["Month", "Year column", "Opening", "Interest", "Principal", "Instalment", "Closing"])
        for i in range(len(m.sched[j])):
            r = 12 + i
            v = [i + 1, f"=$C$8+INT(($C$7+A{r}-1)/12)", "=$C$3" if i == 0 else f"=G{r-1}", f"=C{r}*$C$4/12",
                 f"=IF(A{r}<=$C$6,0,$C$3/($C$5-$C$6))" if eq else f"=IF(A{r}<=$C$6,0,$C$9-D{r})", f"=D{r}+E{r}", f"=C{r}-E{r}"]
            for c, z in enumerate(v, 1):
                x = ws.cell(r, c, z); x.font = F(); x.number_format = "0" if c < 3 else money; x.border = Border(bottom=hair)
        for c, w in zip("ABCDEFG", (18, 40, 15, 14, 14, 14, 15)): ws.column_dimensions[c].width = w

    ws = wb["Form I"]; head(ws, "Form I - Particulars of existing and proposed credit limits", unit_text(m), 8)
    hdr(ws, 5, ["No.", "Nature of facility", "Bank", "Existing limit", "Outstanding", "Limit now proposed", "Rate %", "Security"])
    fac = case["facilities"]
    for i, f in enumerate(fac):
        for c, z in enumerate([i + 1, f["facility"], f["bank"], float(f["existing"] or 0) / m.u, float(f["outstanding"] or 0) / m.u, float(f["proposed"] or 0) / m.u, float(f["rate"] or 0) / 100, f["security"]], 1):
            x = ws.cell(6 + i, c, z); x.font = F(); x.border = Border(bottom=hair); x.alignment = Alignment(wrap_text=True, vertical="top")
            if c in (4, 5, 6): x.number_format = money
            if c == 7: x.number_format = "0.00%"
    r = 6 + max(1, len(fac)); ws.cell(r, 2, "Total").font = F(bold=True)
    for c in (4, 5, 6):
        x = ws.cell(r, c, f"=SUM({CL(c)}6:{CL(c)}{r-1})"); x.font = F(bold=True); x.number_format = money; x.border = Border(top=thin, bottom=thin)
    for c, w in zip("ABCDEFGH", (5, 32, 22, 15, 15, 18, 9, 42)): ws.column_dimensions[c].width = w

    if "Project Cost" in wb.sheetnames:
        ws = wb["Project Cost"]; head(ws, "Cost of project and means of finance", unit_text(m), 3); cost, means = m.project_cost(); r = 5
        for t, L in (("Cost of project", cost), ("Means of finance", means)):
            hdr(ws, r, ["No.", t, "Amount", "Share"]); s = r + 1; e = r + len(L)
            for i, (l, v) in enumerate(L):
                ws.cell(s + i, 1, i + 1).font = F(); ws.cell(s + i, 2, l).font = F(); x = ws.cell(s + i, 3, v / m.u); x.font = F(color="0000FF"); x.number_format = money
                x = ws.cell(s + i, 4, f"=IF(C{e+1}=0,0,C{s+i}/C{e+1})"); x.font = F(); x.number_format = "0.0%"
            ws.cell(e + 1, 2, "Total").font = F(bold=True); x = ws.cell(e + 1, 3, f"=SUM(C{s}:C{e})"); x.font = F(bold=True); x.number_format = money; x.border = Border(top=thin, bottom=thin); r = e + 4
        for c, w in zip("ABCD", (5, 44, 18, 10)): ws.column_dimensions[c].width = w
    if m.B:
        ws = wb["Viability"]; head(ws, "Project viability - net present value, IRR and payback", unit_text(m), m.N + 3); v = m.viability()
        if v:
            hdr(ws, 5, ["", "Particulars", "Start"] + m.years); z = CL(3 + m.N); g = lambda k, y: ref(k, y)
            term = f"{g('net', m.N-1)}+{g('tot_ca', m.N-1)}-{g('cash', m.N-1)}-({g('tot_cl', m.N-1)}-{g('bank_wc', m.N-1)}-{g('cm_tl', m.N-1)})"
            L = [("Investment in fixed assets", ["=-" + g("fa_add", 0)] + [None] * m.N), ("Cash flow before financing (operating + investing)", [None] + ["=" + g("cfo", y) + "+" + g("cfi", y) + ("+" + g("fa_add", 0) if y == 0 else "") for y in range(m.N)]),
                 ("Residual value (net block + working capital other than cash)", [None] * m.N + ["=" + term]), ("Net cash flow", [f"=SUM({CL(3+i)}6:{CL(3+i)}8)" for i in range(m.N + 1)])]
            for i, (l, vals) in enumerate(L):
                ws.cell(6 + i, 2, l).font = F(bold=i == 3)
                for c, q in enumerate(vals): x = ws.cell(6 + i, 3 + c, q); x.number_format = money; x.font = F(bold=i == 3)
            for r, l, q, f in ((11, "Net present value", f"=C9+NPV({pcell['disc']},D9:{z}9)", money), (12, "Internal rate of return", f"=IRR(C9:{z}9)" if v["irr"] is not None else "Not computable", "0.00%"),
                               (13, "Payback period (years, before residual value)", v["payback"] if v["payback"] else "Beyond the projection period", "0.0")):
                ws.cell(r, 2, l).font = F(bold=True); x = ws.cell(r, 3, q); x.font = F(bold=True); x.number_format = f
        ws.column_dimensions["A"].width = 3; ws.column_dimensions["B"].width = 58
        for i in range(m.N + 1): ws.column_dimensions[CL(3 + i)].width = 14

    ws = wb["Sensitivity"]; head(ws, "Sensitivity analysis", unit_text(m) + ". Values calculated by the application; they do not change with this workbook", 7)
    hdr(ws, 5, ["", "Situation", f"Net profit {m.years[m.H]}", f"Net profit {m.years[-1]}", "Average DSCR", "Minimum DSCR", "Lowest cash balance"])
    for i, t in enumerate(m.sensitivity()):
        for c, z in enumerate(t): x = ws.cell(6 + i, 2 + c, z if z is not None else "NA"); x.font = F(); x.number_format = "0.00" if c in (3, 4) else money; x.border = Border(bottom=hair)
    ws.column_dimensions["A"].width = 3; ws.column_dimensions["B"].width = 34
    for c in "CDEFG": ws.column_dimensions[c].width = 18

    # DSCR averages under the statement
    ws = wb["DSCR"]; r = FIRST + len(m.sheets["DSCR"]) + 1; p0, p1 = CL(c0 + m.H), CL(last); ra = FIRST + m.where["ds_a"][1]; rb = FIRST + m.where["ds_b"][1]; rd = FIRST + m.where["dscr"][1]
    for k, (l, q) in enumerate((("Average DSCR (projected years with term debt)", f'=IF(SUM({p0}{rb}:{p1}{rb})=0,"NA",SUMIF({p0}{rb}:{p1}{rb},">0",{p0}{ra}:{p1}{ra})/SUM({p0}{rb}:{p1}{rb}))'),
                                ("Minimum DSCR", f'=IF(COUNT({p0}{rd}:{p1}{rd})=0,"NA",MIN({p0}{rd}:{p1}{rd}))'))):
        ws.cell(r + k, 2, l).font = F(bold=True); x = ws.cell(r + k, 3, q); x.font = F(bold=True); x.number_format = "0.00"

    ws = wb["Cover"]; ws.sheet_view.showGridLines = False; ws.column_dimensions["A"].width = 3; ws.column_dimensions["B"].width = 30; ws.column_dimensions["C"].width = 60
    for r in range(2, 6):
        for c in range(2, 11): ws.cell(r, c).fill = fill(NAVY)
    ws["B3"] = client; ws["B3"].font = F(size=18, bold=True, color="FFFFFF"); ws["B4"] = f"CMA data and financial projections, {m.years[m.H]} to {m.years[-1]}"; ws["B4"].font = F(size=12, color="FFFFFF")
    cl = case["client"]; r = 7
    for l, v in (("Constitution", cl["constitution"]), ("Nature of business", cl["business"]), ("PAN", cl["pan"]), ("GSTIN", cl["gstin"]), ("Address", cl["address"]), ("Bank and branch", ", ".join(x for x in (cl["bank"], cl["branch"]) if x)),
                 ("Projection period", f"{case['proj_n']} projected years" + (" and one estimated year" if m.est else "")), ("Amounts", unit_text(m)), ("Prepared by", firm.get("firm", "")), ("Date", datetime.date.today().strftime("%d-%m-%Y"))):
        if v: ws.cell(r, 2, l).font = F(bold=True, color="5B6B7A"); x = ws.cell(r, 3, v); x.font = F(); x.alignment = Alignment(wrap_text=True); r += 1
    r += 1; ws.cell(r, 2, "Contents").font = F(bold=True, size=12, color=TEAL); r += 1
    for n in wb.sheetnames[1:]:
        x = ws.cell(r, 2, n); x.hyperlink = f"#'{n}'!A1"; x.font = F(color="0563C1", underline="single"); ws.cell(r, 3, SHEET_TITLES.get(n, "")).font = F(); r += 1
    ws.cell(r + 1, 2, "Blue figures are inputs. Black figures are formulas. Change the blue figures in Assumptions and every sheet recalculates.").font = F(italic=True, color="5B6B7A")
    ws.cell(r + 2, 2, DISCLAIMER).font = F(italic=True, color="5B6B7A")
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 1; ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    def chart(kind, title, keys, anchor, fmt):
        ch = kind(); ch.title = title; ch.height, ch.width = 7, 15; ch.legend.position = "b"
        for k, colr in keys:
            sh, i = m.where[k]; ch.add_data(Reference(wb[sh], min_col=2, max_col=last, min_row=FIRST + i, max_row=FIRST + i), from_rows=True, titles_from_data=True)
            s = ch.series[-1]
            if kind is BarChart: s.graphicalProperties.solidFill = colr
            else: s.graphicalProperties.line.solidFill = colr; s.smooth = False
        ch.set_categories(Reference(wb["Form II"], min_col=c0, max_col=last, min_row=5)); ch.y_axis.numFmt = fmt; ch.x_axis.delete = ch.y_axis.delete = False
        if len(keys) == 1: ch.legend = None
        ws.add_chart(ch, anchor)
    chart(BarChart, "Net sales (" + unit_text(m) + ")", [("net_sales", "257DE0")], "E7", "#,##0"); chart(BarChart, "Net profit (" + unit_text(m) + ")", [("pat", "257DE0")], "E22", "#,##0")
    wb.active = 0; wb.save(path); return path


# =====================================================================
#  SECTION 6 - WORD AND PDF REPORTS (one content, two formats)
# =====================================================================
def fmt_num(v, kind="amt", unit="Lakhs"):
    if v is None: return "NA" if kind != "amt" else ""
    if kind == "pct": return f"{v*100:.1f}%"
    if kind == "ratio": return f"{v:.2f}"
    if kind == "days": return f"{v:.0f}"
    d = 0 if unit == "Rupees" else 2
    x = round(abs(v), d)
    if x == 0: return "-"
    w, _, f = f"{x:.{d}f}".partition(".")
    if len(w) > 3: w = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", w[:-3]) + "," + w[-3:]
    s = w + ("." + f if f else "")
    return f"({s})" if v < 0 else s


def stmt_tables(m, sheet, maxcols, skip_memo=False):
    """-> list of (title, header, rows[(style, cells)])"""
    ys = list(range(m.N)); unit = m.case["unit"]; out = []
    parts = [ys] if len(ys) <= maxcols else [ys[i:i + math.ceil(len(ys) / math.ceil(len(ys) / maxcols))] for i in range(0, len(ys), math.ceil(len(ys) / math.ceil(len(ys) / maxcols)))]
    for n, p in enumerate(parts):
        rows = []
        for r in m.sheets[sheet]:
            if r.style == "head": rows.append(("head", [r.label] + [""] * len(p))); continue
            if skip_memo and r.style == "memo": continue
            if r.key == "a_taxrate" and m.case.get("tax_mode") == "Slab": continue
            vals = [None if (r.nf and y == 0 and m.H) else m.v(r.key, y) for y in p]
            if r.key.startswith("a_") and r.kind == "amt" and not any(m.v(r.key, y) for y in ys): continue
            if sheet in ("Profit & Loss", "Balance Sheet", "Cash Flow", "Depreciation", "Term Loans") and not r.style and not any(m.v(r.key, y) for y in ys if not (r.nf and y == 0 and m.H)): continue
            lab = (r.no + ". " if r.no else "") + r.label
            cells = []
            for y, v in zip(p, vals):
                if r.key.startswith("a_") and y < m.H and isinstance(m.expr(r, y), (int, float)): cells.append("")
                elif r.nf and y == 0 and m.H: cells.append("")
                else: cells.append(fmt_num(v, r.kind, unit))
            rows.append((r.style, [lab] + cells))
        clean = [x for i, x in enumerate(rows) if not (x[0] == "head" and (i + 1 == len(rows) or (rows[i + 1][0] == "head" and sheet == "Depreciation")))]
        if sheet == "Depreciation":            # hide classes with no figures
            res, i = [], 0
            while i < len(clean):
                if clean[i][0] == "head":
                    j = i + 1
                    while j < len(clean) and clean[j][0] != "head": j += 1
                    if any(c not in ("-", "", "NA") for _, cs in clean[i + 1:j] for c in cs[1:]) or any(m.v(f"fc_{k}", y) for k, l, _ in CLASSES if l == clean[i][1][0] for y in ys): res += clean[i:j]
                    i = j
                else: res.append(clean[i]); i += 1
            clean = res
        t = SHEET_TITLES[sheet] + (f" (part {n+1} of {len(parts)})" if len(parts) > 1 else "")
        out.append((t, ["Particulars"] + [f"{m.years[y]}\n{m.types[y]}" for y in p], clean))
    return out


def make_charts(m, folder):
    from matplotlib.figure import Figure
    import matplotlib
    matplotlib.rcParams["font.family"] = ["DejaVu Sans"]
    def base(title):
        f = Figure(figsize=(6.2, 2.5), dpi=200); ax = f.subplots(); ax.set_title(title, loc="left", fontsize=9, color="#191919", fontweight="bold")
        for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color("#C9D3DC"); ax.tick_params(length=0, labelsize=7, colors="#666666"); ax.grid(axis="y", color="#E8ECEF", lw=.6); ax.set_axisbelow(True); return f, ax
    out = {}; x = list(range(m.N)); lab = m.years if m.N <= 9 else [y[2:] for y in m.years]
    for k, t, fn in (("net_sales", f"Net sales ({unit_text(m)})", "sales"), ("pat", f"Net profit after tax ({unit_text(m)})", "pat")):
        f, ax = base(t); v = m.series(k); ax.bar(x, v, width=.5, color=["#9CC4F2" if y < m.H else "#257DE0" for y in x]); ax.set_xticks(x, lab)
        ax.axhline(0, color="#C9D3DC", lw=.8)
        for i in {0, max(0, m.H - 1), m.N - 1}: ax.annotate(fmt_num(v[i], "amt", m.case["unit"]), (i, v[i]), textcoords="offset points", xytext=(0, 3 if v[i] >= 0 else -10), ha="center", fontsize=7, color="#191919")
        ax.margins(y=.18)
        if m.H: f.text(.99, .955, "Lighter bars: audited years", ha="right", fontsize=6.5, color="#666666")
        f.tight_layout(); p = os.path.join(folder, fn + ".png"); f.savefig(p); out[fn] = p
    d = [m.v("dscr", y) for y in m.proj]
    if any(z is not None for z in d):
        pts = [(i, min(z, 1e6)) for i, z in enumerate(d) if z is not None]; f, ax = base("Debt service coverage ratio (times)")
        ax.bar([p[0] for p in pts], [p[1] for p in pts], width=.45, color="#257DE0"); ax.set_xticks(range(len(d)), [lab[y] for y in m.proj])
        for i, z in pts: ax.annotate(f"{z:.2f}", (i, z), textcoords="offset points", xytext=(0, 3), ha="center", fontsize=7, color="#191919")
        ax.axhline(1.5, color="#666666", lw=.9, ls="--"); ax.text(-.45, 1.5, "1.50", fontsize=6.5, color="#666666", va="bottom"); ax.margins(y=.18); ax.set_xlim(-.5, len(d) - .5)
        f.tight_layout(); p = os.path.join(folder, "dscr.png"); f.savefig(p); out["dscr"] = p
    return out


NARR = [("intro", "Introduction"), ("promoter", "Promoters and management"), ("product", "Product / service and its uses"), ("market", "Market and marketing"), ("process", "Process and technical details"),
        ("infra", "Location, utilities and manpower"), ("approvals", "Licences and approvals"), ("risk", "Risks and mitigation"), ("conclusion", "Conclusion")]


def draft_narrative(m):
    c = m.case["client"]; p = m.case.get("project") or {}; nm = c["name"] or "The applicant"; co = c["constitution"].lower(); biz = (c["business"] or p.get("name") or "[nature of business]"); biz = biz[0].lower() + biz[1:] if len(biz) > 1 and biz[1].islower() else biz
    f = lambda v: "Rs " + fmt_num(v, "amt", m.case["unit"]) + ("" if m.case["unit"] == "Rupees" else " " + m.case["unit"].lower())
    y0, y1 = m.H, m.N - 1; d = m.dscr_summary(); cost, means = m.project_cost(); L = m.H - 1
    prop = sum(float(x.get("proposed") or 0) for x in m.case["facilities"]) / m.u
    N = {}
    if m.B:
        N["intro"] = f"{nm} ({co}) proposes to set up a unit for {biz}" + (f" at {c['location']}" if c["location"] else "") + f". The total cost of the project is {f(sum(v for _, v in cost)/m.u)}. This report sets out the cost of the project, the means of finance and the expected working results for {m.years[y0]} to {m.years[y1]}."
    else:
        N["intro"] = f"{nm} ({co}) is engaged in {biz}" + (f" at {c['location']}" if c["location"] else "") + f". Net sales were {f(m.v('net_sales', L))} and net profit was {f(m.v('pat', L))} in {m.years[L]}. This report gives the financial projections for {m.years[y0]} to {m.years[y1]}" + (f" in support of credit facilities of {f(prop)}." if prop else ".")
    N["promoter"] = (f"The business is managed by {c['promoters']}. " if c["promoters"] else "") + "[Add the qualification, experience and net worth of each promoter.]"
    N["product"] = (f"The unit will deal in {biz}. " if m.B else f"The business deals in {biz}. ") + (f"Capacity taken from the reference profile: {p['capacity']}. " if p.get("capacity") else "") + "[Describe the product range, quality standards and uses.]"
    N["market"] = "[Describe the main customers, area of sale, competitors, orders in hand and the basis for the sales estimate.]"
    N["process"] = "[Describe the process, main machines with supplier quotations, and source of raw material.]"
    N["infra"] = (f"The unit is located at {c['location'] or c['address']}. " if c["location"] or c["address"] else "") + "[Add details of premises (owned or rented), power load, water and number of employees.]"
    N["approvals"] = "The unit will obtain or renew the registrations that apply to it, such as Udyam registration, GST registration and local authority, labour, pollution control and product-specific licences. [Keep only those that apply.]"
    bp = m.v("be_pct", y0)
    N["risk"] = "The main risks are lower sales than projected, higher material prices and delay in collection from debtors. The effect of lower sales, higher material cost and a higher interest rate is shown in the sensitivity analysis." + (f" The break-even point in {m.years[y0]} is {bp*100:.1f}% of projected sales." if bp is not None and 0 < bp < 5 else "")
    N["conclusion"] = f"Net sales are projected to reach {f(m.v('net_sales', y1))} and net profit {f(m.v('pat', y1))} by {m.years[y1]}." + (f" The average debt service coverage ratio is {d['avg']:.2f} and the minimum is {d['min']:.2f}." if d else "") + " These figures depend on the assumptions stated in this report being achieved."
    return N


def build_blocks(m, kind, firm, charts, maxcols):
    """kind: 'cma' or 'project'"""
    c = m.case["client"]; B = []; u = unit_text(m); unit = m.case["unit"]; A = B.append; fm = lambda v: fmt_num(v / m.u, "amt", unit)
    A(("cover", c["name"] or "Client", "Project report" if kind == "project" else "CMA data", (m.case.get("project") or {}).get("name") or c["business"], [x for x in (
        ("Projection period", f"{m.years[m.H]} to {m.years[-1]}"), ("Constitution", c["constitution"]), ("PAN", c["pan"]), ("GSTIN", c["gstin"]), ("Address", c["address"]), ("Submitted to", ", ".join(x for x in (c["bank"], c["branch"]) if x)),
        ("Prepared by", firm.get("firm", "")), ("Date", datetime.date.today().strftime("%d-%m-%Y"))) if x[1]]))
    d = m.dscr_summary(); ys = [y for y in range(m.N)]; pick = ys if len(ys) <= maxcols else sorted(set([max(0, m.H - 1)] + [m.H + round(i * (m.P - 1) / 4) for i in range(5)]))
    hl = [(l, k, kd) for l, k, kd in (("Net sales", "net_sales", "amt"), ("Net profit after tax", "pat", "amt"), ("Cash accruals", "cash_acc", "amt"), ("Tangible net worth", "r_tnw", "amt"), ("Bank borrowing for working capital", "bank_wc", "amt"),
          ("Term loans outstanding", "t_close", "amt"), ("Current ratio", "r_cr", "ratio"), ("TOL / TNW", "r_tol", "ratio"), ("Debt service coverage ratio", "dscr", "ratio"), ("Net profit / net sales", "r_np", "pct"))]
    A(("h1", "Financial highlights")); A(("p", u + "."))
    A(("table", ["Particulars"] + [f"{m.years[y]}\n{m.types[y]}" for y in pick], [("", [l] + [fmt_num(m.v(k, y), kd, unit) for y in pick]) for l, k, kd in hl], None))
    if d: A(("p", f"Average DSCR is {d['avg']:.2f} and minimum DSCR is {d['min']:.2f} over the {d['years']} projected years in which term debt is serviced."))
    if "sales" in charts: A(("img", charts["sales"])); A(("img", charts["pat"]))
    if "dscr" in charts: A(("img", charts["dscr"]))
    cost, means = m.project_cost()
    def costs():
        for t, L in (("Cost of project", cost), ("Means of finance", means)):
            s = sum(v for _, v in L) or 1
            A(("h2", t)); A(("table", ["Particulars", "Amount", "Share"], [("", [l, fm(v), f"{v/s*100:.1f}%"]) for l, v in L] + [("total", ["Total", fm(s), "100.0%"])], [.6, .22, .18]))
    if kind == "project":
        nar = {**draft_narrative(m), **{k: v for k, v in (m.case.get("narr") or {}).items() if v}}
        A(("pb",)); n = 0
        for k, t in NARR[:7]:
            n += 1; A(("h1", f"{n}. {t}"))
            for para in nar[k].split("\n"):
                if para.strip(): A(("p", para.strip()))
        if cost: A(("h1", f"{n+1}. Project cost and finance")); n += 1; A(("p", u + ".")); costs()
        pr = m.case.get("project") or {}
        if pr.get("source"): A(("p", f"Reference for cost and operating norms: {pr['source']}. {pr.get('url','')} Figures should be supported by current quotations."))
    if m.case["facilities"]:
        if kind == "cma": A(("pb",))
        A(("h1", "Form I - Credit limits, existing and proposed" if kind == "cma" else "Credit facilities")); A(("p", u + "."))
        A(("table", ["Facility", "Bank", "Existing limit", "Outstanding", "Proposed limit", "Rate", "Security"], [("text", [f["facility"], f["bank"], fm(float(f["existing"] or 0)), fm(float(f["outstanding"] or 0)), fm(float(f["proposed"] or 0)), f"{float(f['rate'] or 0):g}%", f["security"]]) for f in m.case["facilities"]] +
           [("total", ["Total", ""] + [fm(sum(float(f[k] or 0) for f in m.case["facilities"])) for k in ("existing", "outstanding", "proposed")] + ["", ""])], [.17, .15, .12, .12, .12, .07, .25]))
    if kind == "cma" and cost: A(("h1", "Cost of project and means of finance")); costs()
    seq = ORDER[:-1] if kind == "cma" else ["Assumptions", "Profit & Loss", "Balance Sheet", "Cash Flow", "DSCR", "Break-even", "Ratios", "Term Loans", "Depreciation"]
    for sh in seq:
        for t, h, rows in stmt_tables(m, sh, maxcols, skip_memo=sh in ("Profit & Loss", "Balance Sheet", "Form VI")):
            A(("cpb", len(rows))); A(("h1", t)); A(("p", u + "." + (" Percentages and days for audited years are calculated from the accounts." if sh == "Assumptions" and m.H else "") + (" Income tax is calculated slab-wise under the new regime, with cess and without surcharge." if sh == "Assumptions" and m.case.get("tax_mode") == "Slab" else ""))); A(("table", h, rows, None))
    A(("h1", "Sensitivity analysis")); A(("p", u + "."))
    q = lambda x: "NA" if x is None else f"{x:.2f}"
    A(("table", ["Situation", f"Net profit\n{m.years[m.H]}", f"Net profit\n{m.years[-1]}", "Average\nDSCR", "Minimum\nDSCR", "Lowest\ncash balance"], [("", [a, fmt_num(b, "amt", unit), fmt_num(e, "amt", unit), q(g), q(h), fmt_num(i, "amt", unit)]) for a, b, e, g, h, i in m.sensitivity()], [.3] + [.14] * 5))
    v = m.viability()
    if v:
        A(("h1", "Project viability")); A(("table", ["Particulars", "Result"], [("", ["Investment in fixed assets", fmt_num(v["cost"], "amt", unit)]), ("", [f"Net present value at {m.params['disc']*100:g}%", fmt_num(v["npv"], "amt", unit)]),
          ("", ["Internal rate of return", f"{v['irr']*100:.1f}%" if v["irr"] is not None else "Not computable"]), ("", ["Payback period (before residual value)", f"{v['payback']:.1f} years" if v["payback"] else "Beyond the projection period"])], [.65, .35]))
    if kind == "project":
        for k, t in NARR[7:]:
            A(("h1", t)); A(("p", nar[k]))
    A(("note", DISCLAIMER + (" Income tax is estimated at the rate or slab shown in the assumptions.")))
    if firm.get("firm"): A(("sign", firm))
    return B


def render_pdf(blocks, path, landscape_=True, footer=""):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle as PS
    from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Paragraph, Table, TableStyle, Spacer, PageBreak, Image, KeepTogether, CondPageBreak
    from xml.sax.saxutils import escape
    W, H = landscape(A4) if landscape_ else A4; M = 34; w = W - 2 * M; nv, tl, gr = colors.HexColor("#" + NAVY), colors.HexColor("#" + TEAL), colors.HexColor("#5B6B7A")
    st = {"p": PS("p", fontName="Helvetica", fontSize=9.5, leading=13.5, spaceAfter=6), "h1": PS("h1", fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=nv, spaceBefore=10, spaceAfter=5), "h2": PS("h2", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=tl, spaceBefore=6, spaceAfter=4),
          "note": PS("n", fontName="Helvetica-Oblique", fontSize=8.5, leading=11.5, textColor=gr, spaceBefore=12)}
    def page(cv, doc):
        cv.saveState()
        if doc.page > 1:
            cv.setStrokeColor(colors.HexColor("#" + LINE)); cv.line(M, 28, W - M, 28); cv.setFont("Helvetica", 7.5); cv.setFillColor(gr); cv.drawString(M, 17, footer[:110]); cv.drawRightString(W - M, 17, f"Page {doc.page}")
        cv.restoreState()
    doc = BaseDocTemplate(path, pagesize=(W, H), leftMargin=M, rightMargin=M, topMargin=32, bottomMargin=36, title=footer, author="")
    doc.addPageTemplates([PageTemplate("a", [Frame(M, 36, w, H - 68, 0, 0, 0, 0)], onPage=page)]); S = []; E = lambda t: escape(str(t))
    for b in blocks:
        k = b[0]
        if k == "cover":
            _, name, kind, sub, info = b
            band = Table([[Paragraph(f'<font size="24" color="white"><b>{E(name)}</b></font>', PS("a", leading=30))], [Paragraph(f'<font size="14" color="white">{E(kind)}</font>', PS("b", leading=20))], [Paragraph(f'<font size="11" color="#D5E3EE">{E(sub or "")}</font>', PS("c", leading=16))]], colWidths=[w])
            band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), nv), ("LEFTPADDING", (0, 0), (-1, -1), 26), ("TOPPADDING", (0, 0), (0, 0), 30), ("BOTTOMPADDING", (0, 2), (0, 2), 28)]))
            it = Table([[Paragraph(f'<font color="#5B6B7A">{E(a)}</font>', st["p"]), Paragraph(E(v), st["p"])] for a, v in info], colWidths=[120, w - 120 - 26]); it.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
            S += [Spacer(1, H * .1), band, Spacer(1, 26), it, PageBreak()]
        elif k in ("h1", "h2"): S += [CondPageBreak(110), Paragraph(E(b[1]), st[k])]
        elif k in ("p", "note"): S.append(Paragraph(E(b[1]), st[k]) if k == "p" else KeepTogether([CondPageBreak(170), Paragraph(E(b[1]), st[k])]))
        elif k == "pb": S.append(PageBreak())
        elif k == "cpb": S.append(CondPageBreak(min(H - 80, 80 + 15 * b[1])))
        elif k == "img": S += [Image(b[1], width=440, height=440 * 2.5 / 6.2), Spacer(1, 4)]
        elif k == "sign":
            f = b[1]; S.append(KeepTogether([Spacer(1, 22), Paragraph("For " + E(f.get("firm", "")), st["p"]), Spacer(1, 30), Paragraph("<br/>".join(E(x) for x in (f.get("partner", ""), "Membership No. " + f["mno"] if f.get("mno") else "", "FRN " + f["frn"] if f.get("frn") else "", "Place: " + f["place"] if f.get("place") else "") if x), st["p"])]))
        elif k == "table":
            _, hd, rows, wd = b; n = len(hd); fs = 8.5 if n <= 9 else 7.6 if n <= 11 else 7
            if wd: cw = [w * x for x in wd]
            else:
                c = min(74, max(50, (w * .72) / (n - 1))); cw = [w - c * (n - 1)] + [c] * (n - 1)
                if n - 1 <= 7 and landscape_: cw = [w - 74 * (n - 1)] + [74] * (n - 1)
            c0 = PS("c0", fontName="Helvetica", fontSize=fs, leading=fs + 2.2); hb = PS("hb", parent=c0, fontName="Helvetica-Bold", textColor=colors.white); hr = PS("hr", parent=hb, alignment=2); cr = PS("cr", parent=c0, alignment=2); cb = PS("cb", parent=c0, fontName="Helvetica-Bold"); ci = PS("ci", parent=c0, fontName="Helvetica-Oblique", textColor=gr, leftIndent=8); hd0 = PS("hd0", parent=cb, textColor=nv)
            data = [[Paragraph(E(x).replace("\n", "<br/>"), hb if i == 0 or (rows and rows[0][0] == "text" and not re.search("limit|Outst|Rate", x)) else hr) for i, x in enumerate(hd)]]
            ts = [("BACKGROUND", (0, 0), (-1, 0), nv), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("FONT", (1, 1), (-1, -1), "Helvetica", fs), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 1.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2), ("LINEBELOW", (0, 1), (-1, -1), .25, colors.HexColor("#E1E7EC"))]
            for i, (s, cells) in enumerate(rows, 1):
                p = {"head": hd0, "total": cb, "sub": cb, "memo": ci}.get(s, c0)
                data.append([Paragraph(E(cells[0]), p)] + ([Paragraph(E(x), cr if re.search("limit|Outst|Rate", hd[q]) else c0) for q, x in enumerate(cells[1:], 1)] if s == "text" else list(cells[1:])))
                if s == "head": ts += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#" + PALE)), ("SPAN", (0, i), (-1, i))]
                if s in ("total", "sub"): ts.append(("FONT", (1, i), (-1, i), "Helvetica-Bold", fs))
                if s == "total": ts += [("LINEABOVE", (0, i), (-1, i), .7, nv), ("LINEBELOW", (0, i), (-1, i), .7, nv)]
                if s == "memo": ts.append(("TEXTCOLOR", (1, i), (-1, i), gr))
            t = Table(data, colWidths=cw, repeatRows=1); t.setStyle(TableStyle(ts)); S += [t, Spacer(1, 8)]
    doc.build(S); return path


def render_docx(blocks, path, footer=""):
    from docx.shared import Pt, RGBColor, Mm, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    D = docx.Document(); sec = D.sections[0]; sec.page_width, sec.page_height = Mm(210), Mm(297); sec.left_margin = sec.right_margin = Mm(16); sec.top_margin = sec.bottom_margin = Mm(16); w = 178.0
    rgb = lambda h: RGBColor.from_string(h)
    n = D.styles["Normal"]; n.font.name = "Calibri"; n.font.size = Pt(11); n.paragraph_format.space_after = Pt(6)
    for s, z, c in (("Heading 1", 14, NAVY), ("Heading 2", 11.5, TEAL)):
        x = D.styles[s]; x.font.name = "Calibri"; x.font.size = Pt(z); x.font.bold = True; x.font.color.rgb = rgb(c); x.element.rPr.rFonts.set(qn("w:asciiTheme"), "") ; x.element.rPr.rFonts.attrib.pop(qn("w:asciiTheme"), None); x.element.rPr.rFonts.attrib.pop(qn("w:hAnsiTheme"), None); x.paragraph_format.space_before = Pt(10); x.paragraph_format.space_after = Pt(4)
    def shade(cell, c):
        e = OxmlElement("w:shd"); e.set(qn("w:val"), "clear"); e.set(qn("w:color"), "auto"); e.set(qn("w:fill"), c); cell._tc.get_or_add_tcPr().append(e)
    fp = sec.footer.paragraphs[0]; r = fp.add_run(footer + "    Page "); r.font.size = Pt(8)
    for t, tx in (("begin", None), (None, "PAGE"), ("end", None)):
        r = fp.add_run(); r.font.size = Pt(8)
        if t: e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), t)
        else: e = OxmlElement("w:instrText"); e.text = tx
        r._r.append(e)
    pend = False
    for b in blocks:
        k = b[0]
        if k == "cover":
            for _ in range(5): D.add_paragraph()
            for t, z, c in ((b[1], 28, NAVY), (b[2], 18, TEAL), (b[3] or "", 13, "5B6B7A")):
                p = D.add_paragraph(); r = p.add_run(t); r.font.size = Pt(z); r.bold = z > 13; r.font.color.rgb = rgb(c)
            D.add_paragraph()
            for a, v in b[4]:
                p = D.add_paragraph(); p.paragraph_format.tab_stops.add_tab_stop(Mm(45)); p.paragraph_format.left_indent = Mm(45); p.paragraph_format.first_line_indent = Mm(-45); r = p.add_run(a + "\t"); r.font.color.rgb = rgb("5B6B7A"); p.add_run(v)
            pend = True
        elif k == "pb" or (k == "cpb" and b[1] > 12): pend = True
        elif k == "cpb": pass
        elif k in ("h1", "h2"):
            h = D.add_heading(b[1], 1 if k == "h1" else 2); h.paragraph_format.page_break_before = pend; h.paragraph_format.keep_with_next = True; pend = False
        elif k in ("p", "note"):
            p = D.add_paragraph(); r = p.add_run(b[1]); r.italic = k == "note"
            if k == "note": r.font.size = Pt(10)
        elif k == "img": D.add_picture(b[1], width=Mm(150))
        elif k == "sign":
            f = b[1]; D.add_paragraph("\nFor " + f.get("firm", "")); D.add_paragraph("\n" + "\n".join(x for x in (f.get("partner", ""), "Membership No. " + f["mno"] if f.get("mno") else "", "FRN " + f["frn"] if f.get("frn") else "", "Place: " + f["place"] if f.get("place") else "") if x))
        elif k == "table":
            _, hd, rows, wd = b; nc = len(hd); fs = 9 if nc <= 7 else 8
            cw = [w * x for x in wd] if wd else [w - min(20, 118 / (nc - 1)) * (nc - 1)] + [min(20, 118 / (nc - 1))] * (nc - 1)
            t = D.add_table(rows=1 + len(rows), cols=nc); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
            tp = t._tbl.tblPr; bd = OxmlElement("w:tblBorders")
            for e_ in ("top", "bottom", "insideH"): e = OxmlElement("w:" + e_); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), LINE); bd.append(e)
            tp.append(bd)
            for i, col in enumerate(t.columns): col.width = Mm(cw[i])
            for ri, (s, cells) in enumerate([("hdr", hd)] + rows):
                row = t.rows[ri]
                if s == "head": row.cells[0].merge(row.cells[-1]); cells = cells[:1]
                trp = row._tr.get_or_add_trPr(); e = OxmlElement("w:cantSplit"); trp.append(e)
                if ri == 0: trp.append(OxmlElement("w:tblHeader"))
                for ci, v in enumerate(cells):
                    c = row.cells[ci]; c.width = Mm(w if s == "head" else cw[ci]); p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(1); p.paragraph_format.space_before = Pt(1); r = p.add_run(str(v)); r.font.size = Pt(fs)
                    r.bold = s in ("hdr", "head", "total", "sub"); r.italic = s == "memo"
                    if ci and (s not in ("text", "hdr") or rows[0][0] != "text" or re.search("limit|Outst|Rate", hd[ci])) and not (s == "text" and not re.search("limit|Outst|Rate", hd[ci])): p.alignment = AL.RIGHT
                    if s == "hdr": shade(c, NAVY); r.font.color.rgb = rgb("FFFFFF")
                    if s == "head": shade(c, PALE); r.font.color.rgb = rgb(NAVY)
            D.add_paragraph().paragraph_format.space_after = Pt(2)
    D.save(path); return path


def export_reports(case, folder, what, firm=None):
    """what: set of 'xlsx','cma_pdf','proj_pdf','proj_docx'. Returns created files."""
    firm = firm or {}; m = Model(case); nm = re.sub(r"[^\w .-]", "", case["client"]["name"] or "Client").strip().rstrip(".") or "Client"; out = []; os.makedirs(folder, exist_ok=True)
    foot = (case["client"]["name"] or "Client") + " | " + f"{m.years[m.H]} to {m.years[-1]}"; ru = case["unit"] == "Rupees"
    P = lambda s: os.path.join(folder, f"{nm} - {s}")
    if "xlsx" in what: out.append(export_excel(case, P("CMA Data.xlsx"), firm))
    with tempfile.TemporaryDirectory() as td:
        ch = make_charts(m, td) if what - {"xlsx"} else {}
        if "cma_pdf" in what: out.append(render_pdf(build_blocks(m, "cma", firm, ch, 8 if ru else 13), P("CMA Report.pdf"), True, foot))
        if "proj_pdf" in what: out.append(render_pdf(build_blocks(m, "project", firm, ch, 5 if ru else 8), P("Project Report.pdf"), False, foot))
        if "proj_docx" in what: out.append(render_docx(build_blocks(m, "project", firm, ch, 5 if ru else 8), P("Project Report.docx"), foot))
    return out


def input_template(path):
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Financial Data"; y = new_case()["base_fy"]
    ws["A1"] = "Audited financial data"; ws["A1"].font = Font(bold=True, size=14, color=NAVY); ws["A2"] = "Enter amounts in rupees. Do not change the names in column A."
    for c, v in enumerate(["Particulars", f"31-03-{y-1}", f"31-03-{y}"], 1): x = ws.cell(4, c, v); x.font = Font(bold=True, color="FFFFFF"); x.fill = PatternFill("solid", fgColor=NAVY)
    r = 5; last = None
    for k, l, n in HEADS:
        if n != last: x = ws.cell(r, 1, {"P": "PROFIT & LOSS ACCOUNT", "M": "CHECK FIGURE", "L": "LIABILITIES", "A": "ASSETS"}[n]); x.font = Font(bold=True, color=TEAL); r += 1; last = n
        ws.cell(r, 1, l)
        for c in (2, 3): ws.cell(r, c).number_format = "#,##0"
        r += 1
    ws.column_dimensions["A"].width = 58; ws.column_dimensions["B"].width = ws.column_dimensions["C"].width = 18; ws.freeze_panes = "B5"; wb.save(path); return path
# =====================================================================
#  SECTION 7 - APPLICATION SCREENS
# =====================================================================
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QUrl, QPointF
from PySide6.QtGui import QBrush, QColor, QFont, QDesktopServices, QKeySequence, QShortcut, QPixmap, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import *

HOME = os.environ.get("CMA_STUDIO_HOME") or os.path.join(os.path.expanduser("~"), "CMA Studio")
os.makedirs(HOME, exist_ok=True)
SETTINGS = os.path.join(HOME, "settings.json"); DBFILE = os.path.join(HOME, "projects.db")

QSS = """
* { font-family: 'Segoe UI', 'Inter', 'Arial'; font-size: 13px; color: #1C2B39; }
QMainWindow, #page, QDialog, QScrollArea, #scrollbody { background: #F4F6F8; }
#side { background: #17324D; } #side QLabel { color: #FFFFFF; }
#brand { font-size: 19px; font-weight: 700; padding: 18px 18px 0 18px; } #brand2 { color: #A9BED0; font-size: 12px; padding: 0 18px 12px 18px; }
#side QPushButton { color: #D5E3EE; background: transparent; border: none; text-align: left; padding: 10px 18px; border-left: 3px solid transparent; }
#side QPushButton:hover { background: #21425F; } #side QPushButton:checked { background: #244967; color: #FFFFFF; border-left: 3px solid #4FD1C5; font-weight: 600; }
#side QPushButton:disabled { color: #6F889D; }
#h1 { font-size: 21px; font-weight: 700; color: #17324D; } #sub { color: #5B6B7A; } #h2 { font-size: 14px; font-weight: 600; color: #17324D; }
#card { background: #FFFFFF; border: 1px solid #DCE3E9; border-radius: 8px; } #kpi { font-size: 19px; font-weight: 700; color: #17324D; } #kl { color: #5B6B7A; font-size: 12px; }
QPushButton { background: #FFFFFF; border: 1px solid #C2CDD6; border-radius: 6px; padding: 7px 14px; } QPushButton:hover { background: #EEF3F7; } QPushButton:disabled { color: #9AA7B2; }
QPushButton:focus { border: 1px solid #0F766E; }
#primary { background: #0F766E; color: #FFFFFF; border: 1px solid #0F766E; font-weight: 600; } #primary:hover { background: #0B5E58; } #primary:disabled { background: #9DC5C1; border-color: #9DC5C1; }
#seg { border-radius: 0; padding: 7px 18px; margin: 0; } #seg:checked { background: #17324D; color: #FFFFFF; font-weight: 600; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background: #FFFFFF; border: 1px solid #C2CDD6; border-radius: 5px; padding: 6px 8px; selection-background-color: #0F766E; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus { border: 1px solid #0F766E; }
QTableWidget { background: #FFFFFF; border: 1px solid #DCE3E9; border-radius: 6px; gridline-color: #E8EDF1; alternate-background-color: #FAFBFC; selection-background-color: #D6EAE8; selection-color: #1C2B39; }
QTableWidget QLineEdit { border-radius: 0; padding: 0 4px; border: 1px solid #0F766E; }
QHeaderView::section { background: #EEF3F7; color: #17324D; font-weight: 600; border: none; border-right: 1px solid #DCE3E9; border-bottom: 1px solid #C9D3DC; padding: 7px 8px; }
QTabBar::tab { background: transparent; padding: 8px 12px; border-bottom: 2px solid transparent; color: #5B6B7A; } QTabBar::tab:selected { color: #0F766E; border-bottom: 2px solid #0F766E; font-weight: 600; } QTabWidget::pane { border: none; }
QComboBox { padding-right: 24px; } QComboBox::drop-down { border: none; width: 24px; } QComboBox::down-arrow { image: url(@down); width: 10px; height: 10px; }
QSpinBox, QDoubleSpinBox { padding-right: 24px; } QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button { border: none; background: transparent; width: 22px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(@up); width: 9px; height: 9px; } QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(@down); width: 9px; height: 9px; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 0; } QScrollBar:horizontal { background: transparent; height: 11px; margin: 0; } QScrollBar::handle { background: #B9C5CF; border-radius: 5px; min-height: 30px; min-width: 30px; } QScrollBar::handle:hover { background: #93A3B1; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar { background: #FFFFFF; border-top: 1px solid #DCE3E9; } QToolTip { background: #17324D; color: #FFFFFF; border: none; padding: 5px; }
"""


def style_sheet():
    """draw the small arrows once and return the style sheet"""
    q = QSS
    for n, pts in (("down", [(3, 7), (10, 14), (17, 7)]), ("up", [(3, 13), (10, 6), (17, 13)])):
        px = QPixmap(20, 20); px.fill(Qt.transparent); p = QPainter(px); p.setRenderHint(QPainter.Antialiasing); p.setPen(QPen(QColor("#5B6B7A"), 2.4)); p.drawPolyline(QPolygonF([QPointF(*z) for z in pts])); p.end()
        f = os.path.join(HOME, f"arrow_{n}.png"); px.save(f); q = q.replace("@" + n, '"' + f.replace("\\", "/") + '"')
    return q


def L(text, name=None, wrap=False):
    w = QLabel(text); w.setWordWrap(wrap)
    if name: w.setObjectName(name)
    return w


def btn(text, fn, primary=False, tip=None):
    b = QPushButton(text.replace("&", "&&")); b.clicked.connect(lambda: fn()); b.setCursor(Qt.PointingHandCursor)
    if primary: b.setObjectName("primary")
    if tip: b.setToolTip(tip)
    return b


def card(title=None):
    f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(9)
    if title: v.addWidget(L(title, "h2"))
    return f, v


def hrow(*w, stretch=True):
    h = QHBoxLayout(); h.setSpacing(8)
    for x in w: h.addWidget(x) if isinstance(x, QWidget) else h.addLayout(x)
    if stretch: h.addStretch(1)
    return h


class Worker(QThread):
    done = Signal(object, str); step = Signal(str)
    def __init__(s, fn, parent): super().__init__(parent); s.fn = fn; s.halt = False
    def run(s):
        try: s.done.emit(s.fn(s), "")
        except Exception as e: s.done.emit(None, str(e) or type(e).__name__)


class Grid(QTableWidget):
    """number grid with copy, paste from Excel, delete and fill right"""
    edited = Signal()
    def __init__(s):
        super().__init__(); s.setAlternatingRowColors(True); s.verticalHeader().hide(); s.verticalHeader().setDefaultSectionSize(28); s.busy = False; s.itemChanged.connect(s._chg)
        s.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel); s.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    def _chg(s, it):
        if s.busy: return
        s.busy = True; v = to_num(it.text())
        if it.text().strip() and v is None: it.setText(""); QApplication.beep()
        elif v is not None: it.setText(s.show_num(v))
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter); s.busy = False; s.edited.emit()
    @staticmethod
    def show_num(v):
        if abs(v) < 1e-9: return ""
        neg = v < 0; t = f"{abs(v):.2f}"; w, f = t.split(".")
        if len(w) > 3: w = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", w[:-3]) + "," + w[-3:]
        return ("-" if neg else "") + w + ("" if f == "00" else "." + f)
    def num(s, r, c):
        it = s.item(r, c); return (to_num(it.text()) or 0.0) if it else 0.0
    def keyPressEvent(s, e):
        if e.matches(QKeySequence.Paste):
            rows = [l.split("\t") for l in QApplication.clipboard().text().rstrip("\n").split("\n")]; r0, c0 = s.currentRow(), s.currentColumn(); s.busy = True
            for i, line in enumerate(rows):
                for j, t in enumerate(line):
                    it = s.item(r0 + i, c0 + j) if r0 + i < s.rowCount() and c0 + j < s.columnCount() else None
                    v = to_num(t.strip().rstrip("%"))
                    if it and it.flags() & Qt.ItemIsEditable and v is not None: it.setText(s.show_num(v)); it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            s.busy = False; s.edited.emit(); return
        if e.matches(QKeySequence.Copy):
            ix = s.selectedIndexes()
            if ix:
                rs, cs = sorted({i.row() for i in ix}), sorted({i.column() for i in ix})
                QApplication.clipboard().setText("\n".join("\t".join(s.item(r, c).text() if s.item(r, c) else "" for c in cs) for r in rs))
            return
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            s.busy = True
            for i in s.selectedItems():
                if i.flags() & Qt.ItemIsEditable: i.setText("")
            s.busy = False; s.edited.emit(); return
        super().keyPressEvent(e)


def cell(text, edit=False, right=True, bold=False, color=None, bg=None):
    it = QTableWidgetItem(str(text)); it.setTextAlignment((Qt.AlignRight if right else Qt.AlignLeft) | Qt.AlignVCenter)
    if not edit: it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if bold: f = it.font(); f.setBold(True); it.setFont(f)
    if color: it.setForeground(QColor(color))
    if bg: it.setBackground(QColor(bg))
    return it


def table(heads, stretch=0):
    t = QTableWidget(0, len(heads)); t.setHorizontalHeaderLabels(heads); t.verticalHeader().hide(); t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.verticalHeader().setDefaultSectionSize(30)
    if stretch is not None: t.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.Stretch)
    return t


HEADFILE = os.path.join(HOME, "my_heads.json")
def head_key(ln): return (ln.get("stype") or "") + "|" + re.sub(r"[^a-z0-9]", "", clean_label(ln["label"]).lower())
def my_heads():
    try:
        with open(HEADFILE, encoding="utf-8") as f: return {k: v for k, v in json.load(f).items() if v in HEAD_LABEL or v in LABELS}
    except (OSError, ValueError): return {}


class ImportDialog(QDialog):
    """every line of the file with its CMA head; the tally below changes with each choice"""
    def __init__(s, parent, data, path, case):
        super().__init__(parent); s.data, s.case0, s.ready, s.good = data, case, False, False; mine = my_heads()
        for ln in data["lines"]:                                       # heads the user chose earlier for the same ledger
            if head_key(ln) in mine and (not ln.get("why") or ln["why"].startswith("from the")): ln["head"], ln["why"] = mine[head_key(ln)], "your earlier choice"
        s.first = [ln["head"] for ln in data["lines"]]
        s.setWindowTitle("Check the imported figures"); s.resize(1180, 760); v = QVBoxLayout(s)
        v.addWidget(L("Check the head chosen for each line", "h1")); v.addWidget(L(os.path.basename(path) + ". Yellow lines need a head. Lines already counted in another line are ignored, with the reason shown.", "sub", True))
        if data.get("failed"): v.addWidget(L(f"<span style='color:#B42318'><b>{data['failed']} formula cells have no saved result and could not be worked out.</b> Open the file in Excel, save it, and upload it again.</span>", None, True))
        s.unit = QComboBox(); s.unit.addItems(UNITS); s.unit.setCurrentText(data["unit"]); ys = data["years"][-3:]; s.years = ys; h = [L("Amounts in the file are in"), s.unit]
        s.base = QComboBox(); s.real = all(y > 1900 for y in ys)
        if not s.real:
            s.base.addItems([f"{y-1}-{str(y)[2:]}" for y in range(case["base_fy"] + 2, case["base_fy"] - 6, -1)]); s.base.setCurrentIndex(2); h += [L("Latest year in the file"), s.base]
        s.show_ = QComboBox(); s.show_.addItems(["All lines", "Lines that need a head", "Lines used in CMA", "Ignored lines"]); h += [L("Show"), s.show_]; s.find = QLineEdit(); s.find.setPlaceholderText("Find a ledger"); s.find.setMaximumWidth(200); h.append(s.find)
        s.cs = QLineEdit(); s.cs.setAlignment(Qt.AlignRight); s.cs.setMaximumWidth(140)
        v.addLayout(hrow(*h))
        if data.get("tb"): v.addLayout(hrow(L("Closing stock (not part of a trial balance), in the same unit"), s.cs))
        s.keys = ["#unmapped", "#ignore"] + [k for k, _, _ in HEADS] + ["#change", "#op_rm", "#draw"]; labs = [LABELS.get(k) or HEAD_LABEL[k] for k in s.keys]; nc = 2 + len(ys); s.hc = nc
        s.t = table(["Line in the file", "Sheet"] + [f"{y-1}-{str(y)[2:]}" if s.real else ("Latest year" if y == 0 else "Previous year") for y in reversed(ys)] + ["Head in CMA", "Remark"], None); s.t.setRowCount(len(data["lines"])); s.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for c, w in ((0, 270), (1, 105), (nc, 300), (nc + 1, 200)): s.t.setColumnWidth(c, w)
        s.t.horizontalHeader().setSectionResizeMode(nc + 1, QHeaderView.Stretch)
        for r, ln in enumerate(data["lines"]):
            s.t.setItem(r, 0, cell(ln["label"], right=False)); s.t.setItem(r, 1, cell(ln["sheet"], right=False, color="#5B6B7A")); s.t.setItem(r, nc + 1, cell(ln.get("why", ""), right=False, color="#5B6B7A"))
            for c, y in enumerate(reversed(ys)): s.t.setItem(r, 2 + c, cell(Grid.show_num(ln["vals"].get(y, 0)) or "-")); s.t.setColumnWidth(2 + c, 120)
            cb = QComboBox(); cb.addItems(labs); cb.setCurrentIndex(s.keys.index(ln["head"])); cb.setFocusPolicy(Qt.StrongFocus); cb.wheelEvent = lambda e: e.ignore(); cb.currentIndexChanged.connect(lambda i, r=r: s.changed(r, i)); s.t.setCellWidget(r, nc, cb)
        s.t.verticalHeader().setDefaultSectionSize(34); v.addWidget(s.t, 1); v.addWidget(L("To change several lines together, select them with Ctrl or Shift, then change the head of one.", "sub", True)); s.sum = L("", None, True); f, fv = card(); fv.addWidget(s.sum); v.addWidget(f)
        s.setyr = QCheckBox("Set the audited years of this CMA from the file"); s.setyr.setChecked(True); s.clr = QCheckBox("Clear the earlier figures of these years first"); s.clr.setChecked(True); s.clr.setToolTip("A profit & loss file clears only profit & loss figures; a balance sheet file clears only balance sheet figures"); s.clr.toggled.connect(lambda *_: s.tm.start()); v.addLayout(hrow(s.setyr, s.clr)); v.addLayout(hrow(btn("Cancel", s.reject), btn("Use these figures", s.finish, True)))
        s.tm = QTimer(s); s.tm.setSingleShot(True); s.tm.setInterval(120); s.tm.timeout.connect(s.tally)
        for sig in (s.unit.currentTextChanged, s.base.currentIndexChanged, s.cs.textChanged, s.setyr.toggled): sig.connect(lambda *_: s.tm.start())
        s.show_.currentIndexChanged.connect(lambda *_: s.filter()); s.find.textChanged.connect(lambda *_: s.filter()); s.ready = True; s.paint(); s.tally(); s.show_.setCurrentIndex(1 if any(h == "#unmapped" for h in s.first) else 2)
    def head(s, r): return s.keys[s.t.cellWidget(r, s.hc).currentIndex()]
    def changed(s, r, i):
        if not s.ready: return
        rows = {x.row() for x in s.t.selectedIndexes()}
        if r in rows and len(rows) > 1:
            s.ready = False
            for q in rows:
                if not s.t.isRowHidden(q): s.t.cellWidget(q, s.hc).setCurrentIndex(i)
            s.ready = True
        s.paint(); s.tm.start()
    def paint(s):
        for r in range(s.t.rowCount()):
            h = s.head(r); bg = QColor("#FFF3C4") if h == "#unmapped" else QBrush(); fg = QColor("#8A97A3") if h == "#ignore" else QColor("#1C2B39")
            for c in range(s.hc):
                s.t.item(r, c).setBackground(bg); s.t.item(r, c).setForeground(fg)
    def filter(s):
        k, q = s.show_.currentIndex(), s.find.text().strip().lower()
        for r in range(s.t.rowCount()):
            h = s.head(r); ok = k == 0 or (k == 1 and h == "#unmapped") or (k == 2 and h not in ("#unmapped", "#ignore")) or (k == 3 and h == "#ignore"); s.t.setRowHidden(r, not (ok and q in s.t.item(r, 0).text().lower()))
    def tally(s):
        c = copy.deepcopy(s.case0)
        try:
            s.apply(c); m = Model(c); un = c["unit"]; q = lambda x: fmt_num(x, "amt", un); out = []; n = sum(s.head(r) == "#unmapped" for r in range(s.t.rowCount()))
            out.append(f"<span style='color:#9A5B00'><b>{n} line{'s need' if n > 1 else ' needs'} a head.</b> They are not added until you choose one.</span>" if n else "Every line has a head or a reason for being ignored.")
            good = n == 0 and not s.data.get("failed") and not s.data.get("tb") and s.real
            for y in range(m.H):
                if not (m.v("tot_ast", y) and m.v("net_sales", y)): good = False
                if not (m.v("tot_ast", y) or m.v("net_sales", y)): continue
                d = m.v("c_bs", y); rp = (c["hist"].get("rep_pat") or [0] * 9)[y] / m.u; e = max(.02, 100 / m.u)
                good = good and bool(rp) and abs(d) <= e and abs(rp - m.v("pat", y)) <= e
                out.append(f"<b>{m.years[y]}</b> ({unit_text(m)}): liabilities {q(m.v('tot_liab', y))}, assets {q(m.v('tot_ast', y))}, " + ("<b style='color:#0F766E'>tallied</b>" if abs(d) <= e else f"<b style='color:#B42318'>difference {q(d)}</b>") + f". Net profit {q(m.v('pat', y))}" + ("" if not rp else ", <b style='color:#0F766E'>same as accounts</b>" if abs(rp - m.v("pat", y)) <= e else f", <b style='color:#B42318'>accounts show {q(rp)}</b>"))
            s.good = good; s.sum.setText("<br>".join(out))
        except Exception as e: s.good = False; s.sum.setText("The figures could not be totalled: " + str(e))
    def finish(s):
        n = sum(s.head(r) == "#unmapped" for r in range(s.t.rowCount()))
        if n and QMessageBox.question(s, APP, f"{n} lines still need a head and will be left out. Continue?") != QMessageBox.Yes: s.show_.setCurrentIndex(1); return
        mine = my_heads()
        for r, ln in enumerate(s.data["lines"]):
            if s.head(r) != s.first[r] and s.head(r) != "#unmapped": mine[head_key(ln)] = s.head(r)
        try:
            with open(HEADFILE, "w", encoding="utf-8") as f: json.dump(mine, f, indent=1)
        except OSError: pass
        s.accept()
    def apply(s, case):
        d = dict(s.data); d["lines"] = [dict(ln, head=s.head(r)) for r, ln in enumerate(s.data["lines"])]
        ys = s.years; latest = max(ys) if s.real else case["base_fy"] + 2 - s.base.currentIndex()
        if d.get("tb") and to_num(s.cs.text()): d["lines"].append({"head": "st_fg", "vals": {max(ys): to_num(s.cs.text())}, "tb": True, "label": "Closing stock"})
        if s.setyr.isChecked():
            old, oh = case["base_fy"], case["hist_n"]; n = max(len(ys), 1); newfirst = latest - n + 1; oldfirst = old - oh + 1
            for k, a in list(case["hist"].items()): case["hist"][k] = [a[f - oldfirst] if 0 <= f - oldfirst < len(a) else 0.0 for f in range(newfirst, latest + 1)]
            case["base_fy"], case["hist_n"] = latest, n
        first = case["base_fy"] - case["hist_n"] + 1; off = 0 if s.real else latest
        mp = {y: y + off - first for y in ys if 0 <= y + off - first < case["hist_n"]}
        return apply_import(case, d, s.unit.currentText(), mp, s.clr.isChecked())


COSTF = [(k, l) for k, l, _ in CLASSES] + [("wc", "Working capital requirement")]
OPF = [("turnover", "Annual sales"), ("raw", "Annual raw material cost"), ("wages", "Annual wages & salaries"), ("util_cost", "Annual power & utilities"), ("rent", "Annual rent"), ("other_exp", "Other annual expenses")]


class ProfileDialog(QDialog):
    """add or edit a project profile; optional suggestions read from a PDF"""
    def __init__(s, parent, p, sugg=None):
        super().__init__(parent); s.p = dict(p); s.setWindowTitle("Project figures"); s.resize(860, 700); v = QVBoxLayout(s); v.addWidget(L("Project figures", "h1"))
        v.addWidget(L("Amounts are in rupees and operating figures are for a full year." + (" Figures read from the PDF are suggestions. Compare each one with the PDF before saving." if sugg is not None else ""), "sub", True))
        s.name, s.cat, s.kw, s.cap = QLineEdit(p.get("name", "")), QLineEdit(p.get("category", "")), QLineEdit(p.get("keywords", "")), QLineEdit(p.get("capacity", "")); f = QFormLayout()
        for l, w in (("Project name", s.name), ("Category", s.cat), ("Other names for search", s.kw), ("Capacity", s.cap)): f.addRow(l, w)
        s.basis = QDoubleSpinBox(); s.basis.setRange(1, 100); s.basis.setValue(float(p.get("basis_util") or 100)); s.basis.setSuffix(" %"); f.addRow("Capacity used for the figures below", s.basis); v.addLayout(f)
        s.t = Grid(); s.t.setColumnCount(3); s.t.setHorizontalHeaderLabels(["Item", "Amount (Rs)", "Line found in the PDF"]); s.rows = COSTF + OPF; s.t.setRowCount(len(s.rows)); s.t.busy = True
        for r, (k, l) in enumerate(s.rows):
            val = float((p.get("cost") or {}).get(k, 0) or 0) if k in dict(COSTF) else float(p.get(k) or 0); note = ""
            if sugg and k in sugg and not val: val, note = max(sugg[k], key=lambda x: x[0]) if k in ("turnover", "pm") else sugg[k][0]
            s.t.setItem(r, 0, cell(l, right=False)); s.t.setItem(r, 1, cell(Grid.show_num(val), True)); s.t.setItem(r, 2, cell(note, right=False, color="#5B6B7A"))
        s.t.busy = False; s.t.setColumnWidth(0, 250); s.t.setColumnWidth(1, 150); s.t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch); v.addWidget(s.t, 1)
        v.addLayout(hrow(btn("Cancel", s.reject), btn("Save to database", s.ok, True)))
    def ok(s):
        if not s.name.text().strip(): QMessageBox.warning(s, APP, "Enter the project name."); return
        s.p.update(name=s.name.text().strip(), category=s.cat.text(), keywords=s.kw.text(), capacity=s.cap.text(), basis_util=s.basis.value()); s.p["cost"] = {}
        for r, (k, _) in enumerate(s.rows):
            if k in dict(COSTF): s.p["cost"][k] = s.t.num(r, 1)
            else: s.p[k] = s.t.num(r, 1)
        s.p.setdefault("source", "Own database"); s.p["source"] = s.p["source"] or "Own database"; s.accept()


class ApplyDialog(QDialog):
    def __init__(s, parent, p, case):
        super().__init__(parent); s.setWindowTitle("Prepare projections from this project"); s.resize(520, 480); s.p = p; v = QVBoxLayout(s); v.addWidget(L(p["name"], "h1")); f = QFormLayout(); s.w = {}
        def sp(k, l, a, b, d, suf, dec=2): w = QDoubleSpinBox(); w.setRange(a, b); w.setDecimals(dec); w.setValue(d); w.setSuffix(suf); s.w[k] = w; f.addRow(l, w); w.valueChanged.connect(s.show_)
        sp("scale", "Size compared with the profile", .1, 100, 1, " times"); sp("escal", "Price increase since the profile was made", 0, 500, 0, " %"); sp("own", "Promoter's contribution", 0, 100, 25, " %"); sp("subsidy", "Capital subsidy", 0, 90, 0, " %")
        sp("rate", "Interest rate on bank loans", 0, 36, 10.5, " %"); sp("tenure", "Term loan period including moratorium", 1, 180, 60, " months", 0); sp("morat", "Moratorium", 0, 36, 6, " months", 0); v.addLayout(f)
        s.info = L("", None, True); v.addWidget(s.info); v.addWidget(L("Sales and costs are taken from the profile. Other expenses such as transport and repairs are often missing there, so add them in Assumptions. Check all figures against current quotations before you give the report to a bank.", "sub", True)); v.addStretch(1)
        v.addLayout(hrow(btn("Cancel", s.reject), btn("Prepare projections", s.accept, True))); s.show_()
    def opt(s): return {k: w.value() for k, w in s.w.items()}
    def show_(s, *_):
        if len(s.w) < 7: return
        o = s.opt(); c = {k: float(x or 0) * o["scale"] * (1 + o["escal"] / 100) for k, x in s.p["cost"].items()}; wc = c.get("wc", 0); fx = sum(c.values()) - wc; b = max(0, 1 - o["own"] / 100 - o["subsidy"] / 100); n = lambda x: "Rs " + (Grid.show_num(round(x)) or "0")
        s.info.setText(f"<b>Project cost {n(fx+wc)}</b><br>Fixed assets {n(fx)}, working capital {n(wc)}<br>Term loan {n(fx*b)}, working capital loan {n(wc*b)}, own funds {n((fx+wc)*o['own']/100)}")


class SourcesDialog(QDialog):
    def __init__(s, main):
        super().__init__(main); s.main = main; s.setWindowTitle("Websites and update schedule"); s.resize(980, 520); v = QVBoxLayout(s); v.addWidget(L("Websites and update schedule", "h1"))
        s.iv = QComboBox(); s.opts = [("Manual only", 0), ("Every 7 days", 7), ("Every 15 days", 15), ("Every 30 days", 30), ("Every 90 days", 90)]
        for a, b in s.opts: s.iv.addItem(a, b)
        s.iv.setCurrentIndex(max(0, s.iv.findData(int(main.db.meta("interval", "30"))))); s.iv.currentIndexChanged.connect(lambda: main.db.set_meta("interval", s.iv.currentData())); v.addLayout(hrow(L("Check for new projects automatically"), s.iv, L("Runs while the app is open", "sub")))
        s.t = table(["Use", "Website", "Address", "Last checked", "Result"], 4); s.t.setColumnWidth(0, 45); s.t.setColumnWidth(1, 240); s.t.setColumnWidth(2, 220); s.t.setColumnWidth(3, 120); s.fill(); v.addWidget(s.t, 1)
        s.n, s.u = QLineEdit(), QLineEdit(); s.n.setPlaceholderText("Website name"); s.u.setPlaceholderText("https:// address of the page that lists project profiles"); h = hrow(s.n, s.u, btn("Add website", s.add), btn("Remove selected", s.rem), stretch=False); h.setStretch(1, 1); v.addLayout(h)
        v.addLayout(hrow(btn("Close", s.accept), btn("Update now", lambda: (s.accept(), main.run_update(False)), True)))
    def fill(s):
        s.rows = s.main.db.sources(); s.t.setRowCount(len(s.rows))
        for r, (i, n, u, e, l, st) in enumerate(s.rows):
            c = QCheckBox(); c.setChecked(bool(e)); c.setStyleSheet("margin-left:12px"); c.toggled.connect(lambda x, i=i: (s.main.db.con.execute("UPDATE sources SET enabled=? WHERE id=?", (int(x), i)), s.main.db.con.commit())); s.t.setCellWidget(r, 0, c)
            for q, t in enumerate((n, u, l or "Not yet", st or ""), 1): x = cell(t, right=False); x.setToolTip(t); s.t.setItem(r, q, x)
    def add(s):
        if not re.match(r"https?://\S+\.\S+", s.u.text().strip()): QMessageBox.warning(s, APP, "Enter the full address, starting with https://"); return
        s.main.db.con.execute("INSERT OR IGNORE INTO sources(name,url) VALUES(?,?)", (s.n.text().strip() or s.u.text().strip(), s.u.text().strip())); s.main.db.con.commit(); s.n.clear(); s.u.clear(); s.fill()
    def rem(s):
        r = s.t.currentRow()
        if r >= 0: s.main.db.con.execute("DELETE FROM sources WHERE id=?", (s.rows[r][0],)); s.main.db.con.commit(); s.fill()


class Main(QMainWindow):
    PAGES = ["Home", "Client & period", "Audited data", "Project database", "Assumptions", "Loans & limits", "Results & ratios", "Report text", "Create reports", "Settings"]
    def __init__(s):
        super().__init__(); s.setWindowTitle(APP); s.resize(1320, 820); s.setMinimumSize(1020, 640); s.case, s.path, s.dirty, s.loading, s.worker = None, None, False, False, None
        s.set = {"firm": "Keshri & Associates, Chartered Accountants", "partner": "", "mno": "", "frn": "", "place": "", "recent": [], "out": "", "bench": dict(DEFAULT_BENCH)}
        try:
            with open(SETTINGS, encoding="utf-8") as f: s.set.update(json.load(f))
        except (OSError, ValueError): pass
        s.db = ProjectDB(DBFILE); root = QWidget(); h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0); s.setCentralWidget(root)
        side = QWidget(); side.setObjectName("side"); side.setFixedWidth(210); sv = QVBoxLayout(side); sv.setContentsMargins(0, 0, 0, 12); sv.setSpacing(1); sv.addWidget(L(APP, "brand")); s.lcl = L("No CMA open", "brand2", True); sv.addWidget(s.lcl); s.nav = []
        s.stack = QStackedWidget(); g = QButtonGroup(s)
        for i, p in enumerate(s.PAGES):
            b = QPushButton(p.replace("&", "&&")); b.setCheckable(True); b.clicked.connect(lambda _, i=i: s.go(i)); g.addButton(b); s.nav.append(b); sv.addWidget(b)
            if i == 8: sv.addStretch(1)
        h.addWidget(side); h.addWidget(s.stack, 1)
        for fn in (s.p_home, s.p_client, s.p_data, s.p_lib, s.p_asm, s.p_loans, s.p_res, s.p_text, s.p_out, s.p_set): s.stack.addWidget(fn())
        QShortcut(QKeySequence.Save, s, s.save); s.statusBar().showMessage("Ready"); s.enable(); s.go(0)
        s.timer = QTimer(s); s.timer.timeout.connect(s.auto); s.timer.start(60 * 60 * 1000); QTimer.singleShot(4000, s.auto)

    # ---------- helpers ----------
    def page(s, title, sub, *top):
        w = QWidget(); w.setObjectName("page"); v = QVBoxLayout(w); v.setContentsMargins(24, 18, 24, 14); v.setSpacing(12); t = QVBoxLayout(); t.setSpacing(2); t.addWidget(L(title, "h1")); t.addWidget(L(sub, "sub", True)); hh = QHBoxLayout(); hh.addLayout(t, 1)
        for b in top: hh.addWidget(b, 0, Qt.AlignTop)
        v.addLayout(hh); return w, v
    def scroll(s, v):
        a = QScrollArea(); a.setWidgetResizable(True); a.setFrameShape(QFrame.NoFrame); b = QWidget(); b.setObjectName("scrollbody"); x = QVBoxLayout(b); x.setContentsMargins(0, 0, 8, 0); x.setSpacing(12); a.setWidget(b); v.addWidget(a, 1); return x
    def msg(s, t): s.statusBar().showMessage(t, 12000)
    def warn(s, t): QMessageBox.warning(s, APP, t)
    def save_settings(s):
        with open(SETTINGS, "w", encoding="utf-8") as f: json.dump(s.set, f, indent=1)
    def touch(s):
        if not s.loading and s.case: s.dirty = True; s.title()
    def title(s):
        n = s.case["client"]["name"] if s.case else ""; s.setWindowTitle(APP + (f" - {n or 'New CMA'}{' (not saved)' if s.dirty else ''}" if s.case else "")); s.lcl.setText((n or "New CMA") if s.case else "No CMA open")
    def enable(s):
        for i, b in enumerate(s.nav): b.setEnabled(i in (0, 3, 9) or s.case is not None)
        if s.case: s.nav[2].setEnabled(s.case["mode"] == "A")
        s.title()
    def go(s, i):
        s.collect_text(); s.stack.setCurrentIndex(i); s.nav[i].setChecked(True); f = {0: s.f_home, 1: s.f_client, 2: s.f_data, 3: s.f_lib, 4: s.f_asm, 5: s.f_loans, 6: s.f_res, 7: s.f_text, 8: s.f_out}.get(i)
        if f:
            s.loading = True
            try: f()
            finally: s.loading = False
    @property
    def u(s): return UNITS[s.case["unit"]]
    def model(s):
        try: return Model(s.case)
        except Exception as e: s.warn("The projections could not be calculated: " + str(e)); return None

    # ---------- home ----------
    def p_home(s):
        w, v = s.page("CMA data and project reports", "Prepare bank projections from audited accounts, or a project report from a project name.")
        h = QHBoxLayout(); h.setSpacing(14)
        for t, d, b, m in (("Existing business", "Upload the last audited accounts. Forms I to VI, ratios, cash flow and DSCR are prepared from them.", "New CMA from audited accounts", "A"), ("New project", "Search a project by name, or enter your own cost. Suitable for a new unit with no past accounts.", "New project report", "B")):
            c, cv = card(t); cv.addWidget(L(d, "sub", True)); cv.addStretch(1); cv.addLayout(hrow(btn(b, lambda m=m: s.new(m), True))); h.addWidget(c, 1)
        v.addLayout(h); v.addLayout(hrow(L("Recent files", "h2"), btn("Open file...", s.open))); s.rt = table(["Client", "File", "Last saved"], 1); s.rt.setColumnWidth(0, 280); s.rt.setColumnWidth(2, 150); s.rt.cellDoubleClicked.connect(lambda r, c: s.open(s.rt.item(r, 1).text())); v.addWidget(s.rt, 1); return w
    def f_home(s):
        rec = [r for r in s.set["recent"] if os.path.exists(r[1])]; s.rt.setRowCount(len(rec))
        for i, r in enumerate(rec):
            for c, t in enumerate(r): s.rt.setItem(i, c, cell(t, right=False))
    def ok_to_leave(s):
        if not s.dirty: return True
        r = QMessageBox.question(s, APP, "Save the changes to this CMA?", QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        return s.save() if r == QMessageBox.Save else r == QMessageBox.Discard
    def new(s, mode):
        s.collect_text()
        if not s.ok_to_leave(): return
        s.case = new_case(mode); set_defaults(s.case); s.path = None; s.dirty = False; s.enable(); s.go(1)
    def open(s, path=None):
        s.collect_text()
        if not s.ok_to_leave(): return
        if not path: path, _ = QFileDialog.getOpenFileName(s, "Open CMA file", HOME, "CMA Studio file (*.cma)")
        if not path: return
        try:
            with open(path, encoding="utf-8") as f: d = json.load(f)
            base = new_case(d["mode"]); base.update(d); Model(base)
        except Exception as e: s.warn(f"This file could not be opened: {e}"); return
        s.case, s.path, s.dirty = base, path, False; s.enable(); s.recent(); s.go(1)
    def recent(s):
        s.set["recent"] = ([[s.case["client"]["name"] or "Unnamed", s.path, datetime.datetime.now().strftime("%d-%m-%Y %H:%M")]] + [r for r in s.set["recent"] if r[1] != s.path])[:15]; s.save_settings()
    def save(s):
        if not s.case: return False
        s.collect_text()
        if not s.path:
            p, _ = QFileDialog.getSaveFileName(s, "Save CMA", os.path.join(HOME, re.sub(r"[^\w .-]", "", s.case["client"]["name"] or "New CMA") + ".cma"), "CMA Studio file (*.cma)")
            if not p: return False
            s.path = p if p.endswith(".cma") else p + ".cma"
        try:
            tmp = s.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f: json.dump(s.case, f, indent=1)
            os.replace(tmp, s.path)
        except OSError as e: s.warn(f"The file could not be saved: {e}"); return False
        s.dirty = False; s.recent(); s.title(); s.msg("Saved"); return True
    def closeEvent(s, e):
        s.collect_text()
        if not s.ok_to_leave(): e.ignore(); return
        if s.worker and s.worker.isRunning(): s.worker.halt = True; s.worker.wait(30000)
        e.accept()

    # ---------- client ----------
    def p_client(s):
        w, v = s.page("Client and period", "Client details appear on the reports. The period applies to every statement.", btn("Save", s.save)); x = s.scroll(v); s.cf = {}
        c, cv = card("Projection period"); s.segs = {}; sg = QHBoxLayout(); sg.setSpacing(0); bg = QButtonGroup(s)
        for n in (3, 5, 7, 10): b = QPushButton(f"{n} years"); b.setObjectName("seg"); b.setCheckable(True); bg.addButton(b); b.clicked.connect(lambda _, n=n: s.set_period(n)); s.segs[n] = b; sg.addWidget(b)
        s.segg = bg; s.pn = QSpinBox(); s.pn.setRange(1, 15); s.pn.setSuffix(" years"); s.pn.valueChanged.connect(lambda n: s.set_period(n)); cv.addLayout(hrow(sg, L("or"), s.pn))
        s.est = QCheckBox("Add the current year as an estimated year before the projected years"); s.est.toggled.connect(lambda b: s.setk("est_year", b)); cv.addWidget(s.est); f = QFormLayout(); f.setHorizontalSpacing(18)
        s.hn = QComboBox(); s.hn.addItems(["1 year", "2 years", "3 years"]); s.hn.currentIndexChanged.connect(lambda i: s.set_hist(i + 1)); s.lhn = L("Audited years to show"); f.addRow(s.lhn, s.hn)
        s.fy = QComboBox(); s.fy.currentIndexChanged.connect(lambda i: s.fy.currentData() and s.setk("base_fy", s.fy.currentData())); s.lfy = L(""); f.addRow(s.lfy, s.fy); s.prov = QCheckBox("Latest year is provisional (not yet audited)"); s.prov.toggled.connect(s.set_prov); f.addRow("", s.prov)
        s.un = QComboBox(); s.un.addItems(UNITS); s.un.currentTextChanged.connect(lambda t: s.setk("unit", t)); f.addRow("Show amounts in", s.un); s.tx = QComboBox(); s.tx.addItem("Fixed rate (set in Assumptions)", "Rate"); s.tx.addItem("Slab-wise, new regime (proprietor / HUF)", "Slab"); s.tx.currentIndexChanged.connect(lambda: s.setk("tax_mode", s.tx.currentData())); f.addRow("Income tax", s.tx); cv.addLayout(f); s.pl = L("", "sub", True); cv.addWidget(s.pl); x.addWidget(c)
        c, cv = card("Client details"); g = QGridLayout(); g.setHorizontalSpacing(14); g.setVerticalSpacing(8)
        for i, (k, l) in enumerate((("name", "Name of client"), ("constitution", "Constitution"), ("business", "Nature of business"), ("promoters", "Promoters / partners / directors"), ("pan", "PAN"), ("gstin", "GSTIN"), ("location", "Location of unit"), ("address", "Address"), ("bank", "Bank"), ("branch", "Branch"))):
            if k == "constitution": e = QComboBox(); e.addItems(CONSTITUTIONS); e.currentTextChanged.connect(s.set_const)
            else: e = QLineEdit(); e.textEdited.connect(lambda t, k=k: (s.case["client"].__setitem__(k, t), s.touch()))
            s.cf[k] = e; g.addWidget(L(l), i // 2, i % 2 * 2); g.addWidget(e, i // 2, i % 2 * 2 + 1)
        g.setColumnStretch(1, 1); g.setColumnStretch(3, 1); cv.addLayout(g); x.addWidget(c); x.addStretch(1); s.nx = btn("Next: audited data", lambda: s.go(2 if s.case["mode"] == "A" else 3), True); v.addLayout(hrow(s.nx)); return w
    def f_client(s):
        c = s.case; A = c["mode"] == "A"
        for k, e in s.cf.items(): e.setCurrentText(c["client"][k]) if k == "constitution" else e.setText(c["client"].get(k, ""))
        s.pn.setValue(c["proj_n"]); s.segg.setExclusive(False)
        for n, b in s.segs.items(): b.setChecked(n == c["proj_n"])
        s.segg.setExclusive(True); s.est.setChecked(c["est_year"]); s.est.setVisible(A); s.hn.setVisible(A); s.lhn.setVisible(A); s.prov.setVisible(A); s.hn.setCurrentIndex(max(0, c["hist_n"] - 1)); s.lfy.setText("Latest audited year" if A else "First year of project"); s.fy.clear(); t = datetime.date.today().year
        for y in range(t + 3, t - 6, -1): e = y + (0 if A else 1); s.fy.addItem(f"{e-1}-{str(e)[2:]}", y)
        s.fy.setCurrentIndex(max(0, s.fy.findData(c["base_fy"]))); s.prov.setChecked("Provisional" in (c.get("hist_type") or [])); s.un.setCurrentText(c["unit"]); s.tx.setCurrentIndex(s.tx.findData(c["tax_mode"])); s.nx.setText("Next: audited data" if A else "Next: choose the project"); s.pline()
    def pline(s): m = Model(s.case); s.pl.setText("Years in the reports: " + ", ".join(f"{y} ({t.lower()})" for y, t in zip(m.years, m.types)))
    def setk(s, k, v):
        if s.loading or not s.case or s.case[k] == v: return
        s.case[k] = v; resize_assumptions(s.case); s.touch(); s.pline()
    def set_period(s, n):
        if s.loading or not s.case: return
        s.setk("proj_n", n); s.loading = True; s.pn.setValue(n); s.segg.setExclusive(False)
        for q, b in s.segs.items(): b.setChecked(q == n)
        s.segg.setExclusive(True); s.loading = False
    def set_hist(s, n):
        if s.loading or not s.case or n == s.case["hist_n"]: return
        o = s.case["hist_n"]
        for k, a in s.case["hist"].items(): s.case["hist"][k] = ([0.0] * (n - o) + a) if n > o else a[o - n:]
        s.case["hist_n"] = n; s.set_prov(s.prov.isChecked()); s.touch(); s.pline()
    def set_prov(s, b):
        if s.case: s.case["hist_type"] = ["Audited"] * (s.case["hist_n"] - 1) + ["Provisional"] if b else []; s.touch(); s.pline()
    def set_const(s, t):
        if s.loading or not s.case: return
        s.case["client"]["constitution"] = t; s.touch(); slab = t in ("Proprietorship", "HUF"); s.tx.setCurrentIndex(s.tx.findData("Slab" if slab else "Rate"))
        r = {"Private Limited Company": 25.168, "Public Limited Company": 25.168, "Partnership Firm": 31.2, "LLP": 31.2}.get(t)
        if r: s.case["asm"]["a_taxrate"] = [r] * len(s.case["asm"].get("a_taxrate") or [0]); s.msg(f"Income tax rate set to {r}%. It can be changed in Assumptions.")

    # ---------- audited data ----------
    def p_data(s):
        w, v = s.page("Audited data", "Upload the accounts, or type or paste the figures. Totals update as you enter.", btn("Blank Excel format", s.tmpl), btn("Save", s.save), btn("Upload accounts...", s.imp, True, "Excel, CSV, PDF or Word"))
        s.dg = Grid(); s.dg.edited.connect(s.d_edit); s.tie = L("", None, True); f, fv = card(); fv.addWidget(s.tie); v.addWidget(f); v.addWidget(s.dg, 1); c, cv = card("Net fixed assets of the latest audited year by type"); g = QGridLayout(); s.sp = {}; cv.addWidget(L("The balance is treated as plant & machinery. Depreciation for projected years uses the rate of each type.", "sub", True))
        for i, (k, l, _) in enumerate(q for q in CLASSES if q[0] != "pm"): e = QLineEdit(); e.setAlignment(Qt.AlignRight); e.editingFinished.connect(s.split_edit); s.sp[k] = e; g.addWidget(L(l), i // 3, i % 3 * 2); g.addWidget(e, i // 3, i % 3 * 2 + 1)
        cv.addLayout(g); v.addWidget(c); v.addLayout(hrow(btn("Next: fill assumptions from these accounts", s.sugg, True))); return w
    def f_data(s):
        m = Model(s.case); H = s.case["hist_n"]; t = s.dg; t.busy = True; t.clear(); t.setColumnCount(1 + H); t.setHorizontalHeaderLabels([f"Particulars ({unit_text(m)})"] + [f"{m.years[y]} {m.types[y]}" for y in range(H)]); s.drows = []; last = None
        for k, l, n in HEADS:
            if n != last and n != "M": s.drows.append((None, {"P": "PROFIT & LOSS ACCOUNT", "L": "LIABILITIES", "A": "ASSETS"}[n])); last = n
            s.drows.append((k, l))
        t.setRowCount(len(s.drows))
        for r, (k, l) in enumerate(s.drows):
            t.setItem(r, 0, cell(l, right=False, bold=k is None, color="#17324D", bg="#EEF3F7" if k is None else None))
            for y in range(H):
                a = s.case["hist"].get(k) or []; t.setItem(r, 1 + y, cell(Grid.show_num(a[y] / s.u) if k and y < len(a) else "", edit=k is not None, bg="#EEF3F7" if k is None else None))
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for y in range(H): t.setColumnWidth(1 + y, 170)
        t.busy = False
        for k, e in s.sp.items(): e.setText(Grid.show_num(float(s.case["fa_split"].get(k, 0)) / s.u))
        s.tiecheck()
    def d_edit(s):
        for r, (k, _) in enumerate(s.drows):
            if k:
                old = s.case["hist"].get(k) or []; new = [s.dg.num(r, 1 + y) * s.u for y in range(s.case["hist_n"])]
                s.case["hist"][k] = [o if i < len(old) and Grid.show_num((o := old[i]) / s.u) == Grid.show_num(n / s.u) else n for i, n in enumerate(new)]     # keep full precision of untouched figures
        s.touch(); s.tiecheck()
    def tiecheck(s):
        m = Model(s.case); out = []
        for y in range(m.H):
            d = m.v("c_bs", y); ok = abs(d) < max(.02, 100 / m.u); q = lambda k: fmt_num(m.v(k, y), "amt", s.case["unit"])
            out.append(f"<b>{m.years[y]}</b>: liabilities {q('tot_liab')}, assets {q('tot_ast')}, " + ("<span style='color:#0F766E'><b>tallied</b></span>" if ok else f"<span style='color:#B42318'><b>difference {fmt_num(d, 'amt', s.case['unit'])}</b></span>") + f". Net profit after tax {q('pat')}" + (f" (accounts: {q2})" if (q2 := fmt_num(((s.case['hist'].get('rep_pat') or [0]*9)[y]) / m.u, 'amt', s.case['unit'])) != "-" else ""))
        s.tie.setText("<br>".join(out))
    def split_edit(s):
        if not s.case: return
        new = {k: (to_num(e.text()) or 0) * s.u for k, e in s.sp.items()}
        if any(abs(new[k] - float(s.case["fa_split"].get(k, 0))) > .5 for k in new):
            s.case["fa_split"] = new; s.touch(); m = Model(s.case)
            if m.v("fc_pm", m.H - 1) < -.005: s.warn("The types entered add up to more than the net fixed assets in the balance sheet.")
    def tmpl(s):
        p, _ = QFileDialog.getSaveFileName(s, "Save blank format", os.path.join(HOME, "Audited Data Format.xlsx"), "Excel (*.xlsx)")
        if p:
            try: input_template(p); QDesktopServices.openUrl(QUrl.fromLocalFile(p))
            except OSError as e: s.warn(str(e))
    def imp(s, path=None):
        if not path: path, _ = QFileDialog.getOpenFileName(s, "Choose the audited accounts", "", "Accounts (*.xlsx *.xlsm *.xls *.csv *.pdf *.docx)")
        if not path: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: d = read_financials(path); err = None
        except Exception as e: err = str(e)
        finally: QApplication.restoreOverrideCursor()
        if err: s.warn("The file could not be read. " + err); return
        if not d["lines"]: s.warn("No figures were found in this file. Use the blank Excel format or type the figures."); return
        g = ImportDialog(s, d, path, s.case); use = False
        if g.good:                                                     # everything linked, tallied and equal to the audited profit
            q = QMessageBox(s); q.setWindowTitle(APP); q.setIcon(QMessageBox.Information); q.setTextFormat(Qt.RichText); q.setText("<b>All heads are linked automatically.</b><br><br>" + g.sum.text()); y = q.addButton("Use these figures", QMessageBox.AcceptRole); q.addButton("See the heads", QMessageBox.ActionRole); x = q.addButton("Cancel", QMessageBox.RejectRole); q.setDefaultButton(y); q.exec()
            if q.clickedButton() is x: return
            use = q.clickedButton() is y
        if use or g.exec() == QDialog.Accepted: k = g.apply(s.case); resize_assumptions(s.case); s.touch(); s.go(2); s.msg(f"{len(k)} heads filled from {os.path.basename(path)}. Check that each year tallies.")
    def sugg(s):
        if any(any(v or []) for k, v in s.case["asm"].items() if k in ("a_rm", "a_deb_days")) and QMessageBox.question(s, APP, "Replace the present assumptions with values worked out from the audited accounts?") != QMessageBox.Yes: s.go(4); return
        set_defaults(s.case); s.touch(); s.go(4); s.msg("Assumptions filled from the latest audited year. Change them to suit the client.")

    # ---------- project database ----------
    def p_lib(s):
        w, v = s.page("Project database", "Type an item or project name, such as paper cup, atta chakki or soap.", btn("Websites & schedule", lambda: SourcesDialog(s).exec()), btn("Update from web now", lambda: s.run_update(False), True)); s.q = QLineEdit(); s.q.setPlaceholderText("Search project name"); s.q.setClearButtonEnabled(True); s.q.textChanged.connect(lambda: s.f_lib()); s.only = QCheckBox("Only projects with figures"); s.only.toggled.connect(lambda: s.f_lib()); h = hrow(s.q, s.only, stretch=False); h.setStretch(0, 1); v.addLayout(h)
        sp = QSplitter(); s.pt = table(["Project", "Category", "Figures"], 0); s.pt.setColumnWidth(1, 160); s.pt.setColumnWidth(2, 90); s.pt.setSelectionMode(QAbstractItemView.SingleSelection); s.pt.itemSelectionChanged.connect(s.lib_sel); sp.addWidget(s.pt); c, cv = card(); s.pd = QLabel(); s.pd.setWordWrap(True); s.pd.setTextFormat(Qt.RichText); s.pd.setAlignment(Qt.AlignTop); s.pd.setOpenExternalLinks(True); a = QScrollArea(); a.setWidgetResizable(True); a.setFrameShape(QFrame.NoFrame); a.setWidget(s.pd); a.setStyleSheet("QScrollArea,QLabel{background:#FFFFFF}"); cv.addWidget(a, 1)
        s.b_use = btn("Use this project", s.use_proj, True); s.b_get = btn("Read figures from its PDF", s.fetch_prof); s.b_ed = btn("Edit figures", s.edit_prof); s.b_del = btn("Delete", s.del_prof); cv.addLayout(hrow(s.b_use, s.b_get)); cv.addLayout(hrow(s.b_ed, s.b_del)); sp.addWidget(c); sp.setSizes([640, 420]); v.addWidget(sp, 1)
        s.ls = L("", "sub", True); v.addWidget(s.ls); v.addLayout(hrow(btn("Add project", s.add_prof), btn("Add from a PDF...", s.add_pdf), btn("Search this name on the web", s.websearch))); return w
    def f_lib(s):
        s.pr = [r for r in s.db.search(s.q.text()) if not s.only.isChecked() or r[7] != "link"]; s.pt.setRowCount(len(s.pr))
        for i, r in enumerate(s.pr): s.pt.setItem(i, 0, cell(r[1], right=False)); s.pt.setItem(i, 1, cell(r[2], right=False)); s.pt.setItem(i, 2, cell("Link only" if r[7] == "link" else "Available", right=False, color="#5B6B7A" if r[7] == "link" else "#0F766E"))
        a, b = s.db.counts(); l = s.db.meta("last_update"); iv = int(s.db.meta("interval", "30")); s.ls.setText(f"{a} projects with figures, {b} with a link to the government profile. Last web update: {datetime.datetime.fromisoformat(l).strftime('%d-%m-%Y %H:%M') if l else 'not yet'}. Automatic update: {f'every {iv} days' if iv else 'off'}.")
        if s.pr: s.pt.selectRow(0)
        s.lib_sel()
    def sel(s): r = s.pt.currentRow(); return s.pr[r] if s.pr and 0 <= r < len(s.pr) else None
    def lib_sel(s):
        r = s.sel(); has = bool(r) and r[7] != "link"; s.b_use.setEnabled(has); s.b_get.setEnabled(bool(r) and bool(r[5])); s.b_ed.setEnabled(bool(r)); s.b_del.setEnabled(bool(r))
        if not r: s.pd.setText("<b>No project found with this name.</b><br><br>Try another name, search the web, or add the project yourself. A project you add stays in your database."); return
        p = json.loads(r[6]); n = lambda x: Grid.show_num(float(x)); e = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;"); t = f"<h3 style='color:#17324D'>{e(r[1])}</h3>"
        if p.get("capacity"): t += f"<p>Capacity: {e(p['capacity'])}</p>"
        def tb(rows): return "<table width='100%' cellpadding='3'>" + "".join(f"<tr><td>{e(a)}</td><td align='right'>{b}</td></tr>" for a, b in rows) + "</table>"
        c = [(l, n(p["cost"][k])) for k, l in COSTF if (p.get("cost") or {}).get(k)]; o = [(l, n(p[k])) for k, l in OPF if p.get(k)]
        if c: t += "<p><b>Project cost (Rs)</b></p>" + tb(c + [("Total", "<b>" + n(sum(float(x or 0) for x in p["cost"].values())) + "</b>")])
        if o: t += f"<p><b>Yearly working (Rs){' at %g%% capacity' % p['basis_util'] if p.get('basis_util', 100) != 100 else ''}</b></p>" + tb(o)
        if not c and not o: t += "<p>Only the link is stored. Read the figures from its PDF, or open the profile and enter them.</p>"
        if p.get("note"): t += f"<p style='color:#5B6B7A'>{e(p['note'])}</p>"
        if r[4]: t += f"<p>Source: {e(r[4])}</p>"
        if str(r[5]).startswith("http"): t += f"<p><a href='{e(r[5])}' style='color:#0F766E'>Open the source profile</a></p>"
        s.pd.setText(t + f"<p style='color:#5B6B7A'>Added or updated {r[8]}</p>")
    def use_proj(s):
        r = s.sel(); p = json.loads(r[6])
        if s.case and s.case["mode"] == "A":
            if QMessageBox.question(s, APP, "The open CMA is for an existing business. Start a new project report for this project?") != QMessageBox.Yes: return
            s.new("B")
            if not s.case or s.case["mode"] != "B": return
        elif not s.case: s.case = new_case("B"); s.path = None; s.enable()
        g = ApplyDialog(s, p, s.case)
        if g.exec() != QDialog.Accepted: return
        apply_project(s.case, p, g.opt())
        if s.case["client"]["constitution"] in ("Proprietorship", "HUF"): s.case["tax_mode"] = "Slab"
        s.touch(); s.enable(); s.go(4)
        if not p.get("turnover"): s.warn("This profile has no usable sales figures. Enter the sales value at 100% capacity and the cost percentages in Assumptions.")
        else: s.msg("Projections prepared. Review the assumptions, then see Results.")
    def bg(s, fn, done, text):
        if s.worker and s.worker.isRunning(): s.msg("Another download is running. Try again when it finishes."); return False
        s.worker = Worker(fn, s); s.worker.step.connect(s.msg); s.worker.done.connect(done); s.msg(text); s.worker.start(); return True
    def fetch_prof(s):
        r = s.sel(); url = r[5]; d = os.path.join(HOME, "profiles"); os.makedirs(d, exist_ok=True)
        def job(w): f = download_file(url, d); return f, extract_profile(f)
        def done(res, err):
            if err: s.warn(f"The profile could not be read. {err[:300]}\n\nOpen the source profile and use Edit figures."); return
            QDesktopServices.openUrl(QUrl.fromLocalFile(res[0])); s.prof_dialog(json.loads(r[6]), res[1])
        s.bg(job, done, "Downloading the profile...")
    def prof_dialog(s, p, sugg=None):
        g = ProfileDialog(s, p, sugg)
        if g.exec() == QDialog.Accepted: s.db.save(g.p, "user"); s.q.setText(g.p["name"]); s.f_lib(); s.msg("Project saved in the database")
    def edit_prof(s): s.prof_dialog(json.loads(s.sel()[6]))
    def add_prof(s): s.prof_dialog({"name": s.q.text().strip().title(), "source": "Own database"})
    def add_pdf(s):
        p, _ = QFileDialog.getOpenFileName(s, "Choose a project profile", "", "PDF (*.pdf)")
        if p:
            try: x = extract_profile(p)
            except Exception as e: s.warn(str(e)); return
            s.prof_dialog({"name": os.path.splitext(os.path.basename(p))[0].replace("_", " ").title(), "source": "Own database"}, x)
    def del_prof(s):
        r = s.sel()
        if QMessageBox.question(s, APP, f"Delete {r[1]} from the project database? This cannot be undone.") == QMessageBox.Yes: s.db.delete(r[0]); s.f_lib()
    def websearch(s): q = s.q.text().strip() or (s.sel()[1] if s.sel() else ""); webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(f"{q} project profile PMEGP KVIC MSME pdf"))
    def run_update(s, auto):
        def done(res, err):
            if s.stack.currentIndex() == 3: s.f_lib()
            if err: s.msg("Web update failed: " + err); return
            n = sum(int(m[1]) for _, st in res if (m := re.search(r"(\d+) new", st))); ok = any(not st.startswith("Failed") for _, st in res); s.msg(f"Web update finished: {n} new projects" if ok else "No website could be reached. The app will try again later.")
            if not auto: QMessageBox.information(s, APP, f"{n} new projects added.\n\n" + "\n".join(f"{a}: {b}" for a, b in res))
        s.bg(lambda w: update_projects(DBFILE, w.step.emit, lambda: w.halt), done, "Checking websites for new projects...")
    def auto(s):
        if update_due(s.db) and not os.environ.get("CMA_NO_AUTO"): s.run_update(True)

    # ---------- assumptions ----------
    def p_asm(s):
        w, v = s.page("Assumptions", "Audited years show the actual figures for comparison. Projected years can be changed.", btn("Copy first year to all years", s.fill_r, tip="Copies the first projected year of the selected rows"), btn("Save", s.save)); tb = QTabWidget(); s.ag = Grid(); s.ag.edited.connect(s.a_edit); tb.addTab(s.ag, "Year-wise assumptions"); q = QWidget(); qv = QVBoxLayout(q); qv.setContentsMargins(0, 10, 0, 0); sc = s.scroll(qv); s.pw = {}
        c, cv = card("Depreciation rates (written down value)"); f = QFormLayout()
        def sp(k, l, form, store): e = QDoubleSpinBox(); e.setRange(0, 100); e.setSuffix(" %"); e.wheelEvent = lambda ev: ev.ignore(); e.valueChanged.connect(lambda x: (not s.loading and s.case) and (s.case[store].__setitem__(k, x), s.touch())); s.pw[(store, k)] = e; form.addRow(l, e)
        for k, l, _ in CLASSES: sp(k, l, f, "dep_rates")
        sp("first_fac", "Share of full depreciation in the year of addition", f, "params"); cv.addLayout(f); sc.addWidget(c); c, cv = card("Break-even and viability"); f = QFormLayout()
        for k, l in (("var_wages", "Wages treated as variable"), ("var_admin", "Selling & admin expenses treated as variable"), ("var_power", "Power treated as variable"), ("disc", "Discount rate for net present value")): sp(k, l, f, "params")
        cv.addLayout(f); sc.addWidget(c); sc.addStretch(1); tb.addTab(q, "Rates && break-even"); v.addWidget(tb, 1); v.addLayout(hrow(btn("Next: loans & limits", lambda: s.go(5), True))); return w
    def f_asm(s):
        m = s.model()
        if not m: return
        t = s.ag; t.busy = True; t.clear(); t.setColumnCount(1 + m.N); t.setHorizontalHeaderLabels(["Assumption"] + [f"{y}\n{k}" for y, k in zip(m.years, m.types)]); s.arows = []
        if m.B: s.arows += [("#", "Base figures (first year)", "amt"), ("base:cap_sales", f"Sales value at 100% capacity ({unit_text(m)})", "amt"), ("base:wages", f"Wages & salaries in first year ({unit_text(m)})", "amt"), ("base:admin", f"Selling & admin expenses in first year ({unit_text(m)})", "amt")]
        sec = None
        for k, l, kind, md, sc in ASM:
            if s.case["mode"] not in md: continue
            if sc != sec: s.arows.append(("#", sc, "")); sec = sc
            s.arows.append((k, l + (f" ({unit_text(m).replace('Amounts in rupees', 'Rs')})" if kind == "amt" else " (%)" if kind == "pct" and "%" not in l else ""), kind))
        t.setRowCount(len(s.arows))
        for r, (k, l, kind) in enumerate(s.arows):
            h = k == "#"; t.setItem(r, 0, cell(l, right=False, bold=h, color="#17324D", bg="#EEF3F7" if h else None))
            for y in range(m.N):
                if h: t.setItem(r, 1 + y, cell("", bg="#EEF3F7")); continue
                if k.startswith("base:"): t.setItem(r, 1 + y, cell(Grid.show_num(s.case["base"][k[5:]] / m.u) if y == 0 else "", edit=y == 0)); continue
                if y < m.H:
                    e = m.rows[k].hist; x = None if isinstance(e, (int, float)) or (m.rows[k].nf and y == 0) else m.v(k, y); t.setItem(r, 1 + y, cell("" if x is None else fmt_num(x, kind, s.case["unit"]), color="#5B6B7A"))
                else: a = s.case["asm"].get(k) or [0.0] * m.P; t.setItem(r, 1 + y, cell(Grid.show_num(a[y - m.H] / (m.u if kind == "amt" else 1)), True))
        t.setColumnWidth(0, 380)
        for y in range(m.N): t.setColumnWidth(1 + y, 104)
        t.busy = False; s.aH, s.aP = m.H, m.P
        for (st, k), e in s.pw.items(): e.setValue(float(s.case[st].get(k, 0)))
    def a_edit(s):
        for r, (k, _, kind) in enumerate(s.arows):
            if k == "#": continue
            f = s.u if kind == "amt" else 1
            keep = lambda o, n: o if Grid.show_num(o / f) == Grid.show_num(n) else n * f
            if k.startswith("base:"): s.case["base"][k[5:]] = keep(s.case["base"][k[5:]], s.ag.num(r, 1))
            else: old = _pad(s.case["asm"].get(k), s.aP); s.case["asm"][k] = [keep(old[j], s.ag.num(r, 1 + s.aH + j)) for j in range(s.aP)]
        s.touch()
    def fill_r(s):
        rows = {i.row() for i in s.ag.selectedIndexes()}
        if not rows: s.warn("Select one or more rows first."); return
        s.ag.busy = True
        for r in rows:
            if s.arows[r][0].startswith("a_"):
                for j in range(1, s.aP): s.ag.item(r, 1 + s.aH + j).setText(s.ag.item(r, 1 + s.aH).text())
        s.ag.busy = False; s.a_edit()

    # ---------- loans ----------
    def p_loans(s):
        w, v = s.page("Loans and limits", "New term loans drive the repayment schedule and DSCR. Form I lists every facility for the bank.", btn("Save", s.save)); v.addLayout(hrow(L("New term loans", "h2"), btn("Add loan", lambda: s.l_add("loans")), btn("Delete selected", lambda: s.l_del("loans")))); s.lt = table(["Name of loan", "Amount", "Rate %", "Period (months)", "Moratorium (months)", "Year taken", "Month taken", "Repayment"], 0); v.addWidget(s.lt, 1); v.addWidget(L("The period includes the moratorium. Existing loan repayment, the working capital limit and its interest rate are in Assumptions.", "sub", True))
        v.addLayout(hrow(L("Form I - existing and proposed limits", "h2"), btn("Add facility", lambda: s.l_add("facilities")), btn("Delete selected", lambda: s.l_del("facilities")))); s.ft = table(["Facility", "Bank", "Existing limit", "Outstanding", "Proposed limit", "Rate %", "Security"], 6); s.ft.setColumnWidth(0, 200); s.ft.setColumnWidth(1, 160); v.addWidget(s.ft, 1); s.lt.itemChanged.connect(lambda i: s.l_read()); s.ft.itemChanged.connect(lambda i: s.l_read()); v.addLayout(hrow(btn("Next: results", lambda: s.go(6), True))); return w
    def f_loans(s):
        s.loading = True; m = Model(s.case); mon = ["April", "May", "June", "July", "August", "September", "October", "November", "December", "January", "February", "March"]; s.lt.setHorizontalHeaderItem(1, QTableWidgetItem(f"Amount ({unit_text(m).replace('Amounts in rupees', 'Rs')})")); 
        for r in range(s.lt.rowCount()):
            for c in (5, 6, 7):
                if s.lt.cellWidget(r, c): s.lt.cellWidget(r, c).hide()
        s.lt.setRowCount(0); s.lt.setRowCount(len(s.case["loans"])); s.lt.verticalHeader().setDefaultSectionSize(36)
        for r, a in enumerate(s.case["loans"]):
            for c, (t, ri) in enumerate(((a["name"], 0), (Grid.show_num(a["amount"] / m.u), 1), (f"{a['rate']:g}", 1), (str(a["tenure"]), 1), (str(a["morat"]), 1))): s.lt.setItem(r, c, cell(t, True, bool(ri)))
            for c, items, cur in ((5, [m.years[y] for y in m.proj], a["year"]), (6, mon, a["month"]), (7, ["Equal principal", "EMI"], 1 if a["type"] == "EMI" else 0)): cb = QComboBox(); cb.addItems(items); cb.setCurrentIndex(int(cur)); cb.wheelEvent = lambda e: e.ignore(); cb.currentIndexChanged.connect(lambda _: s.l_read()); s.lt.setCellWidget(r, c, cb)
        for c, q in ((1, 160), (2, 70), (3, 120), (4, 150), (5, 110), (6, 120), (7, 150)): s.lt.setColumnWidth(c, q)
        s.ft.setRowCount(len(s.case["facilities"]))
        for r, a in enumerate(s.case["facilities"]):
            for c, k in enumerate(("facility", "bank", "existing", "outstanding", "proposed", "rate", "security")): num = k in ("existing", "outstanding", "proposed"); s.ft.setItem(r, c, cell(Grid.show_num(float(a[k] or 0) / m.u) if num else f"{float(a[k] or 0):g}" if k == "rate" else a[k], True, num or k == "rate"))
        for c in (2, 3, 4): s.ft.setColumnWidth(c, 125)
        s.loading = False
    def l_read(s):
        if s.loading or not s.case: return
        g = lambda t, r, c: t.item(r, c).text() if t.item(r, c) else ""; n = lambda t, r, c: to_num(g(t, r, c)) or 0.0; keep = lambda o, x: o if Grid.show_num(o / s.u) == Grid.show_num(x) else x * s.u
        for r, a in enumerate(s.case["loans"]):
            if not s.lt.cellWidget(r, 7): return
            a.update(name=g(s.lt, r, 0), amount=max(0, keep(a["amount"], n(s.lt, r, 1))), rate=max(0, n(s.lt, r, 2)), tenure=min(180, max(1, int(n(s.lt, r, 3)))), morat=max(0, int(n(s.lt, r, 4))), year=s.lt.cellWidget(r, 5).currentIndex(), month=s.lt.cellWidget(r, 6).currentIndex(), type=s.lt.cellWidget(r, 7).currentText())
        for r, a in enumerate(s.case["facilities"]):
            for c, k in enumerate(("facility", "bank", "existing", "outstanding", "proposed", "rate", "security")): a[k] = keep(float(a[k] or 0), n(s.ft, r, c)) if c in (2, 3, 4) else n(s.ft, r, c) if c == 5 else g(s.ft, r, c)
        s.touch()
    def l_add(s, k): s.case[k].append({"name": "New term loan", "amount": 0.0, "rate": 10.0, "tenure": 60, "morat": 6, "year": 0, "month": 0, "type": "Equal principal"} if k == "loans" else {"facility": "Cash credit", "bank": s.case["client"]["bank"], "existing": 0.0, "outstanding": 0.0, "proposed": 0.0, "rate": 10.0, "security": ""}); s.touch(); s.f_loans()
    def l_del(s, k):
        r = (s.lt if k == "loans" else s.ft).currentRow()
        if r >= 0: del s.case[k][r]; s.touch(); s.f_loans()

    # ---------- results ----------
    def p_res(s):
        w, v = s.page("Results and ratios", "All statements for the selected period.", btn("Save", s.save), btn("Create reports", lambda: s.go(8), True)); h = QHBoxLayout(); h.setSpacing(10); s.k = []
        for _ in range(6): c, cv = card(); cv.setSpacing(2); a, b = L("-", "kpi"), L("", "kl"); cv.addWidget(b); cv.addWidget(a); s.k.append((a, b)); h.addWidget(c, 1)
        v.addLayout(h); s.tb = QTabBar(); s.tb.setExpanding(False); s.tb.setUsesScrollButtons(True); s.tb.setDrawBase(False); s.tn = ["Review"] + ORDER; [s.tb.addTab(t.replace("&", "&&")) for t in s.tn]; s.tb.currentChanged.connect(lambda i: s.show_stmt()); v.addWidget(s.tb); s.rs = QTableWidget(); s.rs.verticalHeader().hide(); s.rs.setWordWrap(True); v.addWidget(s.rs, 1); return w
    def f_res(s):
        s.m = s.model()
        if not s.m: return
        m = s.m; d = m.dscr_summary(); z = m.N - 1; un = "" if s.case["unit"] == "Rupees" else " " + s.case["unit"].lower(); q = lambda k: fmt_num(m.v(k, z), "amt", s.case["unit"]); mc = min((m.v("r_cr", y) for y in m.proj if m.v("r_cr", y) is not None), default=None)
        for (a, b), (l, t) in zip(s.k, ((f"Net sales {m.years[z]}", q("net_sales") + un), (f"Net profit {m.years[z]}", q("pat") + un), ("Lowest current ratio", fmt_num(mc, "ratio")), ("Average DSCR", f"{d['avg']:.2f}" if d else "NA"), ("Minimum DSCR", f"{d['min']:.2f}" if d else "NA"), (f"TOL / TNW {m.years[m.H]}", fmt_num(m.v("r_tol", m.H), "ratio")))): b.setText(l); a.setText(t)
        s.show_stmt()
    def show_stmt(s):
        if not getattr(s, "m", None): return
        m, n, t = s.m, s.tn[s.tb.currentIndex()], s.rs; t.clear(); t.setRowCount(0)
        if n == "Review":
            rv = m.review(s.set["bench"]); t.setColumnCount(3); t.setHorizontalHeaderLabels(["Status", "Point", "Details"]); t.setRowCount(len(rv)); sty = {"bad": ("Correct this", "#B42318"), "warn": ("Check", "#9A5B00"), "ok": ("In order", "#0F766E")}
            for r, (a, b, c) in enumerate(sorted(rv, key=lambda x: ("bad", "warn", "ok").index(x[0]))): t.setItem(r, 0, cell(sty[a][0], right=False, bold=True, color=sty[a][1])); t.setItem(r, 1, cell(b, right=False)); t.setItem(r, 2, cell(c, right=False))
            t.setColumnWidth(0, 110); t.setColumnWidth(1, 420); t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch); t.resizeRowsToContents(); return
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive); _, hd, rows = stmt_tables(m, n, 99)[0]; t.setColumnCount(len(hd)); t.setHorizontalHeaderLabels(hd); t.setRowCount(len(rows)); t.verticalHeader().setDefaultSectionSize(27)
        for r, (st, cs) in enumerate(rows):
            for c, x in enumerate(cs): t.setItem(r, c, cell(x, right=c > 0, bold=st in ("head", "total", "sub"), color="#17324D" if st in ("head", "total") else "#5B6B7A" if st == "memo" else None, bg="#EEF3F7" if st == "head" else "#F6F9FB" if st == "total" else None))
        t.setColumnWidth(0, 420)
        for c in range(1, len(hd)): t.setColumnWidth(c, 104 if s.case["unit"] != "Rupees" else 128)

    # ---------- text ----------
    def p_text(s):
        w, v = s.page("Report text", "A draft is prepared from the figures. Replace the parts in [square brackets] with facts about the client.", btn("Draft again", s.redraft), btn("Save", s.save)); x = s.scroll(v); s.ne = {}
        for k, t in NARR: c, cv = card(t); e = QPlainTextEdit(); e.setFixedHeight(92); e.textChanged.connect(s.touch); s.ne[k] = e; cv.addWidget(e); x.addWidget(c)
        return w
    def f_text(s):
        m = s.model(); d = draft_narrative(m) if m else {}; s.draft = d
        for k, e in s.ne.items(): e.setPlainText(s.case["narr"].get(k) or d.get(k, ""))
    def collect_text(s):
        if s.case and s.stack.count() > 7 and s.stack.currentIndex() == 7 and getattr(s, "draft", None) is not None:
            for k, e in s.ne.items():
                t = e.toPlainText().strip()
                if t and t != s.draft.get(k, "").strip(): s.case["narr"][k] = t
                else: s.case["narr"].pop(k, None)                    # unchanged drafts follow the latest figures
    def redraft(s):
        if QMessageBox.question(s, APP, "Replace all text on this page with a fresh draft?") == QMessageBox.Yes: s.case["narr"] = {}; s.loading = True; s.f_text(); s.loading = False; s.touch()

    # ---------- export ----------
    def p_out(s):
        w, v = s.page("Create reports", "Files are saved in the folder you choose."); c, cv = card("Reports"); s.ex = {}
        for k, l in (("xlsx", "CMA data in Excel, with formulas in every statement"), ("cma_pdf", "CMA report in PDF"), ("proj_docx", "Project report in Word"), ("proj_pdf", "Project report in PDF")): b = QCheckBox(l); b.setChecked(True); s.ex[k] = b; cv.addWidget(b)
        s.od = QLineEdit(); h = hrow(L("Folder"), s.od, btn("Choose...", s.pick), stretch=False); h.setStretch(1, 1); cv.addLayout(h); v.addWidget(c); s.pre = L("", None, True); f, fv = card("Before you create"); fv.addWidget(s.pre); v.addWidget(f); v.addLayout(hrow(btn("Create reports", s.export, True), btn("Open folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(s.od.text()))))); s.ol = L("", None, True); v.addWidget(s.ol); v.addStretch(1); return w
    def f_out(s):
        s.od.setText(s.set["out"] or os.path.join(HOME, "Reports")); m = s.model(); s.ol.setText("")
        if not m: return
        rv = m.review(s.set["bench"]); bad = [f"<span style='color:#B42318'><b>Correct this:</b> {a}. {b}</span>" for l, a, b in rv if l == "bad"]; w = sum(l == "warn" for l, _, _ in rv); n = {**draft_narrative(m), **s.case["narr"]}; br = [t for k, t in NARR if "[" in n[k]]
        if w: bad.append(f"{w} point{'s' if w > 1 else ''} to check under Results, Review.")
        if br: bad.append("Project report text still has [square brackets] in: " + ", ".join(br) + ".")
        if not s.case["client"]["name"]: bad.append("Client name is blank.")
        s.pre.setTextFormat(Qt.RichText); s.pre.setText("<br>".join(bad) or "Nothing pending. All statements tally.")
    def pick(s):
        p = QFileDialog.getExistingDirectory(s, "Choose folder", s.od.text())
        if p: s.od.setText(p)
    def export(s):
        what = {k for k, b in s.ex.items() if b.isChecked()}
        if not what: s.warn("Select at least one report."); return
        QApplication.setOverrideCursor(Qt.WaitCursor); err = None
        try: fs = export_reports(s.case, s.od.text(), what, s.set)
        except PermissionError as e: err = f"Close this file and try again: {e.filename}"
        except Exception as e: err = f"The reports could not be created: {e}"; traceback.print_exc()
        finally: QApplication.restoreOverrideCursor()
        if err: s.warn(err); return
        s.set["out"] = s.od.text(); s.save_settings(); s.ol.setText("<b>Created:</b><br>" + "<br>".join(os.path.basename(f) for f in fs)); s.msg(f"{len(fs)} reports created")

    # ---------- settings ----------
    def p_set(s):
        w, v = s.page("Settings", "Used for every client."); x = s.scroll(v); c, cv = card("Firm details on reports"); f = QFormLayout()
        for k, l in (("firm", "Firm name"), ("partner", "Partner / proprietor"), ("mno", "Membership No."), ("frn", "Firm registration No."), ("place", "Place")): e = QLineEdit(s.set.get(k, "")); e.textEdited.connect(lambda t, k=k: (s.set.__setitem__(k, t), s.save_settings())); f.addRow(l, e)
        cv.addLayout(f); x.addWidget(c); c, cv = card("Limits used in the review"); cv.addWidget(L("Banks set their own limits. Change these to match the bank you are applying to.", "sub", True)); f = QFormLayout()
        for k, l in (("cr", "Current ratio, minimum"), ("dscr_avg", "Average DSCR, minimum"), ("dscr_min", "DSCR in any year, minimum"), ("tol", "TOL / TNW, maximum"), ("de", "Debt / equity, maximum"), ("icr", "Interest coverage, minimum"), ("growth", "Yearly sales growth that needs a reason, %")): e = QDoubleSpinBox(); e.setRange(0, 1000); e.setValue(s.set["bench"].get(k, DEFAULT_BENCH[k])); e.wheelEvent = lambda ev: ev.ignore(); e.valueChanged.connect(lambda t, k=k: (s.set["bench"].__setitem__(k, t), s.save_settings())); f.addRow(l, e)
        cv.addLayout(f); x.addWidget(c); 
        if not getattr(sys, "frozen", False):
            c, cv = card("Python libraries"); cv.addWidget(L("Missing libraries are installed when the app starts.", "sub", True)); cv.addLayout(hrow(btn("Update libraries now", s.upd_lib))); x.addWidget(c)
        x.addStretch(1); return w
    def upd_lib(s):
        def job(w):
            r = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", *NEEDS.values()], capture_output=True, text=True)
            if r.returncode: raise RuntimeError(r.stderr[-400:])
            return True
        s.bg(job, lambda r, e: QMessageBox.information(s, APP, "Libraries updated. Restart the app to use them.") if not e else s.warn("Libraries could not be updated. " + e), "Updating libraries...")


def self_test(app, folder):
    """used when building the EXE: run the main steps and write the result to selftest.txt"""
    os.makedirs(folder, exist_ok=True); out = []
    try:
        w = Main(); w.show(); app.processEvents(); f = os.path.join(folder, "accounts.xlsx"); input_template(f); wb = openpyxl.load_workbook(f); ws = wb.active; val = dict(zip([HEAD_LABEL[k] for k in ("sales_dom", "rm", "dep", "capital", "reserves", "gross", "cash")], [9e6, 7e6, 1e5, 1e6, 1.9e6, 1.5e6, 1.4e6]))
        for r in range(5, ws.max_row + 1):
            if ws.cell(r, 1).value in val: ws.cell(r, 2).value = ws.cell(r, 3).value = val[ws.cell(r, 1).value]
        wb.save(f); d = read_financials(f); w.new("A"); apply_import(w.case, d, d["unit"], {y: i for i, y in enumerate(d["years"])}); w.set_period(10); set_defaults(w.case); w.case["client"]["name"] = "Self Test"
        m = Model(w.case); out.append(f"existing: years {m.N}, sales {m.v('net_sales', 1):.2f}, balance difference {max(abs(m.v('c_bs', y)) for y in range(m.N)):.6f}")
        fs = export_reports(w.case, folder, {"xlsx", "cma_pdf", "proj_pdf", "proj_docx"}, w.set); w.go(6); app.processEvents(); w.grab().save(os.path.join(folder, "screen1.png"))
        for p in fs: out.append(f"{os.path.basename(p)} {os.path.getsize(p)}")
        out.append(f"pdf lines read {len(read_financials([p for p in fs if p.endswith('CMA Report.pdf')][0])['lines'])}")
        w.dirty = False; w.go(3); w.q.setText("atta chakki"); app.processEvents(); out.append("search: " + w.pr[0][1]); w.grab().save(os.path.join(folder, "screen2.png")); 
        for q in sorted(x for x in os.listdir(folder) if x.startswith("test_")):
            d = read_financials(os.path.join(folder, q)); c = new_case("A"); c["hist_n"] = len(d["years"]); apply_import(c, d, d["unit"], {y: i for i, y in enumerate(d["years"])}); m = Model(c); out.append(f"{q}: lines {len(d['lines'])}, need head {sum(L['head'] == '#unmapped' for L in d['lines'])}, profit {m.v('pat', m.H - 1):.4f}, balance difference {m.v('c_bs', m.H - 1):.4f}")
        import ssl, xlrd; out.append("ssl " + ssl.OPENSSL_VERSION + ", certificates " + str(os.path.exists(requests.certs.where()))); out.append("ALL OK")
    except Exception: out.append(traceback.format_exc())
    with open(os.path.join(folder, "selftest.txt"), "w", encoding="utf-8") as f: f.write("\n".join(out))


def main():
    app = QApplication(sys.argv); app.setApplicationName(APP); app.setStyle("Fusion"); app.setStyleSheet(style_sheet())
    def hook(t, v, tb):
        with open(os.path.join(HOME, "error.log"), "a", encoding="utf-8") as f: f.write(f"\n{datetime.datetime.now()}\n" + "".join(traceback.format_exception(t, v, tb)))
        QMessageBox.critical(None, APP, f"Something went wrong: {v}\nDetails are saved in {os.path.join(HOME, 'error.log')}")
    sys.excepthook = hook
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test": self_test(app, sys.argv[2]); return
    w = Main(); w.show(); sys.exit(app.exec())


if __name__ == "__main__":
    main()
