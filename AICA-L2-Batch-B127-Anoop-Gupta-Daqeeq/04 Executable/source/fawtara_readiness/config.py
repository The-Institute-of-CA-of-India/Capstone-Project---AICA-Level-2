"""Reference data and tunable settings.

Values marked ASSUMPTION are configurable defaults that each company
should confirm against its own policy or the current OTA specification.
"""

import json
import re
import sys
from pathlib import Path

RESOURCES = Path(__file__).resolve().parent / "resources" / "pint_om"
if not RESOURCES.exists() and hasattr(sys, "_MEIPASS"):
    # a patch without rule files uses the ones built into the exe
    RESOURCES = Path(sys._MEIPASS) / "fawtara_readiness" / "resources" / "pint_om"


def _codelist(name):
    """Official PINT OM 1.0.1 code list (imported from the OTA resource packs)."""
    try:
        return json.loads((RESOURCES / "codelists" / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


PINT_VERSION = (RESOURCES / "VERSION.txt").read_text(encoding="utf-8").strip() if (RESOURCES / "VERSION.txt").exists() else ""

# Oman VATIN: "OM" followed by exactly 10 digits (official rule IBR-003-OM).
VATIN_PATTERN = re.compile(r"^OM\d{10}$")

# Placeholder VATINs seen in legacy masters.
VATIN_DUMMY_PATTERN = re.compile(r"^OM(0{10}|1{10}|9{10}|1234567890|0123456789)$")

# Oman governorates (11): address information only. The OTA "country subdivision" list
# is a list of zones (Mainland Oman and the free / special economic zones), see ZONES below.
GOVERNORATES = {
    "Muscat": ["muscat", "masqat", "مسقط"],
    "Dhofar": ["dhofar", "dhufar", "salalah", "ظفار"],
    "Musandam": ["musandam", "khasab", "مسندم"],
    "Al Buraimi": ["al buraimi", "buraimi", "البريمي"],
    "Ad Dakhiliyah": ["ad dakhiliyah", "dakhiliyah", "al dakhiliya", "dakhiliya", "nizwa", "الداخلية"],
    "Al Batinah North": ["al batinah north", "north batinah", "batinah north", "sohar", "شمال الباطنة"],
    "Al Batinah South": ["al batinah south", "south batinah", "batinah south", "rustaq", "جنوب الباطنة"],
    "Ash Sharqiyah South": ["ash sharqiyah south", "south sharqiyah", "sharqiyah south", "sur", "جنوب الشرقية"],
    "Ash Sharqiyah North": ["ash sharqiyah north", "north sharqiyah", "sharqiyah north", "ibra", "شمال الشرقية"],
    "Ad Dhahirah": ["ad dhahirah", "dhahirah", "al dhahira", "ibri", "الظاهرة"],
    "Al Wusta": ["al wusta", "wusta", "duqm", "haima", "الوسطى"],
}
GOVERNORATE_LOOKUP = {alias: name for name, aliases in GOVERNORATES.items() for alias in aliases}

GCC_COUNTRIES = {"OM", "AE", "SA", "QA", "KW", "BH"}

# ISO 3166-1 alpha-2 codes: the official PINT OM code list (251 codes).
_COUNTRY_ROWS = _codelist("countries")
ISO_COUNTRIES = {r["id"] for r in _COUNTRY_ROWS} or {"OM", "AE", "SA", "QA", "KW", "BH"}
COUNTRY_NAMES = {r["name"].lower(): r["id"] for r in _COUNTRY_ROWS}

# Zones (CL-13-OM country subdivision): MO = Mainland Oman, SHRFZ, SEZAD, SLLFZ, AFZ, OTH.
ZONES = {r["id"]: r["name"].rstrip(".") for r in _codelist("zones")} or {"MO": "Mainland Oman"}
ZONE_ALIASES = {
    "mainland": "MO", "mainland oman": "MO", "oman mainland": "MO",
    "sohar free zone": "SHRFZ", "sohar fz": "SHRFZ", "duqm": "SEZAD", "sezad": "SEZAD",
    "special economic zone at duqm": "SEZAD", "salalah free zone": "SLLFZ", "salalah fz": "SLLFZ",
    "al mazunah free zone": "AFZ", "mazunah": "AFZ", "other": "OTH",
}

# Identifier types (CL-06-OM): CR, TIN, CID, PASNUM, OTHID, ICID, SZLN.
ID_SCHEMES = {r["id"]: r["name"].rstrip(".") for r in _codelist("identifier_schemes")} or {"CR": "Commercial Registration"}
ID_SCHEME_ALIASES = {
    "commercial registration": "CR", "cr no": "CR", "cr number": "CR", "civil id": "CID", "civil": "CID",
    "passport": "PASNUM", "passport number": "PASNUM", "other": "OTHID", "importer customs id": "ICID",
    "customs id": "ICID", "special zone licence": "SZLN", "special zone license": "SZLN",
    "tax identification number": "TIN", "tin": "TIN",
}

# IBAN lengths by country (ISO 13616). Oman: 23 characters (Central Bank of Oman).
IBAN_LENGTHS = {
    "OM": 23, "AE": 23, "SA": 24, "QA": 29, "KW": 30, "BH": 22, "JO": 30, "EG": 29, "LB": 28, "PK": 24,
    "GB": 22, "DE": 22, "FR": 27, "IT": 27, "ES": 24, "NL": 18, "BE": 16, "CH": 21, "TR": 26, "IE": 22,
    "SE": 24, "DK": 18, "NO": 15, "AT": 20, "PT": 25, "PL": 28, "GR": 27, "FI": 18, "LU": 20, "CY": 28,
    "MT": 31, "IQ": 23, "IL": 23, "MU": 30, "TN": 24, "SC": 31, "BR": 29, "UA": 29, "RO": 24, "CZ": 24,
}
COUNTRY_ALIASES = {
    "emirates": "AE", "gcc": "",
    "oman": "OM", "sultanate of oman": "OM", "uae": "AE", "united arab emirates": "AE",
    "ksa": "SA", "saudi arabia": "SA", "qatar": "QA", "kuwait": "KW", "bahrain": "BH",
    "india": "IN", "pakistan": "PK", "uk": "GB", "united kingdom": "GB", "usa": "US",
    "united states": "US", "china": "CN", "germany": "DE",
}

PLACEHOLDER_NAMES = re.compile(
    r"^\s*(cash|cash customer|cash sales|walk[- ]?in|test|testing|dummy|misc|miscellaneous|"
    r"sundry|general customer|one time customer|xxx+|n/?a|na|none|unknown|temp)\b",
    re.IGNORECASE,
)

NAME_NOTE_PATTERN = re.compile(
    r"(\bold\b|\bblocked\b|do not use|don'?t use|\bclosed\b|\bduplicate\b|\bdup\b|"
    r"\bnot in use\b|\binactive\b|\(\s*\d{6,}\s*\)|\b\d{8,}\b)",
    re.IGNORECASE,
)

GOVERNMENT_PATTERN = re.compile(
    r"(\bministry\b|\bauthority\b|\bmunicipality\b|\bgovernment\b|\broyal oman\b|"
    r"\bpublic authority\b|وزارة|هيئة|بلدية)",
    re.IGNORECASE,
)

# Words stripped before comparing names for duplicates.
LEGAL_WORDS = {
    "llc", "l.l.c", "saog", "saoc", "spc", "co", "company", "est", "establishment", "trading",
    "trdg", "and", "&", "the", "group", "intl", "international", "enterprises", "ent", "services",
    "srvs", "wll", "fze", "fzc", "ltd", "limited", "pvt", "partners", "bros",
}

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
OMAN_PHONE_PATTERN = re.compile(r"^(?:\+?968)?[2795]\d{7}$")   # ASSUMPTION: landline 2x, mobile 7x/9x, 5x
OMAN_POSTAL_PATTERN = re.compile(r"^\d{3}$")
CR_PATTERN = re.compile(r"^\d{6,8}$")                            # ASSUMPTION: confirm with MOCIIP format

DORMANT_YEARS = 3              # ASSUMPTION: company policy for dormant accounts
FUZZY_NAME_THRESHOLD = 92      # token-set similarity (0-100) for probable duplicates
FUZZY_MAX_BLOCK = 2500
MAIN_ENTITY = ""              # tie-break for the duplicate survivor (Settings); blank = none         # largest block compared pairwise


# ---- v3.0 payment controls (VND-08 / VND-09)
BIC_PATTERN = re.compile(r"^[A-Z]{4}([A-Z]{2})[A-Z0-9]{2}([A-Z0-9]{3})?$")
INTERMEDIARY_EXEMPT_COUNTRIES = set()      # set in Settings when Treasury confirms no intermediary is needed

# notes typed into names; removed before names are compared so "ABC LLC (OLD)" joins "ABC LLC".
# Only in brackets, after a dash, or as a known phrase, so "Closed Circuit LLC" keeps its name.
_NOTE_WORDS = r"(old|blocked|do not use|don'?t use|not in use|closed|duplicate|dup|inactive|obsolete|cancelled|canceled)"
NAME_NOTE_STRIP = re.compile(
    r"[\(\[]\s*" + _NOTE_WORDS + r"\b[^\)\]]*[\)\]]"          # (OLD), [blocked - dup]
    r"|\s[-\u2013\u2014/]+\s*" + _NOTE_WORDS + r"\b.*$"          # - DO NOT USE ...
    r"|\b(do not use|don'?t use|not in use)\b"                   # phrase anywhere
    r"|\s" + _NOTE_WORDS + r"\s*$",                               # trailing "OLD"
    re.IGNORECASE)
