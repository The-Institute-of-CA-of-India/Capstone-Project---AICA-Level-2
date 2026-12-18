"""Folder and file naming rules (section 3 and 6 of the specification).

Folder : RAHUL_KUMAR_SHARMA_000001
Clash  : RAHUL_KUMAR_SHARMA_SO_SURESH_SHARMA_000002
File   : PAN_Rahul_000001.pdf            (code ON, default)
         PAN_Rahul.pdf                    (code OFF)
Pages  : Aadhaar_Rahul_1_000001.jpg, Aadhaar_Rahul_2_000001.jpg
"""
from __future__ import annotations

import re

INVALID_CHARS = r'[\\/:*?"<>|]'
ABBREVIATIONS = {"PAN", "DL", "ID", "GST", "GSTIN", "FSSAI", "IEC", "LLP", "HUF",
                 "SO", "DO", "WO", "CO", "MSME", "TAN", "ITR", "NOC", "KYC"}

# Default document labels (editable by Admin, stored in doc_labels table).
DEFAULT_DOC_LABELS = {
    "PAN": "PAN",
    "AADHAAR": "Aadhaar",
    "CANCELLED_CHEQUE": "Cancelled_Cheque",
    "PASSBOOK": "Passbook",
    "BANK_STATEMENT": "Bank_Statement",
    "DL": "DL",
    "VOTER_ID": "Voter_ID",
    "PASSPORT": "Passport",
    "OTHER_PERSONAL": "Other",
    "UDYAM": "Udyam",
    "SANSTHAN_AADHAAR": "Sansthan_Aadhaar",
    "SHOP_ACT": "Shop_Act",
    "GST": "GST",
    "FSSAI": "FSSAI",
    "OTHER_BUSINESS": "Other",
}

DOC_DISPLAY_NAMES = {
    "PAN": "PAN Card",
    "AADHAAR": "Aadhaar Card",
    "CANCELLED_CHEQUE": "Cancelled Cheque",
    "PASSBOOK": "Passbook",
    "BANK_STATEMENT": "Bank Statement",
    "DL": "Driving License",
    "VOTER_ID": "Voter ID",
    "PASSPORT": "Passport",
    "OTHER_PERSONAL": "Other Document",
    "UDYAM": "Udyam Registration",
    "SANSTHAN_AADHAAR": "Sansthan Aadhaar",
    "SHOP_ACT": "Shop Act Registration",
    "GST": "GST Registration",
    "FSSAI": "FSSAI Registration",
    "OTHER_BUSINESS": "Other Business Document",
}

PERSONAL_TYPES = ["PAN", "AADHAAR", "CANCELLED_CHEQUE", "PASSBOOK", "BANK_STATEMENT",
                  "DL", "VOTER_ID", "PASSPORT", "OTHER_PERSONAL"]
BUSINESS_TYPES = ["UDYAM", "SANSTHAN_AADHAAR", "SHOP_ACT", "GST", "FSSAI", "OTHER_BUSINESS"]
OTHER_TYPES = {"OTHER_PERSONAL", "OTHER_BUSINESS"}
EXPIRY_TYPES = {"PASSPORT", "DL", "FSSAI", "SHOP_ACT"}


def format_code(number: int) -> str:
    return f"{number:06d}"


def _clean(text: str) -> str:
    text = re.sub(INVALID_CHARS, " ", text or "")
    text = re.sub(r"[^\w\s\-]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _underscore(text: str) -> str:
    text = re.sub(r"[\s\-]+", "_", text.strip())
    return re.sub(r"_+", "_", text).strip("_")


def folder_name(full_name: str, code: str, relation: str | None = None,
                father_name: str | None = None) -> str:
    """Client folder name in CAPITAL letters."""
    parts = [_clean(full_name).upper()]
    if relation and father_name:
        parts.append(relation.upper().replace("/", ""))
        parts.append(_clean(father_name).upper())
    parts.append(code)
    return _underscore(" ".join(parts))


def first_name(full_name: str) -> str:
    words = [w for w in _clean(full_name).split(" ") if w]
    if not words:
        return "Client"
    letters = re.sub(r"[^A-Za-z\u0900-\u097F]", "", words[0])
    return (letters or words[0]).capitalize()


def word_case(word: str) -> str:
    """Capitalise the first letter; keep abbreviations fully in capitals."""
    if not word:
        return word
    if word.upper() in ABBREVIATIONS:
        return word.upper()
    if word.isupper() and len(word) <= 5 and word.isalpha() and len(word) > 1:
        return word  # user typed an abbreviation such as IEC
    return word[:1].upper() + word[1:].lower()


def description_label(description: str) -> str:
    words = _clean(description).split(" ")
    return "_".join(word_case(w) for w in words if w) or "Document"


def doc_label(doc_type: str, description: str | None = None,
              labels: dict[str, str] | None = None) -> str:
    labels = labels or DEFAULT_DOC_LABELS
    base = labels.get(doc_type, DEFAULT_DOC_LABELS.get(doc_type, doc_type))
    if doc_type in OTHER_TYPES:
        return f"{base}_{description_label(description or 'Document')}"
    return base


def file_name(label: str, client_first_name: str, code: str, extension: str,
              include_code: bool = True, page: int | None = None) -> str:
    """Build a file name.  page=None means a single-file document."""
    ext = extension if extension.startswith(".") else f".{extension}"
    parts = [label, client_first_name]
    if page is not None:
        parts.append(str(page))
    if include_code:
        parts.append(code)
    name = _underscore("_".join(p for p in parts if p))
    name = re.sub(INVALID_CHARS, "", name)
    return name + ext.lower()


def export_copy_name(stored_name: str, code: str) -> str:
    """Files copied out of the app always carry the client code."""
    stem, dot, ext = stored_name.rpartition(".")
    if not dot:
        stem, ext = stored_name, ""
    if stem.endswith(code):
        return stored_name
    return f"{stem}_{code}" + (f".{ext}" if ext else "")
