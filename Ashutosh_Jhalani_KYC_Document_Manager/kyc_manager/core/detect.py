"""Identify the document type from OCR text and pull out its details.

Every extraction is only a suggestion: staff confirm or correct it on screen.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

# ---------------------------------------------------------------- patterns
PAN_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
AADHAAR_RE = re.compile(r"(?<!\d)(\d{4}\s?\d{4}\s?\d{4})(?!\d)")
EPIC_RE = re.compile(r"\b([A-Z]{3}[0-9]{7})\b")
PASSPORT_RE = re.compile(r"\b([A-Z][0-9]{7})\b")
DL_RE = re.compile(r"\b([A-Z]{2}[-\s]?[0-9]{2}[-\s]?(?:19|20)[0-9]{2}[-\s]?[0-9]{7})\b")
IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
GSTIN_LOOSE_RE = re.compile(r"\b([0-9OIL]{2}[A-Z]{5}[0-9OIL]{4}[A-Z][1-9A-Z][Z2][0-9A-Z])\b")
PAN_LOOSE_RE = re.compile(r"\b([A-Z]{5}[0-9OIL]{4}[A-Z])\b")
_TO_DIGIT = str.maketrans({"O": "0", "I": "1", "L": "1"})
UDYAM_RE = re.compile(r"\b(UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7})\b", re.I)
FSSAI_RE = re.compile(r"(?<!\d)([0-9]{14})(?!\d)")
SANSTHAN_RE = re.compile(r"\b([0-9]{4}[A-Z]?[0-9]{4,8})\b")
ACCOUNT_RE = re.compile(r"(?:A/?C|ACCOUNT)\s*(?:NO|NUMBER)?\.?\s*[:\-]?\s*([0-9]{9,18})", re.I)
DATE_RE = re.compile(r"\b(\d{2})[/\-.](\d{2})[/\-.](\d{4})\b")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")

KEYWORDS = {
    "PAN": ["INCOME TAX DEPARTMENT", "PERMANENT ACCOUNT NUMBER", "आयकर विभाग", "स्थायी लेखा"],
    "AADHAAR": ["GOVERNMENT OF INDIA", "UNIQUE IDENTIFICATION", "AADHAAR", "भारत सरकार",
                "आधार", "VID", "ENROLMENT"],
    "VOTER_ID": ["ELECTION COMMISSION", "ELECTOR", "निर्वाचन", "EPIC"],
    "PASSPORT": ["REPUBLIC OF INDIA", "PASSPORT", "पासपोर्ट", "P<IND"],
    "DL": ["DRIVING LICENCE", "DRIVING LICENSE", "TRANSPORT DEPARTMENT", "UNION OF INDIA",
           "LICENCE NO", "COV"],
    "CANCELLED_CHEQUE": ["CANCELLED", "CHEQUE", "PAY", "OR BEARER", "RUPEES"],
    "PASSBOOK": ["PASSBOOK", "PASS BOOK", "CUSTOMER ID", "CIF"],
    "BANK_STATEMENT": ["STATEMENT OF ACCOUNT", "ACCOUNT STATEMENT", "OPENING BALANCE",
                       "CLOSING BALANCE", "TRANSACTION"],
    "GST": ["FORM GST REG-06", "REGISTRATION CERTIFICATE", "GOODS AND SERVICES TAX", "GSTIN"],
    "UDYAM": ["UDYAM REGISTRATION", "UDYAM", "MSME", "MINISTRY OF MICRO"],
    "FSSAI": ["FOOD SAFETY", "FSSAI", "FOOD BUSINESS OPERATOR"],
    "SHOP_ACT": ["SHOP", "ESTABLISHMENT", "SHOPS AND ESTABLISHMENTS", "दुकान", "स्थापन"],
    "SANSTHAN_AADHAAR": ["SANSTHAN AADHAAR", "संस्थान आधार", "BHAMASHAH", "SANSTHAN"],
}

NOT_NAME_WORDS = {
    "INCOME", "TAX", "DEPARTMENT", "GOVT", "GOVERNMENT", "INDIA", "OF", "PERMANENT",
    "ACCOUNT", "NUMBER", "CARD", "SIGNATURE", "NAME", "FATHER", "FATHERS", "DATE",
    "BIRTH", "DOB", "MALE", "FEMALE", "MOTHER", "UNIQUE", "IDENTIFICATION", "AUTHORITY",
    "ADDRESS", "AADHAAR", "YEAR", "ISSUE", "VID", "THE", "REPUBLIC", "ELECTION",
    "COMMISSION", "IDENTITY", "ELECTOR", "PHOTO", "GENDER", "HELP", "WWW", "UIDAI",
    "DRIVING", "LICENCE", "LICENSE", "UNION", "REGISTRATION", "CERTIFICATE", "FORM",
    "BANK", "STATEMENT", "PASSPORT", "VALID", "GOVT.",
}

RELATION_PREFIXES = [
    ("WO", re.compile(r"\b(?:W\s*/\s*O|WIFE\s+OF|पत्नी)\s*[:\-.]?\s*(.+)", re.I)),
    ("CO", re.compile(r"\b(?:C\s*/\s*O|CARE\s+OF|केयर\s+ऑफ|द्वारा)\s*[:\-.]?\s*(.+)", re.I)),
    ("SO", re.compile(r"\b(?:S\s*/\s*O|SON\s+OF|पुत्र)\s*[:\-.]?\s*(.+)", re.I)),
    ("DO", re.compile(r"\b(?:D\s*/\s*O|DAUGHTER\s+OF|पुत्री)\s*[:\-.]?\s*(.+)", re.I)),
]


# ---------------------------------------------------------------- Verhoeff
_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
      [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
      [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
      [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
      [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
      [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
      [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
      [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def verhoeff_valid(number: str) -> bool:
    digits = re.sub(r"\D", "", number or "")
    if len(digits) != 12 or digits[0] in "01":
        return False
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


# ---------------------------------------------------------------- validators
def valid_pan(pan: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", (pan or "").strip().upper()))


def valid_mobile(mobile: str) -> bool:
    digits = re.sub(r"\D", "", mobile or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    return bool(MOBILE_RE.match(digits))


def normalise_mobile(mobile: str) -> str:
    digits = re.sub(r"\D", "", mobile or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    return digits


def parse_date(text: str) -> date | None:
    if not text:
        return None
    text = text.strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    m = DATE_RE.search(text)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


def iso(d: date | None) -> str:
    return d.isoformat() if d else ""


def display_date(value: str | None) -> str:
    d = parse_date(value or "")
    return d.strftime("%d/%m/%Y") if d else ""


# ---------------------------------------------------------------- results
@dataclass
class Detection:
    doc_type: str | None
    confidence: int  # 0-100
    scores: dict = field(default_factory=dict)
    fields: dict = field(default_factory=dict)


def _fix_ids(text: str) -> str:
    """Correct common OCR slips (O for 0, I/L for 1) inside PAN and GSTIN numbers."""
    def gst(m):
        t = m.group(1)
        return t[:2].translate(_TO_DIGIT) + t[2:7] + t[7:11].translate(_TO_DIGIT) + t[11:13] + "Z" + t[14]

    def pan(m):
        t = m.group(1)
        return t[:5] + t[5:9].translate(_TO_DIGIT) + t[9]

    text = GSTIN_LOOSE_RE.sub(gst, text)
    return PAN_LOOSE_RE.sub(pan, text)


def _upper(text: str) -> str:
    return _fix_ids((text or "").upper())


def score_types(text: str) -> dict[str, int]:
    up = _upper(text)
    scores: dict[str, int] = {}
    for doc_type, words in KEYWORDS.items():
        scores[doc_type] = sum(12 for w in words if w.upper() in up)
    if PAN_RE.search(up) and ("INCOME" in up or "PERMANENT" in up):
        scores["PAN"] += 40
    elif PAN_RE.search(up):
        scores["PAN"] += 10
    if any(verhoeff_valid(m.group(1)) for m in AADHAAR_RE.finditer(up)):
        scores["AADHAAR"] += 45
    if EPIC_RE.search(up):
        scores["VOTER_ID"] += 25
    if "P<IND" in up.replace(" ", ""):
        scores["PASSPORT"] += 45
    elif PASSPORT_RE.search(up) and "PASSPORT" in up:
        scores["PASSPORT"] += 25
    if DL_RE.search(up):
        scores["DL"] += 35
    if GSTIN_RE.search(up):
        scores["GST"] += 35 if "REG-06" in up or "REGISTRATION CERTIFICATE" in up else 10
    if UDYAM_RE.search(up):
        scores["UDYAM"] += 50
    if FSSAI_RE.search(up) and ("FOOD" in up or "FSSAI" in up):
        scores["FSSAI"] += 35
    if IFSC_RE.search(up):
        for t in ("CANCELLED_CHEQUE", "PASSBOOK", "BANK_STATEMENT"):
            scores[t] += 15
        if "CANCEL" in up:
            scores["CANCELLED_CHEQUE"] += 25
    # Aadhaar text also says "Government of India"; don't let it win on a PAN/DL
    if scores.get("PAN", 0) >= 40:
        scores["AADHAAR"] = max(0, scores["AADHAAR"] - 12)
    return scores


def detect(text: str) -> Detection:
    scores = score_types(text)
    best = max(scores, key=scores.get) if scores else None
    top = scores.get(best, 0) if best else 0
    if top < 20:
        return Detection(None, 0, scores, {})
    ranked = sorted(scores.values(), reverse=True)
    margin = ranked[0] - (ranked[1] if len(ranked) > 1 else 0)
    confidence = max(20, min(99, 35 + top // 2 + margin // 2))
    det = Detection(best, confidence, scores)
    det.fields = extract(best, text)
    return det


def type_mismatch(chosen: str, text: str) -> str | None:
    """Warn when staff picked a type that doesn't match what the scan looks like."""
    det = detect(text)
    if det.doc_type and det.doc_type != chosen and det.confidence >= 60:
        if det.scores.get(chosen, 0) < det.scores[det.doc_type] / 2:
            return det.doc_type
    return None


# ---------------------------------------------------------------- extraction
def _lines(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", ln).strip() for ln in (text or "").splitlines() if ln.strip()]


def _is_name_line(line: str) -> bool:
    clean = re.sub(r"[^A-Za-z .]", "", line).strip()
    if len(clean) < 3 or len(clean) != len(line.strip()):
        return False
    words = [w for w in re.split(r"[ .]+", clean.upper()) if w]
    if not words or len(words) > 6:
        return False
    if any(w in NOT_NAME_WORDS for w in words):
        return False
    return all(len(w) >= 1 for w in words) and sum(len(w) for w in words) >= 3


def _name_case(name: str) -> str:
    return " ".join(w.capitalize() for w in re.sub(r"\s+", " ", name).strip().split(" "))


def _value_after(lines: list[str], label_re: str) -> str:
    for i, ln in enumerate(lines):
        if re.search(label_re, ln, re.I):
            tail = re.split(label_re, ln, flags=re.I)[-1]
            tail = re.sub(r"^[\s:/\-]+", "", tail)
            tail = re.sub(r"^[\u0900-\u097F\s/]+", "", tail)  # drop Hindi label text
            if _is_name_line(tail):
                return tail
            for nxt in lines[i + 1:i + 3]:
                if _is_name_line(nxt):
                    return nxt
    return ""


def _dates(text: str) -> list[date]:
    out = []
    for m in DATE_RE.finditer(text or ""):
        try:
            out.append(date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
        except ValueError:
            continue
    return out


def _date_after(text: str, label_re: str) -> date | None:
    m = re.search(label_re + r"[^0-9]{0,40}(\d{2}[/\-.]\d{2}[/\-.]\d{4})", text or "", re.I)
    return parse_date(m.group(1)) if m else None


def extract_pan(text: str) -> dict:
    up = _upper(text)
    lines = _lines(up)
    out: dict = {}
    m = PAN_RE.search(up)
    if m:
        out["pan"] = m.group(1)
    name = _value_after(lines, r"\bNAME\b(?!.*FATHER)")
    father = _value_after(lines, r"FATHER'?S?\s*NAME")
    if not name:
        # old format: name, father's name, then DOB under the department header
        cands = [ln for ln in lines if _is_name_line(ln)]
        if cands:
            name = cands[0]
            if len(cands) > 1 and not father:
                father = cands[1]
    if name and father and name == father:
        father = ""
    dob = _date_after(up, r"(?:DATE OF BIRTH|DOB|जन्म)")
    if not dob:
        ds = _dates(up)
        dob = ds[0] if ds else None
    out["full_name"] = _name_case(name) if name else ""
    out["father_name"] = _name_case(father) if father else ""
    out["dob"] = iso(dob)
    return out


def extract_relation(text: str) -> tuple[str, str]:
    """Find W/O, C/O, S/O, D/O at the start of the Aadhaar address."""
    for ln in _lines(text):
        for rel, rx in RELATION_PREFIXES:
            m = rx.search(ln)
            if m:
                value = re.split(r"[,;]", m.group(1))[0]
                value = re.sub(r"[^A-Za-z\u0900-\u097F .]", "", value).strip()
                if len(value) >= 3:
                    return rel, _name_case(value) if value.isascii() else value
    return "", ""


def extract_aadhaar(text: str) -> dict:
    up = _upper(text)
    lines = _lines(text)
    out: dict = {}
    numbers = [re.sub(r"\D", "", m.group(1)) for m in AADHAAR_RE.finditer(up)]
    valid = [n for n in numbers if verhoeff_valid(n)]
    if valid:
        out["aadhaar"] = valid[0]
    elif numbers:
        out["aadhaar"] = numbers[0]
        out["aadhaar_unverified"] = True
    dob = _date_after(up, r"(?:DOB|DATE OF BIRTH|जन्म तिथि|जन्म)")
    if not dob:
        y = re.search(r"YEAR OF BIRTH\s*[:\-]?\s*((?:19|20)\d{2})", up)
        if y:
            out["year_of_birth"] = y.group(1)
    out["dob"] = iso(dob)
    gender = ""
    if re.search(r"\bFEMALE\b|महिला", text, re.I):
        gender = "Female"
    elif re.search(r"\bMALE\b|पुरुष", text, re.I):
        gender = "Male"
    out["gender"] = gender
    # name = the English line just above the DOB / gender line
    name = ""
    for i, ln in enumerate(lines):
        if re.search(r"DOB|DATE OF BIRTH|YEAR OF BIRTH|जन्म", ln, re.I):
            for prev in reversed(lines[max(0, i - 3):i]):
                if _is_name_line(prev):
                    name = prev
                    break
            if name:
                break
    out["name"] = _name_case(name) if name else ""
    # address = text after "Address"
    addr = ""
    m = re.search(r"(?:ADDRESS|पता)\s*[:\-]?\s*(.+?)(?:\n\s*\n|\d{4}\s?\d{4}\s?\d{4}|$)",
                  text, re.I | re.S)
    if m:
        addr = re.sub(r"\s+", " ", m.group(1)).strip(" ,")
    out["address"] = addr[:300]
    rel, rel_name = extract_relation(addr or text)
    out["relation"] = rel
    out["relation_name"] = rel_name
    return out


def extract_generic(doc_type: str, text: str) -> dict:
    up = _upper(text)
    out: dict = {}
    if doc_type == "VOTER_ID":
        m = EPIC_RE.search(up)
        out["doc_number"] = m.group(1) if m else ""
    elif doc_type == "PASSPORT":
        m = PASSPORT_RE.search(up)
        out["doc_number"] = m.group(1) if m else ""
        exp = _date_after(up, r"(?:DATE OF EXPIRY|EXPIRY|समाप्ति)")
        if not exp:
            ds = sorted(_dates(up))
            exp = ds[-1] if ds else None
        out["expiry_date"] = iso(exp)
        out["issue_date"] = iso(_date_after(up, r"(?:DATE OF ISSUE|जारी करने)"))
    elif doc_type == "DL":
        m = DL_RE.search(up)
        out["doc_number"] = re.sub(r"[\s]", "", m.group(1)) if m else ""
        exp = _date_after(up, r"(?:VALID TILL|VALIDITY|VALID UPTO|NT\))")
        if not exp:
            ds = sorted(_dates(up))
            exp = ds[-1] if ds else None
        out["expiry_date"] = iso(exp)
    elif doc_type in ("CANCELLED_CHEQUE", "PASSBOOK", "BANK_STATEMENT"):
        m = ACCOUNT_RE.search(up)
        out["doc_number"] = m.group(1) if m else ""
        i = IFSC_RE.search(up)
        out["ifsc"] = i.group(1) if i else ""
    elif doc_type == "GST":
        m = GSTIN_RE.search(up)
        out["doc_number"] = m.group(1) if m else ""
        tn = re.search(r"TRADE NAME[^\n:]*[:\-]?\s*([^\n]+)", up)
        out["trade_name"] = tn.group(1).strip().title() if tn else ""
        out["registration_date"] = iso(_date_after(up, r"(?:DATE OF LIABILITY|DATE OF VALIDITY|FROM)"))
    elif doc_type == "UDYAM":
        m = UDYAM_RE.search(up)
        out["doc_number"] = m.group(1).upper() if m else ""
        tn = re.search(r"NAME OF (?:THE )?ENTERPRISE[^\n:]*[:\-]?\s*([^\n]+)", up)
        out["trade_name"] = tn.group(1).strip().title() if tn else ""
        out["registration_date"] = iso(_date_after(up, r"DATE OF (?:UDYAM )?REGISTRATION"))
    elif doc_type == "FSSAI":
        m = FSSAI_RE.search(up)
        out["doc_number"] = m.group(1) if m else ""
        exp = _date_after(up, r"(?:VALID UPTO|VALID UP TO|VALIDITY|EXPIRY)")
        out["expiry_date"] = iso(exp)
    elif doc_type == "SHOP_ACT":
        m = re.search(r"(?:REGISTRATION|REG\.?|CERTIFICATE)\s*(?:NO|NUMBER)\.?\s*[:\-]?\s*([A-Z0-9/\-]{5,})", up)
        out["doc_number"] = m.group(1) if m else ""
        out["expiry_date"] = iso(_date_after(up, r"(?:VALID UPTO|VALID TILL|VALIDITY|EXPIRY)"))
    elif doc_type == "SANSTHAN_AADHAAR":
        m = re.search(r"(?:SANSTHAN AADHAAR|संस्थान आधार)[^\n0-9]*([0-9A-Z]{8,16})", up)
        out["doc_number"] = m.group(1) if m else ""
    # name printed on the document, for the PAN name cross-check
    out["name_on_document"] = labelled_name(up)
    return out


def labelled_name(up: str) -> str:
    for ln in _lines(up):
        if re.search(r"FATHER|MOTHER|HUSBAND|TRADE|ENTERPRISE|BANK|BRANCH", ln):
            continue
        m = re.search(r"NAME\s*(?:OF\s+(?:THE\s+)?(?:HOLDER|PROPRIETOR|APPLICANT))?\s*[:\-]\s*(.+)", ln)
        if m:
            value = re.sub(r"[^A-Z .]", "", m.group(1)).strip()
            if _is_name_line(value):
                return _name_case(value)
    return ""


def extract(doc_type: str | None, text: str) -> dict:
    if doc_type == "PAN":
        return extract_pan(text)
    if doc_type == "AADHAAR":
        return extract_aadhaar(text)
    if doc_type:
        return extract_generic(doc_type, text)
    return {}


def name_similarity(a: str, b: str) -> int:
    from rapidfuzz import fuzz

    if not a or not b:
        return 100
    return int(fuzz.token_set_ratio(a.upper(), b.upper()))
