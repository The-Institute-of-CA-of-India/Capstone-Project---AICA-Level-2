"""Data model and ledger classification. Amounts are signed: Debit +, Credit -."""
import json, os, re, datetime
from rules import RULES

# classification -> (side, note title); side: 'L' liability, 'A' asset, 'I' income, 'E' expense
CLASSES = {
    "Owners Capital": ("L", "Owners' Capital Account"),
    "Reserves and Surplus": ("L", "Reserves and Surplus"),
    "Long-term Borrowings": ("L", "Long-term Borrowings"),
    "Deferred Tax Liability": ("L", "Deferred Tax Liabilities (Net)"),
    "Other Long-term Liabilities": ("L", "Other Long-term Liabilities"),
    "Long-term Provisions": ("L", "Long-term Provisions"),
    "Short-term Borrowings": ("L", "Short-term Borrowings"),
    "Trade Payables": ("L", "Trade Payables"),
    "Other Current Liabilities": ("L", "Other Current Liabilities"),
    "Short-term Provisions": ("L", "Short-term Provisions"),
    "Property Plant & Equipment": ("A", "Property, Plant and Equipment"),
    "Intangible Assets": ("A", "Intangible Assets"),
    "Capital Work-in-Progress": ("A", "Capital Work-in-Progress"),
    "Investment": ("A", "Non-current Investments"),
    "Deferred Tax Asset": ("A", "Deferred Tax Assets (Net)"),
    "Long-term Loans & Advances": ("A", "Long-term Loans and Advances"),
    "Other Non-current Assets": ("A", "Other Non-current Assets"),
    "Current Investments": ("A", "Current Investments"),
    "Inventories": ("A", "Inventories"),
    "Trade Receivables": ("A", "Trade Receivables"),
    "Cash & Bank": ("A", "Cash and Bank Balances"),
    "Loans & Advances": ("A", "Short-term Loans and Advances"),
    "Other Current Assets": ("A", "Other Current Assets"),
    "Revenue from Operations": ("I", "Revenue from Operations"),
    "Other Income": ("I", "Other Income"),
    "Purchases": ("E", "Purchases"),
    "Direct Expenses": ("E", "Direct / Manufacturing Expenses"),
    "Employee Benefits": ("E", "Employee Benefit Expenses"),
    "Finance Costs": ("E", "Finance Costs"),
    "Depreciation": ("E", "Depreciation and Amortisation Expense"),
    "Other Expenses": ("E", "Other Expenses"),
    "Exceptional Items": ("E", "Exceptional Items"),
    "Extraordinary Items": ("E", "Extraordinary Items"),
    "Prior Period Items": ("E", "Prior Period Items"),
    "Interest to Partners": ("E", "Interest to Partners"),
    "Partners Remuneration": ("E", "Partners' Remuneration"),
    "Tax Expense": ("E", "Tax Expense"),
}
ALIASES = {"Opening Stock": "Inventories"}

def _indirect_expense(ln):
    has = lambda *k: any(x in ln for x in k)
    if has("remuneration"): return "Partners Remuneration"
    if has("depreciat", "depriciat", "depreciaton", "amortis", "amortiz"): return "Depreciation"
    if re.search(r"\bint(erest|\.)?\s+(on|to)\s+(partners?|capital)\b", ln) or ("partner" in ln and "interest" in ln):
        return "Interest to Partners"
    if has("interest on tds", "interest on vat", "interest on gst"): return "Other Expenses"
    if has("income tax", "current tax", "provision for tax", "deferred tax") and not has("interest", "fee", "consult"):
        return "Tax Expense"
    if has("interest", "bank charge", "processing fee", "loan processing"): return "Finance Costs"
    if has("staff welfare"): return "Other Expenses"
    if has("salary", "wages", "bonus", "gratuity", "provident", "esic", " epf", "staff"): return "Employee Benefits"
    return "Other Expenses"

def _map_group(g, ln):
    s = g.upper()
    has = lambda *k: any(x in s for x in k)
    if has("SUNDRY CREDITOR"): return "Trade Payables"
    if has("SUNDRY DEBTOR"): return "Trade Receivables"
    if has("DUTIES"): return "Other Current Liabilities"
    if has("PROVISION"): return "Short-term Provisions"
    if has("BANK OD", "BANK OCC", "CASH CREDIT", "OVERDRAFT"): return "Short-term Borrowings"
    if has("SECURED LOAN", "UNSECURED LOAN", "LOANS (LIABILITY)"): return "Long-term Borrowings"
    if has("RESERVES"): return "Reserves and Surplus"
    if has("CAPITAL ACCOUNT", "PARTNER", "PROPRIETOR"): return "Owners Capital"
    if has("STOCK-IN-HAND", "STOCK IN HAND"): return "Inventories"
    if has("BANK", "CASH-IN-HAND", "CASH IN HAND"): return "Cash & Bank"
    if has("DEPOSIT", "LOANS & ADVANCES", "LOANS AND ADVANCES"): return "Loans & Advances"
    if has("FIXED ASSET"): return "Property Plant & Equipment"
    if has("INVESTMENT"): return "Investment"
    if has("SALES"): return "Revenue from Operations"
    if has("PURCHASE"): return "Purchases"
    if has("INDIRECT INCOME"): return "Other Income"
    if has("DIRECT INCOME"): return "Revenue from Operations"
    if has("INDIRECT EXPENSE"): return _indirect_expense(ln)
    if has("DIRECT EXPENSE"): return "Direct Expenses"
    if has("CURRENT LIABILIT"): return "Other Current Liabilities"
    if has("CURRENT ASSET", "MISC"): return "Other Current Assets"
    return ""

def auto_class(name, chain):
    """chain = [immediate group, parent, grandparent, ...]"""
    ln = name.lower()
    if ln.replace("&", "and") == "profit and loss a/c": return "Owners Capital"
    for g in chain:
        c = _map_group(g, ln)
        if c: return c
    hay = ln + " " + " ".join(chain).lower()
    for kw, c in RULES:
        if kw in hay: return ALIASES.get(c, c)
    return ""

def last_fy():
    """Start year of the most recently completed financial year (the one being finalised)."""
    t = datetime.date.today()
    return t.year - (2 if t.month < 4 else 1)

def default_data():
    return {
        "company": "", "entity": "", "constitution": "Partnership Firm", "nature": "Manufacturing",
        "fy_start": last_fy(),
        "ledgers": {},          # name -> {group, chain, open, cy, in_tally}
        "py": {},               # name -> signed previous-year balance (manual or fetched)
        "override": {},         # name -> classification
        "msme": [],             # creditor names that are micro/small enterprises
        "tally_stock": {"open": 0.0, "close": 0.0, "py_open": 0.0, "py_close": 0.0},
        "stock": {},            # manual overrides of the four stock values
        "partners": {},         # capital ledger -> {ratio, intro, remun, interest}
        "ppe": {},              # asset ledger -> {dep, py_dep}
        "regroup": True,
        "clubs": {},            # ledger -> name under which it is clubbed
        "py_open": {},          # previous-year opening balances (from Tally)
        "moves": {},            # capital ledger -> year's voucher credits / debits
        "scan": {},             # tax audit facts read from Tally vouchers
        "tax": {},              # auditor's own reporting text / inputs for Form 3CD
        "policies": "",
        "disclosures": "",
        "sign": {"firm": "", "frn": "", "member": "", "mno": "", "udin": "", "place": "", "date": "", "partners": ""},
        "conn": {"host": "localhost", "port": 9000},
        "last_refresh": "",
    }

POLICY_DEFAULT = """Basis of preparation: The financial statements are prepared under the historical cost convention on the accrual basis of accounting, in accordance with the generally accepted accounting principles in India and the applicable Accounting Standards issued by the ICAI, and are presented as per the Guidance Note on Financial Statements of Non-Corporate Entities.
Use of estimates: Preparation of financial statements requires estimates and assumptions that affect the reported amounts. Differences between actual results and estimates are recognised in the period in which they are known.
Revenue recognition: Revenue from sale of goods is recognised when the significant risks and rewards of ownership are transferred to the buyer. Revenue from services is recognised as the services are rendered.
Property, plant and equipment: Stated at cost less accumulated depreciation and impairment, if any.
Depreciation: Provided on the written down value method at the rates prescribed under the Income-tax Act, 1961.
Inventories: Valued at the lower of cost and net realisable value.
Taxes on income: Current tax is determined in accordance with the provisions of the Income-tax Act, 1961."""

DISCLOSURE_DEFAULT = """Contingent liabilities and commitments: NIL.
Balances of trade receivables, trade payables, loans and advances are subject to confirmation and reconciliation.
Previous year's figures have been regrouped / reclassified wherever necessary.
Related party disclosures: (state the names, relationship, nature and amount of transactions)."""

def load(path):
    d = default_data()
    with open(path, encoding="utf-8") as f:
        d.update(json.load(f))
    return d

def save(d, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)

def is_suspense(d, name):
    L = d["ledgers"][name]
    return any("suspense" in x.lower() for x in [name, L.get("group", "")] + list(L.get("chain") or []))

def classify(d, name):
    if is_suspense(d, name):      # credit balance -> sundry creditors, debit balance -> sundry debtors
        bal = d["ledgers"][name]["cy"] or d["py"].get(name, 0.0)
        return "Trade Payables" if bal < 0 else "Trade Receivables"
    o = d["override"].get(name)
    if o: return o
    L = d["ledgers"][name]
    return auto_class(name, L.get("chain") or [L.get("group", "")])

def depreciation(d, name):
    """(amount, booked) - depreciation booked in Tally vouchers wins; a typed figure applies only when none is booked."""
    booked = d.get("scan", {}).get("dep", {}).get(name, 0.0)
    if booked: return booked, True
    return d["ppe"].get(name, {}).get("dep", 0.0), False

def stock_values(d):
    s = dict(d["tally_stock"])
    for k, v in d["stock"].items():
        if v is not None: s[k] = v
    if "py_close" not in d["stock"] and not s["py_close"]:
        s["py_close"] = s["open"] if d["py"] else 0.0
    return s

def import_workbook(d, path):
    """Read the firm's existing Input sheet: names, groups, amounts, previous year and overrides."""
    import openpyxl, warnings
    warnings.filterwarnings("ignore")
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    if "Input" not in wb.sheetnames: raise ValueError("This workbook has no 'Input' sheet.")
    ws = wb["Input"]
    rows = list(ws.iter_rows(min_row=1, max_row=1005, max_col=7, values_only=True))
    ent = rows[1][1] if len(rows) > 1 else None
    if ent: d["entity"] = str(ent).strip()
    m = re.search(r"(\d{4})\s*$", str(rows[2][1] or ""))
    if m: d["fy_start"] = int(m.group(1)) - 1
    n = 0
    credit = {"L", "I"}
    for r in rows[5:]:
        name, group, cy, py, _auto, override, final = (list(r) + [None] * 7)[:7]
        if not name or "Unmapped amount" in str(name): continue
        name = str(name).strip()
        cls = ALIASES.get(override or final, override or final)
        if cls not in CLASSES: cls = auto_class(name, [str(group or "")])
        sign = -1 if CLASSES.get(cls, ("A",))[0] in credit else 1
        num = lambda v: float(v) if isinstance(v, (int, float)) else 0.0
        if override and ALIASES.get(override, override) in CLASSES:
            d["override"][name] = ALIASES.get(override, override)
        if name not in d["ledgers"]:
            d["ledgers"][name] = {"group": str(group or ""), "chain": [str(group or "")],
                                  "open": sign * num(py if num(py) else cy), "cy": sign * num(cy), "in_tally": False}
        if num(py): d["py"][name] = sign * num(py)
        n += 1
    return n
