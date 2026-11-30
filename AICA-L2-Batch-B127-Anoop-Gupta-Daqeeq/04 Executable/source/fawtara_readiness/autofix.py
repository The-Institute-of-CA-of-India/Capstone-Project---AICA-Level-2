"""Proposed corrections.

Auto    : mechanical clean-ups with one correct answer (spaces, VATIN formatting,
          ISO country code, governorate spelling, phone and email format).
Review  : changes that need a person to confirm (reclassification, blocking a
          dormant record, moving Arabic text out of the English name field).

Nothing is written back to the ERP. The app exports an update file and a
corrected copy of the master for approval and re-testing.
"""

import pandas as pd

from . import config
from .arabic import has_arabic, translate_name

FIX_COLS = ["record_id", "entity", "customer_code", "name_en", "field", "current_value",
            "proposed_value", "rule", "kind", "approved"]

# canonical field -> column header used in the corrected master (same as the input template)
TEMPLATE_HEADERS = {
    "entity": "Entity", "customer_code": "Party Code", "name_en": "Legal Name", "name_ar": "Arabic Name",
    "vatin": "VAT Number", "cr_number": "CR Number", "id_scheme": "Identifier Type", "id_value": "Identifier Value",
    "party_type": "Party Type", "country": "Country", "zone": "Zone", "governorate": "Governorate",
    "city": "City", "address": "Address Line 1", "address_line2": "Address Line 2",
    "address_line3": "Address Line 3", "postal_code": "Post Code", "phone": "Phone", "email": "Email",
    "created_date": "Created Date", "last_txn_date": "Last Transaction Date", "status": "Status",
    "iban": "IBAN", "bank_country": "Bank Country", "reverse_charge": "Reverse Charge",
    "wht_treatment": "WHT Treatment", "intercompany": "Intercompany Code",
}


def nz_iban_ok(v):
    from .normalise import iban_check
    return iban_check(v)[0]


def _row(r, field, cur, new, rule, kind):
    return {"record_id": r["record_id"], "entity": r["entity"], "customer_code": r["customer_code"],
            "name_en": r["name_en"], "field": field, "current_value": "" if cur is None else str(cur),
            "proposed_value": new, "rule": rule, "kind": kind, "approved": "No"}


def propose_fixes(p: pd.DataFrame, findings: pd.DataFrame, records: pd.DataFrame) -> pd.DataFrame:
    out = []
    codes = findings.groupby("record_id")["code"].agg(set).to_dict() if len(findings) else {}
    action = dict(zip(records["record_id"], records["action"]))
    for r in p.to_dict("records"):
        rid = r["record_id"]
        rc = codes.get(rid, set())
        raw_v = str(r["vatin"]).strip()
        if r["_vatin"] and raw_v != r["_vatin"] and config.VATIN_PATTERN.match(r["_vatin"]) \
                and not config.VATIN_DUMMY_PATTERN.match(r["_vatin"]):
            out.append(_row(r, "vatin", raw_v, r["_vatin"], "VATIN formatting (VAT-06)", "Auto"))
        if r["name_en"] and str(r["name_en_raw"]) != r["name_en"]:
            out.append(_row(r, "name_en", r["name_en_raw"], r["name_en"], "Name spacing (NAM-03)", "Auto"))
        gov_raw = str(r["governorate"]).strip()
        if r["_gov"] and gov_raw != r["_gov"]:
            out.append(_row(r, "governorate", gov_raw, r["_gov"], "Governorate standard name", "Auto"))
        c_raw = str(r["country"]).strip()
        if r["_country"] and c_raw != r["_country"]:
            out.append(_row(r, "country", c_raw, r["_country"], "Country ISO code", "Auto"))
        ph_raw = str(r["phone"]).strip()
        if r["_phone"] and config.OMAN_PHONE_PATTERN.match(r["_phone"]):
            digits = r["_phone"][-8:]
            std = f"+968 {digits}"
            if ph_raw != std:
                out.append(_row(r, "phone", ph_raw, std, "Phone format +968", "Auto"))
        z_raw = str(r["zone"]).strip()
        if r["_zone"] and r["_zone_ok"] and z_raw != r["_zone"]:
            out.append(_row(r, "zone", z_raw, r["_zone"], "Zone code (CL-13-OM)", "Auto"))
        ids_raw = str(r["id_scheme"]).strip()
        if r["_idscheme"] and not r["_idscheme"].startswith("?") and ids_raw != r["_idscheme"]:
            out.append(_row(r, "id_scheme", ids_raw, r["_idscheme"], "Identifier type code (CL-06-OM)", "Auto"))
        ib_raw = str(r["iban"]).strip()
        if r["_iban"] and ib_raw != r["_iban"] and nz_iban_ok(r["_iban"]):
            out.append(_row(r, "iban", ib_raw, r["_iban"], "IBAN without spaces", "Auto"))
        em = str(r["email"]).strip()
        if em and config.EMAIL_PATTERN.match(em) and em != em.lower():
            out.append(_row(r, "email", em, em.lower(), "Email lower case", "Auto"))

        # ---- review items
        if "CLS-03" in rc or ("CLS-01" in rc and config.GOVERNMENT_PATTERN.search(r["name_en"] or r["name_ar"] or "")):
            out.append(_row(r, "party_type", r["party_type"], "B2G", "Government body to B2G (CLS-03)", "Review"))
        if "CLS-02" in rc:
            out.append(_row(r, "party_type", r["party_type"], "B2B", "Consumer with VATIN to B2B (CLS-02)", "Review"))
        if "NAM-06" in rc and has_arabic(r["name_en"]) and not r["name_ar"]:
            out.append(_row(r, "name_ar", "", r["name_en"], "Move Arabic text to Arabic name (NAM-06)", "Review"))
            out.append(_row(r, "name_en", r["name_en"], translate_name(r["name_en"])[0],
                            "English name from offline translation (NAM-06)", "Review"))
        if "ADR-08" in rc:
            out.append(_row(r, "zone", "", "MO", "Zone missing: Mainland Oman unless in a free zone (ADR-08)", "Review"))
        if action.get(rid) == "Block (dormant): do not clean":
            out.append(_row(r, "status", r["status"], "Blocked", "Block dormant record (LIF-01)", "Review"))
    df = pd.DataFrame(out, columns=FIX_COLS)
    if len(df):
        df = df.sort_values(["kind", "rule", "entity", "customer_code"]).reset_index(drop=True)
    return df


def corrected_master(p: pd.DataFrame, fixes: pd.DataFrame) -> pd.DataFrame:
    """The input master (canonical fields) with approved fixes applied, using template headers."""
    base = p[["record_id"] + list(TEMPLATE_HEADERS)].copy()
    base["name_en"] = p["name_en_raw"]
    ok = fixes[fixes["approved"] == "Yes"]
    idx = {rid: i for i, rid in enumerate(base["record_id"])}
    for f in ok.itertuples(index=False):
        i = idx.get(f.record_id)
        if i is not None:
            base.iat[i, base.columns.get_loc(f.field)] = f.proposed_value
    return base.drop(columns=["record_id"]).rename(columns=TEMPLATE_HEADERS)


def erp_update_rows(fixes: pd.DataFrame) -> pd.DataFrame:
    """One row per record, one column per changed field (approved only): the ERP upload layout."""
    ok = fixes[fixes["approved"] == "Yes"]
    if ok.empty:
        return pd.DataFrame(columns=["Entity", "Customer Code"])
    wide = ok.pivot_table(index=["entity", "customer_code"], columns="field", values="proposed_value",
                          aggfunc="last").reset_index()
    wide.columns.name = None
    return wide.rename(columns={k: TEMPLATE_HEADERS.get(k, k) for k in wide.columns}).fillna("")
