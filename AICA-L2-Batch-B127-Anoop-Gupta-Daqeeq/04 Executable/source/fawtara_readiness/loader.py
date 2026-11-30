"""Load customer or vendor masters from Tally, Zoho Books, SAP, Oracle,
Dynamics or any spreadsheet export, and map them to one canonical schema.

Column headers differ between systems and versions, so mapping works by
synonyms. Always review the mapping sheet in the report, and pass a
mapping file (JSON) to override any guess.
"""

import json
import re
from pathlib import Path

import pandas as pd

CANONICAL_FIELDS = [
    "entity", "customer_code", "name_en", "name_ar", "vatin", "cr_number", "id_scheme", "id_value",
    "party_type", "country", "zone", "governorate", "city", "address", "address_line2", "address_line3",
    "postal_code", "phone", "email", "created_date", "last_txn_date", "status",
    # vendor master and cross-check (optional in a customer file)
    "iban", "bank_country", "reverse_charge", "wht_treatment", "intercompany",
    "beneficiary_swift", "intermediary_bank", "intermediary_swift",
]
REQUIRED_ANY = ("name_en", "vatin", "customer_code")      # a master must have at least two of these


class WrongFileError(ValueError):
    """The selected file is not a customer / vendor master (for example one of this app's own reports)."""


REPORT_SHEETS = {"summary", "error catalogue", "record risk ranking", "column mapping", "duplicate clusters",
                 "merge plan", "erp upload", "changes", "vat check", "detail", "findings", "cross-check"}

# Typical header variants. Tally and Zoho exports vary by version and localisation,
# so these are starting points, not a guarantee.
SYNONYMS = {
    "entity": ["entity", "company", "company code", "legal entity", "business unit", "bu", "opco",
               "organisation", "organization", "branch company"],
    "customer_code": ["customer code", "customer id", "customer no", "customer number", "account code",
                      "ledger code", "party code", "contact id", "vendor code", "vendor id", "supplier code",
                      "supplier id", "supplier no", "vendor no", "entity code", "code", "bp code", "kunnr", "lifnr"],
    "name_en": ["customer name", "supplier name", "vendor name", "name", "ledger name", "ledger", "party name",
                "display name", "legal name", "registration name",
                "company name", "account name", "vendor name", "contact name", "mailing name",
                "name (english)", "english name", "name_en", "name1"],
    "name_ar": ["arabic name", "name (arabic)", "name_ar", "customer name arabic", "اسم العميل",
                "الاسم", "name arabic", "ledger name arabic"],
    "vatin": ["vatin", "vat number", "vat no", "vat no.", "vat registration number", "vat reg no",
              "tax registration number", "trn", "vat tin", "tax id", "tax number", "vat id",
              "tax registration no", "vat registration no"],
    "cr_number": ["cr number", "cr no", "cr no.", "commercial registration", "commercial registration number",
                  "cr", "trade license", "trade licence", "registration number"],
    "party_type": ["party type", "customer type", "supplier type", "vendor type", "supplier category",
                   "vendor category", "customer category", "type", "category",
                   "registration type", "gst treatment", "vat treatment", "tax treatment", "b2b/b2c"],
    "country": ["country", "country code", "billing country", "country/region"],
    "governorate": ["governorate", "state", "region", "province", "billing state", "state/province",
                    "wilayat region"],
    "city": ["city", "town", "wilayat", "billing city", "city/town"],
    "address": ["address line 1", "address", "billing address", "street", "address1", "mailing address",
                "billing street", "street name", "address 1"],
    "address_line2": ["address line 2", "address2", "address 2", "street 2", "billing street 2",
                      "additional street", "additional street name", "area"],
    "address_line3": ["address line 3", "address3", "address 3", "street 3", "billing street 3", "po box",
                      "p.o. box", "p o box", "pobox"],
    "zone": ["zone", "zone code", "free zone", "special zone", "country subdivision", "country subdivision code",
             "subdivision code", "subentity code"],
    "id_scheme": ["identifier type", "id type", "identifier scheme", "id scheme", "identification type",
                  "scheme", "buyer identifier scheme", "party identifier type"],
    "id_value": ["identifier value", "identifier", "identifier number", "id number", "identification number", "party identifier",
                 "buyer identifier", "civil id", "passport number", "szln", "special zone licence number"],
    "iban": ["iban", "iban number", "bank iban", "beneficiary iban", "bank account iban"],
    "bank_country": ["bank country", "bank country code", "beneficiary bank country"],
    "reverse_charge": ["reverse charge", "rcm", "reverse charge applicable", "rcm applicable",
                       "reverse charge treatment"],
    "wht_treatment": ["wht treatment", "wht", "withholding tax", "wht category", "withholding tax category",
                      "wht code"],
    "beneficiary_swift": ["beneficiary swift", "beneficiary bic", "swift code", "swift", "bic", "bank swift",
                          "swift/bic", "bic code", "bank swift code"],
    "intermediary_bank": ["intermediary bank", "intermediary bank name", "correspondent bank",
                          "correspondent bank name", "intermediary"],
    "intermediary_swift": ["intermediary swift", "intermediary bic", "intermediary swift code",
                           "correspondent swift", "correspondent bic", "intermediary bank swift"],
    "intercompany": ["intercompany", "intercompany code", "ic code", "trading partner", "related party",
                     "related party code"],
    "postal_code": ["postal code", "post code", "postcode", "zip", "zip code", "pincode", "pin code",
                    "billing code"],
    "phone": ["phone", "telephone", "mobile", "mobile no", "phone no", "contact number", "tel",
              "mobile phone", "work phone"],
    "email": ["email", "e-mail", "email id", "email address", "mail"],
    "created_date": ["created date", "created on", "creation date", "date created", "created time",
                     "opening date"],
    "last_txn_date": ["last transaction date", "last invoice date", "last txn date", "last activity",
                      "last sale date", "last billed"],
    "status": ["status", "active", "blocked", "is active", "account status", "inactive"],
}


def _norm_header(h) -> str:
    return re.sub(r"[\s_]+", " ", str(h).strip().lower())


def suggest_mapping(columns):
    """Return {canonical_field: source_column} using exact synonym matches first,
    then 'contains' matches. Each source column is used at most once."""
    norm = {_norm_header(c): c for c in columns}
    mapping, used = {}, set()
    for field in CANONICAL_FIELDS:
        for syn in SYNONYMS[field]:
            src = norm.get(_norm_header(syn))
            if src is not None and src not in used:
                mapping[field] = src
                used.add(src)
                break
    for field in CANONICAL_FIELDS:
        if field in mapping:
            continue
        for nh, src in norm.items():
            if src in used:
                continue
            if any(_norm_header(syn) in nh for syn in SYNONYMS[field] if len(syn) > 3):
                mapping[field] = src
                used.add(src)
                break
    return mapping


def read_any(path: Path, sheet=None) -> pd.DataFrame:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(path, sheet_name=sheet or 0, dtype=str)
    for enc in ("utf-8-sig", "utf-16", "cp1256", "latin-1"):   # cp1256 = Windows Arabic
        try:
            return pd.read_csv(path, dtype=str, encoding=enc, keep_default_na=False)
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise ValueError(f"Could not decode {path.name}")


def guard_file(path: Path):
    """Refuse this app's own reports and exports, which are sometimes picked by mistake."""
    path = Path(path)
    name = path.name.lower()
    if name.startswith(("daqeeq_", "fawtara_readiness_", "findings_filtered_", "merge_plan_", "erp_update_", "progress_",
                        "vat_check_", "crosscheck_", "einvoice_check_")):
        raise WrongFileError(f"'{path.name}' is a report produced by this app, not a master file. "
                             "Please choose the customer or vendor master exported from your ERP.")
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True)
            names = {n.strip().lower() for n in wb.sheetnames}
            wb.close()
        except Exception:  # noqa: BLE001
            return
        if len(names & REPORT_SHEETS) >= 3:
            raise WrongFileError(f"'{path.name}' looks like a Daqeeq / Fawtara Readiness report (sheets: "
                                 f"{', '.join(sorted(names & REPORT_SHEETS))}). Please choose the master file.")


def load_master(path: Path, mapping_file: Path = None, default_entity: str = "ENTITY-1", sheet=None):
    """Load a master file. Returns (canonical DataFrame, mapping used, unmapped source columns)."""
    guard_file(path)
    raw = read_any(path, sheet)
    mapping = suggest_mapping(raw.columns)
    if sum(1 for f in REQUIRED_ANY if f in mapping) < 2 and not mapping_file:
        raise WrongFileError(
            "The columns in this file were not recognised as a customer or vendor master. "
            f"Found: {', '.join(map(str, list(raw.columns)[:12]))}. Expected headers such as Customer Name, "
            "VAT Number and Customer Code (see the input template), or supply a column-mapping file.")
    if mapping_file:
        override = json.loads(Path(mapping_file).read_text(encoding="utf-8"))
        for k, v in override.items():
            if k in CANONICAL_FIELDS:
                if v and v in list(raw.columns):
                    mapping[k] = v
                else:
                    mapping.pop(k, None)          # "not in my file"
        if sum(1 for f in REQUIRED_ANY if f in mapping) < 2:
            raise WrongFileError("The column mapping must include at least two of: legal name, VAT number, party code.")

    df = pd.DataFrame(index=raw.index)
    for field in CANONICAL_FIELDS:
        src = mapping.get(field)
        df[field] = raw[src].astype(str) if src in raw.columns else ""
    df = df.fillna("").replace({"nan": "", "None": "", "NaT": ""})
    if (df["entity"].str.strip() == "").all():
        df["entity"] = default_entity
    df.insert(0, "record_id", [f"R{i + 1:06d}" for i in range(len(df))])

    # Data minimisation: unmapped columns are not carried forward.
    unmapped = [c for c in raw.columns if c not in mapping.values()]
    return df, mapping, unmapped
