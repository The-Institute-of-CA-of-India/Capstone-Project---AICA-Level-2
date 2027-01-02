"""Read the GSTR-2B Excel file downloaded from the GST portal."""
import re

import ids_engine as eng

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
# sheet: (kind, label of the document number)
SHEETS = {"B2B": ("doc", "invoice number"), "B2BA": ("doc", "invoice number"),
          "B2B-CDNR": ("note", "note number"), "B2B-CDNRA": ("note", "note number"),
          "ECOM": ("doc", "document number"), "ECOMA": ("doc", "document number"),
          "ISD": ("isd", "isd document number"), "IMPG": ("boe", "number"),
          "IMPGSEZ": ("boe", "number")}


def period_of(value):
    """'Apr-2026' or a date as 04-2026."""
    if hasattr(value, "month"):
        return f"{value.month:02d}-{value.year}"
    m = re.match(r"\s*([A-Za-z]{3})[a-z]*[-' ]+(\d{2,4})\s*$", str(value or ""))
    if not m or m.group(1).lower() not in MONTHS:
        return ""
    year = int(m.group(2))
    return f"{MONTHS.index(m.group(1).lower()) + 1:02d}-{year + 2000 if year < 100 else year}"


def columns(top, sub):
    """Label of each column from the two heading rows, without '(Rs)'."""
    out = []
    for n in range(max(len(top), len(sub))):
        label = eng.text(sub[n] if n < len(sub) else "") or eng.text(top[n] if n < len(top) else "")
        out.append(re.sub(r"\s*\(.*?\)", "", label).strip().lower())
    return out


def read_sheet(ws, kind, number_label):
    if hasattr(ws, "reset_dimensions"):
        ws.reset_dimensions()
    table = list(ws.iter_rows(values_only=True))
    head = next((n for n, r in enumerate(table[:15])
                 if "return period" in [eng.text(v).lower() for v in r]), None)
    if head is None or head + 1 >= len(table):
        return []
    labels = columns(table[head], table[head + 1])

    def places(*names):
        return [n for n, x in enumerate(labels) if x in names]

    out = []
    for row in table[head + 2:]:
        def get(names, last=False):
            found = places(*names)
            if not found:
                return ""
            n = found[-1] if last else found[0]
            return row[n] if n < len(row) and row[n] is not None else ""

        period = period_of(get(("return period",)))
        number = eng.text(get((number_label,), True))
        if not period or not number:
            continue
        if kind == "note":
            nature = eng.text(get(("note type",), True)).upper()
            doc = "Debit Note" if nature.startswith("D") else "Credit Note"
            when, value = get(("note date",), True), get(("taxable value",))
        else:
            nature = eng.text(get(("invoice type", "document type", "isd doc type",
                                   "isd document type"), True)).upper()
            doc = ("Credit Note" if "CREDIT" in nature else
                   "Debit Note" if "DEBIT" in nature else eng.DOC_TYPES[0])
            when = get(("invoice date", "document date", "isd document date", "date"), True)
            value = get(("taxable value",))
        answer = eng.text(get(("itc availability", "eligibility of itc"))).upper()
        rec = {"Supplier GSTIN": eng.text(get(("gstin of supplier", "gstin of isd"))).upper(),
               "Supplier name": eng.text(get(("trade/legal name",))) or "Import",
               "Document type": doc, "Document no": number, "Document date": when,
               "Taxable value": value, "IGST": get(("integrated tax",)),
               "CGST": get(("central tax",)), "SGST": get(("state/ut tax",)),
               "Cess": get(("cess",)), eng.P2: period,
               "ITC available": "No" if answer.startswith("N") else "Yes"}
        original = places(number_label)
        if len(original) > 1:                      # amendment sheet
            rec["_replaces"] = (rec["Supplier GSTIN"], eng.text(row[original[0]]).upper())
        out.append(rec)
    return out


def read(wb):
    """All documents of the portal workbook, amendments replacing the originals."""
    records = []
    for name, (kind, label) in SHEETS.items():
        if name not in wb.sheetnames:
            continue
        for rec in read_sheet(wb[name], kind, label):
            old = rec.pop("_replaces", None)
            if old:
                records = [r for r in records
                           if (r["Supplier GSTIN"], r["Document no"].upper()) != old]
            records.append(rec)
    if not records:
        raise ValueError("No documents were found in this GSTR-2B file.")
    for n, rec in enumerate(records, start=2):
        rec["_row"] = n
    return records


def applicant(wb):
    """The taxpayer's own GSTIN from the heading of the first sheet that shows it."""
    for name in wb.sheetnames:
        ws = wb[name]
        if hasattr(ws, "reset_dimensions"):
            ws.reset_dimensions()
        for row in ws.iter_rows(max_row=6, values_only=True):
            cells = [eng.text(v) for v in row if eng.text(v)]
            if len(cells) >= 2 and cells[0].upper().startswith("GSTIN") and \
                    eng.gstin_ok(cells[1].upper()):
                return cells[1].upper()
    return ""
