"""Cleaning and normalisation helpers (English and Arabic)."""

import re
import unicodedata

from . import config

_ARABIC_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_ARABIC_CHARS = re.compile(r"[؀-ۿ]")
_LATIN_CHARS = re.compile(r"[A-Za-z]")
_NON_PRINTABLE = re.compile(r"[\x00-\x1F\x7F​-‏‪-‮﻿]")
_MULTISPACE = re.compile(r"\s{2,}")
_PUNCT = re.compile(r"[^\w\s؀-ۿ]")


def clean_text(s: str) -> str:
    s = "" if s is None else str(s)
    s = _NON_PRINTABLE.sub("", s)
    s = _MULTISPACE.sub(" ", s)
    return s.strip()


def has_arabic(s: str) -> bool:
    return bool(_ARABIC_CHARS.search(s or ""))


def has_latin(s: str) -> bool:
    return bool(_LATIN_CHARS.search(s or ""))


def normalise_arabic(s: str) -> str:
    s = clean_text(s)
    s = _ARABIC_DIACRITICS.sub("", s)
    s = re.sub("[إأآٱ]", "ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    s = _PUNCT.sub(" ", s)
    s = re.sub(r"\b(شركة|مؤسسة|ش\s*م\s*م|ش\s*م\s*ع\s*ع|للتجارة|التجارية)\b", " ", s)
    return _MULTISPACE.sub(" ", s).strip()


def name_key(s: str) -> str:
    """Comparable English name: upper case, no punctuation, no legal words."""
    s = unicodedata.normalize("NFKC", clean_text(s)).lower()
    s = config.NAME_NOTE_STRIP.sub(" ", s)            # "(OLD)", "- DO NOT USE" are notes, not part of the name
    s = s.replace("&", " and ").replace(".", "")   # L.L.C. -> llc, S.A.O.G -> saog
    s = _PUNCT.sub(" ", s)
    tokens = [t for t in s.split() if t not in config.LEGAL_WORDS]
    # unify common Arabic article spellings in transliteration: al-, el-, al
    tokens = [re.sub(r"^(el|al)(?=[a-z]{3,})", "al ", t).strip() for t in tokens]
    return " ".join(" ".join(tokens).split()).upper()


def clean_vatin(s: str) -> str:
    return re.sub(r"[\s\-./]", "", clean_text(s)).upper()


def clean_phone(s: str) -> str:
    digits = re.sub(r"\D", "", clean_text(s))
    if digits.startswith("00968"):
        digits = digits[2:]
    return digits


def country_code(s: str) -> str:
    v = clean_text(s)
    if not v:
        return ""
    up = v.upper()
    if up in config.ISO_COUNTRIES:
        return up
    low = v.lower()
    if low in config.COUNTRY_ALIASES:
        return config.COUNTRY_ALIASES[low]
    return config.COUNTRY_NAMES.get(low, "")


def governorate(s: str) -> str:
    v = clean_text(s).lower()
    if not v:
        return ""
    if v in config.GOVERNORATE_LOOKUP:
        return config.GOVERNORATE_LOOKUP[v]
    for alias, name in config.GOVERNORATE_LOOKUP.items():
        if len(alias) > 4 and alias in v:
            return name
    return ""


def party_type(s: str) -> str:
    """Map ERP-specific labels to B2B, B2B-NR (business, not VAT registered), B2G, B2C or ''."""
    v = clean_text(s).lower().replace("_", " ")
    if not v:
        return ""
    if any(k in v for k in ("not registered", "unregistered", "non registered", "non-registered", "b2b-nr")):
        return "B2B-NR"
    if any(k in v for k in ("b2g", "government", "govt", "public sector", "ministry")):
        return "B2G"
    if any(k in v for k in ("b2c", "consumer", "individual", "retail", "walk in", "walk-in")):
        return "B2C"
    if any(k in v for k in ("b2b", "business", "registered", "corporate", "company", "trade", "wholesale",
                            "supplier", "vendor", "foreign", "overseas", "non-resident", "local")):
        return "B2B"
    return ""


def is_active(s: str) -> bool:
    v = clean_text(s).lower()
    return not any(k in v for k in ("block", "inactive", "closed", "disabled", "suspend")) and v not in ("no", "false", "0", "n")


# ---- v2.0: zones, identifier types, IBAN, yes/no flags

def zone(s: str):
    """(code, recognised) for a zone value; '' when blank."""
    v = clean_text(s)
    if not v:
        return "", True
    up = v.upper()
    if up in config.ZONES:
        return up, True
    alias = config.ZONE_ALIASES.get(v.lower())
    return (alias, True) if alias else (up, False)


def id_scheme(s: str):
    v = clean_text(s)
    if not v:
        return ""
    up = v.upper().replace(" ", "")
    if up in config.ID_SCHEMES:
        return up
    return config.ID_SCHEME_ALIASES.get(v.lower(), "?" + v)


def clean_iban(s: str) -> str:
    return re.sub(r"[\s\-./]", "", clean_text(s)).upper()


def iban_check(s: str):
    """(ok, reason) using ISO 13616 length and the mod-97 check digits."""
    v = clean_iban(s)
    if not v:
        return False, "blank"
    if not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]+$", v):
        return False, "invalid characters"
    cc = v[:2]
    if cc not in config.ISO_COUNTRIES:
        return False, f"unknown country {cc}"
    need = config.IBAN_LENGTHS.get(cc)
    if need and len(v) != need:
        return False, f"length {len(v)} (expected {need} for {cc})"
    if not need and not 15 <= len(v) <= 34:
        return False, f"length {len(v)}"
    num = "".join(str(int(ch, 36)) for ch in v[4:] + v[:4])
    if int(num) % 97 != 1:
        return False, "check digits do not match"
    return True, "valid"


def yes_no(s: str) -> str:
    """'Y', 'N' or '' from free text such as Yes, No, RCM, Not applicable, Exempt."""
    v = clean_text(s).lower()
    if not v:
        return ""
    if v in ("y", "yes", "true", "1", "rcm", "applicable", "reverse charge") or v.startswith("yes"):
        return "Y"
    return "N"
