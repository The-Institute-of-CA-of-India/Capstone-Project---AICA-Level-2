"""Calculation and validation engine for the IDS Refund Desk (no screen code here).
All processing is local. Nothing is sent over the network.
"""
import json
import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

# ---- rule settings (change here when the law or the utility changes) ----
INVERTED_RATES = {5.0}          # output rates treated as inverted
SERVICES_FROM = 202611          # input-service ITC counts if availed from Nov 2026
TOLERANCE = 1.0                 # rupees, for tax and GSTR-2B matching

INWARD_TYPES = [
    "Inward Supplies from Registered Persons", "Inward Supplies from ISD",
    "Inward Supplies liable to Reverse Charge (Registered Persons)",
    "Inward Supplies liable to Reverse Charge (Unregistered Persons)",
    "Import of Goods", "Import of Services",
    "Import of Goods (Supplies from SEZ to DTA)",
    "Import of Services (Supplies from SEZ to DTA)"]
OWN_GSTIN_TYPES = {INWARD_TYPES[3], "Import of Goods", "Import of Services"}
SERVICE_IMPORTS = {"Import of Services", "Import of Services (Supplies from SEZ to DTA)"}
NO_2B_TYPES = {INWARD_TYPES[3]} | SERVICE_IMPORTS
GOODS_IMPORTS = {"Import of Goods", "Import of Goods (Supplies from SEZ to DTA)"}
IGST_ONLY_TYPES = GOODS_IMPORTS | SERVICE_IMPORTS
ISD = "Inward Supplies from ISD"
CATEGORIES = ["Inputs", "Input Services", "Capital Goods"]
OUTWARD_TYPES = ["B2B", "B2C-Large", "B2C-Small"]


def locked_fields(kind):
    """Fields the offline utility locks for a type of inward supply."""
    locked = set()
    if kind in OWN_GSTIN_TYPES:
        locked.add("Supplier GSTIN")
    if kind not in GOODS_IMPORTS:
        locked.add("Port code")
    if kind in IGST_ONLY_TYPES:
        locked |= {"CGST", "SGST"}
    if kind == ISD:
        locked |= {"HSN/SAC", "Tax rate"}
    return locked


def portal_refund(turnover, tax, adjusted, net_itc, end_bal, filing_bal):
    """Lowest of formula amount, ledger at period end and ledger at filing, split by head."""
    formula = max(0.0, r2(turnover * net_itc / adjusted - tax)) if adjusted > 0 else 0.0
    at_end, at_filing = r2(sum(end_bal.values())), r2(sum(filing_bal.values()))
    refund = max(0.0, min(formula, at_end, at_filing))
    i = min(refund, filing_bal["i"])
    rest = r2(refund - i)
    c = min(r2(rest / 2), filing_bal["c"])
    s = min(r2(rest - c), filing_bal["s"])
    c = r2(c + min(r2(rest - c - s), r2(filing_bal["c"] - c)))
    return dict(formula=formula, at_end=at_end, at_filing=at_filing, refund=refund,
                split={"i": r2(i), "c": r2(c), "s": r2(s)})
DOC_TYPES = ["Invoice/Bill of Entry", "Debit Note", "Credit Note"]
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z][Z1-9A-J][0-9A-Z]")
HEADS = ("i", "c", "s")

ROW_HEAD = ["Sr No", "Type of Inward Supply", "GSTIN of Supplier", "Name of Supplier",
            "Type of Document", "Document No", "Port Code", "Date", "HSN/SAC", "Tax Rate",
            "Category", "Taxable Value", "IGST", "CGST", "SGST", "Cess", "Total Tax",
            "Blocked 17(5)", "Eligible for ITC", "Eligible ITC Amount", "GSTR-2B Period",
            "Outward Type", "Outward Doc Type", "Outward No", "Outward Date", "Outward HSN",
            "Outward Taxable", "Outward Rate", "Outward IGST", "Outward CGST",
            "Outward SGST", "Outward Cess"]


def r2(x):
    return float(Decimal(repr(float(x))).quantize(Decimal("0.01"), ROUND_HALF_UP))


def text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def num(v):
    t = text(v).replace(",", "")
    if not t:
        return 0.0
    try:
        return float(t)
    except ValueError:
        return float("nan")


def parse_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    m = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", text(v))
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None


def ym(d):
    return d.year * 100 + d.month


def period(p):
    return int(p[2:]) * 100 + int(p[:2]) if re.fullmatch(r"(0[1-9]|1[0-2])\d{4}", p) else None


def fy(d):
    return d.year - 1 if d.month < 4 else d.year


def norm(n):
    return re.sub(r"[^A-Z0-9]", "", text(n).upper()).lstrip("0")


def gstin_ok(g):
    if not GSTIN_RE.fullmatch(g):
        return False
    total = 0
    for k, ch in enumerate(g[:14]):
        x = CHARS.index(ch) * (2 if k % 2 else 1)
        total += x // 36 + x % 36
    return CHARS[(36 - total % 36) % 36] == g[14]


def tax_of(r):
    return num(r.get("IGST")) + num(r.get("CGST")) + num(r.get("SGST")) + num(r.get("Cess"))


# ---- input file layouts (column order follows Statement 1A) ----
BL = "ITC not available u/s 17(5)"
EFI = "Eligible for ITC"
AMT = "Eligible ITC amount"
P2 = "GSTR-2B period"
P_KEYS = ["Type of inward supply", "Supplier GSTIN", "Supplier name", "Document type",
          "Document no", "Port code", "Document date", "HSN/SAC", "Tax rate", "Category",
          "Taxable value", "IGST", "CGST", "SGST", "Cess", "Total tax", BL, EFI, AMT, P2,
          "ITC availed date"]
S_KEYS = ["Outward type", "Document type", "Document no", "Document date", "HSN/SAC",
          "Taxable value", "Tax rate", "IGST", "CGST", "SGST", "Cess"]
B_KEYS = ["Supplier GSTIN", "Supplier name", "Document type", "Document no", "Document date",
          "Taxable value", "IGST", "CGST", "SGST", "Cess", P2, "ITC available"]
FILES = {"Purchases": ("Purchase Books", P_KEYS), "GSTR2B": ("GSTR-2B", B_KEYS),
         "Sales": ("Sales Register", S_KEYS)}


def period_text(v):
    """GSTR-2B period as mm-yyyy, even if Excel turned it into a date."""
    if isinstance(v, (date, datetime)):
        return v.strftime("%m-%Y")
    return text(v)


def load_table(path, kind):
    """Read one input file: sheet named after the file type, else the first sheet."""
    name, keys = FILES[kind]
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if kind == "GSTR2B" and name not in wb.sheetnames and "B2B" in wb.sheetnames:
            import gstr2b                     # the file as downloaded from the portal
            return gstr2b.read(wb), {"Applicant GSTIN": gstr2b.applicant(wb), "portal": "Yes"}
        ws = wb[name] if name in wb.sheetnames else wb[wb.sheetnames[0]]
        rows = ws.iter_rows(values_only=True)
        head = [text(h) for h in next(rows, [])]
        optional = {"Total tax", BL, EFI, AMT, P2, "Cess", "Port code", "ITC available"}
        missing = [k for k in keys if k not in head and k not in optional]
        if missing:
            raise ValueError(f"This does not look like the {name} file. Missing column(s): "
                             + ", ".join(missing[:5]))
        out = []
        for n, row in enumerate(rows, start=2):
            rec = dict(zip(head, row))
            if any(text(rec.get(k)) for k in ("Document no", "Taxable value")):
                rec["_row"] = n
                out.append(rec)
        about = {}
        if "About" in wb.sheetnames:
            about = {text(r[0]): text(r[1]) for r in wb["About"].iter_rows(values_only=True)
                     if len(r) > 1}
        return out, about
    finally:
        wb.close()


def reconcile(data, me, tolerance=TOLERANCE):
    """Books against GSTR-2B, one line per document."""
    me = me.strip().upper()

    def group(records):
        out, seen = {}, set()
        for r in records:
            lid = line_id(r)
            if lid in seen:
                continue
            seen.add(lid)
            g = text(r.get("Supplier GSTIN")).upper()
            key = ("" if g == me else g, text(r.get("Document type")), norm(r.get("Document no")))
            d = out.setdefault(key, dict(g=g, name=text(r.get("Supplier name")), dt=key[1],
                                         no=text(r.get("Document no")), v=0.0, t=0.0,
                                         period=period_text(r.get(P2)),
                                         kind=text(r.get("Type of inward supply")),
                                         avail=text(r.get("ITC available"))))
            v, t = num(r.get("Taxable value")), tax_of(r)
            d["v"] += v if v == v else 0
            d["t"] += t if t == t else 0
        return out

    books, twob = group(data["Purchases"]), group(data["GSTR2B"])
    out = []
    for key in list(books) + [k for k in twob if k not in books]:
        b, m = books.get(key), twob.get(key)
        d = b or m
        if b and b["kind"] in NO_2B_TYPES and not m:
            status = "Not expected in 2B"
        elif not m:
            status = "Not in GSTR-2B"
        elif not b:
            status = "Not in books"
        elif m["avail"].lower() == "no":
            status = "2B: ITC not available"
        elif abs(b["v"] - m["v"]) > tolerance or abs(b["t"] - m["t"]) > tolerance:
            status = "Amount differs"
        elif b["period"] and b["period"] != m["period"]:
            status = "2B period differs"
        else:
            status = "Matched"
        bv, bt = (b["v"], b["t"]) if b else (0.0, 0.0)
        mv, mt = (m["v"], m["t"]) if m else (0.0, 0.0)
        out.append([status, d["g"], d["name"], d["dt"], d["no"], r2(bv), r2(bt), r2(mv), r2(mt),
                    r2(bt - mt), b["period"] if b else "", m["period"] if m else ""])
    return out


RECON_HEAD = ["Status", "Supplier GSTIN", "Supplier name", "Document type", "Document no",
              "Books taxable", "Books tax", "2B taxable", "2B tax", "Tax difference",
              "Books 2B period", "2B period"]


def line_id(r):
    return json.dumps({k: text(v) for k, v in r.items() if k != "_row"}, sort_keys=True)


def process(data, me, from_p, to_p, rev=None, other=None, ledger=None,
            turnover_inv=None, turnover_adj=None, tax_inv=None):
    me = me.strip().upper()
    start, end = period(from_p.strip()), period(to_p.strip())
    if not gstin_ok(me):
        raise ValueError("Applicant GSTIN is not valid.")
    if not start or not end or end < start:
        raise ValueError("Enter the period as mmyyyy.")
    rev = rev or dict.fromkeys(HEADS, 0.0)
    other = other or dict.fromkeys(HEADS, 0.0)
    log = []

    def add(sheet, row, doc, status, reason, tax=0.0):
        log.append([sheet, row, doc, status, reason, r2(tax) if tax == tax else 0.0])

    # GSTR-2B and books, totalled per document
    def doc_key(r):
        g = text(r.get("Supplier GSTIN")).upper()
        return ("" if g == me else g, text(r.get("Document type")), norm(r.get("Document no")))

    twob = {}
    for r in data["GSTR2B"]:
        key = doc_key(r)
        m = twob.setdefault(key, {"v": 0.0, "t": 0.0, "period": period_text(r.get(P2)),
                                  "avail": text(r.get("ITC available")),
                                  "doc": text(r.get("Document no"))})
        m["v"] += num(r.get("Taxable value"))
        m["t"] += tax_of(r)
    books, counted = {}, set()
    for r in data["Purchases"]:
        lid = line_id(r)
        if lid in counted:
            continue
        counted.add(lid)
        key = doc_key(r)
        b = books.setdefault(key, [0.0, 0.0])
        b[0] += num(r.get("Taxable value"))
        b[1] += tax_of(r)

    def check_inward(r):
        """Return (record, None) if the line can go in the statement, else (None, reason)."""
        kind = text(r.get("Type of inward supply"))
        g = text(r.get("Supplier GSTIN")).upper()
        name = text(r.get("Supplier name"))
        dt = text(r.get("Document type"))
        no = text(r.get("Document no")).upper()
        hsn, cat = text(r.get("HSN/SAC")), text(r.get("Category"))
        rate = num(r.get("Tax rate"))
        v, i, c, s, cs = (num(r.get(k)) for k in
                          ("Taxable value", "IGST", "CGST", "SGST", "Cess"))
        total = i + c + s + cs
        d, a = parse_date(r.get("Document date")), parse_date(r.get("ITC availed date"))
        port = text(r.get("Port code")).upper()
        own = kind in OWN_GSTIN_TYPES
        if kind not in INWARD_TYPES:
            return None, "Type of inward supply is not one the utility accepts"
        if not own and (not gstin_ok(g) or g == me):
            return None, "Supplier GSTIN invalid or same as applicant"
        if not name or len(name) > 100 or '"' in name or "/" in name:
            return None, "Supplier name is blank, too long, or has / or quotes"
        if dt not in DOC_TYPES:
            return None, "Document type not accepted"
        if not re.fullmatch(r"[A-Z0-9/-]{1,16}", no):
            return None, "Document number: up to 16 letters, digits, / or - only"
        if kind in GOODS_IMPORTS and not re.fullmatch(r"[A-Z0-9]{6}", port):
            return None, "Port code missing or invalid"
        if not d or not a:
            return None, "Invalid document date or ITC availed date"
        if ym(d) > end:
            return None, "Document dated after the period"
        if not start <= ym(a) <= end:
            return None, "ITC availed outside the refund period"
        if kind != ISD and not re.fullmatch(r"\d{4}|\d{6}|\d{8}", hsn):
            return None, "HSN/SAC must be 4, 6 or 8 digits"
        if cat not in ("Inputs", "Input Services", "Capital Goods"):
            return None, "Category missing or invalid"
        if cat == "Capital Goods":
            return None, "Capital goods: not in Net ITC before 1 April 2027"
        if cat == "Input Services" and ym(a) < SERVICES_FROM:
            return None, "Input service ITC availed before 1 November 2026"
        if not all(x >= 0 for x in (v, i, c, s, cs)):
            return None, "Amounts must be non-negative numbers"
        if (i and (c or s)) or (not i and not (c and s)):
            return None, "Enter either IGST, or both CGST and SGST"
        if kind in IGST_ONLY_TYPES and (c or s):
            return None, "Only IGST applies to imports and SEZ supplies"
        given = text(r.get("Total tax"))
        if given and abs(num(given) - total) > 0.011:
            return None, "Total tax is not the sum of IGST, CGST, SGST and Cess"
        if total > v:
            return None, "Tax exceeds taxable value"
        if kind != ISD and abs(v * rate / 100 - (i + c + s)) > TOLERANCE:
            return None, "Tax does not agree with taxable value x rate"
        p2 = ""
        if kind not in NO_2B_TYPES:
            key = doc_key(r)
            m = twob.get(key)
            if not m:
                return None, "Not found in GSTR-2B"
            if m["avail"].lower() == "no":
                return None, "GSTR-2B shows ITC not available"
            if abs(m["v"] - books[key][0]) > TOLERANCE or abs(m["t"] - books[key][1]) > TOLERANCE:
                return None, (f"Books and GSTR-2B differ (2B taxable {m['v']:,.2f}, "
                              f"tax {m['t']:,.2f})")
            p2 = m["period"]
            book_p2 = period_text(r.get(P2))
            if book_p2 and book_p2 != p2:
                add("Purchases", r["_row"], no, "Check",
                    f"Books show 2B period {book_p2}; GSTR-2B period {p2} is used", total)
            if not re.fullmatch(r"(0[1-9]|1[0-2])-\d{4}", p2):
                return None, "GSTR-2B period must be mm-yyyy"
        blocked = text(r.get(BL)) or "No"
        if blocked not in ("Yes", "No", "Partially"):
            return None, "17(5) flag must be Yes, No or Partially"
        flag = text(r.get(EFI)) or {"No": "Yes", "Yes": "No"}.get(blocked, "Partially")
        if flag not in ("Yes", "No", "Partially"):
            return None, "Eligible for ITC must be Yes, No or Partially"
        if blocked == "Yes" and flag != "No" or blocked == "Partially" and flag == "Yes":
            return None, "17(5) and Eligible for ITC answers contradict each other"
        amt = text(r.get(AMT))
        if flag == "Partially" and not amt:
            return None, "Enter the eligible ITC amount for a partly eligible line"
        el = total if flag == "Yes" else 0.0 if flag == "No" else num(amt)
        if amt and abs(num(amt) - el) > 0.011:
            return None, "Eligible ITC amount does not agree with the Yes/No answer"
        if not 0 <= el <= total + 0.005:
            return None, "Eligible ITC must be between 0 and total tax"
        return dict(type=kind, g=me if own else g, name=name, dt=dt, no=no,
                    port=port if kind in GOODS_IMPORTS else "",
                    date=d.strftime("%d-%m-%Y"), fy=fy(d), hsn="" if kind == ISD else hsn,
                    rate="" if kind == ISD else rate, cat=cat,
                    v=v, i=i, c=c, s=s, cs=cs, bl=blocked, el=el, p2=p2), None

    inward, seen = {}, set()
    for r in data["Purchases"]:
        doc, lid = text(r.get("Document no")), line_id(r)
        if lid in seen:
            add("Purchases", r["_row"], doc, "Excluded", "Duplicate line", tax_of(r))
            continue
        seen.add(lid)
        rec, reason = check_inward(r)
        if reason:
            add("Purchases", r["_row"], doc, "Excluded", reason, tax_of(r))
            continue
        key = tuple(rec[k] for k in ("g", "dt", "no", "fy", "hsn", "rate", "cat"))
        old = inward.get(key)
        if not old:
            inward[key] = rec
        elif (any(old[k] != rec[k] for k in ("bl", "type", "name", "date"))
              or bool(old["i"]) != bool(rec["i"])):
            add("Purchases", r["_row"], doc, "Excluded",
                "Lines of the same document are inconsistent", tax_of(r))
        else:
            for k in ("v", "i", "c", "s", "cs", "el"):
                old[k] += rec[k]
            add("Purchases", r["_row"], doc, "Check",
                "Merged with another line (same document, HSN and rate)", tax_of(r))

    purchase_docs = {norm(r.get("Document no")) for r in data["Purchases"]}
    booked = {(k[0], k[1], k[2]) for k in books}
    for key, m in twob.items():
        if key not in booked and norm(m["doc"]) not in purchase_docs:
            add("GSTR2B", "", m["doc"], "Check",
                "In GSTR-2B but not in the purchase register", m["t"])

    outward, out_seen = {}, set()
    for r in data["Sales"]:
        ot, dt = text(r.get("Outward type")), text(r.get("Document type"))
        small = ot == "B2C-Small"
        no = "B2COTH" if small else text(r.get("Document no")).upper()
        d, hsn = parse_date(r.get("Document date")), text(r.get("HSN/SAC"))
        rate = num(r.get("Tax rate"))
        v, i, c, s, cs = (num(r.get(k)) for k in
                          ("Taxable value", "IGST", "CGST", "SGST", "Cess"))
        reason, lid = None, line_id(r)
        if ot not in ("B2B", "B2C-Small", "B2C-Large") or dt not in DOC_TYPES:
            reason = "Outward or document type not accepted"
        elif not re.fullmatch(r"[A-Z0-9/-]{1,16}", no):
            reason = "Document number not accepted"
        elif not d or not start <= ym(d) <= end:
            reason = "Date invalid or outside the refund period"
        elif not re.fullmatch(r"\d{4}|\d{6}|\d{8}", hsn):
            reason = "HSN/SAC must be 4, 6 or 8 digits"
        elif not all(x >= 0 for x in (v, i, c, s, cs)):
            reason = "Amounts must be non-negative numbers"
        elif (i and (c or s)) or (not i and not (c and s)):
            reason = "Enter either IGST, or both CGST and SGST"
        elif i + c + s + cs > v or abs(v * rate / 100 - (i + c + s)) > TOLERANCE:
            reason = "Tax does not agree with taxable value x rate"
        elif not small and lid in out_seen:
            reason = "Duplicate line"
        if not reason:
            out_seen.add(lid)
            key = (dt, no, "" if small else fy(d), hsn, rate)
            old = outward.get(key)
            if not old:
                outward[key] = dict(ot=ot, dt=dt, no=no, hsn=hsn, rate=rate, v=v, i=i, c=c,
                                    s=s, cs=cs,
                                    date="01-07-2017" if small else d.strftime("%d-%m-%Y"))
            elif bool(old["i"]) != bool(i) or old["ot"] != ot:
                reason = ("B2C-Small has inter and intra-state supplies at one HSN and rate: "
                          "handle manually" if small
                          else "Lines of the same document are inconsistent")
            else:
                for k, x in zip(("v", "i", "c", "s", "cs"), (v, i, c, s, cs)):
                    old[k] += x
        if reason:
            add("Sales", r["_row"], text(r.get("Document no")), "Excluded", reason,
                i + c + s + cs)

    inw, outw = list(inward.values()), list(outward.values())

    def total_of(items, f):
        return r2(sum((-1 if x["dt"] == "Credit Note" else 1) * f(x) for x in items))

    def full(x):
        return x["i"] + x["c"] + x["s"] + x["cs"]

    total, rev38, rev_other = {}, {}, {}
    for h in HEADS:
        total[h] = total_of(inw, lambda x: x[h])
        ineligible = total_of(inw, lambda x: x[h] * (full(x) - x["el"]) / full(x) if full(x) else 0)
        rev38[h] = r2(rev[h] + ineligible)
        rev_other[h] = r2(other[h])
    net = r2(sum(total[h] - rev38[h] - rev_other[h] for h in HEADS))
    services = total_of([x for x in inw if x["cat"] == "Input Services"],
                        lambda x: x["el"] * (x["i"] + x["c"] + x["s"]) / full(x) if full(x) else 0)
    inverted = [x for x in outw if x["rate"] in INVERTED_RATES]
    tinv = total_of(inverted, lambda x: x["v"]) if turnover_inv is None else turnover_inv
    adj = total_of(outw, lambda x: x["v"]) if turnover_adj is None else turnover_adj
    tax = (total_of(inverted, lambda x: x["i"] + x["c"] + x["s"])
           if tax_inv is None else tax_inv)

    def formula(n):
        return r2(tinv * n / adj - tax) if adj > 0 else 0.0

    amount = formula(net)
    refund = max(0.0, amount if ledger is None else min(amount, ledger))
    working = [
        ["Turnover of inverted rated supply", tinv],
        ["Adjusted total turnover", adj],
        ["Tax on input lines (all rows in the statement)", r2(sum(total.values()))],
        ["Less: 17(5) ineligible and rule 38/42/43", r2(sum(rev38.values()))],
        ["Less: other reversals", r2(sum(rev_other.values()))],
        ["Net ITC", net],
        ["  of which input services (before reversals)", services],
        ["Turnover x Net ITC / Adjusted total turnover", r2(tinv * net / adj) if adj > 0 else 0.0],
        ["Less: tax payable on inverted supplies", tax],
        ["Formula amount", amount],
        ["Refund: lower of formula and ledger balance, not below zero", refund],
        ["Increase in formula amount because of input services (approx.)",
         r2(amount - formula(net - services))]]

    def money(x):
        return f"{r2(x):.2f}" if x else ""

    rows = []
    for k in range(max(len(inw), len(outw))):
        left, right = [""] * 20, [""] * 11
        if k < len(inw):
            x = inw[k]
            eligible = "No" if x["el"] <= 0 else "Partially" if x["el"] < full(x) - 0.001 else "Yes"
            left = [x["type"], x["g"], x["name"], x["dt"], x["no"], x["port"], x["date"],
                    x["hsn"], "" if x["rate"] == "" else f"{x['rate']:g}", x["cat"], f"{r2(x['v']):.2f}", money(x["i"]),
                    money(x["c"]), money(x["s"]), money(x["cs"]), f"{r2(full(x)):.2f}",
                    x["bl"], eligible, f"{r2(x['el']):.2f}", x["p2"]]
        if k < len(outw):
            y = outw[k]
            right = [y["ot"], y["dt"], y["no"], y["date"], y["hsn"], f"{r2(y['v']):.2f}",
                     f"{y['rate']:g}", money(y["i"]), money(y["c"]), money(y["s"]),
                     money(y["cs"])]
        rows.append([str(k % 10000 + 1)] + left + right)

    return dict(rows=rows, log=log, working=working, total=total, rev38=rev38,
                rev_other=rev_other, inward=len(inw), outward=len(outw), refund=refund)


LOG_HEAD = ["Sheet", "Row", "Document", "Status", "Reason", "Tax amount"]


def save_input(path, kind, records, gstin=""):
    """Write one input file with dropdowns and text formats. Total tax is a live formula."""
    name, keys = FILES[kind]
    wb = Workbook()
    ws = wb.active
    ws.title = name
    ws.append(keys)
    col = {k: get_column_letter(n) for n, k in enumerate(keys, 1)}
    for n, rec in enumerate(records, start=2):
        row = []
        for k in keys:
            v = rec.get(k)
            if k == P2:
                v = period_text(v)
            elif "date" in k.lower() and parse_date(v):
                v = parse_date(v).strftime("%d-%m-%Y")
            elif k in ("Taxable value", "Tax rate", "IGST", "CGST", "SGST", "Cess", AMT) and text(v):
                v = num(v) if num(v) == num(v) else v
            row.append(None if v == "" else v)
        ws.append(row)
        if "Total tax" in col:
            ws[f"{col['Total tax']}{n}"] = "=" + "+".join(
                f"N({col[k]}{n})" for k in ("IGST", "CGST", "SGST", "Cess"))
    last = max(len(records) + 500, 2000)
    for n, k in enumerate(keys, 1):
        letter = get_column_letter(n)
        ws.column_dimensions[letter].width = 34 if k.startswith("Type of") else 24 if "name" in k else 17
        head = ws.cell(1, n)
        head.font = Font(name="Arial", bold=True, color="FFFFFF")
        head.fill = PatternFill("solid", fgColor="0F2A43")
        head.alignment = Alignment(wrap_text=True, vertical="center")
        if k in ("Document no", "Port code", "HSN/SAC", "Document date", "ITC availed date", P2,
                 "Supplier GSTIN"):
            for r in range(2, last + 1):
                ws.cell(r, n).number_format = "@"
    lists = {"Type of inward supply": INWARD_TYPES, "Document type": DOC_TYPES,
             "Category": CATEGORIES, "Outward type": OUTWARD_TYPES, BL: ["No", "Yes", "Partially"],
             EFI: ["Yes", "No", "Partially"], "ITC available": ["Yes", "No"]}
    ref = wb.create_sheet("Lists")
    used = 0
    for k, values in lists.items():
        if k not in col:
            continue
        used += 1
        source = get_column_letter(used)
        for r, value in enumerate(values, 1):
            ref.cell(r, used, value)
        rule = DataValidation(type="list", formula1=f"=Lists!${source}$1:${source}${len(values)}",
                              allow_blank=True, showErrorMessage=True)
        rule.add(f"{col[k]}2:{col[k]}{last}")
        ws.add_data_validation(rule)
    ref.sheet_state = "hidden"
    about = wb.create_sheet("About")
    about.append(["Item", "Value"])
    about.append(["Applicant GSTIN", gstin])
    about.append(["How to fill", "Keep the column headings. Dates dd-mm-yyyy. 2B period mm-yyyy."])
    about.column_dimensions["A"].width, about.column_dimensions["B"].width = 20, 70
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(keys))}{len(records) + 1}"
    wb.save(path)


def save_book(path, sheets, colours=None):
    wb = Workbook()
    wb.remove(wb.active)
    for title, table in sheets:
        ws = wb.create_sheet(title)
        for row in table:
            ws.append(row)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        if colours:
            for row in ws.iter_rows(min_row=2):
                shade = colours.get(row[0].value)
                if shade:
                    for cell in row:
                        cell.fill = PatternFill("solid", fgColor=shade.lstrip("#"))
        for col in ws.columns:
            width = max(len(text(c.value)) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(width + 2, 60)
    wb.save(path)
