"""Debit Note / Credit Note registers from Tally checked against GSTR-8A / Table 8A.

What is checked for every note in the Tally Debit Note Register ('D') and Credit Note Register ('C'):
  * Is the party's GSTIN in the 8A download at all (B2B invoices and/or CDNR notes)?
  * Is there a matching supplier note in the 8A "CDNR" sheet (credit / debit notes the supplier reported)?
    - a debit note you issued to a supplier (purchase return, rate difference) normally shows in 8A as the
      supplier's CREDIT note; a supplier's debit note booked in Tally (Credit Note voucher) shows as a DEBIT note.
    - matched on note number first, then on taxable value + tax (within the tolerance), nearest date.
  * Notes without GST (TDS adjustments, discounts) and sales-side notes (customer notes: SALE / OUTPUT ledgers)
    are not expected in 8A – they are reported as such, still with the "GSTIN in 8A" check.
8A notes that match no Tally note are listed as "only in 8A" (supplier's note not booked in Tally).
The invoice reconciliation is not changed by this check.
"""
from __future__ import annotations

import re

from . import classic as C

NOTE_SHEET = re.compile(r"^\s*cdnr?\s*$", re.I)        # CDNR (not the amendment sheet CDNRA)
SIDE = {"D": "Debit Note Register", "C": "Credit Note Register"}
EXPECT_8A_TYPE = {"D": "C", "C": "D"}     # our debit note <-> supplier's credit note and vice versa
TYPE_NAME = {"C": "Credit note", "D": "Debit note", "": "—"}
REQUIRED = ("gstin",)

ST = {
    "NO": "MATCHED IN 8A – note number",
    "AMT": "MATCHED IN 8A – amount",
    "DIFF": "IN 8A WITH AMOUNT DIFFERENCE",
    "NOT_G": "NOT IN 8A – supplier GSTIN is in 8A",
    "NOT_X": "NOT IN 8A – GSTIN not in 8A",
    "NOGST": "WITHOUT GST – not expected in 8A",
    "SALES": "SALES SIDE (customer note) – not expected in 8A",
    "ONLY_G": "ONLY IN 8A – supplier's note not in Tally",
}
ST_COLOR = {ST["NO"]: "E3F5EA", ST["AMT"]: "E3F5EA", ST["DIFF"]: "FDE7E5", ST["NOT_G"]: "FDEAD7",
            ST["NOT_X"]: "FFF3D6", ST["NOGST"]: "ECEFF3", ST["SALES"]: "EEE8FD", ST["ONLY_G"]: "FBE4EF"}
MATCHED = (ST["NO"], ST["AMT"], ST["DIFF"])

_SALES = re.compile(r"(?i)\b(sale|sales|output|out\s*put|outward)\b")
_PURCH = re.compile(r"(?i)\b(purchase|purchases|input|inward)\b")
_TAX_WORD = re.compile(r"(?i)gst|tax|cess")
_NOTE_NO = re.compile(r"(?i)note\s*(no|number|num)|voucher\s*(no|number)|ref(erence)?\.?\s*(no|number)|document\s*(no|number)")
_NOTE_DATE = re.compile(r"(?i)note\s*date|document\s*date")
_NOTE_TYPE = re.compile(r"(?i)note\s*type|type\s*of\s*note|document\s*type|note\s*/\s*refund|\bdebit\s*/\s*credit\b|\bcr\s*/\s*dr\b")


# ---- mapping --------------------------------------------------------------------------------------------
def fix_map(f: dict) -> dict:
    """Correct the automatic column mapping of a Tally note register.

    * a tax head must say GST / tax ("CENTRAL SALE" is a sales ledger, not CGST),
    * every other amount ledger column (PURCHASE, SALE, Discount, Addl. Cost …) is taxable value,
    * the note / voucher number column is the number.
    """
    m, labels = f["map"], f["labels"]
    aoa = _aoa(f)
    body = [r or [] for r in aoa[f["hdrIdx"] + 1:]]
    for k in ("igst", "cgst", "sgst"):
        keep = [c for c in C.cols_of(m.get(k, -1)) if _TAX_WORD.search(labels[c] or "")]
        m[k] = keep if len(keep) > 1 else (keep[0] if keep else -1)
    used = {c for k, v in m.items() if k not in ("taxable", "ledgerMode") for c in C.cols_of(v)}
    text_cols = {m.get(k) for k in ("gstin", "name", "invoice", "date") if isinstance(m.get(k), int)}
    if not C.cols_of(m.get("invoice", -1)):
        for c, lab in enumerate(labels):
            if _NOTE_NO.search(lab or "") and c not in used:
                m["invoice"] = c
                text_cols.add(c)
                break
    taxable = []
    for c, lab in enumerate(labels):
        if c in used or c in text_cols or not lab:
            continue
        if re.search(r"(?i)date|particular|type|buyer|supplier|party|name|gstin|narration|no\.?$|number", lab):
            continue
        vals = [C._cell(r, c) for r in body]
        nums = [v for v in vals if C.parse_amount(v)["v"]]
        if nums and all(C.parse_amount(v).get("ok", True) for v in nums):
            taxable.append(c)
    if taxable:
        m["taxable"] = taxable if len(taxable) > 1 else taxable[0]
        m["ledgerMode"] = len(taxable) > 1
    return m


def _aoa(f: dict):
    return next(s["aoa"] for s in f["sheets"] if s["name"] == f["sheet"])


def note_kind(f: dict, rec: dict) -> str:
    """'purchase', 'sales' or 'nogst' from the ledger columns that carry an amount in this note."""
    aoa = _aoa(f)
    row = aoa[rec["row"] - 1] or [] if rec["row"] - 1 < len(aoa) else []
    m, labels = f["map"], f["labels"]
    cols = [c for k in ("taxable", "igst", "cgst", "sgst") for c in C.cols_of(m.get(k, -1))]
    active = [labels[c] or "" for c in cols if C.parse_amount(C._cell(row, c))["v"]]
    sales = any(_SALES.search(x) for x in active)
    purch = any(_PURCH.search(x) for x in active)
    if rec["igst"] + rec["cgst"] + rec["sgst"] == 0:
        return "nogst"
    if sales and not purch:
        return "sales"
    return "purchase"


# ---- GSTR-8A CDNR sheet -------------------------------------------------------------------------------------
def cdnr_sheet(gfile: dict | None) -> dict | None:
    if not gfile:
        return None
    for s in gfile.get("sheets", []):
        if NOTE_SHEET.match(s["name"]):
            return s
    return None


def parse_8a_notes(gfile: dict | None) -> list[dict]:
    """Supplier credit / debit notes from the 8A CDNR sheet, one entry per note (rate-wise rows added up)."""
    s = cdnr_sheet(gfile)
    if not s:
        return []
    aoa = s["aoa"]
    idx = s["det"]["index"]
    labels = C.build_headers(aoa, idx)
    m = C.auto_map(labels, aoa, idx)
    type_col = -1
    for c, lab in enumerate(labels):
        lab = lab or ""
        if _NOTE_TYPE.search(lab) and type_col < 0:
            type_col = c
        elif _NOTE_DATE.search(lab):
            m["date"] = c
        elif _NOTE_NO.search(lab) and not re.search(r"(?i)type|date|value", lab):
            m["invoice"] = c
    if not C.cols_of(m.get("invoice", -1)) or not C.cols_of(m.get("gstin", -1)):
        return []
    parsed = C.parse_records(aoa, idx, m, "G", {"absAmounts": True, "labels": labels, "idPrefix": "N",
                                                "file": (gfile or {}).get("name", "")})
    S = C.full_settings({})
    notes: dict = {}
    for r in parsed["records"]:
        t = C.cell_text(C._cell(aoa[r["row"] - 1] or [], type_col)).strip().upper() if type_col >= 0 else ""
        typ = "C" if t.startswith("C") else ("D" if t.startswith("D") else "")
        key = (r["gstin"], typ, C.norm_key(r["inv"], S))
        n = notes.get(key)
        if n is None:
            notes[key] = n = dict(r, type=typ, rows=[r["row"]])
        else:
            for k in ("taxable", "igst", "cgst", "sgst"):
                n[k] += r[k]
            n["rows"].append(r["row"])
    return list(notes.values())


# ---- the check ----------------------------------------------------------------------------------------------------
def _tax(r):
    return r["igst"] + r["cgst"] + r["sgst"]


def check(files_d: list[dict], files_c: list[dict], gfile: dict | None, g_invoices: list[dict],
          tol_paise: int = 100, date_window_days: int = 120) -> dict:
    S = C.full_settings({})
    notes8a = parse_8a_notes(gfile)
    b2b = {}
    for r in g_invoices:
        x = b2b.setdefault(r["gstin"], {"n": 0, "taxable": 0, "tax": 0, "name": r.get("name", "")})
        x["n"] += 1
        x["taxable"] += r["taxable"]
        x["tax"] += _tax(r)
    n8_by_g: dict = {}
    for n in notes8a:
        n8_by_g.setdefault(n["gstin"], []).append(n)
    used: set = set()
    lines = []
    for src, files in (("D", files_d), ("C", files_c)):
        for f in files:
            for r in f.get("records", []):
                kind = note_kind(f, r)
                lines.append({"src": src, "t": r, "kind": kind, "g": None, "status": "", "file": f["name"]})

    def day(r):
        return r["date"]["day"] if r.get("date") else None

    def free(line, want_type):
        return [n for n in n8_by_g.get(line["t"]["gstin"], []) if id(n) not in used and
                (not want_type or not n["type"] or n["type"] == want_type)]

    def close(a, b):
        return abs(a - b) <= tol_paise

    def take(line, n, status):
        used.add(id(n))
        line["g"], line["status"] = n, status

    # pass 1: note number; pass 2: amounts; pass 3: taxable only (tax differs)
    for p in (1, 2, 3):
        for ln in lines:
            if ln["g"] is not None or ln["kind"] == "sales" or not ln["t"]["gstin"]:
                continue
            t = ln["t"]
            cands = free(ln, EXPECT_8A_TYPE[ln["src"]])
            if p == 1:
                k = C.norm_key(t["inv"], S)
                hit = [n for n in cands if k and C.norm_key(n["inv"], S) == k]
                if hit:
                    n = hit[0]
                    ok = close(n["taxable"], t["taxable"]) and close(_tax(n), _tax(t))
                    take(ln, n, ST["NO"] if ok else ST["DIFF"])
                continue
            if ln["kind"] == "nogst" and p == 3:
                continue
            hit = [n for n in cands if close(n["taxable"], t["taxable"]) and (p == 3 or close(_tax(n), _tax(t)))
                   and n["taxable"]]
            if day(t) is not None:
                hit = [n for n in hit if day(n) is None or abs(day(n) - day(t)) <= date_window_days]
                hit.sort(key=lambda n: abs((day(n) or day(t)) - day(t)))
            if hit:
                take(ln, hit[0], ST["AMT"] if p == 2 else ST["DIFF"])
    for ln in lines:
        g = ln["t"]["gstin"]
        ln["in8a"] = bool(g and (g in b2b or g in n8_by_g))
        ln["b2b"] = b2b.get(g, {"n": 0, "taxable": 0, "tax": 0})
        ln["n8"] = len(n8_by_g.get(g, []))
        if ln["status"]:
            continue
        if ln["kind"] == "sales":
            ln["status"] = ST["SALES"]
        elif ln["kind"] == "nogst":
            ln["status"] = ST["NOGST"]
        else:
            ln["status"] = ST["NOT_G"] if ln["in8a"] else ST["NOT_X"]
    tally_g = {ln["t"]["gstin"] for ln in lines}
    only8a = [{"src": "G", "t": None, "kind": "", "g": n, "status": ST["ONLY_G"], "file": "",
               "in8a": True, "b2b": b2b.get(n["gstin"], {"n": 0, "taxable": 0, "tax": 0}),
               "n8": len(n8_by_g.get(n["gstin"], [])), "inTallyNotes": n["gstin"] in tally_g}
              for n in notes8a if id(n) not in used]
    rows = lines + only8a
    counts = {v: 0 for v in ST.values()}
    for ln in rows:
        counts[ln["status"]] += 1
    return {"rows": rows, "counts": counts, "notes8a": len(notes8a), "has_cdnr": cdnr_sheet(gfile) is not None,
            "n_d": sum(1 for ln in lines if ln["src"] == "D"), "n_c": sum(1 for ln in lines if ln["src"] == "C"),
            "gstin_in8a": sum(1 for ln in lines if ln["in8a"]),
            "gstins_in8a": len({ln["t"]["gstin"] for ln in lines if ln["in8a"]})}


COLUMNS = ["Sr. No.", "Register", "Party", "GSTIN", "Tally Note No.", "Tally Date", "Kind", "Tally Taxable",
           "Tally IGST", "Tally CGST", "Tally SGST", "8A Note Type", "8A Note No.", "8A Note Date", "8A Taxable",
           "8A Tax", "Taxable Difference", "Tax Difference", "Status", "GSTIN in 8A?", "8A B2B invoices of GSTIN",
           "8A B2B taxable of GSTIN", "8A notes of GSTIN", "Tally Excel Row", "8A Excel Row(s)"]
KIND_NAME = {"purchase": "Purchase side", "sales": "Sales side (customer)", "nogst": "Without GST", "": ""}


def row_record(ln: dict, i: int) -> dict:
    t, g = ln["t"], ln["g"]
    p = lambda v: v / 100
    rec = {"Sr. No.": i + 1, "Register": SIDE.get(ln["src"], "GSTR-8A CDNR"),
           "Party": (t or g).get("name", ""), "GSTIN": (t or g)["gstin"],
           "Tally Note No.": t["inv"] if t else "", "Tally Date": C.fmt_date(t["date"]) if t and t["date"] else "",
           "Kind": KIND_NAME[ln["kind"]],
           "Tally Taxable": p(t["taxable"]) if t else None, "Tally IGST": p(t["igst"]) if t else None,
           "Tally CGST": p(t["cgst"]) if t else None, "Tally SGST": p(t["sgst"]) if t else None,
           "8A Note Type": TYPE_NAME[g["type"]] if g else "", "8A Note No.": g["inv"] if g else "",
           "8A Note Date": C.fmt_date(g["date"]) if g and g["date"] else "",
           "8A Taxable": p(g["taxable"]) if g else None, "8A Tax": p(_tax(g)) if g else None,
           "Taxable Difference": p(t["taxable"] - g["taxable"]) if t and g else None,
           "Tax Difference": p(_tax(t) - _tax(g)) if t and g else None,
           "Status": ln["status"],
           "GSTIN in 8A?": "Yes" if ln["in8a"] else "No",
           "8A B2B invoices of GSTIN": ln["b2b"]["n"], "8A B2B taxable of GSTIN": p(ln["b2b"]["taxable"]),
           "8A notes of GSTIN": ln["n8"], "Tally Excel Row": t["row"] if t else None,
           "8A Excel Row(s)": ", ".join(str(x) for x in g["rows"]) if g else ""}
    if ln["src"] == "G":
        rec["GSTIN in 8A?"] = "Yes" + (" · party also in Tally notes" if ln.get("inTallyNotes") else "")
    return rec
