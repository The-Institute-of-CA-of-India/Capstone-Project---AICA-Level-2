"""
Extracts invoice-like data from a PDF (text based, e.g. a GST sales/purchase
invoice or a bank statement is NOT supported - this targets invoices) and
converts the extracted fields into Tally-importable voucher XML.

Because PDFs vary wildly in layout, we use a best-effort regex/heuristic
extraction. Users can review/edit the extracted fields in the web UI before
the XML is produced.
"""
from __future__ import annotations
import re
from pypdf import PdfReader
from .xml_builder import esc, parse_date_to_tally, clean_amount
from .excel_converter import build_voucher_xml

DATE_RE = re.compile(
    r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[\-\s][A-Za-z]{3,9}[\-\s]\d{2,4})"
)
INVOICE_NO_RE = re.compile(
    r"(?:invoice|bill|voucher)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Za-z0-9\-/]+)",
    re.IGNORECASE,
)
GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z]{1}[A-Z\d]{1}[Z]{1}[A-Z\d]{1})\b")
AMOUNT_LABEL_RE = {
    "total": re.compile(r"(?:grand\s*)?total\s*(?:amount)?\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)", re.IGNORECASE),
    "taxable": re.compile(r"taxable\s*(?:value|amount)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)", re.IGNORECASE),
    "cgst": re.compile(r"cgst\s*(?:@?\s*[\d.]+%?)?\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)", re.IGNORECASE),
    "sgst": re.compile(r"s?gst\s*(?:@?\s*[\d.]+%?)?\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)", re.IGNORECASE),
    "igst": re.compile(r"igst\s*(?:@?\s*[\d.]+%?)?\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)", re.IGNORECASE),
}
PARTY_LABEL_RE = re.compile(
    r"(?:bill\s*to|customer\s*name|buyer|sold\s*to|party\s*name|to)\s*[:\-]?\s*([A-Za-z0-9&.,\-\s]{3,60})",
    re.IGNORECASE,
)


def extract_text(pdf_path: str) -> str:
    reader = PdfReader(pdf_path)
    text_parts = []
    for page in reader.pages:
        try:
            text_parts.append(page.extract_text() or "")
        except Exception:
            text_parts.append("")
    return "\n".join(text_parts)


def extract_tables_rows(pdf_path: str):
    """Very light-weight 'table' extraction: splits lines that look like
    item rows (description ... qty ... rate ... amount) using whitespace runs.
    Returns list of dict rows with item_name/quantity/rate/amount guesses."""
    reader = PdfReader(pdf_path)
    rows = []
    row_re = re.compile(
        r"^(?P<desc>.{3,40}?)\s{2,}(?P<qty>\d+(?:\.\d+)?)\s+(?P<rate>[\d,]+\.?\d*)\s+(?P<amount>[\d,]+\.?\d*)\s*$"
    )
    for page in reader.pages:
        text = page.extract_text() or ""
        for line in text.split("\n"):
            m = row_re.match(line.strip())
            if m:
                rows.append({
                    "item_name": m.group("desc").strip(),
                    "quantity": clean_amount(m.group("qty")),
                    "rate": clean_amount(m.group("rate")),
                    "amount": clean_amount(m.group("amount")),
                })
    return rows


def parse_invoice_fields(text: str) -> dict:
    fields = {}

    dm = DATE_RE.search(text)
    fields["date"] = parse_date_to_tally(dm.group(1)) if dm else ""
    fields["date_raw"] = dm.group(1) if dm else ""

    im = INVOICE_NO_RE.search(text)
    fields["voucher_number"] = im.group(1).strip() if im else ""

    gm = GSTIN_RE.search(text)
    fields["gstin"] = gm.group(1) if gm else ""

    pm = PARTY_LABEL_RE.search(text)
    fields["party_name"] = re.split(r"\n|GSTIN", pm.group(1))[0].strip() if pm else ""

    for key, pattern in AMOUNT_LABEL_RE.items():
        m = pattern.search(text)
        fields[key] = clean_amount(m.group(1)) if m else 0.0

    return fields


def pdf_to_voucher_rows(pdf_path: str, voucher_type: str = "Sales") -> list[dict]:
    text = extract_text(pdf_path)
    header = parse_invoice_fields(text)
    item_rows = extract_tables_rows(pdf_path)

    rows = []
    if item_rows:
        for it in item_rows:
            row = {
                "date": header.get("date"),
                "voucher_number": header.get("voucher_number"),
                "party_name": header.get("party_name"),
                "gstin": header.get("gstin"),
                "item_name": it["item_name"],
                "quantity": it["quantity"],
                "rate": it["rate"],
                "amount": it["amount"],
                "unit": "Nos",
                "cgst_amount": 0,
                "sgst_amount": 0,
                "igst_amount": 0,
            }
            rows.append(row)
        # apply overall tax split proportionally if header-level tax found & single row group
        if len(rows) == 1:
            rows[0]["cgst_amount"] = header.get("cgst", 0)
            rows[0]["sgst_amount"] = header.get("sgst", 0)
            rows[0]["igst_amount"] = header.get("igst", 0)
    else:
        # fallback: single-line voucher using totals only
        amount = header.get("taxable") or header.get("total") or 0
        rows.append({
            "date": header.get("date"),
            "voucher_number": header.get("voucher_number"),
            "party_name": header.get("party_name"),
            "gstin": header.get("gstin"),
            "item_name": "Invoice Items",
            "quantity": 1,
            "rate": amount,
            "amount": amount,
            "unit": "Nos",
            "cgst_amount": header.get("cgst", 0),
            "sgst_amount": header.get("sgst", 0),
            "igst_amount": header.get("igst", 0),
        })

    return rows, header, text


def convert_pdf_to_tally_xml(pdf_path: str, voucher_type: str = "Sales",
                              company_name: str = "") -> tuple[str, list[dict], dict]:
    rows, header, _ = pdf_to_voucher_rows(pdf_path, voucher_type)
    xml = build_voucher_xml(rows, voucher_type, company_name)
    return xml, rows, header
