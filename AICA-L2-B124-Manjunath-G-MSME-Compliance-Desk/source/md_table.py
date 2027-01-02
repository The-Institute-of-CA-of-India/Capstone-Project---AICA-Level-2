"""MSME Compliance Desk - reads lists in almost any layout: Excel, CSV, Word tables and PDF.

You do not need to open this file. Run app.py.

How it works: the heading row is found, each column is recognised by its heading, and the rows are turned
into the same bills and payments that the Tally files give. The user sees and can change all of this first.
"""
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl

import md_import as imp
import md_vendors as ven
from md_db import DeskError, fy_of, fy_start, guarded, gstin_ok, pan_ok, read_date, rupees, show_date

LIST, OPEN, BILL, PAY, MIX, BAL = "Vendor list", "Old unpaid bills", "Purchase bills", "Payments", "Day Book or ledger", "Year-end balances"
KINDS = [LIST, OPEN, BILL, PAY, MIX, BAL]              # also the loading order
ABOUT = {LIST: "Names, PAN, GSTIN, phone and MSME details of vendors.",
         OPEN: "Bills that were unpaid on the day the books begin.",
         BILL: "One line for each purchase or expense bill. A purchase register also fits.",
         PAY: "One line for each payment to a vendor.",
         MIX: "Bills and payments together: a Day Book, or the ledger statement of a vendor.",
         BAL: "What is payable on a later date. Used only to compare, it adds no bills."}
IGNORE = "Do not use"
# role: (name shown, pattern for the heading, can more than one column have it)
ROLES = {
    "vendor": ("Vendor name", r"(vendors?|suppliers?|part(y|ies)|creditors?|payee|beneficiary)('?s)?( ?/ ?\w+)?( (ledger )?(name|ledger|account|details)( .*)?)?|name of (the )?(vendor|supplier|party|creditor|payee).*|particulars|paid to|ledger( name)?|account( name| head)|name", False),
    "date": ("Date", r"(payment|paid|voucher|vch|posting|entry|document|doc|transaction|txn|value|book|booking|purchase)? ?(date|dt)|date of (payment|entry|purchase|voucher|transaction)|paid on|entered on", False),
    "number": ("Bill no.", r"(supplier|vendor|party|purchase|tax|original)?('?s)? ?(invoice|bill|inv)( ?/ ?bill)? ?(no|number|num|nos|ref|reference|#).*|(voucher |vch )?ref(erence)? ?(no|number)?|document (no|number)|(invoice|bill)|new ref", False),
    "bill_date": ("Bill date", r"(supplier|vendor|party|tax)?('?s)? ?(invoice|bill|inv)( ?/ ?bill)? ?(date|dt)|(voucher |vch )?ref(erence)? date|date of (invoice|bill)|document date", False),
    "total": ("Bill amount, with GST", r"gross total|(grand |bill |invoice |inv |gross |net |total )+(amount|value|amt|total)?|total (amount|value|amt)?( .*)?|amount.*|amt.*|amount \(?rs\.?\)?|(bill|invoice|inv) (amount|value|amt|total).*", False),
    "taxable": ("Amount before GST", r"taxable.*|value|basic.*|assessable.*|(purchase|expense)s? ?(value|amount|amt)?|amount before (gst|tax).*|(net of|without|excl.*) (gst|tax).*", True),
    "gst": ("GST", r"(input |output )?(c|s|i|ut)gst.*|(input |total )?gst( amount| amt| value| \(rs\.?\))?|(total )?tax (amount|amt|value)|cess.*|integrated tax.*|central tax.*|state.* tax.*", True),
    "tds": ("TDS deducted", r"tds.*|tax deducted.*|194.*", True),
    "nature": ("Expense or fixed asset", r"expense or (fixed )?asset|nature|type of purchase|capital.*", False),
    "credit_days": ("Credit days", r"credit (days|period).*|due days|days|payment terms|terms|bill credit period", False),
    "accepted": ("Accepted on", r"(goods |date of )?(accepted|acceptance|received|receipt|delivery|delivered)( on| date)?|grn date|date of (acceptance|delivery|receipt)", False),
    "vch_no": ("Voucher no.", r"(voucher|vch|entry|receipt|payment) ?(no|number).*", False),
    "vtype": ("Voucher type", r"(voucher|vch|transaction|txn|entry) ?type|type|supplier voucher type", False),
    "debit": ("Debit", r"debit.*|dr\.?( amount| amt)?|paid|withdrawals?", False),
    "credit": ("Credit", r"credit( amount| amt| \(.*)?|cr\.?( amount| amt)?|billed|deposits?", False),
    "amount": ("Amount", r"(payment |paid |net |pending |outstanding |balance |opening |closing |bill |invoice )?(amount|amt|balance|value)( paid| pending| outstanding| due| payable)?.*|paid|pending.*|outstanding.*|total.*|unpaid.*", False),
    "ref": ("Bill no. paid", r"(against |agst |paid |for )?(supplier |vendor |party )?(invoice|bill|inv)( ?/ ?bill)? ?(nos?|number|num|ref|reference)?( paid| adjusted| cleared)?|(against|agst).*|bills? (paid|adjusted|cleared).*|(voucher )?ref(erence)?( no| number)?", False),
    "cheque": ("Cheque or UTR no.", r"(cheque|chq|instrument|utr|neft|rtgs|transaction|txn)( ?/ ?\w+)*( (no|number|id|ref|details).*)?", False),
    "bank_date": ("Cleared in bank on", r"bank(er'?s)? date|clear(ed|ing|ance).*|realis.*|reconcil.*", False),
    "mode": ("Cash or bank", r"(payment )?mode( of payment)?|cash or bank|paid (by|through|from)|bank( name| account)?|through", False),
    "pan": ("PAN", r"pan( ?/ ?it)? ?(no|number)?.*|income tax (no|number).*", False),
    "gstin": ("GSTIN", r"gst(in)?( ?/ ?uin| no| number| registration.*).*|gstin.*", False),
    "email": ("E-mail", r"e-? ?mail.*", False),
    "phone": ("Mobile", r"(mobile|phone|contact|whatsapp|cell).*", False),
    "opening": ("Balance when books begin", r"(opening|op).*(balance|bal).*|balance when books begin.*|opening.*", False),
    "status": ("MSME or not", r"(msme|mse|ssi) ?(status|registered|y/n|or not|\?|yes.*)?|registered (under|as|with) msme.*|msme.*", False),
    "category": ("Micro, Small or Medium", r"(msme |enterprise |udyam )?(category|class(ification)?|size|type of enterprise)|micro.*small.*|type", False),
    "activity": ("Manufacturer, Service or Trader", r"(major |nature of )?(activity|business).*|manufacturer.*service.*|nature", False),
    "udyam": ("Udyam number", r"(udyam|msme|uam).*(no|number|reg).*|udyam", False),
    "udyam_date": ("Udyam date", r"(udyam|msme|uam|registration).*date.*|date of (udyam )?registration", False),
    "agreed": ("Agreed credit days", r"(agreed |agreement )?(credit|payment) ?(days|period|terms).*|agreement.*days.*|days", False),
}
FIELDS = {
    LIST: ["udyam_date", "udyam", "category", "status", "vendor", "pan", "gstin", "email", "phone", "opening", "activity", "agreed"],
    OPEN: ["bill_date", "vendor", "number", "credit_days", "amount", "date"],
    BILL: ["bill_date", "accepted", "vtype", "vch_no", "vendor", "number", "taxable", "gst", "tds", "credit_days", "nature", "gstin", "pan", "total", "date"],
    PAY: ["bank_date", "vtype", "vch_no", "vendor", "cheque", "mode", "tds", "ref", "gstin", "pan", "amount", "date"],
    MIX: ["bill_date", "vtype", "vch_no", "vendor", "debit", "credit", "number", "amount", "date", "gstin"],
    BAL: ["bill_date", "vendor", "number", "amount", "debit", "credit", "date"],
}
NEED = {LIST: [("vendor",)], OPEN: [("vendor",), ("amount",)], BILL: [("vendor",), ("date", "bill_date"), ("total", "taxable")], PAY: [("vendor",), ("date",), ("amount",)],
        MIX: [("vendor",), ("date",), ("debit", "credit", "amount"), ("vtype", "debit", "credit")], BAL: [("vendor",), ("amount", "credit")]}
SPENT = re.compile(r"purchase|expense|freight|cartage|carriage|charges|consum|repair|labour|job ?work|rent|fees|packing|material|stores|round|discount|insurance|loading|transport", re.I)
NOT_ROWS = re.compile(r"^(grand |sub ?|page )?totals?\b.*|^(opening|closing) (balance|stock).*|^carried (over|forward).*|^brought forward.*|^continued.*|^\(?as per details\)?$|^total:?$", re.I)
SKIP_SHEETS = re.compile(r"^(how to fill|example|examples|read me|help)$", re.I)


def norm(x):
    return re.sub(r"\s+", " ", re.sub(r"[\r\n_*:]+", " ", str(x if x is not None else ""))).strip(" .").lower()


def words(x):
    return re.sub(r"\s+", " ", str(x)).strip() if x not in (None, "") else ""


def fits(role, head):
    h = norm(head)
    return bool(h) and len(h) < 70 and re.fullmatch(ROLES[role][1], h.replace(".", "")) is not None


# ------------------------------------------------------------------ opening the file
def _cell(c):
    v = c.value
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        side = re.findall(r"\b(Dr|Cr)\b", c.number_format or "")
        if len(set(side)) == 1:             # Tally often shows Dr or Cr only through the cell format
            return f"{abs(Decimal(str(v)))} {side[0]}"
    return v


def _xlsx(path):
    try:
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    except Exception:
        raise DeskError("This Excel file could not be opened. If it is open in Excel, close it there. If it has a password, remove it.")
    out = []
    try:
        for ws in wb.worksheets:
            if ws.sheet_state != "visible" or SKIP_SHEETS.match(ws.title.strip()):
                continue
            ws.reset_dimensions()
            rows = []
            for r in ws.iter_rows(max_col=80):
                rows.append([_cell(c) for c in r])
                if len(rows) > 300_000:
                    raise DeskError("This sheet has more than 3 lakh rows. Please split the file by period.")
            out.append((ws.title, rows))
    finally:
        wb.close()
    return out


def _csv(path):
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        body = raw.decode("utf-16", "replace")
    else:
        try:
            body = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            body = raw.decode("cp1252", "replace")
    sample = body[:20000]
    mark = max(",;\t|", key=sample.count)
    return [(Path(path).stem, [list(r) for r in csv.reader(io.StringIO(body.replace("\0", "")), delimiter=mark)])]


def _docx(path):
    import docx
    try:
        d = docx.Document(path)
    except Exception:
        raise DeskError("This Word file could not be opened.")
    return [(f"Table {i}", [[c.text for c in r.cells] for r in t.rows]) for i, t in enumerate(d.tables, 1)]


def _pdf(path):
    """Words on a page are put back into columns by where they stand under the headings."""
    import logging
    import pdfplumber
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    rows, heads = [], None
    every = [r for f in FIELDS.values() for r in f]
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                lines = defaultdict(list)
                for w in page.extract_words(keep_blank_chars=False, x_tolerance=1.5, y_tolerance=2):
                    lines[round(w["bottom"] / 3.5)].append(w)
                for k in sorted(lines):
                    if k - 1 in lines and abs(min(w["bottom"] for w in lines[k]) - max(w["bottom"] for w in lines[k - 1])) < 1.5:
                        lines[k - 1] += lines.pop(k)
                for k in sorted(lines):
                    cells = []
                    for w in sorted(lines[k], key=lambda w: w["x0"]):
                        if cells and w["x0"] - cells[-1][1] < 0.45 * (w["bottom"] - w["top"]):
                            cells[-1] = [cells[-1][0], w["x1"], cells[-1][2] + " " + w["text"]]
                        else:
                            cells.append([w["x0"], w["x1"], w["text"]])
                    if sum(any(fits(r, c[2]) for r in every) for c in cells) >= 3:
                        if heads and [h[2] for h in heads] == [c[2] for c in cells]:
                            continue                # the same headings again on the next page
                        heads = cells
                        rows.append([c[2] for c in cells])
                    elif not heads or len(cells) == 1 and not re.search(r"\d", cells[0][2]):
                        rows.append([c[2] for c in cells])
                    else:
                        line = [""] * len(heads)
                        for x0, x1, t in cells:
                            near = [(-min(x1, h[1]) + max(x0, h[0]), i) for i, h in enumerate(heads)]
                            i = min(near)[1]
                            line[i] = (line[i] + " " + t).strip()
                        rows.append(line)
    except DeskError:
        raise
    except Exception:
        raise DeskError("The PDF could not be opened. It may be damaged or have a password.")
    return [(Path(path).stem, rows)]


def open_grids(path):
    """One Grid for each list in the file."""
    end = Path(path).suffix.lower()
    if end == ".xls":
        raise DeskError("This is an old .xls file. Open it in Excel, choose File, Save As, 'Excel Workbook (.xlsx)', and add the new file.")
    read = {".xlsx": _xlsx, ".xlsm": _xlsx, ".csv": _csv, ".txt": _csv, ".docx": _docx, ".pdf": _pdf}.get(end)
    if not read:
        raise DeskError("This kind of file cannot be read. Use Excel, CSV, Word, PDF or Tally XML.")
    grids = []
    for name, rows in read(path):
        rows = [r for r in rows]
        if any(words(c) for r in rows for c in r):
            grids.append(Grid(path, name, rows))
    alike = defaultdict(list)           # one sheet for each vendor: read together
    for g in grids:
        if g.kind == MIX and g.parties and g.head is not None:
            alike[tuple(norm(x) for x in g.names)].append(g)
    for same in alike.values():
        for g in same[1:]:
            shift = len(same[0].rows)
            same[0].rows += g.rows
            same[0].parties.update({k + shift: v for k, v in g.parties.items()})
            same[0].sheet = f"{len(same)} sheets"
            grids.remove(g)
    return grids


# ------------------------------------------------------------------ values
def money(v):
    """Paise, with the sign written in the file. None when the cell is empty."""
    if v is None or isinstance(v, bool) or isinstance(v, str) and not v.strip(" -"):
        return None
    if isinstance(v, (int, float, Decimal)):
        return int((Decimal(str(v)) * 100).quantize(Decimal(1)))
    if isinstance(v, (date, datetime)):
        raise DeskError("a date is in the amount column")
    s = str(v).strip()
    if not re.fullmatch(r"(?i)[\s(-]*(rs\.?|inr|₹)?[\s(-]*[\d,]*\.?\d+\s*[)-]?\s*(dr|cr)?\.?", s):
        raise DeskError(f"'{s[:25]}' is not an amount")
    try:
        return imp.paise(s.replace("₹", ""))
    except (DeskError, InvalidOperation):
        raise DeskError(f"'{s[:25]}' is not an amount")


def side(v):
    m = re.search(r"\b(dr|cr)\.?\s*$", v.strip(), re.I) if isinstance(v, str) else None
    return m.group(1).lower() if m else ""


def day(v):
    if v in (None, "") or isinstance(v, str) and not v.strip(" -"):
        return None
    if isinstance(v, datetime):
        out = v.date().isoformat()
    elif isinstance(v, date):
        out = v.isoformat()
    elif isinstance(v, (int, float)) and 36000 < v < 60000:         # a date that Excel kept as a number
        out = (date(1899, 12, 30) + timedelta(days=int(v))).isoformat()
    else:
        s = re.sub(r"\s+\d{1,2}:\d{2}.*$", "", words(v)).replace("'", "-")
        s = re.sub(r"(?i)\bsept\b", "Sep", s)
        m = re.fullmatch(r"(\d{1,2})[\s./-]*([A-Za-z]{3,9})[\s.,/-]*(\d{2}|\d{4})", s)
        if m:
            s = f"{m.group(1)}-{m.group(2)[:3]}-{m.group(3)}"
        try:
            out = imp.tally_date(s) if re.fullmatch(r"\d{8}", s) else read_date(s)
        except DeskError:
            out = None
        if not out:
            raise DeskError(f"'{words(v)[:25]}' is not a date the app understands (use day-month-year)")
    if not "2005-04-01" <= out <= "2045-03-31":
        raise DeskError(f"the date {show_date(out)} is not likely")
    return out


def entry_type(t):
    """The voucher type in plain terms, or '' when it has nothing to do with vendors' accounts."""
    t = norm(t)
    if not t:
        return None
    if re.search(r"order|memo|stock|receipt note|delivery|rejection|attendance|physical|revers|quotation", t):
        return ""
    for name, pattern in (("Debit Note", r"debit ?note|dr\.? ?note|dbnt|d/?n\b|purchase return|return"), ("Credit Note", r"credit ?note|cr\.? ?note|crnt|c/?n\b"), ("Purchase", r"purc|^pur\b|bill|invoice|expense"),
                          ("Payment", r"payment|pymt|^pay\b|paid|bank|cheque|neft|rtgs|upi|^cash"), ("Receipt", r"receipt|rcpt"), ("Journal", r"journal|jrnl|^jv\b"), ("Contra", r"contra|ctra"), ("Sales", r"sale")):
        if re.search(pattern, t):
            return name
    return "Journal"


def same_name(s):
    """'M/s ABC Private Limited.' and 'ABC Pvt Ltd' are the same. 'ABC (Old)' is not."""
    s = re.sub(r"\b(m/s|messrs)\b\.?", " ", s.lower())
    s = re.sub(r"\bprivate\b", "pvt", re.sub(r"\blimited\b", "ltd", s)).replace("&", " and ")
    return re.sub(r"[^a-z0-9]", "", s)


class Names:
    """Finds the vendor meant by a name in the file."""

    def __init__(self, client, also=()):
        chart = imp.Chart(client)
        self.exact, self.near, self.gst, self.pan = {}, defaultdict(set), defaultdict(set), defaultdict(set)
        self.other = {chart.name[i].lower() for i, k in chart.kind.items() if k != "creditor" and chart.row[i]["in_masters"]}
        for i, k in chart.kind.items():
            if k == "creditor":
                self._add(chart.name[i], chart.row[i]["gstin"], chart.row[i]["pan"])
        for r in client.q("SELECT k.ledger_name, v.pan, v.gstin FROM vendor_links k JOIN vendors v ON v.id=k.vendor_id"):
            if r["ledger_name"].lower() in self.exact:
                self._add(r["ledger_name"], r["gstin"], r["pan"])
        for n in also:
            self._add(n)
        self.old = set(self.exact)
        self.changed = {}

    def _add(self, name, gstin="", pan=""):
        name = self.exact.setdefault(name.lower(), name)
        self.near[same_name(name)].add(name)
        if gstin:
            self.gst[gstin.upper()].add(name)
        if pan:
            self.pan[pan.upper()].add(name)

    def find(self, name, gstin="", pan="", add=True):
        """(name to use, '' or a reason for not using it)."""
        if name.lower() in self.exact:
            return self.exact[name.lower()], ""
        if name.lower() in self.other:
            return None, f"{name} is not under the vendor groups in Tally"
        for group in (self.near[same_name(name)] if same_name(name) else (), self.gst.get(gstin, ()), self.pan.get(pan, ())):
            if len(group) == 1:
                hit = next(iter(group))
                self.changed[name] = hit
                return hit, ""
        if not add:
            return None, f"{name} is not a known vendor"
        self._add(name, gstin, pan)
        return name, ""


# ------------------------------------------------------------------ one list
class Grid:
    def __init__(self, path, sheet, rows):
        self.path, self.sheet, self.rows = str(path), sheet, rows
        self.rate, self.remove, self.checked, self.party = None, False, False, ""
        self.parties = self._parties()
        self.set_head(self._find_head())

    # ---- what is where
    def _parties(self):
        """Ledger statements name the vendor above the headings: {row: name}."""
        out = {}
        for i, r in enumerate(self.rows):
            full = [words(c) for c in r if words(c)]
            if not full or len(full) > 3:
                continue
            m = re.match(r"(?i)^ledger\s*(account)?\s*(of)?\s*:\s*(.*)$", " ".join(full[:2]))
            if m and words(m.group(3)):
                out[i] = re.sub(r"\s+\d{1,2}-[A-Za-z]{3}-\d{2,4}.*$", "", words(m.group(3)))
            elif re.fullmatch(r"(?i)ledger account|ledger", full[0]) and i:
                for back in range(i - 1, max(i - 4, -1), -1):
                    above = [words(c) for c in self.rows[back] if words(c)]
                    if above:
                        out[back] = above[0]
                        break
        return out

    def _find_head(self):
        every = {r for f in FIELDS.values() for r in f}
        best = (0, None)
        for i, r in enumerate(self.rows[:60]):
            full = [c for c in r if words(c)]
            if len(full) < 2 or any(isinstance(c, (int, float, datetime)) for c in full):
                continue
            n = sum(any(fits(x, c) for x in every) for c in full)
            if n >= 2 and n > best[0]:
                best = (n, i)
        return best[1]

    def set_head(self, i):
        self.head = i
        self.names = []
        self.start = 0
        if i is None:
            self.kind, self.roles = None, {}
            return
        names = [words(c) for c in self.rows[i]]
        self.start = i + 1
        if i + 1 < len(self.rows):          # Tally sometimes writes headings over two rows
            below = self.rows[i + 1]
            full = [c for c in below if words(c)]
            if full and all(isinstance(c, str) and not re.search(r"\d", c) for c in full) and any(words(c) and (k >= len(names) or not names[k]) and norm(c) in ("debit", "credit", "amount", "opening", "date", "no")
                                                                                          for k, c in enumerate(below)):
                names += [""] * (len(below) - len(names))
                names = [n or words(below[k]) if k < len(below) else n for k, n in enumerate(names)]
                self.start = i + 2
        width = max((len(r) for r in self.rows[self.start:self.start + 200]), default=0)
        self.names = names + [""] * (width - len(names))
        self.set_kind(self._guess_kind())

    def _has(self, role):
        return any(fits(role, n) for n in self.names)

    def _guess_kind(self):
        title = norm(f"{self.sheet} {Path(self.path).stem} " + " ".join(words(c) for r in self.rows[:self.head or 0] for c in r)[:600])
        has = self._has
        exact = {norm(k): k for k in KINDS}.get(norm(self.sheet))
        if exact:
            return exact
        if self.parties and (has("debit") or has("credit")):
            return MIX
        if has("vtype") and (has("debit") or has("credit")):
            return MIX
        if has("debit") and has("credit") and has("date"):
            return MIX
        named = lambda *w: any(x in title for x in w)
        pending = any(re.search(r"pending|outstanding|unpaid|balance", norm(n)) for n in self.names)
        if not has("date") and not has("bill_date"):
            return OPEN if pending and has("number") else LIST if has("pan") or has("gstin") or has("udyam") or has("phone") or named("vendor list", "vendor master", "supplier list") else OPEN if has("amount") and has("vendor") else LIST
        if pending and has("number") and not has("taxable"):
            return OPEN
        if has("taxable") or has("gst") or named("purchase", "bills register", "expense register") and not named("payment"):
            return BILL
        if any(re.search(r"paid|payment|cheque|chq|utr|bank|mode", norm(n)) for n in self.names) or named("payment", "bank"):
            return PAY
        return BILL if has("number") or has("bill_date") else PAY if has("vendor") and has("amount") else LIST

    def set_kind(self, kind):
        """Recognises the columns for this kind of list."""
        self.kind, self.roles = kind, {}
        taken = set()
        body = self.rows[self.start:self.start + 300]
        filled = lambda k: sum(1 for r in body if k < len(r) and words(r[k]))
        for role in FIELDS[kind]:
            hits = [k for k, n in enumerate(self.names) if k not in self.roles and fits(role, n)]
            if role == "vendor" and len(hits) > 1:      # 'Particulars' is only the second choice
                hits.sort(key=lambda k: (norm(self.names[k]) in ("particulars", "name"), -filled(k)))
            if role in ("date", "amount", "total", "number", "vch_no", "ref") and len(hits) > 1:
                hits.sort(key=lambda k: (norm(self.names[k]) not in ("date", "amount", "gross total", "supplier invoice no", "voucher ref no"), not filled(k)))
            for k in hits:
                if ROLES[role][2] or role not in taken:
                    self.roles[k] = role
                    taken.add(role)
        by = {v: k for k, v in self.roles.items()}
        if kind in (BILL, PAY) and "date" not in by and "bill_date" in by and kind == BILL:
            pass        # the bill date is then also the entry date
        if kind == BILL:
            if "taxable" in by and any(norm(n) == "value" or norm(n).startswith("taxable") for n in self.names):
                for k, role in list(self.roles.items()):        # 'Value' already holds the sum of the purchase columns
                    if role == "taxable" and norm(self.names[k]) != "value" and not norm(self.names[k]).startswith("taxable"):
                        del self.roles[k]
            elif "total" in by:
                for k, n in enumerate(self.names):
                    if k not in self.roles and n and SPENT.search(n) and self._numbers(k):
                        self.roles[k] = "taxable"
        if kind == PAY and "amount" not in by:
            for k, n in enumerate(self.names):
                if k not in self.roles and (fits("debit", n) or fits("total", n)) and self._numbers(k):
                    self.roles[k] = "amount"
                    break
        if kind in (OPEN, BAL) and "bill_date" not in by and "date" in by:
            self.roles[by["date"]] = "bill_date"
        if kind == MIX and self.parties:
            self.roles = {k: v for k, v in self.roles.items() if v != "amount"}

    def _numbers(self, k):
        seen = [r[k] for r in self.rows[self.start:self.start + 200] if k < len(r) and words(r[k])]
        good = 0
        for x in seen:
            try:
                good += money(x) is not None
            except DeskError:
                pass
        return bool(seen) and good >= 0.7 * len(seen)

    def signature(self):
        return "layout:" + hashlib.sha256(json.dumps([norm(n) for n in self.names]).encode()).hexdigest()[:24]

    def recall(self, saved):
        """Uses the choices made the last time a file with the same headings was loaded."""
        try:
            d = json.loads(saved)
            if d["kind"] in KINDS:
                self.kind, self.rate = d["kind"], d["rate"]
                self.roles = {int(k): v for k, v in d["roles"].items() if v in FIELDS[d["kind"]] and int(k) < len(self.names)}
                self.checked = True
        except (ValueError, KeyError, TypeError, AttributeError):
            pass

    def choices(self):
        return json.dumps(dict(kind=self.kind, rate=self.rate, roles=self.roles))

    def title(self):
        name = Path(self.path).name
        return name if norm(self.sheet) in (norm(Path(self.path).stem), "sheet1", "table 1") or self.sheet == Path(self.path).stem else f"{name}, {self.sheet}"

    def missing(self):
        """Names of the columns still needed."""
        if self.head is None:
            return ["a row with headings"]
        have = set(self.roles.values())
        return [" or ".join(ROLES[x][0] for x in group) for group in NEED[self.kind] if not have & set(group)
                and not (group == ("vendor",) and self.kind == MIX and (self.parties or self.party))]

    def examples(self, k):
        out = []
        for r in self.rows[self.start:self.start + 400]:
            if k < len(r) and words(r[k]):
                v = r[k]
                out.append(show_date(v.date().isoformat()) if isinstance(v, datetime) else words(v))
                if len(out) == 3:
                    break
        return "  |  ".join(x[:26] for x in out)

    # ---- reading the rows
    def read(self, client, known=()):
        """Turns the rows into bills, payments, old bills or vendors. Nothing is saved."""
        lack = self.missing()
        if lack:
            raise DeskError("Please choose the column for: " + ", ".join(lack) + ".")
        out = dict(entries=[], vendors=[], old=[], openings=[], bad=[], left=Counter(), notes=[])
        cols = defaultdict(list)
        for k, role in sorted(self.roles.items()):
            cols[role].append(k)
        names = out["names"] = Names(client, known)
        before = (client.profile() or {}).get("opening_date")
        last_date, party = None, self.party
        split = bool(cols["taxable"] or cols["gst"])
        statement = self.kind == MIX and bool(self.parties or self.party)
        if self.parties:
            first = [k for k in self.parties if k < self.start]
            party = self.parties[max(first)] if first else party

        def cell(r, role):
            k = cols[role][0] if cols[role] else None
            return r[k] if k is not None and k < len(r) else None

        def text_at(r, role):
            """A name can stand one column to the right, after To, By, Dr or Cr."""
            if not cols[role]:
                return ""
            k = cols[role][0]
            end = k + 1
            while end < len(self.names) and not self.names[end] and end not in self.roles:
                end += 1
            bits = [words(x) for x in r[k:end] if words(x)]
            if bits and re.fullmatch(r"(?i)to|by|dr|cr", bits[0]) and role == "vendor":
                bits = bits[1:]
            return re.sub(r"^(To|By)\s+(?=[A-Z])", "", bits[0]) if bits and role == "vendor" else bits[0] if bits else ""

        def add_up(r, role):
            got = [money(r[k]) for k in cols[role] if k < len(r)]
            got = [x for x in got if x is not None]
            return sum(abs(x) if role == "tds" else x for x in got) if got else None

        for i in range(self.start, len(self.rows)):
            r, where = self.rows[i], f"Row {i + 1}"
            if i in self.parties:
                party, last_date = self.parties[i], None
                continue
            if not any(words(c) for c in r):
                continue
            if sum(words(c) != "" and k < len(self.names) and norm(c) == norm(self.names[k]) for k, c in enumerate(r)) >= 2:
                continue                # the headings again
            try:
                name = text_at(r, "vendor")
                if statement:
                    what, name = name, party
                    if re.match(r"(?i)^opening balance", what):
                        d, c = money(cell(r, "debit")) or 0, money(cell(r, "credit")) or 0
                        if d or c:
                            out["openings"].append((names.find(party)[0], abs(c) - abs(d), day(cell(r, "date"))))
                        continue
                    if NOT_ROWS.match(what) or not what and not words(cell(r, "vtype")):
                        continue
                if not name or NOT_ROWS.match(name):
                    continue
                gst, pan = words(cell(r, "gstin")).upper().replace(" ", ""), words(cell(r, "pan")).upper().replace(" ", "")
                row = dict(row=i + 1, gstin=gst if gstin_ok(gst) else "", pan=pan if pan_ok(pan) else "")
                if self.kind == LIST:
                    self._vendor(r, name, row, cell, names, out)
                elif self.kind in (OPEN, BAL):
                    self._old(r, name, row, cell, names, out, before)
                else:
                    when = day(cell(r, "date"))
                    bill_day = day(cell(r, "bill_date"))
                    if not when and self.kind == MIX:
                        if not words(cell(r, "vtype")) or not last_date:
                            continue            # a detail line under a voucher
                        when = last_date
                    when = when or (bill_day if self.kind == BILL else None)
                    if self.kind == MIX:
                        last_date = when
                    self._entry(r, name, row, when, bill_day, cell, add_up, names, out, split, statement, text_at(r, "vendor") if statement else "")
            except DeskError as e:
                out["bad"].append((i + 1, words(text_at(r, "vendor"))[:40], str(e)))
        out["new"] = sorted((n for k, n in names.exact.items() if k not in names.old), key=str.lower)
        if names.changed:
            out["notes"].append("Read as the same vendor: " + "; ".join(f"{a} = {b}" for a, b in list(names.changed.items())[:6]) + ("..." if len(names.changed) > 6 else ""))
        if self.kind == BILL and not split and not self.rate and out["entries"]:
            out["notes"].append("The file does not show GST separately, so the whole amount is treated as expense. If it includes GST, choose the GST rate.")
        rest = sum(e["other"] for e in out["entries"] if e["is"] == "bill")
        if rest:
            out["notes"].append(f"Rs. {rupees(rest)} of the bill totals is not explained by the columns chosen. It is kept apart and not disallowed.")
        if self.kind in (PAY, MIX) and out["entries"] and not any(e["ref"] for e in out["entries"] if e["is"] == "paid"):
            out["notes"].append("The payments have no bill numbers, so each payment clears the vendor's oldest bill first (shown as Estimated).")
        return out

    def _vendor(self, r, name, row, cell, names, out):
        d = dict(row, name=names.find(name)[0], opening=None)
        v = cell(r, "opening")
        amount = money(v)
        if amount is not None:
            d["opening"] = amount
        for k in ("email", "phone"):
            d[k] = re.sub(r"\.0$", "", words(cell(r, k)))
        given = {k: words(cell(r, k)) for k in ("pan", "gstin", "status", "category", "activity", "udyam", "agreed")}
        for k in ("pan", "gstin"):
            if given[k] and not d[k]:
                out["bad"].append((row["row"], name[:40], f"{k.upper()} '{given[k]}' is not valid. The vendor is loaded without it"))
        more = d["more"] = {}
        size = re.search(r"(?i)micro|small|medium", given["category"] + " " + given["status"])
        if size:
            more["size"] = size.group(0).capitalize()
        kind = re.search(r"(?i)manufact|servic|trad", given["activity"] + " " + given["category"])
        if kind:
            more["activity"] = {"m": "Manufacturer", "s": "Service", "t": "Trader"}[kind.group(0)[0].lower()]
        number = re.search(r"(?i)UDYAM\W*([A-Z]{2})\W*(\d{2})\W*(\d{7})", given["udyam"] + " " + given["status"])
        if number:
            more["udyam"] = "UDYAM-{}-{}-{}".format(*(x.upper() for x in number.groups()))
        elif given["udyam"]:
            out["bad"].append((row["row"], name[:40], f"Udyam number '{given['udyam']}' is not valid. The vendor is loaded without it"))
        when = day(cell(r, "udyam_date"))
        if when:
            more["udyam_date"] = when
        days = re.search(r"\d+", given["agreed"])
        if days and 0 < int(days.group(0)) <= 365:
            more["agreed"] = int(days.group(0))
        if any(x["name"].lower() == d["name"].lower() for x in out["vendors"]):
            raise DeskError("this vendor is already in an earlier row")
        out["vendors"].append(d)

    def _old(self, r, name, row, cell, names, out, before):
        v = cell(r, "amount")
        amount = money(v)
        if amount is None and self.kind == BAL:
            c, d = money(cell(r, "credit")), money(cell(r, "debit"))
            amount = abs(c or 0) - abs(d or 0) if c or d else None
        if not amount:
            return
        when = day(cell(r, "bill_date"))
        days = re.search(r"\d+", words(cell(r, "credit_days")))
        number = re.sub(r"\.0$", "", words(cell(r, "number")))
        if self.kind == OPEN and before and when and when >= before:
            raise DeskError(f"an old bill must be dated before {show_date(before)}, when the books begin")
        who, why = names.find(name, row["gstin"], row["pan"])
        if not who:
            raise DeskError(why)
        out["old"].append(dict(row, vendor=who, number="" if norm(number) == "on account" else number, date=when, amount=amount, days=int(days.group(0)) if days else None))

    def _entry(self, r, name, row, when, bill_day, cell, add_up, names, out, split, statement, contra):
        word = words(cell(r, "vtype"))
        vtype = entry_type(word)
        if vtype == "" or vtype == "Contra":
            out["left"][f"{word}: not a bill or payment"] += 1
            return
        if self.kind == BILL:
            total, taxable, gst, tds = (add_up(r, x) for x in ("total", "taxable", "gst", "tds"))
            if total is None and taxable is None:
                return
            vtype = vtype if vtype in ("Debit Note", "Credit Note", "Journal", "Purchase") else "Purchase"
            minus = (total if total is not None else taxable) < 0 or vtype == "Debit Note" or side(cell(r, "total")) == "dr"
        else:
            if self.kind == PAY:
                amount = money(cell(r, "amount"))
                minus = True
                vtype = vtype if vtype in ("Payment", "Debit Note", "Journal") else "Payment"
                if amount is not None and amount < 0 and side(cell(r, "amount")) != "dr":
                    minus, vtype = False, "Receipt"
            else:
                d, c, x = money(cell(r, "debit")), money(cell(r, "credit")), money(cell(r, "amount"))
                if d or c:
                    amount, minus = (c or 0) - (d or 0), (abs(d or 0) > abs(c or 0))
                elif x:
                    amount = x
                    minus = side(cell(r, "amount")) == "dr" or not side(cell(r, "amount")) and vtype in ("Payment", "Debit Note", "Sales")
                else:
                    return
                vtype = vtype or ("Payment" if minus else "Purchase")
            if not amount:
                return
            total, taxable, gst, tds = abs(amount), None, None, add_up(r, "tds") if self.kind == PAY else None
        sure = self.kind in (BILL, PAY) or statement or vtype in ("Purchase",)
        who, why = names.find(name, row["gstin"], row["pan"], add=sure)
        if not who:
            out["left"][f"{vtype}: {why}"] += 1
            return
        if not when:
            raise DeskError("the date is missing")
        number = re.sub(r"\.0$", "", words(cell(r, "number")))
        ref = re.sub(r"\.0$", "", words(cell(r, "ref")))
        vno = re.sub(r"\.0$", "", words(cell(r, "vch_no")))
        e = dict(row, vendor=who, date=when, vtype=vtype, vch_no=vno, tds=0, contra=contra, guessed=False)
        if minus or vtype == "Receipt":
            amount = abs(total if total is not None else taxable + (gst or 0))
            e.update({"is": "paid"}, amount=-amount if vtype == "Receipt" and not minus else amount, tds=abs(tds or 0) if self.kind == PAY else 0, ref="" if norm(ref or number) == "on account" else ref or (number if self.kind == BILL else ""),
                     bank_date=day(cell(r, "bank_date")), cheque=re.sub(r"\.0$", "", words(cell(r, "cheque"))), cash=bool(re.match(r"(?i)cash", words(cell(r, "mode")) or contra)))
            out["entries"].append(e)
            return
        tds, capital, other = abs(tds or 0), 0, 0
        if total is None:
            total = taxable + (gst or 0)
        if taxable is not None:
            gst = gst or 0
            if tds and abs(total + tds - taxable - gst) <= 1000 < abs(total - taxable - gst):
                total += tds            # the total in the file is after TDS
            other = total - taxable - gst
            if abs(other) <= 1000:      # rounding
                taxable, other = taxable + other, 0
        elif gst is not None:
            taxable = total - gst
        elif self.rate:
            taxable = int((Decimal(total) * 100 / (100 + Decimal(str(self.rate)))).quantize(Decimal(1)))
            gst = total - taxable
        else:
            taxable, gst = total, 0
            e["guessed"] = not split
        if tds >= total:
            raise DeskError("the TDS is as large as the bill")
        if re.search(r"(?i)asset|capital", words(cell(r, "nature"))) and not re.search(r"(?i)expense", words(cell(r, "nature"))):
            capital, taxable = taxable, 0
        days = re.search(r"\d+", words(cell(r, "credit_days")))
        e.update({"is": "bill"}, amount=total, expense=taxable, gst=gst, capital=capital, other=other, tds=tds, number=number, bill_date=bill_day, ref="",
                 days=int(days.group(0)) if days else None, accepted=day(cell(r, "accepted")))
        out["entries"].append(e)


# ------------------------------------------------------------------ turning rows into Tally-like vouchers
LEDGERS = {"expense": ("Purchases and expenses (Excel)", "Purchase Accounts", ""), "gst": ("GST (Excel)", "Duties & Taxes", "GST"), "tds": ("TDS (Excel)", "Duties & Taxes", "TDS"),
           "capital": ("Fixed assets (Excel)", "Fixed Assets", ""), "other": ("Not explained (Excel)", "Suspense A/c", ""), "bank": ("Bank (Excel)", "Bank Accounts", ""), "cash": ("Cash (Excel)", "Cash-in-Hand", "")}
NO_SPLIT = "Amount not split into expense and GST in the file"


def _ledger(name, parent, tax="", **k):
    return dict(dict(name=name, parent=parent, opening=0, pan="", gstin="", billwise=1, credit_days=None, tax_type=tax, email="", phone="", msme_raw="", bills=[]), **k)


def _line(ledger, amount, refs=(), **k):
    return dict(dict(ledger=ledger, amount=amount, refs=list(refs), instrument="", instrument_date=None, bank_date=None, pay_mode=""), **k)


def vouchers(entries, kind):
    """{identity: voucher}. The same row in a later file has the same identity, so it is not counted twice."""
    out, serial = {}, Counter()
    L = {k: v[0] for k, v in LEDGERS.items()}
    for e in entries:
        who, v = e["vendor"], e["vendor"].lower()
        if e["is"] == "bill":
            no = e["number"] or (e["vch_no"] if kind != PAY else "")
            key = ("B", v, e["vtype"], no.lower(), fy_of(e["bill_date"] or e["date"])) if no else ("B", v, e["vtype"], e["date"], e["amount"])
            net = e["amount"] - e["tds"]
            lines = [_line(who, net, [("New Ref", e["number"], net, e["days"])] if e["number"] else [])]
            lines += [_line(L[k], -e[k]) for k in ("expense", "gst", "capital", "other") if e[k]] + ([_line(L["tds"], e["tds"])] if e["tds"] else [])
        else:
            a = e["amount"]
            key = ("P", v, e["vtype"], e["date"], a, e["ref"].lower(), e["cheque"].lower(), e["vch_no"].lower())
            if e["vtype"] == "Debit Note":
                to = L["expense"]
            elif re.search(r"(?i)\btds\b|194[a-z]", e["contra"]):
                to = L["tds"]
            elif e["vtype"] in ("Payment", "Receipt"):
                to = L["cash"] if e["cash"] else L["bank"]
            else:
                to = L["other"]
            lines = [_line(who, -a - e["tds"], [("Agst Ref", e["ref"], -a - e["tds"], None)] if e["ref"] else []),
                     _line(to, a, bank_date=e["bank_date"], instrument=e["cheque"])] + ([_line(L["tds"], e["tds"])] if e["tds"] else [])
        serial[key] += 1
        guid = f"{imp.EXCEL}{'M' if kind == MIX else key[0]}-" + hashlib.sha256(repr((key, serial[key])).encode()).hexdigest()[:28]
        x = dict(guid=guid, alter_id="", number=e["vch_no"] or e.get("number") or "", date=e["date"], vtype=e["vtype"], party=who, reference=e.get("number") or "", reference_date=e.get("bill_date"),
                 narration=NO_SPLIT if e["guessed"] else "", cancelled=False, optional=False, lines=lines, balanced=sum(l["amount"] for l in lines) == 0, entry=e)
        x["content_hash"] = hashlib.sha256(repr([x[k] for k in ("number", "date", "vtype", "party", "reference", "reference_date", "narration")] + [(l["ledger"], l["amount"], l["refs"], l["instrument"], l["bank_date"]) for l in lines]).encode()).hexdigest()
        out[guid] = x
    return out


def already(client, vs):
    """Entries that are already in from another file, for example from the Tally Day Book."""
    have = Counter()
    for r in client.q("SELECT g.name, v.date, l.amount, v.guid FROM lines l JOIN vouchers v ON v.id=l.voucher_id JOIN ledgers g ON g.id=l.ledger_id WHERE v.counts=1"):
        have[(r["name"].lower(), r["date"], r["amount"], r["guid"][:3] if r["guid"].startswith(imp.EXCEL) else "")] += 1
    known = {r[0] for r in client.q("SELECT guid FROM vouchers")}
    out = []
    for g, v in vs.items():
        if g in known:
            continue
        who, d, a = v["party"].lower(), v["date"], v["lines"][0]["amount"]
        for family in ("", "XLB", "XLP", "XLM"):
            if family != g[:3] and have[(who, d, a, family)] > 0:
                have[(who, d, a, family)] -= 1
                out.append(g)
                break
    return out


def earlier(client, vs):
    """Rows of the same vendors and dates, loaded earlier from Excel, that are not in this file any more."""
    if not vs:
        return []
    dates = [v["date"] for v in vs.values()]
    who, families = {v["party"].lower() for v in vs.values()}, {g[:3] for g in vs}
    return [r["id"] for r in client.q("SELECT id,guid,party FROM vouchers WHERE guid LIKE ? AND date BETWEEN ? AND ?", (imp.EXCEL + "%", min(dates), max(dates)))
            if r["guid"][:3] in families and r["guid"] not in vs and (r["party"] or "").lower() in who]


def preview(client, grid, known=()):
    """Everything the user sees before loading."""
    p = grid.read(client, known)
    p["vouchers"] = vouchers(p["entries"], grid.kind)
    p["same"] = already(client, p["vouchers"])
    p["earlier"] = earlier(client, p["vouchers"])
    bills = [e for e in p["entries"] if e["is"] == "bill"]
    paid = [e for e in p["entries"] if e["is"] == "paid"]
    p["bills"], p["paid"] = bills, paid
    bits = []
    for rows, one in ((bills, "bill"), (paid, "payment")):
        if rows:
            bits.append(f"{len(rows)} {one}{'s' if len(rows) > 1 else ''}, Rs. {rupees(sum(e['amount'] + (e['tds'] if one == 'payment' else 0) for e in rows))}")
    if p["old"]:
        bits.append(f"{len(p['old'])} {'balance' if grid.kind == BAL else 'old bill'}{'' if len(p['old']) == 1 else 's'}, Rs. {rupees(sum(x['amount'] for x in p['old']))}")
    if p["vendors"]:
        bits.append(f"{len(p['vendors'])} vendors")
    p["say"] = "; ".join(bits) or "Nothing to load was found"
    return p


# ------------------------------------------------------------------ loading
@guarded
def load(client, grid, as_on, user, say=lambda t: None):
    """Loads one list that the user has seen. Returns the result in plain words."""
    say(f"Reading {grid.title()}...")
    p = preview(client, grid)
    if not (p["entries"] or p["old"] or p["vendors"]):
        raise DeskError("No rows could be used in this list." + (f" Row {p['bad'][0][0]}: {p['bad'][0][2]}." if p["bad"] else ""))
    kind, con = grid.kind, client.con
    if kind == BAL:
        if not as_on:
            raise DeskError("Please type the date of these balances.")
        return imp.import_bills_payable(client, grid.path, as_on, user, [(x["vendor"], x["number"], x["date"], x["amount"], x["row"]) for x in p["old"]])
    begin = client.profile()["opening_date"]
    have = {r["name"].lower(): r for r in client.q("SELECT * FROM ledgers")}
    tally = bool(client.one("SELECT 1 FROM imports WHERE kind='Masters'"))
    new, notes = {}, []

    def make(name):
        if name.lower() not in have and name.lower() not in new:
            new[name.lower()] = _ledger(name, "Sundry Creditors")
        return new.get(name.lower())
    vs = {g: v for g, v in p["vouchers"].items() if g not in set(p["same"])}
    for v in vs.values():
        make(v["party"])
    if vs:
        for name, parent, tax in LEDGERS.values():
            if name.lower() not in have:
                new[name.lower()] = _ledger(name, parent, tax)
    for x in p["vendors"]:
        g = make(x["name"])
        if g is not None:
            g.update(pan=x["pan"], gstin=x["gstin"], email=x["email"], phone=x["phone"], opening=x["opening"] or 0)
    olds = defaultdict(list)
    for x in p["old"]:
        olds[x["vendor"]].append(x)
        make(x["vendor"])
    for name, rows in olds.items():
        total, g = sum(x["amount"] for x in rows), new.get(name.lower())
        if g is not None:
            g["opening"] = total

    def after():
        """Runs inside the same save, once the bills are built."""
        ids = {r["name"].lower(): r for r in client.q("SELECT * FROM ledgers")}
        again = False
        for x in p["vendors"]:
            r = ids[x["name"].lower()]
            if x["name"].lower() not in new:
                for k in ("pan", "gstin", "email", "phone"):
                    if x[k] and not r[k]:
                        con.execute(f"UPDATE ledgers SET {k}=? WHERE id=?", (x[k], r["id"]))
                if x["opening"] is not None and x["opening"] != r["opening"]:
                    if tally:
                        notes.append(f"{x['name']}: the opening balance in Tally, {rupees(r['opening'])}, was kept.")
                    else:
                        con.execute("UPDATE ledgers SET opening=? WHERE id=?", (x["opening"], r["id"]))
                again = True
        for name, rows in olds.items():
            r, total = ids[name.lower()], sum(x["amount"] for x in rows)
            bills = [(x["number"], x["date"], x["days"], x["amount"]) for x in rows]
            if tally and client.one("SELECT 1 FROM opening_bills WHERE ledger_id=?", (r["id"],)):
                notes.append(f"{name}: not loaded, because Tally already gives its old bills.")
                continue
            was = client.one("SELECT COALESCE(SUM(amount),0) FROM opening_bills WHERE ledger_id=?", (r["id"],))[0]
            if tally and total > r["opening"]:
                notes.append(f"{name}: not loaded, because the old bills add up to {rupees(total)} and the Tally opening balance is {rupees(r['opening'])}.")
                continue
            if r["opening"] in (0, was) and not tally:
                con.execute("UPDATE ledgers SET opening=? WHERE id=?", (total, r["id"]))
            elif r["opening"] != total:
                notes.append(f"{name}: the old bills add up to {rupees(total)}, but the balance when books begin is {rupees(r['opening'])}. The rest is kept as 'age not known'.")
            con.execute("DELETE FROM opening_bills WHERE ledger_id=?", (r["id"],))
            con.executemany("INSERT INTO opening_bills(ledger_id,ref,bill_date,credit_days,amount) VALUES(?,?,?,?,?)", [(r["id"], *b) for b in bills])
            again = True
        first = {}
        for v in vs.values():
            first[v["party"]] = min(v["date"], first.get(v["party"], v["date"]))
        for name, amount, when in p["openings"]:
            r = ids.get(name.lower()) or client.one("SELECT * FROM ledgers WHERE name=?", (name,))
            at_start = begin and (when <= begin if when else fy_of(first.get(name, begin)) == fy_of(begin))
            if not r or tally or not at_start:
                notes.append(f"{name}: the opening balance of {rupees(amount)} in the statement was not used.")
            elif r["opening"] != amount:
                con.execute("UPDATE ledgers SET opening=? WHERE id=?", (amount, r["id"]))
                again = True
        if again:
            imp.rebuild(client)
            imp.sync_vendors(client)
        for x in p["vendors"]:
            _details(client, x, user, notes, begin)
        if any(v["entry"].get("accepted") for v in vs.values()):
            rows = {(b["party"].lower(), g): b for b, g in ((b, client.one("SELECT guid FROM vouchers WHERE id=?", (b["voucher_id"],))) for b in ven.bill_list(client)) if g for g in [g[0]]}
            for g, v in vs.items():
                b = rows.get((v["party"].lower(), g))
                if b and v["entry"].get("accepted"):
                    try:
                        ven.save_bill_input(client, b, v["entry"]["accepted"], None, None, False, user, f"from {Path(grid.path).name}", commit=False)
                    except DeskError as e:
                        notes.append(str(e))
        return ""
    names = {LIST: LIST, OPEN: OPEN, BILL: BILL, PAY: PAY, MIX: "Day Book (Excel)"}
    sha = hashlib.sha256(f"{imp.file_sha(grid.path)}|{grid.sheet}|{kind}".encode()).hexdigest()
    text = imp.store(client, grid.path, sha, names[kind], [], [], list(new.values()), vs, user, say, excel=True, remove=p["earlier"] if grid.remove else (), after=after)
    n = sum(g["parent"] == "Sundry Creditors" for g in new.values())
    text = re.sub(r"\d+ ledgers(; )?", lambda m: f"{n} new vendor{'' if n == 1 else 's'}{m.group(1) or ''}" if n else "", text, count=1)
    if p["old"]:
        text += f"; {len(p['old'])} old bill{'' if len(p['old']) == 1 else 's'}"
    if p["vendors"]:
        text += f"; details of {len(p['vendors'])} vendors"
    if p["same"]:
        text += f"; {len(p['same'])} were left out because they are already in from another file"
    if p["bad"]:
        text += f"; {len(p['bad'])} rows need attention, first row {p['bad'][0][0]}: {p['bad'][0][2]}"
    text = text.replace(": ; ", ": ")
    con.execute("UPDATE imports SET summary=? WHERE sha256=?", (text, sha))
    con.commit()
    if notes:
        text += "\n" + "\n".join(notes[:8]) + (f"\n...and {len(notes) - 8} more" if len(notes) > 8 else "")
    return text


def _details(client, x, user, notes, begin):
    vid, more = ven.vendor_of(client, x["name"]), x["more"]
    if not vid:
        return
    old, d = ven.vendor(client, vid), {}
    for k in ("pan", "gstin", "email", "phone"):
        if x[k] and x[k] != (old[k] or ""):
            d[k] = x[k]
    for k in ("activity", "udyam", "udyam_date"):
        if more.get(k):
            d[k] = more[k]
    if more.get("size"):            # from the year the books begin, or of registration if that is later
        start = max(begin or "2023-04-01", more.get("udyam_date") or old["udyam_date"] or "2023-04-01", "2023-04-01")
        d["category"] = {fy_of(start): more["size"]}
    if more.get("agreed"):
        d.update(written=True, credit_days=more["agreed"], assumed=old["assumed"] if old["terms_known"] else False)
    try:
        ven.save_vendor(client, vid, d, user, "from the vendor list", commit=False)
    except DeskError as e:
        notes.append(str(e))


# ------------------------------------------------------------------ templates to fill
def _examples():
    d = date
    return {
        LIST: (["Vendor name", "PAN", "GSTIN", "E-mail", "Mobile", "Balance when books begin", "Micro, Small or Medium", "Manufacturer, Service or Trader", "Udyam number", "Udyam date", "Agreed credit days"],
               [30, 14, 19, 26, 14, 16, 16, 18, 23, 13, 12], {"Micro, Small or Medium": ven.CATEGORY, "Manufacturer, Service or Trader": ven.ACTIVITY},
               ["One row for each vendor. Only the name is a must. Leave blank what you do not know.", "Balance when books begin: what you owed on that day. Type it with a minus sign if the vendor owed you.",
                "Agreed credit days: fill only if there is a written agreement or purchase order."],
               [["Sharada Tools", "ABCPS1234K", None, "sharada@example.com", "9800000001", 50000.0, "Micro", "Manufacturer", "UDYAM-KR-03-0123456", d(2021, 7, 15), 45], ["Ravi Transport", None, None, None, None, None, None, "Service", None, None, None]]),
        OPEN: (["Vendor name", "Bill no.", "Bill date", "Unpaid amount", "Credit days"], [30, 18, 13, 16, 12], {},
               ["Only bills that were unpaid on the day the books begin. One row for each bill.", "Type an advance given to the vendor with a minus sign."],
               [["Sharada Tools", "ST/98", d(2025, 2, 10), 50000.0, None]]),
        BILL: (["Date", "Vendor name", "Bill no.", "Bill date", "Amount before GST", "GST", "TDS deducted", "Bill amount, with GST", "Expense or fixed asset", "Credit days", "Accepted on"],
               [13, 30, 18, 13, 16, 14, 13, 18, 16, 10, 13], {"Expense or fixed asset": ["Expense", "Fixed asset"]},
               ["One row for each purchase or expense bill. Date: when it was entered in the books.", "Give the amount before GST and the GST. If you only know the total, fill only the last amount column.",
                "Accepted on: the delivery date. Leave blank if it is the bill date."],
               [[d(2025, 4, 12), "Sharada Tools", "ST/101", d(2025, 4, 10), 100000.0, 18000.0, None, 118000.0, "Expense", 45, d(2025, 4, 12)], [d(2025, 5, 2), "Ravi Transport", "77", d(2025, 5, 1), 20000.0, None, 400.0, 20000.0, "Expense", None, None]]),
        PAY: (["Date", "Vendor name", "Amount paid", "Bill no. paid", "TDS deducted", "Cash or bank", "Cheque or UTR no.", "Cleared in bank on"], [13, 30, 16, 18, 13, 12, 20, 16], {"Cash or bank": ["Bank", "Cash"]},
              ["One row for each payment. If one payment covers three bills, use three rows.", "Bill no. paid: leave blank if not known. The payment then clears the oldest bill first.",
               "TDS deducted: only if it was deducted while paying and not in the bill."],
              [[d(2025, 5, 20), "Sharada Tools", 118000.0, "ST/101", None, "Bank", "UTR123", d(2025, 5, 20)]]),
    }


TALLY = {
    "Tally Day Book layout": ("Day Book", ["Date", "Particulars", "Vch Type", "Vch No.", "Debit Amount", "Credit Amount"], [13, 34, 14, 12, 16, 16],
                              [[date(2025, 4, 12), "Sharada Tools", "Purchase", "1", None, 118000.0], [date(2025, 5, 20), "Sharada Tools", "Payment", "1", 118000.0, None]],
                              ["In Tally: Gateway of Tally, Day Book. Change the period with Alt+F2, press Alt+E (Export), choose Excel. Or paste the rows here.",
                               "Journals that start with an expense do not show the vendor in this report. The XML file shows everything."]),
    "Tally Purchase Register layout": ("Purchase Register", ["Date", "Particulars", "Voucher Type", "Voucher No.", "Voucher Ref. No.", "Voucher Ref. Date", "GSTIN/UIN", "PAN", "Value", "Gross Total", "CGST", "SGST", "IGST", "TDS"],
                                       [13, 34, 14, 12, 18, 14, 19, 14, 15, 15, 12, 12, 12, 12],
                                       [[date(2025, 4, 12), "Sharada Tools", "Purchase", "1", "ST/101", date(2025, 4, 10), None, "ABCPS1234K", 100000.0, 118000.0, 9000.0, 9000.0, None, None]],
                                       ["In Tally: Display More Reports, Account Books, Purchase Register. Open the month list, press F8 (Columnar), and export to Excel. Or paste the rows here."]),
    "Tally vendor ledger layout": ("Ledger", ["Date", "Particulars", "Vch Type", "Vch No.", "Debit", "Credit"], [13, 34, 14, 12, 16, 16],
                                   [[date(2025, 4, 1), "Opening Balance", None, None, None, 50000.0], [date(2025, 4, 12), "Purchases", "Purchase", "1", None, 118000.0], [date(2025, 5, 20), "Canara Bank", "Payment", "1", 118000.0, None]],
                                   ["In Tally: Display More Reports, Account Books, Ledger, choose the vendor, and export to Excel. Use one sheet for each vendor.",
                                    "If you paste the rows here, type the vendor name after the word 'Ledger:' in the next line."]),
    "Tally Bills Payable layout": ("Bills Payable", ["Date", "Ref. No.", "Party's Name", "Pending Amount", "Due on"], [13, 18, 34, 16, 13],
                                   [[date(2026, 2, 10), "ST/140", "Sharada Tools", 59000.0, date(2026, 3, 27)]],
                                   ["In Tally: Display More Reports, Statements of Accounts, Outstandings, Payables. Export to Excel, or paste the rows here.",
                                    "For the day before the books begin, load it as 'Old unpaid bills'. For a later year end, it is used to compare."]),
}
ALL = "All in one workbook (recommended)"
TEMPLATES = [(ALL, "Vendors, old bills, purchase bills and payments on four sheets."), (LIST, ABOUT[LIST]), (BILL, ABOUT[BILL]), (PAY, ABOUT[PAY]), (OPEN, ABOUT[OPEN]),
             ("Tally Day Book layout", "Paste or export the Day Book."), ("Tally Purchase Register layout", "Paste or export the columnar register."),
             ("Tally vendor ledger layout", "The statement of one or more vendors."), ("Tally Bills Payable layout", "Unpaid bills on a date.")]


def make_template(which, path):
    sheets, sample = [], []
    for k, (head, widths, lists, notes, rows) in _examples().items():
        if which in (ALL, k):
            sheets.append((k, notes, head, [], widths, lists))
            sample.append((k, head, rows))
    if which in TALLY:
        sheet, head, widths, rows, notes = TALLY[which]
        sheets.append((sheet, notes + (["Ledger: "] if sheet == "Ledger" else []), head, [], widths, {}))
        sample.append((sheet, head, rows))
    if not sheets:
        raise DeskError("Please choose a template.")
    ven._make(path, sheets)
    wb = openpyxl.load_workbook(path)
    ws = wb.create_sheet("Example")
    ws.append(["This sheet shows how the rows should look. It is never loaded. All names are made up."])
    ws["A1"].font = ven.Font(italic=True, color="5F6B76")
    for title, head, rows in sample:
        ws.append([])
        ws.append([title])
        ws.cell(ws.max_row, 1).font = ven.Font(bold=True, size=12)
        ws.append(head)
        for c in ws[ws.max_row]:
            c.font, c.fill, c.alignment = ven.Font(bold=True), ven.PatternFill("solid", fgColor="DCE4EC"), ven.Alignment(wrap_text=True)
        for r in rows:
            ws.append(r)
            for c in ws[ws.max_row]:
                c.number_format = "dd-mm-yyyy" if isinstance(c.value, (date, datetime)) else "#,##,##0.00" if isinstance(c.value, float) else "General"
    for i in range(1, 15):
        ws.column_dimensions[ven.get_column_letter(i)].width = 18
    for s in wb.worksheets[:-1]:            # a whole column is ready for dates, text and amounts
        hr = next(r[0].row for r in s.iter_rows(max_row=8) if sum(c.value is not None for c in r) > 1)
        for c in s[hr]:
            h = norm(c.value)
            kind = "dd-mm-yyyy" if re.search(r"date| on$", h) and "no" not in h.split() else "#,##,##0.00" if re.search(r"amount|balance|gst$|tds|debit|credit$|value|total|gst\b", h) and "gstin" not in h else "@" if re.search(r"no\.?$|number|mobile|pan|gstin", h) else None
            if kind:
                for n in range(hr + 1, hr + 501):
                    s.cell(n, c.column).number_format = kind
    try:
        wb.save(path)
    except PermissionError:
        raise DeskError("The file could not be saved. If it is open in Excel, close it and try again.")
