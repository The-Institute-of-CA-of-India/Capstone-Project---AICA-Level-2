"""GST Purchase Reconciliation engine (Tally Prime vs GSTR-8A / Table 8A).

A faithful Python port of the proven browser tool's `recon-engine.js` - same header
recognition, same Tally ledger-wise taxable value, same matching levels L1-L6, same
statuses, same paise arithmetic and Excel-style rounding - so both tools give the
same result on the same files. Differential tests compare this module with the
original JavaScript engine.

All money values are integer PAISE. Dates are dicts {y, m, d, day} (day = days since 1970-01-01).
"""
from __future__ import annotations

import math
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Context, Decimal

from rapidfuzz.distance import Levenshtein

# ---------------------------------------------------------------------------
# 1. FIELD DEFINITIONS & HEADER RECOGNITION
# ---------------------------------------------------------------------------
FIELDS = [
    {"key": "gstin", "label": "GSTIN of Supplier", "required": True},
    {"key": "name", "label": "Supplier Name", "required": False},
    {"key": "invoice", "label": "Invoice Number", "required": True},
    {"key": "date", "label": "Invoice Date", "required": False, "recommended": True},
    {"key": "taxable", "label": "Taxable Value", "required": True},
    {"key": "igst", "label": "IGST", "required": False, "recommended": True},
    {"key": "cgst", "label": "CGST", "required": False, "recommended": True},
    {"key": "sgst", "label": "SGST / UTGST", "required": False, "recommended": True},
    {"key": "gross", "label": "Invoice Value / Gross Total", "required": False, "check": True},
    {"key": "roundoff", "label": "Round Off", "required": False, "check": True},
    {"key": "tds", "label": "TDS deducted", "required": False, "check": True},
    {"key": "rcm", "label": "Reverse charge (Y/N)", "required": False, "rcmGroup": True},
    {"key": "rcmTax", "label": "RCM tax ledger column(s)", "required": False, "rcmGroup": True},
]
FIELD_LABEL = {f["key"]: f["label"] for f in FIELDS}
MULTI_FIELDS = ["taxable", "igst", "cgst", "sgst", "roundoff", "tds", "rcmTax"]
AMOUNT_FIELDS = ["taxable", "igst", "cgst", "sgst"]
CHECK_FIELDS = ["gross", "roundoff", "tds"]
AMOUNT_LABEL = {"taxable": "Taxable Value", "igst": "IGST", "cgst": "CGST", "sgst": "SGST"}

_NEG_TAX = ["actualitc", "considered", "itcamount", "reduction", "declared", "ims", "reduced", "rcm", "reverse"]
HEADER_RULES = {
    "gstin": {"pos": [("gstinofsupplier", 100), ("suppliergstin", 100), ("gstinofthesupplier", 100), ("partygstin", 95),
                      ("gstinuin", 90), ("gstinno", 85), ("gstin", 80), ("gstnumber", 70), ("gstno", 70)],
              "neg": ["ecommerce", "operator", "recipient", "company", "own", "status"]},
    "name": {"pos": [("tradelegalname", 100), ("nameofsupplier", 100), ("suppliername", 100), ("nameofthesupplier", 100),
                     ("legalname", 90), ("tradename", 90), ("partyname", 90), ("partyaccountname", 90), ("particulars", 70),
                     ("ledgername", 60), ("name", 40)],
             "neg": ["gstin", "operator", "ecommerce", "state"]},
    "invoice": {"pos": [("supplierinvoiceno", 100), ("supplierinvoicenumber", 100), ("supplierbillno", 95), ("invoicenumber", 95),
                        ("invoiceno", 95), ("billno", 85), ("billnumber", 85), ("documentnumber", 80), ("documentno", 80),
                        ("docno", 75), ("referenceno", 60), ("refno", 60), ("vouchernumber", 45), ("voucherno", 45), ("invoice", 40)],
                "neg": ["date", "value", "type", "amount", "period"]},
    "date": {"pos": [("supplierinvoicedate", 100), ("supplierbilldate", 95), ("invoicedate", 95), ("billdate", 85),
                     ("documentdate", 80), ("docdate", 75), ("referencedate", 60), ("date", 40)],
             "neg": ["filing", "period", "cancellation", "amendment", "due", "return", "gstr"]},
    "taxable": {"pos": [("taxablevalue", 100), ("taxableamount", 95), ("assessablevalue", 90), ("taxable", 80)],
                "neg": ["nontaxable", "exempt", "nil"] + _NEG_TAX, "negWords": ["rate"]},
    "igst": {"pos": [("integratedtax", 100), ("inputigst", 98), ("igstamount", 98), ("igst", 95), ("integrated", 70)],
             "neg": ["percent", "cess"] + _NEG_TAX, "negWords": ["rate"]},
    "cgst": {"pos": [("centraltax", 100), ("inputcgst", 98), ("cgstamount", 98), ("cgst", 95), ("central", 70)],
             "neg": ["percent", "cess"] + _NEG_TAX, "negWords": ["rate"]},
    "sgst": {"pos": [("stateuttax", 100), ("statetax", 100), ("sgstutgst", 100), ("inputsgst", 98), ("sgstamount", 98),
                     ("sgst", 95), ("utgst", 90), ("utilitytax", 0)],
             "neg": ["percent", "cess", "placeofsupply"] + _NEG_TAX, "negWords": ["rate"]},
    "gross": {"pos": [("grosstotal", 100), ("invoicevalue", 95), ("totalinvoicevalue", 95), ("billamount", 80),
                      ("invoiceamount", 80), ("gross", 70)],
              "neg": ["note", "document", "taxable"]},
    "roundoff": {"pos": [("roundoff", 100), ("rounding", 90), ("roundedoff", 100)], "neg": []},
    "tds": {"pos": [("tdsfor", 100), ("tdson", 100), ("tds", 90)], "neg": ["tdsrate", "receivable"]},
    "rcm": {"pos": [("supplyattractreversecharge", 100), ("attractreversecharge", 100), ("reversecharge", 95),
                    ("rcmapplicable", 90), ("rcmyn", 90)],
            "neg": ["tax", "payable", "amount", "igst", "cgst", "sgst"]},
    "rcmTax": {"pos": [("rcm", 90), ("reversecharge", 90)], "neg": ["attract", "applicable", "yn"]},
}


def js_str(v) -> str:
    """JavaScript String(v) for the value types read from Excel."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Infinity" if v > 0 else "-Infinity"
        if v.is_integer() and abs(v) < 1e21:
            return str(int(v))
        r = repr(v)
        if "e" in r:  # JS: 1e-7 / 1.5e+21
            mant, exp = r.split("e")
            exp_i = int(exp)
            return f"{mant}e{'+' if exp_i > 0 else '-'}{abs(exp_i)}"
        return r
    return str(v)


def header_token(s) -> str:
    return re.sub(r"[^a-z0-9]", "", js_str(s).lower())


def score_header(field: str, text) -> int:
    t = header_token(text)
    if not t:
        return 0
    rule = HEADER_RULES[field]
    for n in rule["neg"]:
        if n in t:
            return 0
    words = re.split(r"[^a-z0-9%]+", js_str(text).lower())
    for w in rule.get("negWords", []):
        if w in words:
            return 0
    if "%" in words and field != "taxable":
        return 0
    best = 0
    for p, s in rule["pos"]:
        if p in t and s > best:
            best = s
    return best


def cell_text(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", js_str(v)).strip()


def fill_merges(aoa: list[list], merges) -> list[list]:
    """merges: iterable of (r1, c1, r2, c2) 0-based inclusive."""
    for (sr, sc, er, ec) in merges or []:
        if er - sr > 5:
            continue
        row = aoa[sr] if sr < len(aoa) else []
        v = row[sc] if sc < len(row) else None
        if v is None or v == "":
            continue
        for r in range(sr, er + 1):
            while r >= len(aoa):
                aoa.append([])
            for c in range(sc, ec + 1):
                while c >= len(aoa[r]):
                    aoa[r].append("")
                if aoa[r][c] is None or aoa[r][c] == "":
                    aoa[r][c] = v
    return aoa


def _cell(row, c):
    return row[c] if c < len(row) else None


def build_headers(aoa, hdr_idx: int) -> list[str]:
    seg = aoa[max(0, hdr_idx - 2): hdr_idx + 6]
    width = max([0] + [len(r) if r else 0 for r in seg])
    above = (aoa[hdr_idx - 1] if hdr_idx - 1 < len(aoa) else []) if hdr_idx > 0 else []
    above = above or []
    group_row = len({cell_text(x) for x in above if cell_text(x)}) >= 3
    hdr = aoa[hdr_idx] if hdr_idx < len(aoa) else []
    out = []
    for c in range(width):
        child = cell_text(_cell(hdr or [], c))
        parent = cell_text(_cell(above, c)) if hdr_idx > 0 else ""
        label = child
        if child and group_row and parent and parent != child:
            label = parent + " › " + child
        if not label and parent:
            label = parent
        if not label and hdr_idx > 1:
            label = cell_text(_cell(aoa[hdr_idx - 2] or [], c))
        out.append(label)
    return out


def score_header_row(labels) -> dict:
    total = fields = 0
    for f in FIELDS:
        if f.get("check") or f.get("rcmGroup"):
            continue
        best = 0
        for lab in labels:
            best = max(best, score_header(f["key"], lab))
        if best > 0:
            total += best
            fields += 1
    return {"total": total, "fields": fields}


def detect_header_row(aoa) -> dict:
    best_idx, best = 0, {"total": -1, "fields": 0}
    for i in range(min(len(aoa), 40)):
        row = aoa[i] or []
        if not any(cell_text(v) for v in row):
            continue
        sc = score_header_row(build_headers(aoa, i))
        if sc["fields"] > best["fields"] or (sc["fields"] == best["fields"] and sc["total"] > best["total"]):
            best, best_idx = sc, i
    return {"index": best_idx, "score": best["total"], "fields": best["fields"]}


NOT_TAXABLE_TOKENS = ["gross", "grandtotal", "roundoff", "rounding", "tds", "tcs", "cess", "igst", "cgst", "sgst", "utgst",
                      "integratedtax", "centraltax", "stateut", "statetax", "narration", "voucher", "gstin", "invoice",
                      "particular", "discount", "quantity", "closingbal", "openingbal", "rcm", "reverse"]
NOT_TAXABLE_WORDS = ["total", "rate", "date", "qty", "pan", "place", "state", "address", "balance", "value", "amount", "type",
                     "no", "number", "ref", "reference", "order", "godown", "bill", "party", "serial", "sl", "gst", "uin"]


def not_taxable_heading(label) -> bool:
    t = header_token(label)
    if any(x in t for x in NOT_TAXABLE_TOKENS):
        return True
    words = re.split(r"[^a-z0-9]+", js_str(label).lower())
    return any(w in NOT_TAXABLE_WORDS for w in words)


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def column_profile(aoa, hdr_idx, c) -> dict:
    nums = nonzero = text = 0
    for i in range(hdr_idx + 1, len(aoa)):
        v = _cell(aoa[i] or [], c)
        if v is None or v == "":
            continue
        if _is_num(v):
            nums += 1
            if v != 0:
                nonzero += 1
            continue
        p = parse_amount(v)
        if not p["invalid"] and not p["blank"]:
            nums += 1
            if p["v"]:
                nonzero += 1
        elif not p["blank"]:
            text += 1
    return {"nums": nums, "nonzero": nonzero, "text": text}


def cols_of(v) -> list[int]:
    if isinstance(v, list):
        return v
    return [v] if v is not None and v >= 0 else []


def _is_portal_duplicate(labels, c) -> bool:
    def leaf(lab):
        return header_token(js_str(lab).split("›")[-1])
    for i in range(c):
        if leaf(labels[i]) == leaf(labels[c]) and \
                score_header("igst", labels[i]) + score_header("cgst", labels[i]) + score_header("sgst", labels[i]) > 0:
            return True
    return False


def auto_map(labels, aoa=None, hdr_idx=0) -> dict:
    scores = {f["key"]: [score_header(f["key"], lab) for lab in labels] for f in FIELDS}
    m: dict = {}
    used: set = set()
    cand = []
    for k in ["gstin", "invoice", "date", "name", "gross"]:
        for c, s in enumerate(scores[k]):
            if s > 0:
                cand.append((k, c, s))
    cand.sort(key=lambda x: (-x[2], x[1]))
    for k, c, s in cand:
        if k in m or c in used:
            continue
        m[k] = c
        used.add(c)
    # a2) reverse-charge flag: a Y/N text column
    bc, bsc = -1, 0
    for c, sc in enumerate(scores["rcm"]):
        if sc > bsc and c not in used:
            p = column_profile(aoa, hdr_idx, c) if aoa is not None else {"nums": 0}
            if not p["nums"]:
                bsc, bc = sc, c
    if bc >= 0:
        m["rcm"] = bc
        used.add(bc)
    # a3) RCM tax ledger columns
    cols = [c for c, sc in enumerate(scores["rcmTax"])
            if sc > 0 and c not in used and aoa is not None and column_profile(aoa, hdr_idx, c)["nonzero"] > 0]
    if cols:
        m["rcmTax"] = cols[0] if len(cols) == 1 else cols
        used.update(cols)
    # b) tax heads, round-off, TDS
    for k in ["igst", "cgst", "sgst", "roundoff", "tds"]:
        strong, weak = [], []
        for c, s in enumerate(scores[k]):
            if c in used:
                continue
            if s >= 90:
                strong.append(c)
            elif s > 0:
                weak.append((s, c))
        weak.sort(key=lambda x: (-x[0], x[1]))
        if strong:
            cs = strong if (k in ("roundoff", "tds") or aoa is None) else \
                [c for c in strong if not _is_portal_duplicate(labels, c)]
        else:
            cs = [weak[0][1]] if weak else []
        if cs:
            m[k] = cs[0] if len(cs) == 1 else cs
            used.update(cs)
    # c) taxable value
    best, bs = -1, 0
    for c, s in enumerate(scores["taxable"]):
        if c not in used and s > bs:
            bs, best = s, c
    m["ledgerMode"] = False
    if best >= 0 and bs >= 80:
        m["taxable"] = best
        used.add(best)
    elif aoa is not None:
        cols = []
        for c, lab in enumerate(labels):
            if c in used or not lab:
                continue
            if not_taxable_heading(lab):
                continue
            p = column_profile(aoa, hdr_idx, c)
            if p["nonzero"] > 0 and p["text"] == 0:
                cols.append(c)
        if cols:
            m["taxable"] = cols[0] if len(cols) == 1 else cols
            m["ledgerMode"] = True
            used.update(cols)
        elif best >= 0:
            m["taxable"] = best
            used.add(best)
    elif best >= 0:
        m["taxable"] = best
        used.add(best)
    for f in FIELDS:
        if f["key"] not in m:
            m[f["key"]] = -1
    return m


# ---------------------------------------------------------------------------
# 2. VALUE PARSERS
# ---------------------------------------------------------------------------
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
GSTIN_RE_LOOSE = re.compile(r"^[0-9]{2}[A-Z0-9]{10}[0-9A-Z]{3}$")
GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_char(first14: str):
    total = 0
    for i in range(14):
        v = GSTIN_CHARS.find(first14[i])
        if v < 0:
            return None
        p = v * (1 if i % 2 == 0 else 2)
        total += p // 36 + p % 36
    return GSTIN_CHARS[(36 - total % 36) % 36]


def validate_gstin(g: str) -> str:
    if not g:
        return "BLANK"
    if len(g) != 15:
        return "INVALID_FORMAT"
    if not GSTIN_RE.match(g):
        return "VALID_SPECIAL" if GSTIN_RE_LOOSE.match(g) else "INVALID_FORMAT"
    st = int(g[:2])
    if not (1 <= st <= 38) and st not in (97, 99):
        return "INVALID_FORMAT"
    return "VALID" if gstin_check_char(g[:14]) == g[14] else "INVALID_CHECKSUM"


_CTX15 = Context(prec=15, rounding=ROUND_HALF_UP)
_SIX = Decimal("0.000001")


def number_to_paise(n):
    """JS: Number(Math.abs(n).toPrecision(15)).toFixed(6) -> paise, half-up on the 3rd decimal."""
    if n is None or not math.isfinite(n):
        return None
    neg = n < 0
    x15 = float(_CTX15.plus(Decimal(abs(float(n)))))
    s = str(Decimal(x15).quantize(_SIX, rounding=ROUND_HALF_UP))
    ip, fp = s.split(".")
    p = int(ip) * 100 + int(fp[:2])
    if ord(fp[2]) >= 53:
        p += 1
    return -p if neg else p


_AMT_OK = re.compile(r"^[0-9]*\.?[0-9]+$|^[0-9]+\.$")


def parse_amount(raw, absolute: bool = False) -> dict:
    if raw is None or raw == "":
        return {"v": 0, "blank": True, "invalid": False}
    if _is_num(raw):
        p = number_to_paise(float(raw))
        if p is None:
            return {"v": 0, "blank": False, "invalid": True}
        return {"v": abs(p) if absolute else p, "blank": False, "invalid": False}
    if isinstance(raw, bool):
        return {"v": 0, "blank": False, "invalid": True}
    s = js_str(raw).strip()
    if s == "" or re.fullmatch(r"[-–—]+", s) or re.fullmatch(r"(?i)nil", s):
        return {"v": 0, "blank": True, "invalid": False}
    neg = False
    if re.fullmatch(r"\(.*\)", s):
        neg, s = True, s[1:-1]
    s = re.sub(r"(?i)₹|rs\.?|inr", "", s)
    s = re.sub(r"/-\s*$", "", s)
    drcr = re.search(r"(?i)\s*(dr|cr)\.?\s*$", s)
    if drcr:
        s = s[:drcr.start()]
    s = re.sub(r"[,\s]", "", s)
    if s.startswith("-"):
        neg, s = not neg, s[1:]
    if s.endswith("-"):
        neg, s = not neg, s[:-1]
    if not _AMT_OK.search(s):
        return {"v": 0, "blank": False, "invalid": True}
    p = number_to_paise(float(s))
    if p is None:
        return {"v": 0, "blank": False, "invalid": True}
    if neg:
        p = -p
    return {"v": abs(p) if absolute else p, "blank": False, "invalid": False}


MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
          "oct": 10, "nov": 11, "dec": 12}
_EPOCH = date(1970, 1, 1)


def mk_date(y, m, d):
    y, m, d = int(y), int(m), int(d)
    if y < 100:
        y += 2000
    if not (1990 <= y <= 2100 and 1 <= m <= 12 and d >= 1):
        return None
    dim = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    if d > dim:
        return None
    return {"y": y, "m": m, "d": d, "day": (date(y, m, d) - _EPOCH).days}


def excel_serial_to_date(n):
    if not (0 < n < 2958466):
        return None
    dt = _EPOCH + timedelta(days=math.floor(n) - 25569)
    return mk_date(dt.year, dt.month, dt.day)


_D1 = re.compile(r"^([0-9]{4})[-/.]([0-9]{1,2})[-/.]([0-9]{1,2})(?:[ T].*)?$")
_D2 = re.compile(r"^([0-9]{1,2})[-/. ]([0-9]{1,2})[-/. ]([0-9]{2}|[0-9]{4})(?: .*)?$")
_D3 = re.compile(r"^([0-9]{1,2})[-/ .]?([A-Za-z]{3,9})[-/ .,]*([0-9]{2}|[0-9]{4})$")
_D4 = re.compile(r"^([A-Za-z]{3,9})[ -]([0-9]{1,2}),?[ -]([0-9]{2}|[0-9]{4})$")
_D5 = re.compile(r"^[0-9]{5}(\.[0-9]+)?$")


def parse_date(raw) -> dict:
    if raw is None or raw == "":
        return {"v": None, "blank": True, "invalid": False}
    if _is_num(raw):
        v = excel_serial_to_date(float(raw))
        return {"v": v, "blank": False, "invalid": not v}
    s = re.sub(r"\s+", " ", js_str(raw).strip())
    if not s:
        return {"v": None, "blank": True, "invalid": False}
    v = None
    m = _D1.match(s)
    if m:
        v = mk_date(m[1], m[2], m[3])
    elif (m := _D2.match(s)):
        v = mk_date(m[3], m[2], m[1])
    elif (m := _D3.match(s)):
        mo = MONTHS.get(m[2].lower()[:4]) or MONTHS.get(m[2].lower()[:3])
        if mo:
            v = mk_date(m[3], mo, m[1])
    elif (m := _D4.match(s)):
        mo = MONTHS.get(m[1].lower()[:3])
        if mo:
            v = mk_date(m[3], mo, m[2])
    elif _D5.match(s):
        v = excel_serial_to_date(float(s))
    return {"v": v, "blank": False, "invalid": not v}


def fmt_date(d) -> str:
    if not d:
        return ""
    return f"{d['d']:02d}-{d['m']:02d}-{d['y']}"


def fmt_money(p) -> str:
    if p is None:
        return ""
    neg = p < 0
    p = abs(p)
    r, ps = p // 100, f"{p % 100:02d}"
    s = str(r)
    if len(s) > 3:
        last3, rest = s[-3:], s[:-3]
        rest = re.sub(r"\B(?=(\d{2})+(?!\d))", ",", rest)
        s = rest + "," + last3
    return ("-" if neg else "") + s + "." + ps


def invoice_text(raw) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bool):
        return js_str(raw)
    if _is_num(raw):
        if isinstance(raw, int) or float(raw).is_integer():
            return js_str(raw)
        return js_str(float(_CTX15.plus(Decimal(float(raw)))))
    return re.sub(r"[  -​]", " ", js_str(raw)).strip()


# ---------------------------------------------------------------------------
# 3. RECORD IMPORT & VALIDATION
# ---------------------------------------------------------------------------
ISSUE_TEXT = {
    "GSTIN_BLANK": "GSTIN is blank – record cannot be auto-matched",
    "INVALID_FORMAT": "GSTIN format is invalid",
    "INVALID_CHECKSUM": "GSTIN check digit is invalid",
    "INV_BLANK": "Invoice number is blank – record cannot be auto-matched",
    "DATE_BLANK": "Invoice date is blank",
    "DATE_INVALID": "Invoice date could not be read",
    "AMOUNT_INVALID": "Amount is not a valid number (treated as 0)",
    "DUPLICATE": "Duplicate invoice in the same file",
    "NO_GST": "No taxable value and no GST (e.g. TDS-only or adjustment voucher) – not expected in GSTR-8A",
    "GROSS_MISMATCH": "Taxable value + GST does not agree with the invoice value / gross total – check that every "
                      "ledger column is mapped",
}
_TOTAL_RE = re.compile(r"(?i)(^|\s)(grand\s*)?(sub\s*)?total\b")


def parse_records(aoa, hdr_idx: int, m: dict, src: str, opts: dict | None = None) -> dict:
    opts = opts or {}
    labels = opts.get("labels") or []
    id_prefix = opts.get("idPrefix", "")
    records, excluded = [], []
    for i in range(hdr_idx + 1, len(aoa)):
        row = aoa[i] or []
        if not any(cell_text(v) != "" for v in row):
            continue

        def get(k):
            cs = cols_of(m.get(k, -1))
            return _cell(row, cs[0]) if cs else ""
        gstin = re.sub(r"\s", "", cell_text(get("gstin")).upper())
        inv = invoice_text(get("invoice"))
        name = cell_text(get("name"))
        row_text = " ".join(cell_text(v) for v in row)
        if not gstin and not inv and _TOTAL_RE.search(row_text):
            excluded.append({"src": src, "row": i + 1, "reason": "Total / summary line (no GSTIN and no invoice number)",
                             "text": row_text[:160]})
            continue
        r = {"id": src + id_prefix + str(i + 1), "src": src, "row": i + 1, "file": opts.get("file", ""),
             "gstin": gstin, "name": name, "inv": inv, "issues": []}
        r["gstinStatus"] = validate_gstin(gstin)
        if r["gstinStatus"] == "BLANK":
            r["issues"].append({"code": "GSTIN_BLANK"})
        elif r["gstinStatus"] in ("INVALID_FORMAT", "INVALID_CHECKSUM"):
            r["issues"].append({"code": r["gstinStatus"], "detail": gstin})
        if not inv:
            r["issues"].append({"code": "INV_BLANK"})
        d_raw = get("date")
        pdt = parse_date(d_raw)
        r["date"], r["dateRaw"] = pdt["v"], cell_text(d_raw)
        if not isinstance(m.get("date"), list) and m.get("date", -1) >= 0:
            if pdt["blank"]:
                r["issues"].append({"code": "DATE_BLANK"})
            elif pdt["invalid"]:
                r["issues"].append({"code": "DATE_INVALID", "detail": r["dateRaw"]})
        r["rcm"] = bool(re.fullmatch(r"(?i)\s*(y|yes)\s*", cell_text(get("rcm"))))
        for k in AMOUNT_FIELDS + CHECK_FIELDS + ["rcmTax"]:
            v = 0
            for c in cols_of(m.get(k, -1)):
                pa = parse_amount(_cell(row, c), bool(opts.get("absAmounts")))
                v += pa["v"]
                if pa["invalid"] and k in AMOUNT_FIELDS:
                    lab = cell_text(labels[c] if c < len(labels) else "")
                    r["issues"].append({"code": "AMOUNT_INVALID",
                                        "detail": f'{AMOUNT_LABEL[k]} – column "{lab}": "{cell_text(_cell(row, c))}"'})
            r[k] = v
        tax = r["igst"] + r["cgst"] + r["sgst"]
        if r["taxable"] == 0 and tax == 0:
            r["issues"].append({"code": "NO_GST"})
        elif src == "T" and cols_of(m.get("gross", -1)) and r["gross"]:
            diff = r["gross"] - (r["taxable"] + tax - abs(r["tds"]))
            if abs(diff) > abs(r["roundoff"]) + 100:
                r["issues"].append({"code": "GROSS_MISMATCH", "detail":
                                    f"Invoice value ₹{fmt_money(r['gross'])} vs taxable + tax"
                                    f"{' − TDS' if r['tds'] else ''} ₹{fmt_money(r['taxable'] + tax - abs(r['tds']))} "
                                    f"(difference ₹{fmt_money(diff)})"})
        records.append(r)
    return {"records": records, "excluded": excluded}


# ---------------------------------------------------------------------------
# 4. INVOICE NUMBER NORMALISATION
# ---------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "separators": " -/\\._,#:;'\"()[]",
    "ignoreCase": True,
    "stripLeadingZeros": True,
    "stripFY": True,
    "enableL3": True,
    "enableL4": True,
    "enableL5": True,
    "enableL6": True,
    "rcmSeparate": True,
    "fuzzyThreshold": 80,
    "tol": {"taxable": 100, "igst": 100, "cgst": 100, "sgst": 100},
    "dateTolDays": 0,
    "validationWindowDays": 7,
    "absAmounts": False,
}


def full_settings(s: dict | None) -> dict:
    out = dict(DEFAULT_SETTINGS)
    out.update(s or {})
    out["tol"] = {**DEFAULT_SETTINGS["tol"], **((s or {}).get("tol") or {})}
    return out


def _strip_zeros(run: str) -> str:
    s = run.lstrip("0")
    return s if s else "0"


def norm_key(inv: str, S: dict) -> str:
    if not inv:
        return ""
    s = inv.upper() if S["ignoreCase"] else inv
    seps = S.get("separators") or ""
    tokens = re.split("[" + "".join(re.escape(ch) for ch in seps) + "]+", s) if seps else [s]
    out = ""
    for tok in tokens:
        if not tok:
            continue
        t = re.sub(r"[0-9]+", lambda mm: _strip_zeros(mm.group(0)), tok) if S["stripLeadingZeros"] else tok
        if out and re.search(r"[0-9]$", out) and re.match(r"[0-9]", t):
            out += "|"
        out += t
    return out


_FY0 = re.compile(r"(?:F\.?Y\.?\s*)?(20[0-9]{2})\s*[-/]\s*(20[0-9]{2}|[0-9]{2})")
_FY1 = re.compile(r"(20[0-9]{2})([0-9]{2})$")
_FY2 = re.compile(r"(?<![0-9])([0-9]{2})\s*[-/]\s*([0-9]{2})(?![0-9])")


def remove_fy(s: str) -> str:
    def rep(mm):
        y1 = int(mm.group(1))
        b = mm.group(2)
        y2 = 2000 + int(b) if len(b) == 2 else int(b)
        return " " if y2 == y1 + 1 else mm.group(0)
    out = _FY0.sub(rep, s)
    mm = _FY1.search(out)
    if mm and 2000 + int(mm.group(2)) == int(mm.group(1)) + 1:
        out = out[:mm.start()]
    cut, pos = [], 0
    while True:
        mm = _FY2.search(out, pos)
        if not mm:
            break
        a, b = int(mm.group(1)), int(mm.group(2))
        if b == a + 1 and 15 <= a <= 60:
            cut.append((mm.start(), mm.end()))
            pos = mm.end() if mm.end() > mm.start() else mm.start() + 1
        else:
            pos = mm.start() + 1
    for st, en in reversed(cut):
        out = out[:st] + " " + out[en:]
    return re.sub(r"(?i)F\.?Y\.?\s*$", "", out)


def _numeric_keys_of(s: str) -> list[str]:
    runs = re.findall(r"[0-9]+", s)
    if not runs:
        return []
    a = _strip_zeros("".join(runs))
    b = "".join(_strip_zeros(r) for r in runs)
    return [a] if a == b else [a, b]


def _plain_number_parts(s: str) -> str:
    return "/".join(t for t in re.split(r"(?i)[^A-Z0-9]+", s) if re.fullmatch(r"[0-9]+", t))


def numeric_keys(inv: str, S: dict) -> list[str]:
    if not inv:
        return []
    out: list[str] = []

    def add(k):
        if k not in out:
            out.append(k)
    for k in _numeric_keys_of(inv):
        add(k)
    no_fy = remove_fy(inv.upper()) if S["stripFY"] else inv.upper()
    if S["stripFY"]:
        for k in _numeric_keys_of(no_fy):
            add(k)
    if re.search(r"(?i)[A-Z][0-9]|[0-9][A-Z]", no_fy):
        plain = _plain_number_parts(no_fy)
        if plain:
            for k in _numeric_keys_of(plain):
                add(k)
    return [k for k in out if k != "0"]


def alpha_key(inv: str, S: dict) -> str:
    s = remove_fy(inv.upper()) if S["stripFY"] else inv.upper()
    return re.sub(r"[^A-Z]", "", s)


def exact_key(inv: str) -> str:
    return re.sub(r"\s+", " ", inv).strip()


def js_round(x: float) -> int:
    return math.floor(x + 0.5)


def similarity(a: str, b: str) -> int:
    a, b = (a or "").replace("|", ""), (b or "").replace("|", "")
    if not a or not b:
        return 0
    return js_round((1 - Levenshtein.distance(a, b) / max(len(a), len(b))) * 100)


def prepare_keys(recs, S):
    for r in recs:
        r["kExact"] = exact_key(r["inv"])
        r["kNorm"] = norm_key(r["inv"], S)
        r["kNum"] = numeric_keys(r["inv"], S)
        r["kAlpha"] = alpha_key(r["inv"], S)
        r["totalTax"] = r["igst"] + r["cgst"] + r["sgst"]
        r["eligible"] = bool(r["gstin"] and r["inv"])


def mark_duplicates(recs) -> list[dict]:
    groups: dict = {}
    for r in recs:
        r["dup"] = None
        if not r["gstin"] or not r["kNorm"]:
            continue
        groups.setdefault(r["gstin"] + "\u0000" + r["kNorm"], []).append(r)
    out, gid = [], 0
    for members in groups.values():
        if len(members) < 2:
            continue
        gid += 1
        same = all(all(mm[f] == members[0][f] for f in AMOUNT_FIELDS) for mm in members)
        info = {"group": ("TD" if members[0]["src"] == "T" else "GD") + str(gid), "count": len(members),
                "sameAmounts": same, "members": [mm["id"] for mm in members]}
        for mm in members:
            mm["dup"] = info
        out.append(info)
    return out


# ---------------------------------------------------------------------------
# 5. MATCHING
# ---------------------------------------------------------------------------
def _within(a, b, tol):
    return abs(a - b) <= tol


def _dates_within(t, g, days):
    if not t["date"] or not g["date"]:
        return True
    return abs(t["date"]["day"] - g["date"]["day"]) <= days


def _is_rcm_pair(t, g, S):
    return S["rcmSeparate"] and (g["rcm"] or t["rcm"])


def _financial_ok(t, g, S):
    tot_tol = S["tol"]["igst"] + S["tol"]["cgst"] + S["tol"]["sgst"]
    tax_ok = _is_rcm_pair(t, g, S) or _within(t["totalTax"], g["totalTax"], tot_tol)
    return _within(t["taxable"], g["taxable"], S["tol"]["taxable"]) and tax_ok and \
        _dates_within(t, g, S["validationWindowDays"])


def _heads_ok(t, g, S):
    heads = ["taxable"] if _is_rcm_pair(t, g, S) else AMOUNT_FIELDS
    return all(_within(t[f], g[f], S["tol"][f]) for f in heads)


def _num_hit(t, g):
    return any(k in g["kNum"] for k in t["kNum"])


def level_test(level, t, g, S) -> dict:
    if level == 1:
        return {"ok": t["kExact"] == g["kExact"]}
    if level == 2:
        return {"ok": bool(t["kNorm"]) and t["kNorm"] == g["kNorm"]}
    if level == 3:
        if not t["kNum"] or not g["kNum"] or not _num_hit(t, g):
            return {"ok": False}
        if t["kAlpha"] and g["kAlpha"] and t["kAlpha"] != g["kAlpha"]:
            return {"ok": False}
        return {"ok": _financial_ok(t, g, S)}
    if level == 4:
        if len(t["kNorm"]) < 3 or len(g["kNorm"]) < 3:
            return {"ok": False}
        sim = similarity(t["kNorm"], g["kNorm"])
        if sim < S["fuzzyThreshold"] or not _financial_ok(t, g, S) or not _heads_ok(t, g, S):
            return {"ok": False, "sim": sim}
        return {"ok": True, "sim": sim}
    if level == 5:
        if not t["date"] or not g["date"] or not t["kNum"] or not g["kNum"] or not _num_hit(t, g):
            return {"ok": False}
        if t["kAlpha"] and g["kAlpha"] and t["kAlpha"] != g["kAlpha"]:
            return {"ok": False}
        return {"ok": abs(t["date"]["day"] - g["date"]["day"]) <= S["validationWindowDays"]}
    if level == 6:
        if not t["date"] or not g["date"] or not t["taxable"]:
            return {"ok": False}
        if t["kAlpha"] and g["kAlpha"] and t["kAlpha"] != g["kAlpha"]:
            return {"ok": False}
        if abs(t["date"]["day"] - g["date"]["day"]) > S["validationWindowDays"]:
            return {"ok": False}
        return {"ok": _heads_ok(t, g, S), "sim": similarity(t["kNorm"], g["kNorm"])}
    return {"ok": False}


STATUS = {
    "EXACT": "EXACT MATCH",
    "FORMAT": "MATCHED WITH INVOICE FORMAT DIFFERENCE",
    "TAXDIFF": "MATCHED WITH TAX DIFFERENCE",
    "PARTIAL": "PARTIALLY MATCHED",
    "ONLY_T": "ONLY IN TALLY",
    "ONLY_G": "ONLY IN GSTR-8A",
    "DUP": "DUPLICATE INVOICE",
    "AMB": "AMBIGUOUS MATCH",
}
ALL_STATUSES = list(STATUS.values())
MATCHED_STATUSES = [STATUS["EXACT"], STATUS["FORMAT"], STATUS["TAXDIFF"], STATUS["PARTIAL"]]
METHOD_NAME = {
    1: "L1 – Exact invoice number",
    2: "L2 – Normalised invoice number",
    3: "L3 – Numeric portion + financial validation",
    4: "L4 – Fuzzy similarity + financial validation",
    5: "L5 – Numeric portion + invoice date",
    6: "L6 – Same amounts + invoice date",
    "M": "Manual link",
}


def _sum(recs, f):
    return sum(r[f] for r in recs)


def _q(s):
    return '"' + s + '"'


def _explain(level, t, g, S, sim):
    parts = [f"Same GSTIN ({t['gstin']})."]
    if level == 1:
        parts.append(f"Invoice numbers identical after trimming spaces: {_q(t['kExact'])}.")
    if level == 2:
        parts.append(f"Normalised invoice numbers equal: {_q(t['inv'])} → {t['kNorm']}, {_q(g['inv'])} → {g['kNorm']}.")
    if level == 3:
        k = next(x for x in t["kNum"] if x in g["kNum"])
        parts.append(f"Numeric portion equal ({k}) for {_q(t['inv'])} and {_q(g['inv'])}; alphabetic parts compatible ("
                     f"{t['kAlpha'] or '—'} / {g['kAlpha'] or '—'}); taxable value and total tax within tolerance" +
                     (f"; dates {abs(t['date']['day'] - g['date']['day'])} day(s) apart (window "
                      f"{S['validationWindowDays']})" if t["date"] and g["date"] else "; date not available on one side")
                     + ".")
    if level == 4:
        parts.append(f"Invoice numbers {sim}% similar ({t['kNorm']} vs {g['kNorm']}); taxable value, every tax head and "
                     "date validated. Fuzzy match – please review and confirm.")
    if level == 5:
        k = next(x for x in t["kNum"] if x in g["kNum"])
        parts.append(f"Numeric portion equal ({k}) for {_q(t['inv'])} and {_q(g['inv'])}; alphabetic parts compatible; "
                     f"invoice dates {abs(t['date']['day'] - g['date']['day'])} day(s) apart. Only one invoice qualifies "
                     "on each side. Amounts are compared below.")
    if level == 6:
        parts.append(f"Invoice numbers differ ({_q(t['inv'])} vs {_q(g['inv'])}) but taxable value, IGST, CGST, SGST all "
                     f"agree and invoice dates are {abs(t['date']['day'] - g['date']['day'])} day(s) apart; only one "
                     "invoice qualifies on each side. Please verify the invoice number and confirm.")
    return " ".join(parts)


def build_match_row(t_recs, g_recs, level, S, extra=None) -> dict:
    extra = extra or {}
    totals, diffs = {}, {}
    for f in AMOUNT_FIELDS:
        totals["t_" + f], totals["g_" + f] = _sum(t_recs, f), _sum(g_recs, f)
        diffs[f] = totals["t_" + f] - totals["g_" + f]
    notes = []
    rcm = bool(S["rcmSeparate"] and (any(r["rcm"] for r in g_recs) or any(r["rcm"] for r in t_recs)))
    tax_diff_heads = [f for f in AMOUNT_FIELDS if abs(diffs[f]) > S["tol"][f] and not (rcm and f != "taxable")]
    if rcm:
        t8 = _sum(g_recs, "igst") + _sum(g_recs, "cgst") + _sum(g_recs, "sgst")
        notes.append(f"RCM supply (GSTR-8A: reverse charge = Y) – GST ₹{fmt_money(t8)} is payable by you under reverse "
                     "charge; status is based on taxable value, the tax is reconciled in the RCM report")
        booked = _sum(t_recs, "igst") + _sum(t_recs, "cgst") + _sum(t_recs, "sgst")
        if booked:
            notes.append(f"Input GST ₹{fmt_money(booked)} is booked in the Tally purchase voucher for this RCM supply – check")
    for f in tax_diff_heads:
        notes.append(f"{AMOUNT_LABEL[f]} differs by ₹{fmt_money(diffs[f])}")
    date_mismatch, date_diff, gstin_diff = False, None, False
    if len(t_recs) == 1 and len(g_recs) == 1:
        t, g = t_recs[0], g_recs[0]
        if t["date"] and g["date"]:
            date_diff = t["date"]["day"] - g["date"]["day"]
            if abs(date_diff) > S["dateTolDays"]:
                date_mismatch = True
                notes.append(f"Invoice dates differ by {abs(date_diff)} day(s)")
        else:
            notes.append("Invoice date missing in " + ("both files" if not t["date"] and not g["date"]
                                                       else "Tally" if not t["date"] else "GSTR-8A"))
        if t["gstin"] != g["gstin"]:
            gstin_diff = True
            notes.append(f"Different GSTINs linked manually ({t['gstin']} vs {g['gstin']}) – correct the GSTIN in Tally")
    if any(any(i["code"] == "NO_GST" for i in r.get("issues", [])) for r in t_recs):
        notes.append("Tally voucher has no taxable value and no GST (TDS-only / adjustment entry) – the purchase and ITC "
                     "may be booked in another voucher or not booked")
    elif t_recs and all(not r["taxable"] for r in t_recs) and \
            _sum(t_recs, "igst") + _sum(t_recs, "cgst") + _sum(t_recs, "sgst"):
        notes.append("Tally voucher has GST but no taxable value in the purchase / expense ledger columns – check the "
                     "ledger used")
    multi = len(t_recs) > 1 or len(g_recs) > 1
    if multi:
        notes.append(f"Split / consolidated reconciliation approved by user ({len(t_recs)} Tally : {len(g_recs)} GSTR-8A)")
    inv_equal = len(t_recs) == 1 and len(g_recs) == 1 and t_recs[0]["kExact"] == g_recs[0]["kExact"]
    if tax_diff_heads:
        status = STATUS["TAXDIFF"]
    elif multi or gstin_diff:
        status = STATUS["PARTIAL"]
    elif level in (4, 6):
        status = STATUS["PARTIAL"]
    elif date_mismatch:
        status = STATUS["PARTIAL"]
    elif inv_equal:
        status = STATUS["EXACT"]
    else:
        status = STATUS["FORMAT"]
    sim = extra["sim"] if extra.get("sim") is not None else \
        similarity("".join(r["kNorm"] for r in t_recs), "".join(r["kNorm"] for r in g_recs))
    if level == 1:
        confidence = 100
    elif level == 2:
        confidence = 95
    elif level == 3:
        confidence = 90 if (t_recs[0]["date"] and g_recs[0]["date"]
                            and t_recs[0]["date"]["day"] == g_recs[0]["date"]["day"]) else 85
    elif level == 4:
        confidence = min(80, sim)
    elif level == 5:
        confidence = 75
    elif level == 6:
        confidence = 60
    else:
        confidence = 100
    ids = ",".join(sorted(r["id"] for r in t_recs)) + "|" + ",".join(sorted(r["id"] for r in g_recs))
    row = {"rcm": rcm, "key": "M:" + ids, "kind": "MATCH", "t": t_recs, "g": g_recs, "level": level,
           "method": METHOD_NAME[level], "status": status, "confidence": confidence, "sim": sim, "notes": notes,
           "diffs": diffs, "totals": totals, "dateDiff": date_diff,
           "explanation": (extra.get("explanation") or "Linked manually by user.") if level == "M"
           else _explain(level, t_recs[0], g_recs[0], S, sim)}
    row.update(extra)
    return row


def single_row(r, status, extra=None) -> dict:
    is_t = r["src"] == "T"
    totals, diffs = {}, {}
    for f in AMOUNT_FIELDS:
        totals["t_" + f] = r[f] if is_t else 0
        totals["g_" + f] = 0 if is_t else r[f]
        diffs[f] = totals["t_" + f] - totals["g_" + f]
    row = {"rcm": bool(r["rcm"]), "key": ("T:" if is_t else "G:") + r["id"], "kind": "T" if is_t else "G",
           "t": [r] if is_t else [], "g": [] if is_t else [r], "level": None, "method": "", "status": status,
           "confidence": None, "sim": None, "notes": [], "diffs": diffs, "totals": totals, "explanation": ""}
    row.update(extra or {})
    return row


def _components(edges):
    parent: dict = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for e in edges:
        for n in (e["t"]["id"], e["g"]["id"]):
            parent.setdefault(n, n)
        a, b = find(e["t"]["id"]), find(e["g"]["id"])
        if a != b:
            parent[a] = b
    comps: dict = {}
    for e in edges:
        root = find(e["t"]["id"])
        c = comps.setdefault(root, {"t": {}, "g": {}, "edges": []})
        c["t"].setdefault(e["t"]["id"], e["t"])
        c["g"].setdefault(e["g"]["id"], e["g"])
        c["edges"].append(e)
    return list(comps.values())


def reconcile(T, G, S=None, manual=None) -> dict:
    """manual = {"links": [{"id","t":[ids],"g":[ids],"remark","ts","fromLevel"}], "forbidden": ["Tid|Gid"]}"""
    S = full_settings(S)
    manual = manual or {"links": [], "forbidden": []}
    forbidden = set(manual.get("forbidden") or [])
    prepare_keys(T, S)
    prepare_keys(G, S)
    dup_t, dup_g = mark_duplicates(T), mark_duplicates(G)
    by_id = {r["id"]: r for r in list(T) + list(G)}
    used: set = set()
    rows: list = []
    skipped = []

    for link in manual.get("links") or []:
        tr = [by_id.get(i) for i in link["t"]]
        gr = [by_id.get(i) for i in link["g"]]
        if any(x is None for x in tr) or any(x is None for x in gr) or \
                any(i in used for i in link["t"] + link["g"]) or not tr or not gr:
            skipped.append(link)
            continue
        used.update(link["t"] + link["g"])
        method = METHOD_NAME["M"] + (f" (confirmed {METHOD_NAME[link['fromLevel']][:2]} suggestion)"
                                     if link.get("fromLevel") in METHOD_NAME and link.get("fromLevel") != "M" else "")
        rows.append(build_match_row(tr, gr, "M", S, {
            "manual": True, "linkId": link.get("id"), "method": method,
            "explanation": "Linked manually by user" + (f" on {link['ts']}" if link.get("ts") else "") +
                           (f' – "{link["remark"]}"' if link.get("remark") else "") + "."}))

    groups: dict = {}
    for r in list(T) + list(G):
        if r["id"] in used or not r["eligible"]:
            continue
        grp = groups.setdefault(r["gstin"], {"t": [], "g": []})
        grp["t" if r["src"] == "T" else "g"].append(r)
    amb: dict = {}
    levels = [1, 2] + ([3] if S["enableL3"] else []) + ([4] if S["enableL4"] else []) + \
        ([5] if S["enableL5"] else []) + ([6] if S["enableL6"] else [])
    for grp in groups.values():
        if not grp["t"] or not grp["g"]:
            continue
        for level in levels:
            t_free = [r for r in grp["t"] if r["id"] not in used]
            g_free = [r for r in grp["g"] if r["id"] not in used]
            if not t_free or not g_free:
                break
            edges = []
            for t in t_free:
                for g in g_free:
                    if t["id"] + "|" + g["id"] in forbidden:
                        continue
                    res = level_test(level, t, g, S)
                    if res["ok"]:
                        edges.append({"t": t, "g": g, "sim": res.get("sim")})
            for c in _components(edges):
                ts, gs = list(c["t"].values()), list(c["g"].values())
                if len(ts) == 1 and len(gs) == 1 and not ts[0]["dup"] and not gs[0]["dup"]:
                    rows.append(build_match_row(ts, gs, level, S, {"sim": c["edges"][0]["sim"]}))
                else:
                    for r in ts + gs:
                        others = []
                        for e in c["edges"]:
                            if e["t"] is r or e["g"] is r:
                                o = e["g"] if e["t"] is r else e["t"]
                                others.append({"id": o["id"], "inv": o["inv"], "row": o["row"], "level": level,
                                               "sim": similarity(r["kNorm"], o["kNorm"]), "dup": bool(o["dup"])})
                        amb[r["id"]] = {"level": level, "cands": others}
                for r in ts + gs:
                    used.add(r["id"])

    hints: dict = {}
    free = [r for r in list(T) + list(G) if r["id"] not in used and not r["dup"] and r["inv"]]
    free_g = [r for r in free if r["src"] == "G"]
    free_t = [r for r in free if r["src"] == "T"]
    tol_t = S["tol"]["taxable"]

    def hint_for(r, pool):
        out = []
        for o in pool:
            same_g = r["gstin"] == o["gstin"]
            num_eq = bool(r["kNum"] and o["kNum"] and _num_hit(r, o) and
                          (not r["kAlpha"] or not o["kAlpha"] or r["kAlpha"] == o["kAlpha"]))
            amt_eq = r["taxable"] != 0 and abs(r["taxable"] - o["taxable"]) <= tol_t
            gap = abs(r["date"]["day"] - o["date"]["day"]) if r["date"] and o["date"] else None
            why = ""
            if same_g and (num_eq or amt_eq) and (gap is None or gap <= 45):
                why = "same number and taxable value" if num_eq and amt_eq else \
                    "same invoice number" if num_eq else "same taxable value"
            elif not same_g and r["gstin"] and o["gstin"] and (r["kNorm"] == o["kNorm"] or num_eq) and amt_eq and \
                    (gap is None or gap <= 31):
                why = f"same invoice number and taxable value under a DIFFERENT GSTIN ({o['gstin']})"
            if not why:
                continue
            if same_g and not num_eq and gap is not None and gap > 15:
                continue
            out.append({"id": o["id"], "inv": o["inv"], "row": o["row"], "level": "hint",
                        "sim": similarity(r["kNorm"], o["kNorm"]), "dup": False, "hint": why, "crossGstin": not same_g,
                        "gap": gap, "score": (2 if num_eq else 0) + (2 if amt_eq else 0) + (1 if same_g else 0)
                        - (gap or 0) / 100})
        out.sort(key=lambda x: -x["score"])
        return out[:5]
    for r in free_t:
        h = hint_for(r, free_g)
        if h:
            hints[r["id"]] = h
    for r in free_g:
        h = hint_for(r, free_t)
        if h:
            hints[r["id"]] = h

    for r in list(T) + list(G):
        if r["id"] in used and r["id"] not in amb:
            continue
        a = amb.get(r["id"])
        side = "GSTR-8A" if r["src"] == "T" else "Tally"
        cand_txt = ", ".join(_q(c["inv"]) + " (row " + str(c["row"]) + (", duplicate" if c["dup"] else "") + ")"
                             for c in a["cands"]) if a else ""
        if r["dup"]:
            rows.append(single_row(r, STATUS["DUP"], {
                "dupGroup": r["dup"]["group"], "cands": a["cands"] if a else [],
                "method": "Not auto-matched (duplicate)" if a else "",
                "explanation": f"Invoice appears {r['dup']['count']} times in {'Tally' if r['src'] == 'T' else 'GSTR-8A'}"
                               f" for this GSTIN (group {r['dup']['group']}, "
                               f"{'identical amounts' if r['dup']['sameAmounts'] else 'DIFFERENT amounts'}). Duplicates "
                               "are never merged – resolve manually." +
                               (f" Possible {side} counterpart(s): {cand_txt}." if a else f" No {side} counterpart found.")}))
        elif a:
            rows.append(single_row(r, STATUS["AMB"], {
                "cands": a["cands"], "method": "Ambiguous at " + METHOD_NAME[a["level"]][:2],
                "explanation": (f"More than one {side} invoice qualifies" if len(a["cands"]) > 1 else
                                f"The {side} candidate also qualifies for another invoice or is a duplicate") +
                               f" at {METHOD_NAME[a['level']]}. Candidates: {cand_txt}. Select the correct one manually."}))
        else:
            why = []
            if not r["gstin"]:
                why.append("GSTIN blank")
            if not r["inv"]:
                why.append("invoice number blank")
            no_gst = any(i["code"] == "NO_GST" for i in r["issues"])
            h = hints.get(r["id"], [])
            rows.append(single_row(r, STATUS["ONLY_T"] if r["src"] == "T" else STATUS["ONLY_G"], {
                "noGst": no_gst, "cands": h, "hasHint": bool(h), "crossHint": any(x["crossGstin"] for x in h),
                "method": "Possible counterpart – not auto-matched" if h else "",
                "explanation": (f"Not eligible for automatic matching ({', '.join(why)})." if why else
                                f"No {side} invoice with the same GSTIN qualified at any matching level.") +
                               (" This entry has no taxable value and no GST (e.g. TDS-only / adjustment voucher), so it "
                                "is not expected in GSTR-8A." if no_gst else "") +
                               (" POSSIBLE COUNTERPART(S) – verify and link manually: " + "; ".join(
                                   _q(x["inv"]) + " (row " + str(x["row"]) + ": " + x["hint"] +
                                   (f", dates {x['gap']} day(s) apart" if x["gap"] else "") + ")" for x in h) + "."
                                if h else "")}))

    for row in rows:
        anyr = (row["t"] or row["g"])[0] if (row["t"] or row["g"]) else None
        row["gstin"] = (row["t"][0]["gstin"] if row["t"] else "") or (row["g"][0]["gstin"] if row["g"] else "") or ""
        row["name"] = next((r["name"] for r in row["t"] if r["name"]), None) or \
            next((r["name"] for r in row["g"] if r["name"]), "") or ""
        row["sortDay"] = anyr["date"]["day"] if anyr and anyr["date"] else None
    rows.sort(key=lambda r: (r["gstin"], r["sortDay"] or 0))
    return {"rows": rows, "dupT": dup_t, "dupG": dup_g, "skippedLinks": skipped, "settings": S}


def summarize(rows) -> dict:
    c = {"tally": 0, "gstr": 0, "matched": 0}
    for k in STATUS.values():
        c[k] = 0
    fin = {f: {"t": 0, "g": 0} for f in AMOUNT_FIELDS}
    for r in rows:
        c["tally"] += len(r["t"])
        c["gstr"] += len(r["g"])
        c[r["status"]] = c.get(r["status"], 0) + 1
        if r["status"] in MATCHED_STATUSES:
            c["matched"] += 1
        for f in AMOUNT_FIELDS:
            fin[f]["t"] += r["totals"]["t_" + f]
            fin[f]["g"] += r["totals"]["g_" + f]
    fin["total"] = {"t": fin["igst"]["t"] + fin["cgst"]["t"] + fin["sgst"]["t"],
                    "g": fin["igst"]["g"] + fin["cgst"]["g"] + fin["sgst"]["g"]}
    return {"counts": c, "fin": fin}


def rank_candidates(base, pool, S=None) -> list[dict]:
    out = []
    for o in pool:
        sim = similarity(base["kNorm"], o["kNorm"])
        num_hit = bool(base.get("kNum") and o.get("kNum") and _num_hit(base, o))
        d_tax = abs(base["taxable"] - o["taxable"])
        amt = 1 if d_tax == 0 else max(0, 1 - d_tax / max(1, abs(base["taxable"])))
        same_g = base["gstin"] == o["gstin"]
        gap = abs(base["date"]["day"] - o["date"]["day"]) if base["date"] and o["date"] else None
        score = (40 if same_g else 0) + sim * 0.3 + (10 if num_hit else 0) + amt * 20 + \
            (max(0, 10 - gap) if gap is not None else 0)
        out.append({"rec": o, "sim": sim, "numHit": num_hit, "sameG": same_g, "dateGap": gap, "score": js_round(score)})
    out.sort(key=lambda x: -x["score"])
    return out


def to_excel_serial(d):
    return (date(d["y"], d["m"], d["d"]) - date(1899, 12, 30)).days if d else None
