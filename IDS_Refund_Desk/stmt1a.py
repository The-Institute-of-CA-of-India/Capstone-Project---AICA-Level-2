"""Statement 1A: round to two decimals, check, and write the upload JSON.

The JSON layout and the row checks follow the macros of the offline utility
GST_REFUND_S01A.xlsb, version 3.0. The GST portal's validation is the final one."""
import json
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from openpyxl import load_workbook

import ids_engine as eng

VERSION = "3.0"
MAX_ROWS = 9991                       # utility rows 20 to 10010
COLS = eng.ROW_HEAD                   # 32 columns, utility columns A to AF
MONEY = (11, 12, 13, 14, 15, 16, 19, 26, 28, 29, 30, 31)
UPPER = (2, 3, 5, 6, 20, 23)          # the utility upper-cases these (GSTIN, name, nos.)
NO_2B = eng.NO_2B_TYPES


def D(text):
    try:
        return Decimal(str(text).replace(",", "").strip() or "0")
    except InvalidOperation:
        return None


def two(d):
    return d.quantize(Decimal("0.01"), ROUND_HALF_UP)


def clean_rows(rows):
    """Round amounts to 2 decimals. Returns (rows, list of changes [row, column, old, new])."""
    out, changes = [], []
    for n, raw in enumerate(rows, start=1):
        r = [cell(v, i) for i, v in enumerate((list(raw) + [""] * 32)[:32])]

        def put(i, new, old=None):
            changes.append([n, COLS[i], r[i] if old is None else old, new])
            r[i] = new

        for i in MONEY:
            d = D(r[i])
            if r[i] != "" and d is not None:
                new = f"{two(d):.2f}"
                if two(d) != d:
                    put(i, new)
                else:
                    r[i] = new
        # Total tax and eligible amount may be off by a paisa or so after rounding.
        parts = [D(r[i]) for i in (12, 13, 14, 15)]
        if r[1] and None not in parts and D(r[16]) is not None and r[16] != "":
            want = two(sum(parts))
            if 0 < abs(D(r[16]) - want) <= Decimal("0.05"):
                put(16, f"{want:.2f}")
            have, total = D(r[19]), D(r[16])
            if have is not None and 0 < have - total <= Decimal("0.05"):
                put(19, f"{two(total):.2f}")
        out.append(r)
    return out, changes


def cell(v, i):
    """One cell as the text the statement should hold."""
    if v is None:
        return ""
    if isinstance(v, date):
        return f"{v:%m-%Y}" if i == 20 else f"{v:%d-%m-%Y}"
    if isinstance(v, float):
        v = str(int(v)) if v.is_integer() else repr(v)
    v = str(v).strip()
    return v.upper() if i in UPPER else v


def read_file(path):
    """Read a Statement 1A sheet: the utility (.xlsb) or an exported rows workbook."""
    if path.lower().endswith(".xlsb"):
        from pyxlsb import open_workbook
        with open_workbook(path) as wb:
            with wb.get_sheet("RFD_STMT01A") as ws:
                table = [[c.v for c in row] for row in ws.rows(sparse=False)]
        head = {"gstin": table[3][2], "from": table[4][2], "to": table[5][2],
                "reversal": [table[i][12:16] for i in (9, 10)]}
        rows = [r[:32] for r in table[19:]]
        for r in rows:                      # date serials from the binary format
            for i in (7, 24):
                if i < len(r) and isinstance(r[i], float):
                    r[i] = date.fromordinal(date(1899, 12, 30).toordinal() + int(r[i]))
    else:
        wb = load_workbook(path, data_only=True, read_only=True)
        ws = wb["RFD_STMT01A"] if "RFD_STMT01A" in wb.sheetnames else wb[wb.sheetnames[0]]
        table = [list(r) for r in ws.iter_rows(values_only=True)]
        saved = None
        if "Reversals" in wb.sheetnames:
            saved = [list(r)[:4] for r in wb["Reversals"].iter_rows(min_row=2, values_only=True)]
        wb.close()
        if ws.title == "RFD_STMT01A":
            head = {"gstin": table[3][2], "from": table[4][2], "to": table[5][2],
                    "reversal": [table[i][12:16] for i in (9, 10)]}
            rows = [r[:32] for r in table[19:]]
        else:
            start = next((n + 1 for n, r in enumerate(table)
                          if r and str(r[0]).strip().lower().startswith("sr")), None)
            if start is None:
                raise ValueError("No Statement 1A heading row (starting 'Sr No') was found.")
            head, rows = {}, [r[:32] for r in table[start:]]
            if saved and len(saved) == 2:
                head["reversal"] = saved
    rows = [r for r in rows if any(v not in (None, "") for v in r[:32])]
    if not rows:
        raise ValueError("The file has no Statement 1A rows.")
    return head, rows


def validate(rows, gstin, from_p, to_p, reversal):
    """Return errors as [row, document, message]. Row 0 means the header or reversal boxes."""
    errors = []
    gstin = gstin.strip().upper()

    def bad(n, doc, msg):
        errors.append([n, doc, msg])

    if not eng.gstin_ok(gstin):
        bad(0, "", "Applicant GSTIN is missing or incorrect")
    periods = []
    for label, p in (("From", from_p), ("To", to_p)):
        if not re.fullmatch(r"(0[1-9]|1[0-2])\d{4}", p):
            bad(0, "", f"{label} period must be mmyyyy")
        else:
            periods.append((int(p[2:]), int(p[:2])))
    if len(periods) == 2 and periods[0] > periods[1]:
        bad(0, "", "To period is before From period")
    for label, line in zip(("Reversal row 10", "Reversal row 11"), reversal):
        if any(not re.fullmatch(r"-?\d{1,15}(\.\d{1,2})?", str(x).strip()) for x in line):
            bad(0, "", f"{label}: enter a number with up to 2 decimals in every box (0 if nil)")
    if not rows:
        bad(0, "", "There are no rows")
    if len(rows) > MAX_ROWS:
        bad(0, "", f"The utility takes at most {MAX_ROWS:,} rows")
    to_key = periods[-1] if periods else None

    seen_in, seen_out, same_doc, notes = {}, {}, {}, {}

    def check_date(n, doc, value, label):
        d = eng.parse_date(value) if re.fullmatch(r"\d\d-\d\d-\d{4}", value) else None
        if not d:
            bad(n, doc, f"{label} must be a real date as dd-mm-yyyy")
            return None
        d = d.date() if hasattr(d, "date") else d
        if d < date(2017, 7, 1) or d > date.today():
            bad(n, doc, f"{label} is before 01-07-2017 or in the future")
        elif to_key and (d.year, d.month) > to_key:
            bad(n, doc, f"{label} is after the To period")
        return d

    def amounts(n, doc, r, idx):
        for i in idx:
            if r[i] != "" and not re.fullmatch(r"\d{0,15}\.?\d{0,2}", r[i]):
                bad(n, doc, f"{COLS[i]}: a positive number with up to 2 decimals is needed")
                return False
            if r[i].endswith("."):
                bad(n, doc, f"{COLS[i]}: nothing follows the decimal point")
                return False
        return True

    for n, r in enumerate(rows, start=1):
        inward, outward = any(r[1:21]), any(r[21:32])
        doc = r[5] or r[23]
        if not re.fullmatch(r"\d{1,15}", r[0]) or int(r[0] or 0) == 0:
            bad(n, doc, "Sr No must be a whole number above zero")
        if not inward and not outward:
            bad(n, doc, "The row has no inward or outward details")
        if inward:
            (kind, g, name, dt, no, port, when, hsn, rate, cat, taxable, i, c, s, cs, total,
             blocked, flag, el, p2) = r[1:21]
            doc = no
            if kind not in eng.INWARD_TYPES:
                bad(n, doc, "Select a valid type of inward supply")
                continue
            if kind not in eng.OWN_GSTIN_TYPES:
                if not eng.gstin_ok(g):
                    bad(n, doc, "Supplier GSTIN is missing or incorrect")
                elif g == gstin:
                    bad(n, doc, "Supplier GSTIN cannot be the applicant's GSTIN")
            if not name or len(name) > 100 or '"' in name or "/" in name:
                bad(n, doc, "Supplier name is blank, over 100 characters, or has / or quotes")
            if dt not in eng.DOC_TYPES:
                bad(n, doc, "Select the type of document")
            elif kind in eng.GOODS_IMPORTS and dt != eng.DOC_TYPES[0]:
                bad(n, doc, "Import of goods takes Invoice/Bill of Entry only")
            if not re.fullmatch(r"[A-Z0-9/-]{1,16}", no) or re.fullmatch(r"[0/-]+", no):
                bad(n, doc, "Document no: up to 16 letters, digits, / or -, not only zeros")
            if kind in eng.GOODS_IMPORTS and not re.fullmatch(r"[A-Z0-9]{6}", port):
                bad(n, doc, "Port code of 6 characters is needed")
            d = check_date(n, doc, when, "Document date")
            if kind != eng.ISD:
                if not re.fullmatch(r"\d{4}|\d{6}|\d{8}", hsn):
                    bad(n, doc, "HSN/SAC must be 4, 6 or 8 digits")
                if not re.fullmatch(r"\d{1,2}(\.\d{1,2})?", rate):
                    bad(n, doc, "Tax rate is needed (up to 2 digits and 2 decimals)")
            if cat not in eng.CATEGORIES:
                bad(n, doc, "Select the category of inward supply")
            if taxable == "":
                bad(n, doc, "Taxable value is needed")
            if kind in eng.IGST_ONLY_TYPES:
                if i == "" or c or s:
                    bad(n, doc, "Imports and SEZ supplies take Integrated tax only")
            elif not ((i and not c and not s) or (not i and c and s)
                      or (kind == eng.ISD and i)):
                bad(n, doc, "Enter either IGST, or both CGST and SGST")
            if amounts(n, doc, r, (11, 12, 13, 14, 15)):
                parts = sum(D(x) for x in (i, c, s, cs))
                if total == "" or D(total) is None or two(D(total)) != two(parts):
                    bad(n, doc, "Total Tax must equal IGST + CGST + SGST + Cess")
                if taxable and (D(i) > D(taxable) or (c and s and D(c) + D(s) > D(taxable))):
                    bad(n, doc, "Tax is more than the taxable value")
            if blocked not in ("Yes", "No", "Partially"):
                bad(n, doc, "Select whether ITC is blocked under section 17(5)")
            if flag not in ("Yes", "No", "Partially"):
                bad(n, doc, "Select Eligible for ITC")
            elif flag != "No":
                if not re.fullmatch(r"\d{1,15}(\.\d{1,2})?", el):
                    bad(n, doc, "Eligible ITC amount is needed, up to 2 decimals")
                elif D(total) is not None and D(el) > D(total):
                    bad(n, doc, "Eligible ITC cannot exceed Total Tax")
            if kind not in NO_2B and not p2:
                bad(n, doc, "GSTR-2B period is needed")
            if p2 and p2 != "NA" and not re.fullmatch(r"(0[1-9]|1[0-2])-\d{4}", p2):
                bad(n, doc, "GSTR-2B period must be mm-yyyy or NA")
            if d:
                year = eng.fy(d)
                facts = (when, kind, name, port, p2)
                first = same_doc.setdefault(("in", g, dt, no, year), facts)
                if first != facts:
                    bad(n, doc, "Date, type, supplier name, port or 2B period differs between "
                                "lines of this document")
                key = (g, dt, no, year, hsn, rate, cat.upper())
                if key in seen_in:
                    bad(n, doc, f"Same document, HSN, rate and category as row {seen_in[key]}")
                seen_in.setdefault(key, n)
                if dt != eng.DOC_TYPES[0]:
                    if notes.setdefault(("in", g, no, year), dt) != dt:
                        bad(n, doc, "Same number used for a debit note and a credit note")
        if outward:
            ot, dt, no, when, hsn, v, rate, i, c, s, cs = r[21:32]
            doc = no
            small = ot == "B2C-Small"
            if ot not in eng.OUTWARD_TYPES:
                bad(n, doc, "Select the type of outward supply")
                continue
            if dt not in eng.DOC_TYPES:
                bad(n, doc, "Select the outward document type")
            if not re.fullmatch(r"[A-Z0-9/-]{1,16}", no) or re.fullmatch(r"[0/-]+", no):
                bad(n, doc, "Outward number: up to 16 letters, digits, / or -, not only zeros")
            d = check_date(n, doc, when, "Outward date")
            if not re.fullmatch(r"\d{4}|\d{6}|\d{8}", hsn):
                bad(n, doc, "Outward HSN/SAC must be 4, 6 or 8 digits")
            if v == "":
                bad(n, doc, "Outward taxable value is needed")
            if not re.fullmatch(r"\d{1,2}(\.\d{1,2})?", rate):
                bad(n, doc, "Outward tax rate is needed")
            if not small and not ((i and not c and not s) or (not i and c and s)):
                bad(n, doc, "Outward: enter either IGST, or both CGST and SGST")
            if amounts(n, doc, r, (26, 28, 29, 30, 31)) and v:
                if D(i) > D(v) or (c and s and D(c) + D(s) > D(v)):
                    bad(n, doc, "Outward tax is more than the taxable value")
            if d:
                year = eng.fy(d)
                if same_doc.setdefault(("out", dt, no, year), (when, ot)) != (when, ot):
                    bad(n, doc, "Date or type differs between lines of this outward document")
                key = (dt, no, year, hsn, rate)
                if key in seen_out:
                    bad(n, doc, f"Same outward document, HSN and rate as row {seen_out[key]}")
                seen_out.setdefault(key, n)
                if dt != eng.DOC_TYPES[0]:
                    if notes.setdefault(("out", no, year), dt) != dt:
                        bad(n, doc, "Same number used for a debit note and a credit note")
    return errors


def num(text):
    """A JSON number as the utility writes it: no trailing zeros."""
    d = D(text)
    return int(d) if d == d.to_integral_value() else float(d)


def build_json(rows, gstin, from_p, to_p, reversal):
    """Group lines into documents exactly as the utility does."""
    def rev(line):
        return {k: f"{two(D(x)):.2f}" for k, x in
                zip(("tolIGST", "tolCGST", "tolSGST", "tolCess"), line)}

    inward, outward = {}, {}
    for r in rows:
        if r[1]:
            key = (r[2].upper(), r[4].upper(), r[5].upper(), r[7])
            doc = inward.get(key)
            if not doc:
                doc = inward[key] = {"sno": "", "istype": r[1], "stin": r[2], "supNm": r[3],
                                     "idtype": r[4], "inum": r[5]}
                if r[6]:
                    doc["portcd"] = r[6]
                doc["idt"] = r[7]
                if r[1] not in NO_2B:
                    doc["rtnprd2B"] = r[20]
                doc["hsn"] = []
            line = {} if r[1] == eng.ISD else {"hnum": r[8], "txRt": num(r[9])}
            line.update(txVal=num(r[11]), iamt=num(r[12]), camt=num(r[13]), samt=num(r[14]),
                        cess=num(r[15]), ttaxpd=num(r[16]), catgry=r[10], itcavl=r[17],
                        itcelg=r[18], itcamt=num(r[19]))
            doc["hsn"].append(line)
        if r[21]:
            key = (r[22].upper(), r[23].upper(), r[24])
            doc = outward.get(key)
            if not doc:
                doc = outward[key] = {"sno": "", "ostype": r[21], "odtype": r[22], "oinum": r[23],
                                      "oidt": r[24], "ohsn": []}
            doc["ohsn"].append({"hnum": r[25], "txRt": num(r[27]), "txVal": num(r[26]),
                                "iamt": num(r[28]), "samt": num(r[30]), "camt": num(r[29]),
                                "cess": num(r[31])})
    docs = list(inward.values()) + list(outward.values())
    for n, doc in enumerate(docs, start=1):
        doc["sno"] = str(n)
    return {"gstin": gstin.strip().upper(), "fromFp": from_p, "toFp": to_p, "refundRsn": "INVITC",
            "version": VERSION, "rvslData": {"rvslCGST": rev(reversal[0]),
                                             "rvslOthr": rev(reversal[1])},
            "stmt01A": docs}


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)


def compare(ours, theirs_path):
    """Differences between our JSON and one made by the offline utility (order ignored)."""
    with open(theirs_path, encoding="utf-8-sig", errors="replace") as f:
        try:
            theirs = json.load(f)
        except ValueError as e:
            raise ValueError(f"That file is not readable JSON. ({e})")

    def flat(doc):
        out = {}
        for k in ("gstin", "fromFp", "toFp", "version"):
            out["Header " + k] = str(doc.get(k))
        for name, line in doc.get("rvslData", {}).items():
            for k, v in line.items():
                out[f"Reversal {name} {k}"] = str(D(v))
        for d in doc.get("stmt01A", []):
            inward = "istype" in d
            ident = " ".join(str(d.get(k, "")).upper() for k in
                             (("stin", "idtype", "inum", "idt") if inward
                              else ("odtype", "oinum", "oidt")))
            for k, v in d.items():
                if k not in ("sno", "hsn", "ohsn"):
                    out[f"{ident}: {k}"] = str(v).upper()
            for line in d.get("hsn" if inward else "ohsn", []):
                tag = f"{ident} [{line.get('hnum', '')} {line.get('txRt', '')} {line.get('catgry', '')}]"
                for k, v in line.items():
                    out[f"{tag}: {k}"] = str(v).upper() if isinstance(v, str) else str(two(D(v)))
        return out

    a, b = flat(ours), flat(theirs)
    return [[k, a.get(k, "(not present)"), b.get(k, "(not present)")]
            for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


def reversals(result):
    """Rows 10 and 11 of the utility (IGST, CGST, SGST, Cess) from the app's working."""
    cess = Decimal(0)
    for r in result["rows"]:
        total, el, c = D(r[16]), D(r[19]), D(r[15])
        if r[1] and total:
            cess += (-1 if r[4] == "Credit Note" else 1) * c * (total - el) / total
    return [[f"{result['rev38'][h]:.2f}" for h in eng.HEADS] + [f"{two(cess):.2f}"],
            [f"{result['rev_other'][h]:.2f}" for h in eng.HEADS] + ["0.00"]]


def reversals_from_rows(rows, rev38, other):
    """For a file without rows 10 and 11: ineligible tax in the rows plus the typed reversals."""
    out = [D(x) or Decimal(0) for x in rev38] + [Decimal(0)]
    for r in rows:
        total, el = D(r[16]), D(r[19])
        if r[1] and total and el is not None:
            sign = -1 if r[4] == "Credit Note" else 1
            for k, i in enumerate((12, 13, 14, 15)):
                out[k] += sign * (D(r[i]) or 0) * (total - el) / total
    return [[f"{two(x):.2f}" for x in out], [f"{two(D(x) or Decimal(0)):.2f}" for x in other] + ["0.00"]]
