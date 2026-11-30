"""New Party Check (v3.0): validate one new customer or supplier before it is created in the ERP.

1. Runs the same rules as a full analysis on the single record (for its master type).
2. Searches the reference index for possible duplicates (VATIN, CR, phone, IBAN, name variants).
3. Checks the other side (a new supplier that already exists as a customer, and the reverse).
4. Vendor mode: IBAN already used by a different supplier is raised as a payment-fraud red flag.
"""

from datetime import datetime
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

from . import __version__, config
from .catalogue import CATALOGUE
from .checks import prepare, record_checks
from .loader import CANONICAL_FIELDS

FORM_FIELDS = [
    # field, label, applies to (C/V/E)
    ("entity", "Entity", "CVE"), ("customer_code", "Proposed party code", "CVE"),
    ("name_en", "Legal name (English)", "CVE"), ("name_ar", "Legal name (Arabic)", "CVE"),
    ("party_type", "Party type", "CVE"), ("vatin", "VAT number", "CVE"), ("cr_number", "CR number", "CVE"),
    ("id_scheme", "Identifier type", "CVE"), ("id_value", "Identifier value", "CVE"),
    ("country", "Country", "CVE"), ("zone", "Zone", "CVE"), ("city", "City", "CVE"),
    ("address", "Address line 1", "CVE"), ("address_line2", "Address line 2", "CVE"),
    ("address_line3", "Address line 3", "CVE"), ("postal_code", "Post code", "CVE"),
    ("phone", "Phone", "CVE"), ("email", "Email", "CVE"),
    ("iban", "IBAN", "V"), ("bank_country", "Bank country", "V"), ("reverse_charge", "Reverse charge (Y/N)", "V"),
    ("wht_treatment", "WHT treatment", "V"), ("beneficiary_swift", "Beneficiary bank SWIFT/BIC", "V"),
    ("intermediary_bank", "Intermediary bank", "V"), ("intermediary_swift", "Intermediary SWIFT/BIC", "V"),
]
TYPE_LETTER = {"Customer": "C", "Vendor": "V", "Own entity": "E"}


def form_fields(master_type):
    letter = TYPE_LETTER[master_type]
    return [(f, lab) for f, lab, ap in FORM_FIELDS if letter in ap]


def _record_frame(values: dict) -> pd.DataFrame:
    row = {f: str(values.get(f, "") or "") for f in CANONICAL_FIELDS}
    row["status"] = row["status"] or "Active"
    row["created_date"] = datetime.now().date().isoformat()
    df = pd.DataFrame([row])
    df.insert(0, "record_id", "NEW")
    return df


def check_party(values: dict, master_type: str, index=None, other_index=None) -> dict:
    p = prepare(_record_frame(values))
    r = p.iloc[0]
    findings = [f for f in record_checks(p, master_type) if f["code"] not in ("LIF-01", "LIF-02")]
    issues = []
    for f in findings:
        d = CATALOGUE[f["code"]]
        issues.append({"Code": f["code"], "Severity": d.severity, "Problem": d.title, "Rule": d.rule_ref,
                       "Field": f.get("field", ""), "How to fix": d.fix})
    matches = []
    if index is not None and len(index["df"]):
        matches = _search(r, index["df"], master_type, same_side=True)
    other = []
    if other_index is not None and len(other_index["df"]):
        other = _search(r, other_index["df"], master_type, same_side=False)
    crit = sum(1 for i in issues if i["Severity"] in ("Critical", "High"))
    fraud = any("payment-fraud" in m["Signal"] for m in matches)
    if fraud:
        verdict = "Stop: IBAN belongs to another supplier"
    elif any(m["Strength"] == "Strong" for m in matches):
        verdict = "Stop: party already exists"
    elif crit:
        verdict = "Fix before creating"
    elif issues or matches:
        verdict = "Create after review"
    else:
        verdict = "Ready to create"
    return {"verdict": verdict, "issues": issues, "matches": matches, "other_side": other,
            "values": {f: values.get(f, "") for f, _ in form_fields(master_type)}, "master_type": master_type,
            "checked": datetime.now(), "index": index, "other_index": other_index}


def _search(r, ref: pd.DataFrame, master_type, same_side):
    out = {}

    def hit(i, signal, strength):
        row = ref.iloc[i]
        k = (row["entity"], row["customer_code"])
        prev = out.get(k)
        if prev and prev["Strength"] == "Strong":
            prev["Signal"] += "; " + signal
            return
        out[k] = {"Entity": row["entity"], "Code": row["customer_code"], "Name": row["name_en"],
                  "VAT number": row.get("_vatin", ""), "Signal": signal if not prev else prev["Signal"] + "; " + signal,
                  "Strength": "Strong" if strength == "Strong" or (prev and prev["Strength"] == "Strong") else strength}

    for col, val, label in (("_vatin", r["_vatin"], "Same VAT number"), ("cr_number", r["cr_number"], "Same CR"),
                            ("_phone", r["_phone"], "Same phone")):
        if val and col in ref.columns:
            for i in ref.index[ref[col] == val]:
                hit(ref.index.get_loc(i), label, "Strong" if label != "Same phone" else "Possible")
    if r["_iban"] and "_iban" in ref.columns:
        for i in ref.index[ref["_iban"] == r["_iban"]]:
            row = ref.loc[i]
            diff = row["_key"] != r["_key"]
            label = ("Same IBAN, different supplier name (payment-fraud red flag)" if diff and master_type == "Vendor"
                     and same_side else "Same IBAN")
            hit(ref.index.get_loc(i), label, "Strong")
    if r["_key"]:
        keys = ref["_key"].tolist()
        for _, score, i in process.extract(r["_key"], keys, scorer=fuzz.token_sort_ratio,
                                           score_cutoff=config.FUZZY_NAME_THRESHOLD, limit=15):
            hit(i, "Same name" if score == 100 else f"Similar name ({score:.0f}%)",
                "Strong" if score == 100 else "Possible")
    res = sorted(out.values(), key=lambda m: (m["Strength"] != "Strong", m["Entity"], m["Code"]))
    if not same_side:
        for m in res:
            m["Signal"] = ("Exists as supplier: " if master_type != "Vendor" else "Exists as customer: ") + m["Signal"]
    return res


def write_evidence_pdf(result, out_path, user=""):
    """One-page 'Master creation check' PDF to attach to the creation request."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    from .security import mask_identifier
    NAVY = colors.HexColor("#1F3864")
    W, H = A4
    c = canvas.Canvas(str(out_path), pagesize=A4)
    c.setTitle("Master creation check")
    m = 15 * mm
    c.setFillColor(NAVY)
    c.rect(0, H - 24 * mm, W, 24 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(m, H - 13 * mm, f"Master creation check: new {result['master_type'].lower()}")
    c.setFont("Helvetica", 8.5)
    c.drawString(m, H - 19 * mm, f"Daqeeq {__version__}  |  {result['checked']:%d %b %Y %H:%M}"
                                 + (f"  |  Checked by {user}" if user else ""))
    verdict = result["verdict"]
    col = {"Ready to create": "#16A34A", "Create after review": "#B45309"}.get(verdict, "#DC2626")
    c.setFillColor(colors.HexColor(col))
    c.roundRect(m, H - 38 * mm, W - 2 * m, 10 * mm, 2 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(m + 4 * mm, H - 34.5 * mm, f"Result: {verdict}")
    y = H - 47 * mm

    def head(t):
        nonlocal y
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(m, y, t)
        y -= 5.5 * mm

    def line(t, bold=False, size=8.5, colour=colors.black):
        nonlocal y
        c.setFillColor(colour)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(m + 2 * mm, y, t[:120])
        y -= 4.4 * mm

    head("Party details as entered")
    labels = dict(form_fields(result["master_type"]))
    for f, v in result["values"].items():
        if v:
            shown = mask_identifier(v) if f in ("iban", "id_value") else v
            line(f"{labels[f]}: {shown}")
    y -= 2 * mm
    head(f"Data checks ({len(result['issues'])} issue(s))")
    if not result["issues"]:
        line("No issues: all rules passed for this master type.")
    for i in result["issues"]:
        line(f"[{i['Severity']}] {i['Code']}  {i['Problem']}" + (f"  ({i['Rule']})" if i["Rule"] else ""))
    y -= 2 * mm
    head(f"Duplicate search ({len(result['matches'])} possible match(es))")
    idx = result.get("index")
    line("Reference: " + (f"{idx['source']}, {idx['records']:,} records, saved {idx['saved']:%d %b %Y}"
                          if idx else "no reference master loaded"), size=7.5, colour=colors.HexColor("#5A6270"))
    if not result["matches"]:
        line("No existing record matches this party.")
    for mm_ in result["matches"][:12]:
        line(f"{mm_['Strength']}: {mm_['Entity']} {mm_['Code']}  {mm_['Name']}  -  {mm_['Signal']}")
    if result["other_side"]:
        y -= 2 * mm
        head("Other master")
        for mm_ in result["other_side"][:6]:
            line(f"{mm_['Entity']} {mm_['Code']}  {mm_['Name']}  -  {mm_['Signal']}")
    y -= 4 * mm
    head("Approval")
    line("Requested by: ______________________      Approved by (master data control): ______________________")
    line("Date: ____________                           ERP code created: ____________")
    c.setFillColor(colors.HexColor("#5A6270"))
    c.setFont("Helvetica", 6.5)
    c.drawString(m, 8 * mm, "Daqeeq: Fawtara Master Data Control. Independent tool, not affiliated with the Oman Tax "
                            "Authority. Rules: " + config.PINT_VERSION)
    c.drawRightString(W - m, 4.5 * mm, "Page 1 of 1")
    c.save()
    return Path(out_path)
