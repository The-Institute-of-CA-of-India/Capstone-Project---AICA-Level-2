"""Fill the CA certificate (unjust enrichment, inverted duty refund) from the firm's format."""
import os
import re
import sys
import zipfile
from calendar import monthrange
from datetime import date
from xml.sax.saxutils import escape

import ids_engine as eng

LIMIT = 200000
STATE_ACTS = {
    "01": ("Jammu and Kashmir", "JKGST"), "02": ("Himachal Pradesh", "HPGST"), "03": ("Punjab", "PGST"),
    "05": ("Uttarakhand", "UKGST"), "06": ("Haryana", "HGST"), "07": ("Delhi", "DGST"),
    "08": ("Rajasthan", "RGST"), "09": ("Uttar Pradesh", "UPGST"), "10": ("Bihar", "BGST"),
    "19": ("West Bengal", "WBGST"), "20": ("Jharkhand", "JGST"), "21": ("Odisha", "OGST"),
    "22": ("Chhattisgarh", "CGGST"), "23": ("Madhya Pradesh", "MPGST"), "24": ("Gujarat", "GGST"),
    "27": ("Maharashtra", "MGST"), "29": ("Karnataka", "KGST"), "30": ("Goa", "GGST"),
    "32": ("Kerala", "KSGST"), "33": ("Tamil Nadu", "TNGST"), "34": ("Puducherry", "PGST"),
    "36": ("Telangana", "TGST"), "37": ("Andhra Pradesh", "APGST"),
}
FIELDS = [("applicant", "Applicant name"), ("address", "Principal place of business (full address)"),
          ("state", "State Act: name of State"), ("sgst", "State Act: short form"),
          ("engagement", "Engagement letter date (dd-mm-yyyy)"), ("amount", "Refund claimed (Rs.)"),
          ("firm", "Firm name"), ("frn", "Firm registration no. (FRN)"),
          ("partner", "Signing CA's name (without 'CA.')"), ("designation", "Designation"),
          ("memno", "Membership no."), ("place", "Place"), ("date", "Certificate date (dd-mm-yyyy)"),
          ("udin", "UDIN (leave blank until generated)")]
CONFIRM = [
    ("officer", "The Proper Officer has asked for this certificate (paragraph 3 says so)."),
    ("outward", "I verified the inverted-rate outward invoices against books, GSTR-1 and GSTR-3B."),
    ("debit", "I verified that no debit note or supplementary invoice recovering the ITC or refund was issued."),
    ("ledger", "I verified the debit in the credit ledger and that the amount is not charged to profit and loss."),
]


def template_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "certificate_template.docx")


def ordinal(d):
    n = d.day
    end = "th" if 10 < n % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n:02d}{end} {d:%B %Y}"


def period_dates(from_p, to_p):
    try:
        a = date(int(from_p[2:]), int(from_p[:2]), 1)
        y, m = int(to_p[2:]), int(to_p[:2])
        b = date(y, m, monthrange(y, m)[1])
    except (ValueError, IndexError):
        raise ValueError("Enter the From and To periods on the Dashboard as mmyyyy.")
    if len(from_p) != 6 or len(to_p) != 6 or a > b:
        raise ValueError("Enter the From and To periods on the Dashboard as mmyyyy.")
    return a, b


def build(values, confirmed, gstin, from_p, to_p):
    """Check the details and return the placeholder values."""
    v = {k: str(values.get(k, "")).strip() for k, _ in FIELDS}
    gstin = gstin.strip().upper()
    if not eng.gstin_ok(gstin):
        raise ValueError("Enter a valid applicant GSTIN on the Dashboard.")
    missing = [label for k, label in FIELDS if k != "udin" and not v[k]]
    if missing:
        raise ValueError("Please fill: " + "; ".join(missing))
    if not confirmed.get("officer"):
        raise ValueError(
            "Rule 89(2)(m) does not require this certificate for an inverted duty refund "
            "(section 54(8)(b)). Paragraph 3 of the format states that the Proper Officer has "
            "required it, so tick that box only if the officer has asked.")
    if not all(confirmed.get(k) for k, _ in CONFIRM[1:]):
        raise ValueError("The certificate says these three checks were done. "
                         "Tick each one only after you have done it.")
    start, end = period_dates(from_p, to_p)
    signed, engaged = eng.parse_date(v["date"]), eng.parse_date(v["engagement"])
    if not signed or not engaged:
        raise ValueError("Enter both dates as dd-mm-yyyy.")
    signed, engaged = [d.date() if hasattr(d, "date") else d for d in (signed, engaged)]
    if signed < engaged:
        raise ValueError("The certificate date is before the engagement letter date.")
    if signed <= end:
        raise ValueError("The certificate date must be after the end of the tax period.")
    amount = eng.num(v["amount"].replace(",", ""))
    if amount != amount or amount <= 0:
        raise ValueError("Enter the refund claimed as a number above zero.")
    udin = v["udin"].upper()
    if udin and not (re.fullmatch(r"\d{8}[A-Z0-9]{10}", udin) and udin[2:8] == v["memno"].zfill(6)):
        raise ValueError("A UDIN has 18 characters and carries your membership number in "
                         "places 3 to 8. Check it, or leave it blank.")
    months = f"{start:%B %Y}" if (start.year, start.month) == (end.year, end.month) \
        else f"{start:%B %Y} to {end:%B %Y}"
    return {"APPLICANT": v["applicant"], "MONTHS": months, "ENGAGEMENT": ordinal(engaged),
            "GSTIN": gstin, "ADDRESS": v["address"].rstrip(" ,."), "STATE": v["state"],
            "SGST": v["sgst"], "PERIOD": f"{ordinal(start)} to {ordinal(end)}",
            "AMOUNT": indian(amount), "FIRM": v["firm"], "FRN": v["frn"], "PLACE": v["place"],
            "DATE": signed.strftime("%d-%m-%Y"), "PARTNER": v["partner"],
            "DESIGNATION": v["designation"], "MEMNO": v["memno"], "UDIN": udin or "__________________"}


def indian(x):
    whole, paise = f"{x:.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    head = re.sub(r"\B(?=(\d\d)+$)", ",", head)
    out = f"{head},{tail}" if head else tail
    return out if paise == "00" else f"{out}.{paise}"


def write(path, mapping, template=None):
    template = template or template_path()
    with zipfile.ZipFile(template) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        for name in src.namelist():
            data = src.read(name)
            if name == "word/document.xml":
                text = re.sub(r"\{\{([A-Z]+)\}\}",
                              lambda m: escape(mapping[m.group(1)]), data.decode("utf-8"))
                data = text.encode("utf-8")
            out.writestr(name, data)


def evidence(sales, from_p, to_p):
    """What the loaded sales register shows for the first two checks."""
    if not sales:
        return "No sales register loaded. Load it (or import from Tally) to see what it shows."
    try:
        start, end = period_dates(from_p, to_p)
    except ValueError as e:
        return str(e)
    inverted, wrong, debits = 0, [], []
    for r in sales:
        d = eng.parse_date(r.get("Document date"))
        d = d.date() if hasattr(d, "date") else d
        if not d or not start <= d <= end:
            continue
        if eng.text(r.get("Document type")) == "Debit Note":
            debits.append(eng.text(r.get("Document no")))
        rate = eng.num(r.get("Tax rate"))
        if rate in eng.INVERTED_RATES:
            inverted += 1
            taxable = eng.num(r.get("Taxable value"))
            if abs(eng.tax_of(r) - taxable * rate / 100) > eng.TOLERANCE:
                wrong.append(eng.text(r.get("Document no")))

    def names(items):
        return ", ".join(items[:5]) + (" ..." if len(items) > 5 else "")
    return (f"Sales register for the period: {inverted} inverted-rate documents; "
            f"{len(wrong)} where tax differs from taxable value x rate"
            + (f" ({names(wrong)})" if wrong else "")
            + f"; {len(debits)} debit notes" + (f" ({names(debits)})" if debits else "")
            + ".\nThis does not compare GSTR-1, GSTR-3B or the ledgers. Those checks are yours.")
