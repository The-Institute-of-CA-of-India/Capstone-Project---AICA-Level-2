"""Format checks for PAN, GSTIN, email, mobile numbers and FRN.

Each function returns True/False (or a cleaned value / None) so it can be reused by the
setup wizard, the client screens and the bulk import.
"""
import re

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
# GSTIN = 2-digit state code + PAN + entity number (1-9/A-Z) + 'Z' + check character
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FRN_RE = re.compile(r"^[0-9]{6}[A-Z]$")          # ICAI firm registration no., e.g. 012345C
TIME_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")  # 24-hour HH:MM

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# State/UT codes 01-38, plus 97 (other territory) and 99 (centre jurisdiction).
VALID_STATE_CODES = {f"{n:02d}" for n in range(1, 39)} | {"97", "99"}


def clean(value):
    """Trim spaces; treat None as empty text."""
    return (value or "").strip()


def is_valid_pan(pan):
    return bool(PAN_RE.match(clean(pan).upper()))


def gstin_check_char(first14):
    """Work out the 15th (check) character of a GSTIN from its first 14 characters.

    The GSTN method: alternate characters are multiplied by 1 and 2, each product is
    split into 'quotient + remainder' of 36 and added up; the check character is
    whatever brings the total up to the next multiple of 36.
    """
    total = 0
    for i, ch in enumerate(first14):
        product = GSTIN_CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return GSTIN_CHARS[(36 - total % 36) % 36]


def is_valid_gstin(gstin):
    gstin = clean(gstin).upper()
    if not GSTIN_RE.match(gstin) or gstin[:2] not in VALID_STATE_CODES:
        return False
    return gstin[14] == gstin_check_char(gstin[:14])


def gstin_matches_pan(gstin, pan):
    """Characters 3 to 12 of a GSTIN are the holder's PAN."""
    return clean(gstin).upper()[2:12] == clean(pan).upper()


def is_valid_email(email):
    return bool(EMAIL_RE.match(clean(email)))


def is_valid_frn(frn):
    return bool(FRN_RE.match(clean(frn).upper()))


def is_valid_time(text):
    return bool(TIME_RE.match(clean(text)))


def normalise_mobile(number):
    """Keep digits only. Returns the digits if 10-15 long (with or without country code), else None."""
    digits = re.sub(r"\D", "", clean(number))
    return digits if 10 <= len(digits) <= 15 else None


# The 4th letter of a PAN shows the holder's status.
PAN_LETTER_FOR_TYPE = {"individual": "P", "HUF": "H", "firm": "F", "LLP": "F", "company": "C", "trust": "T"}


def pan_matches_type(pan, client_type):
    """True if the PAN's 4th letter fits the client type (or there is no PAN to check)."""
    pan = clean(pan).upper()
    expected = PAN_LETTER_FOR_TYPE.get(client_type)
    return not pan or not expected or (len(pan) > 3 and pan[3] == expected)


def type_from_pan(pan, name=""):
    """Guess the client type from the PAN's 4th letter. 'F' is a firm, or an LLP if the name says so."""
    pan = clean(pan).upper()
    if not is_valid_pan(pan):
        return None
    letter = pan[3]
    if letter == "F":
        return "LLP" if "LLP" in clean(name).upper().split() else "firm"
    return {"P": "individual", "H": "HUF", "C": "company", "T": "trust"}.get(letter)


def cell_text(value):
    """Text from an Excel/Word cell. Excel stores phone numbers as numbers (9876543210.0) - undo that."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def with_country_code(number, country_code):
    """WhatsApp numbers are stored in wa.me format: country code + number, digits only.
    A 10-digit number gets the firm's country code added; longer ones already have one."""
    digits = normalise_mobile(number)
    if digits and len(digits) == 10:
        digits = country_code + digits
    return digits


def is_valid_phone(number):
    """Office phone: digits plus optional + - ( ) and spaces, 6 to 15 digits."""
    text = clean(number)
    digits = re.sub(r"\D", "", text)
    return bool(re.match(r"^[0-9+\-() ]+$", text)) and 6 <= len(digits) <= 15
