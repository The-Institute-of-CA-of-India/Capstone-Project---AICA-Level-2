"""Record-level checks. Each finding carries one error code from the catalogue.

v2.0: aligned with the official PINT OM 1.0.1 rules (see catalogue.rule_ref) and
run per master type: Customer (buyer side), Vendor (supplier side) or
Own entity (your group companies as seller).
"""

from datetime import datetime
from types import SimpleNamespace

import pandas as pd

from . import config
from . import normalise as nz
from .catalogue import applies_to


def _parse_dates(s: pd.Series) -> pd.Series:
    """ISO dates first; anything else read day-first (the GCC convention)."""
    iso = pd.to_datetime(s, errors="coerce", format="ISO8601")
    rest = iso.isna() & s.astype(str).str.strip().ne("")
    if rest.any():
        iso[rest] = pd.to_datetime(s[rest], errors="coerce", dayfirst=True, format="mixed")
    return iso


def prepare(df: pd.DataFrame, as_of: datetime = None) -> pd.DataFrame:
    """Add normalised helper columns used by checks, duplicates and scoring."""
    as_of = pd.Timestamp(as_of or datetime.now())
    p = df.copy()
    for col in ("address_line2", "address_line3", "zone", "id_scheme", "id_value", "iban", "bank_country",
                "reverse_charge", "wht_treatment", "intercompany", "beneficiary_swift", "intermediary_bank",
                "intermediary_swift"):
        if col not in p.columns:
            p[col] = ""
    p["name_en_raw"] = p["name_en"].astype(str)
    for col in ("name_en", "name_ar", "city", "address", "address_line2", "address_line3", "customer_code",
                "entity", "email", "cr_number", "id_value", "wht_treatment", "intercompany", "beneficiary_swift",
                "intermediary_bank", "intermediary_swift"):
        p[col] = p[col].map(nz.clean_text)
    p["_vatin"] = p["vatin"].map(nz.clean_vatin)
    p["_phone"] = p["phone"].map(nz.clean_phone)
    p["_country"] = p["country"].map(nz.country_code)
    p["_gov"] = p["governorate"].map(nz.governorate)
    zr = p["zone"].map(nz.zone)
    p["_zone"] = [z for z, _ in zr]
    p["_zone_ok"] = [ok for _, ok in zr]
    p["_idscheme"] = p["id_scheme"].map(nz.id_scheme)
    p["_iban"] = p["iban"].map(nz.clean_iban)
    p["_bank_cc"] = [nz.country_code(b) or (i[:2] if i[:2] in config.ISO_COUNTRIES else "")
                     for b, i in zip(p["bank_country"], p["_iban"])]
    p["_rcm"] = p["reverse_charge"].map(nz.yes_no)
    p["_ptype"] = p["party_type"].map(nz.party_type)
    p["_active"] = p["status"].map(nz.is_active)
    p["_key"] = p["name_en"].map(nz.name_key)
    p["_key_ar"] = p["name_ar"].map(nz.normalise_arabic)
    p["_last_txn"] = _parse_dates(p["last_txn_date"])
    p["_created"] = _parse_dates(p["created_date"])
    ref = p["_last_txn"].fillna(p["_created"])
    p["_dormant"] = p["_active"] & ref.notna() & ((as_of - ref).dt.days > 365 * config.DORMANT_YEARS)
    # Omani party: country OM, or blank country with an OM VATIN, an Omani governorate or an Omani zone
    p["_omani"] = (p["_country"] == "OM") | (
        (p["_country"] == "") & ((p["_vatin"].str.startswith("OM")) | (p["_gov"] != "") | (p["_zone"] != ""))
    )
    return p


def _f(row, code, field, value="", proposed=""):
    return {
        "record_id": row.record_id, "entity": row.entity, "customer_code": row.customer_code,
        "code": code, "field": field, "current_value": value, "proposed_value": proposed,
    }


def record_checks(p: pd.DataFrame, master_type: str = "Customer") -> list:
    vendor, own = master_type == "Vendor", master_type == "Own entity"
    seller = vendor or own                     # seller-side rules (IBR-006/010/011-OM)
    findings = []

    def add(r, code, *a):
        if applies_to(code, master_type):
            findings.append(_f(r, code, *a))

    for r in (SimpleNamespace(**d) for d in p.to_dict("records")):
        name = r.name_en
        b2c = r._ptype == "B2C" and not seller
        is_gov = bool(config.GOVERNMENT_PATTERN.search(name or "") or config.GOVERNMENT_PATTERN.search(r.name_ar or ""))
        foreign = r._country not in ("", "OM")

        # ---- Party name
        if not name and not r.name_ar:
            add(r, "NAM-01", "name_en")
        else:
            if name and config.PLACEHOLDER_NAMES.search(name):
                add(r, "NAM-02", "name_en", name)
            if name and config.NAME_NOTE_PATTERN.search(name):
                add(r, "NAM-05", "name_en", name)
            if name and nz.has_arabic(name) and not nz.has_latin(name):
                add(r, "NAM-06", "name_en", name, "move to name_ar")
            if r.name_ar and nz.has_latin(r.name_ar) and not nz.has_arabic(r.name_ar):
                add(r, "NAM-06", "name_ar", r.name_ar, "move to name_en")
            if r._omani and not r.name_ar and (seller or r._ptype in ("B2B", "B2G", "B2B-NR")):
                add(r, "NAM-04", "name_ar")
        orig = r.name_en_raw
        if orig is not None and orig != name and name:
            add(r, "NAM-03", "name_en", orig, name)

        # ---- VAT identification (IBR-003-OM: OM + exactly 10 digits)
        v, raw_v = r._vatin, str(r.vatin)
        if v:
            if config.VATIN_DUMMY_PATTERN.match(v):
                add(r, "VAT-03", "vatin", raw_v)
            elif v.startswith("OM") and not config.VATIN_PATTERN.match(v):
                add(r, "VAT-02", "vatin", raw_v)
            elif not v.startswith("OM") and (r._omani or r._country == ""):
                add(r, "VAT-02", "vatin", raw_v)
            elif raw_v.strip() != v and config.VATIN_PATTERN.match(v):
                add(r, "VAT-06", "vatin", raw_v, v)
            if v.startswith("OM") and foreign:
                add(r, "VAT-04", "vatin/country", f"{raw_v} / {r.country}")
        elif own or (r._omani and r._ptype == "B2B" and not is_gov):
            add(r, "VAT-01", "vatin")

        # ---- Registration and identifiers (IBR-016-OM, CL-06-OM)
        has_id = bool(r.id_value) or bool(r.cr_number)
        if r.id_value and (not r._idscheme or r._idscheme.startswith("?")):
            add(r, "REG-04", "id_scheme", r.id_scheme, "CR / TIN / CID / PASNUM / OTHID / ICID / SZLN")
        if not v and not has_id and not b2c and r._ptype != "" and not (name and config.PLACEHOLDER_NAMES.search(name)):
            add(r, "REG-03", "vatin/identifier")
        cr = r.cr_number
        if r._omani and r._ptype in ("B2B", "B2B-NR") and not cr and not is_gov and not (r.id_value and r._idscheme == "CR"):
            add(r, "REG-01", "cr_number")
        elif cr and not config.CR_PATTERN.match(cr):
            add(r, "REG-02", "cr_number", cr)

        # ---- Address and zone (IBR-019-OM buyer / IBR-010-OM seller; CL-13-OM; IBR-150..152-OM)
        need_full = seller or not b2c
        if need_full:
            if not r.address or not r.city:
                add(r, "ADR-01", "address/city", " / ".join(x for x in (r.address, r.city) if x))
            elif not r.address_line2 or not r.address_line3:
                add(r, "ADR-05", "address_line2/3")
            pc = nz.clean_text(r.postal_code)
            if not pc:
                add(r, "ADR-06", "postal_code")
        pc = nz.clean_text(r.postal_code)
        if r._omani and pc and not config.OMAN_POSTAL_PATTERN.match(pc):
            add(r, "ADR-04", "postal_code", pc)
        if not r._country:
            add(r, "ADR-03", "country", r.country)
        if r._zone and not r._zone_ok:
            add(r, "ADR-02", "zone", r.zone, "MO / SHRFZ / SEZAD / SLLFZ / AFZ / OTH")
        elif r._zone and r._zone != "MO" and not (r._idscheme == "SZLN" and r.id_value):
            add(r, "ADR-07", "id_value", r.zone, "SZLN")
        elif not r._zone and r._omani and need_full:
            add(r, "ADR-08", "zone", "", "MO")

        # ---- Classification
        if not r._ptype:
            add(r, "CLS-01", "party_type", r.party_type, "B2G" if is_gov else "")
        elif r._ptype == "B2C" and v and config.VATIN_PATTERN.match(v):
            add(r, "CLS-02", "party_type", r.party_type, "B2B")
        if r._ptype and r._ptype != "B2G" and is_gov:
            add(r, "CLS-03", "party_type", r.party_type, "B2G")

        # ---- Contact
        if r.email and not config.EMAIL_PATTERN.match(r.email):
            add(r, "CON-01", "email", r.email)
        if r._phone and r._omani and not config.OMAN_PHONE_PATTERN.match(r._phone):
            add(r, "CON-02", "phone", r.phone)
        if not r.email and not r._phone:
            add(r, "CON-03", "email/phone")
        if seller and not r._phone:
            add(r, "CON-04", "phone")

        # ---- Supplier tax and payments
        if vendor:
            if r._rcm == "Y" and r._country == "OM":
                add(r, "VND-01", "reverse_charge", r.reverse_charge, "N")
            if foreign and r._rcm == "":
                add(r, "VND-02", "reverse_charge")
            if foreign and not r.wht_treatment:
                add(r, "VND-03", "wht_treatment")
            if r._iban:
                ok, why = nz.iban_check(r._iban)
                if not ok:
                    add(r, "VND-04", "iban", r.iban, why)
                elif r._country and r._bank_cc and r._bank_cc != r._country:
                    add(r, "VND-06", "iban/country", f"{r._iban[:2]} account / {r._country} supplier")
            elif r._active and not r._dormant:
                add(r, "VND-07", "iban")
            if foreign and r._country not in config.INTERMEDIARY_EXEMPT_COUNTRIES:
                missing = [lab for lab, v in (("beneficiary SWIFT", r.beneficiary_swift),
                                              ("intermediary bank", r.intermediary_bank),
                                              ("intermediary SWIFT", r.intermediary_swift)) if not str(v).strip()]
                if missing:
                    add(r, "VND-08", "intermediary_bank", "", "missing: " + ", ".join(missing))
            for fld in ("beneficiary_swift", "intermediary_swift"):
                code_ = str(getattr(r, fld)).replace(" ", "").upper()
                if code_:
                    m = config.BIC_PATTERN.match(code_)
                    if not m or m.group(1) not in config.ISO_COUNTRIES:
                        add(r, "VND-09", fld, getattr(r, fld))

        # ---- Lifecycle
        if r._dormant:
            last = r._last_txn if pd.notna(r._last_txn) else r._created
            add(r, "LIF-01", "last_txn_date", str(last.date()) if pd.notna(last) else "")
        if not r.customer_code:
            add(r, "LIF-02", "customer_code")
    return findings


def shared_iban_findings(p: pd.DataFrame) -> list:
    """VND-05: one IBAN on suppliers with different names (vendor master only)."""
    out = []
    sub = p[p["_iban"] != ""]
    sub = sub[sub["_iban"].duplicated(keep=False)]
    for iban, g in sub.groupby("_iban"):
        if g["_key"].nunique() > 1:
            for r in g.itertuples(index=False):
                out.append({"record_id": r.record_id, "entity": r.entity, "customer_code": r.customer_code,
                            "code": "VND-05", "field": "iban", "current_value": iban,
                            "proposed_value": f"{g['_key'].nunique()} suppliers share this IBAN"})
    return out
