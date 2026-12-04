"""
GST IntelliScrutiny AI - Document intelligence for GST notices
===============================================================
* Text extraction from text-based PDFs (PyMuPDF, falling back to pypdf).
* Scanned-PDF detection (no OCR in this version - user is told to use
  OCR or paste text manually).
* Offline, pattern-based extraction of key particulars (no AI).
* Identifier masking before any text is sent to an external AI service.
"""
from __future__ import annotations

import io
import re

from engine import parse_money

NOTICE_TYPES = [
    ("ASMT-10", r"ASMT[\s\-]*10"),
    ("DRC-01A", r"DRC[\s\-]*01\s*A"),
    ("DRC-01", r"DRC[\s\-]*01(?!\s*A)"),
    ("DRC-07", r"DRC[\s\-]*07"),
    ("REG-17", r"REG[\s\-]*17"),
    ("REG-31", r"REG[\s\-]*31"),
]

GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
DATE_RE = r"(\d{1,2}[./-]\d{1,2}[./-]\d{4})"
SEP = r"[ \t]*(?:[:\-][ \t]*|\n[ \t]*)"  # "Label: value" or label and value on separate lines
AMOUNT_RE = r"(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.\d{1,2})?)"

EMPTY_FIELDS = {
    "notice_type": None, "classification_confidence": None, "taxpayer_name": None, "gstin": None,
    "notice_reference": None, "notice_date": None, "financial_year": None, "tax_period": None,
    "issuing_authority": None, "statutory_provisions": [], "allegations": [], "tax_amount": None,
    "interest_amount": None, "penalty_amount": None, "total_demand": None,
    "response_deadline": None, "documents_requested": [], "issues": [], "summary": None,
}


class PDFError(Exception):
    pass


def extract_pdf_text(data: bytes) -> dict:
    """Return {'text', 'pages', 'method', 'scanned', 'warnings'}; raises PDFError for invalid files."""
    if not data or not data[:1024].lstrip().startswith(b"%PDF"):
        raise PDFError("The uploaded file is not a valid PDF document.")
    text_pages, method, warnings = [], "", []
    try:
        try:
            import pymupdf as fitz  # PyMuPDF >= 1.24 (new import name)
        except ImportError:
            import fitz  # older PyMuPDF versions
        with fitz.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise PDFError("The PDF is password protected. Remove the password and upload again.")
            text_pages = [p.get_text("text") for p in doc]
        method = "PyMuPDF"
    except ImportError:
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise PDFError("The PDF is password protected. Remove the password and upload again.")
            text_pages = [(p.extract_text() or "") for p in reader.pages]
            method = "pypdf"
        except PDFError:
            raise
        except Exception as e:
            raise PDFError(f"Could not read the PDF: {e}")
    except PDFError:
        raise
    except Exception as e:
        raise PDFError(f"Could not read the PDF: {e}")

    text = "\n".join(text_pages).strip()
    pages = len(text_pages)
    scanned = pages > 0 and len(re.sub(r"\s", "", text)) < 40 * pages
    if scanned:
        warnings.append("Little or no extractable text was found - this looks like a scanned PDF. "
                        "OCR is not included in this version. Please run OCR externally or paste "
                        "the notice text manually.")
    return {"text": text, "pages": pages, "method": method, "scanned": scanned, "warnings": warnings}


def _first(pattern, text, flags=re.IGNORECASE, group=1):
    m = re.search(pattern, text, flags)
    return m.group(group).strip() if m else None


def _amount_after(label_pattern, text):
    m = re.search(label_pattern + r"[^\n₹]{0,80}?" + AMOUNT_RE, text, re.IGNORECASE)
    if not m:
        return None
    try:
        return float(parse_money(m.group(1)))
    except ValueError:
        return None


def offline_extract(text: str) -> dict:
    """Pattern-based extraction. Only returns what is literally found; never guesses."""
    out = {k: (list(v) if isinstance(v, list) else v) for k, v in EMPTY_FIELDS.items()}
    if not text:
        return out
    for name, pat in NOTICE_TYPES:
        if re.search(pat, text, re.IGNORECASE):
            out["notice_type"] = name
            out["classification_confidence"] = "pattern-match"
            break
    g = GSTIN_RE.search(text)
    out["gstin"] = g.group(0) if g else None
    out["taxpayer_name"] = _first(r"(?:Name of (?:the )?(?:taxpayer|registered person)|Legal Name)" + SEP + r"([^\n]+)", text)
    out["notice_reference"] = _first(r"(?:Reference|Ref\.?)\s*(?:No\.?|Number)\s*[:\-]?\s*([A-Z0-9/\-_.]+)", text)
    out["notice_date"] = _first(r"Date(?: of (?:notice|issue))?" + SEP + DATE_RE, text)
    fy = re.search(r"(?:Financial Year|F\.?\s?Y\.?)\s*[:\-]?\s*(20\d{2})\s*[-–]\s*(\d{2,4})", text, re.IGNORECASE)
    if fy:
        end = fy.group(2)
        out["financial_year"] = f"{fy.group(1)}-{end[-2:]}"
    out["tax_period"] = _first(r"Tax Period" + SEP + r"([^\n]+)", text)
    out["issuing_authority"] = _first(r"(?:Proper Officer|Issued by|Designation)\s*[:\-]\s*([^\n]+)", text)
    provs = re.findall(r"(?:Section|Sec\.|u/s)\s*(\d+[A-Z]?(?:\(\d+[a-z]?\))*)", text, re.IGNORECASE)
    rules = re.findall(r"Rule\s*(\d+[A-Z]?(?:\(\d+[A-Z]?\))*)", text, re.IGNORECASE)
    seen = []
    for p in [f"Section {x}" for x in provs] + [f"Rule {x}" for x in rules]:
        if p not in seen:
            seen.append(p)
    out["statutory_provisions"] = seen
    out["tax_amount"] = _amount_after(r"(?:Total tax|Tax amount|Total discrepancy|Tax involved)", text)
    out["interest_amount"] = _amount_after(r"Interest(?: amount| demanded)?\s*[:\-]", text)
    out["penalty_amount"] = _amount_after(r"Penalty(?: amount| demanded)?\s*[:\-]", text)
    out["total_demand"] = _amount_after(r"Total demand", text)
    out["response_deadline"] = (
        _first(r"(?:within|reply by|on or before)\s+(\d+\s+days)", text) or
        _first(r"(?:reply by|on or before|last date)\s*[:\-]?\s*" + DATE_RE, text))
    flat = re.sub(r"\s+", " ", text)
    segments = re.split(r"(?<=[a-z0-9)])\.\s+(?=[A-Z])|\s(?:\d{1,2})\s(?=[A-Z][a-z])|(?:\s\d{1,3}(?:,\d{2,3})+){3,}", flat)
    allegations = []
    for seg in segments:
        seg = re.sub(r"(\s\d{1,3}(?:,\d{2,3})+)+$", "", seg.strip(" -•"))
        if (re.search(r"\b(short|excess|mismatch|not paid|exceeds|less than)\b", seg, re.I)
                and 30 < len(seg) < 400 and seg not in allegations):
            allegations.append(seg)
    out["allegations"] = allegations[:8]
    docs = re.search(r"(?:documents?|records?)\s+(?:required|requested|to be (?:produced|furnished))[^\n]*\n((?:\s*[\-•\d(].+\n?){1,10})", text, re.I)
    if docs:
        out["documents_requested"] = [re.sub(r"^\s*[\-•\d().]+\s*", "", d).strip()
                                      for d in docs.group(1).splitlines() if d.strip()]
    out["summary"] = "Pattern-based (offline) extraction - fields not found are left blank. Verify every value."
    return out


def mask_identifiers(text: str, extra_names: list[str] | None = None) -> tuple[str, dict]:
    """Replace GSTIN, PAN, e-mail, phone and given names with tokens.
    Returns (masked_text, mapping token->original)."""
    mapping = {}
    counters = {}

    def _sub(regex, label, s):
        def repl(m):
            val = m.group(0)
            for tok, orig in mapping.items():
                if orig == val:
                    return tok
            counters[label] = counters.get(label, 0) + 1
            tok = f"[{label}-{counters[label]}]"
            mapping[tok] = val
            return tok
        return regex.sub(repl, s)

    s = text or ""
    s = _sub(GSTIN_RE, "GSTIN", s)
    s = _sub(PAN_RE, "PAN", s)
    s = _sub(EMAIL_RE, "EMAIL", s)
    s = _sub(PHONE_RE, "PHONE", s)
    for name in (extra_names or []):
        if name and len(name.strip()) > 2:
            s = re.sub(re.escape(name.strip()), "{{TAXPAYER_NAME}}", s, flags=re.IGNORECASE)
            mapping["{{TAXPAYER_NAME}}"] = name.strip()
    return s, mapping


def unmask(text: str, mapping: dict) -> str:
    for tok, orig in mapping.items():
        text = text.replace(tok, orig)
    return text
