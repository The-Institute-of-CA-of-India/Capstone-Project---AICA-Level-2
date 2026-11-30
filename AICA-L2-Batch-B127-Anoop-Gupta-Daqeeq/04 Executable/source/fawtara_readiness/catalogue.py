"""Error catalogue: every anomaly the engine can raise.

Version 2.0 is aligned with the official PINT OM 1.0.1 validation rules
(Oman Tax Authority resource packs). Where a check mirrors an official rule,
`rule_ref` names it, so every finding can be traced to the rule an e-invoice
would fail.

Severity reflects the likely effect on a Fawtara e-invoice:
    Critical  a fatal validation rule fails: the invoice is rejected
    High      likely rejection or warning, or a material tax / payment risk
    Medium    data quality issue that weakens matching, reporting or controls
    Low       hygiene; fix when convenient

`applies` lists the master types a check runs on:
    C = Customer master (buyer side), V = Vendor master (supplier side),
    E = Own entities (your group companies as seller).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorDef:
    code: str
    category: str
    severity: str
    title: str
    fawtara_impact: str
    fix: str
    owner: str
    auto_fixable: bool = False
    rule_ref: str = ""
    applies: str = "CVE"
    payment_only: bool = False      # payment control, not an OTA rejection risk: excluded from the readiness score


SEVERITY_WEIGHT = {"Critical": 40, "High": 20, "Medium": 8, "Low": 2}
SEVERITY_ORDER = ["Critical", "High", "Medium", "Low"]
MASTER_TYPES = {"Customer": "C", "Vendor": "V", "Own entity": "E"}

CATEGORIES = {
    "VAT": "VAT identification",
    "NAM": "Party name",
    "ADR": "Address and zone",
    "CLS": "Party classification",
    "REG": "Registration and identifiers",
    "CON": "Contact details",
    "DUP": "Duplicates",
    "LIF": "Record lifecycle",
    "VND": "Supplier tax and payments",
}

_DEFS = [
    # ---- VAT identification
    ErrorDef("VAT-01", "VAT", "Critical", "VATIN missing for an Omani VAT-registered party",
             "Registered buyers need their VATIN on full tax invoices; the seller VATIN is mandatory on every invoice",
             "Obtain the VAT certificate or confirm the party is not registered and reclassify it",
             "AR task force", rule_ref="IBR-016-OM / IBR-006-OM"),
    ErrorDef("VAT-02", "VAT", "Critical", "VATIN format invalid (must be OM followed by exactly 10 digits)",
             "Fails the official VATIN format rule; invoice rejected",
             "Correct from the VAT certificate; verify on the OTA VATIN lookup",
             "AR task force", rule_ref="IBR-003-OM"),
    ErrorDef("VAT-03", "VAT", "Critical", "Placeholder or dummy VATIN",
             "A dummy number may pass the format check but reports the wrong party to the OTA",
             "Replace with the real VATIN or clear it and reclassify the party",
             "AR task force", rule_ref="IBR-003-OM"),
    ErrorDef("VAT-04", "VAT", "High", "Omani VATIN on a non-Omani party",
             "Country and tax identifier contradict each other; transaction type may be wrong",
             "Confirm the party's country of establishment and correct country or VATIN",
             "Tax team", rule_ref="IBR-160-OM"),
    ErrorDef("VAT-05", "VAT", "High", "Same VATIN used by different party names",
             "One VATIN must map to one legal person; reporting to the OTA will be inconsistent",
             "Confirm the legal entity; merge records or correct the wrong VATIN",
             "Tax team"),
    ErrorDef("VAT-06", "VAT", "Medium", "VATIN formatting (spaces, lower case, punctuation)",
             "Fails the strict format rule until cleaned",
             "Apply the proposed cleaned value", "Master data team", auto_fixable=True, rule_ref="IBR-003-OM"),
    # ---- Party name
    ErrorDef("NAM-01", "NAM", "Critical", "Party name missing",
             "Buyer and seller names are mandatory on every invoice",
             "Populate the legal name from the CR or VAT certificate", "AR task force", rule_ref="ibr-006 / ibr-007"),
    ErrorDef("NAM-02", "NAM", "High", "Placeholder or test name (CASH, TEST, DUMMY, MISC)",
             "Generic parties cannot be identified on a tax invoice",
             "Block the record; move transactions to the proper party or the simplified invoice flow",
             "AR task force"),
    ErrorDef("NAM-03", "NAM", "Low", "Extra spaces or non-printable characters in name",
             "Cosmetic, but breaks exact matching and duplicate checks",
             "Apply the proposed cleaned value", "Master data team", auto_fixable=True),
    ErrorDef("NAM-04", "NAM", "Medium", "Arabic name missing for an Omani party",
             "Bilingual records support matching with OTA data and Arabic invoice copies",
             "Add the Arabic legal name from the CR certificate", "Master data team"),
    ErrorDef("NAM-05", "NAM", "Medium", "Internal notes inside the name (OLD, BLOCKED, DO NOT USE, phone numbers)",
             "Notes print on the invoice as part of the legal name",
             "Move notes to a remarks field; block the record if obsolete", "Master data team"),
    ErrorDef("NAM-06", "NAM", "Medium", "Wrong script in name field (Arabic in English field or the reverse)",
             "Field content does not match its purpose; matching and printing affected",
             "Move the text to the correct field", "Master data team"),
    # ---- Address and zone
    ErrorDef("ADR-01", "ADR", "Critical", "Address line 1 or city missing",
             "Address line 1 and city are mandatory for the buyer on full tax invoices and for every seller",
             "Populate from the CR certificate or customer confirmation", "AR task force",
             rule_ref="IBR-019-OM / IBR-010-OM"),
    ErrorDef("ADR-02", "ADR", "High", "Zone code not in the official list (MO, SHRFZ, SEZAD, SLLFZ, AFZ, OTH)",
             "Country subdivision codes are validated against the OTA code list",
             "Select a valid zone code", "Master data team", rule_ref="CL-13-OM"),
    ErrorDef("ADR-03", "ADR", "High", "Country missing or not a valid ISO 3166 code",
             "The country code is mandatory and drives domestic, GCC, export and reverse-charge treatment",
             "Set the ISO 3166 alpha-2 country code", "Master data team", rule_ref="ibr-009 / ibr-011"),
    ErrorDef("ADR-04", "ADR", "Low", "Post code in an unusual format for Oman (expected 3 digits)",
             "Minor; may indicate a PO Box typed in the post code field",
             "Correct the post code; keep the PO Box in address line 3", "Master data team"),
    ErrorDef("ADR-05", "ADR", "Critical", "Address line 2 or line 3 missing",
             "Address lines 1, 2 and 3 are all mandatory on full tax invoices (buyer) and every invoice (seller)",
             "Complete the address: line 2 (area, way) and line 3 (PO Box)", "AR task force",
             rule_ref="IBR-019-OM / IBR-010-OM"),
    ErrorDef("ADR-06", "ADR", "Critical", "Post code missing",
             "The post code is mandatory with the address on full tax invoices and every seller address",
             "Add the post code", "AR task force", rule_ref="IBR-019-OM / IBR-010-OM"),
    ErrorDef("ADR-07", "ADR", "High", "Free-zone party without a Special Zone Licence Number (SZLN)",
             "Special zone supplies need the SZLN identifier for parties outside Mainland Oman",
             "Record the SZLN with identifier type SZLN", "Tax team", rule_ref="IBR-151-OM / IBR-152-OM"),
    ErrorDef("ADR-08", "ADR", "Low", "Zone not recorded for an Omani party",
             "The zone (Mainland or a free zone) is required on special zone supplies",
             "Record MO for mainland parties or the free-zone code", "Master data team", rule_ref="IBR-150-OM"),
    # ---- Party classification
    ErrorDef("CLS-01", "CLS", "High", "Party type missing (B2B, B2G, B2C)",
             "Party type decides which invoice type, rules and fields apply",
             "Classify the party", "AR task force"),
    ErrorDef("CLS-02", "CLS", "Medium", "Party classified B2C but holds a VATIN",
             "A registered business treated as a consumer may get a simplified invoice in error",
             "Reclassify as B2B or B2G", "AR task force", applies="C"),
    ErrorDef("CLS-03", "CLS", "Medium", "Government body not classified as B2G",
             "B2G flows follow a separate onboarding phase and rules",
             "Reclassify as B2G", "AR task force", applies="CV"),
    # ---- Registration and identifiers
    ErrorDef("REG-01", "REG", "Medium", "CR number missing for an Omani business",
             "Weakens party identification and KYC; the CR is the fallback identifier when there is no VATIN",
             "Add the CR number from the certificate", "Master data team"),
    ErrorDef("REG-02", "REG", "Low", "CR number not numeric or outside the expected length",
             "Likely typing error", "Correct the CR number", "Master data team"),
    ErrorDef("REG-03", "REG", "Critical", "No VATIN and no buyer identifier",
             "A full tax invoice needs either the buyer VATIN or a buyer identifier (CR, Civil ID, passport, other)",
             "Record the CR number, or the identifier with its type", "AR task force", rule_ref="IBR-016-OM", applies="C"),
    ErrorDef("REG-04", "REG", "High", "Identifier type missing or not in the official list",
             "Identifier types must be CR, TIN, CID, PASNUM, OTHID, ICID or SZLN",
             "Set the identifier type from the official list", "Master data team", rule_ref="CL-06-OM"),
    # ---- Contact
    ErrorDef("CON-01", "CON", "Low", "Email address invalid",
             "Delivery of invoice copies may fail", "Correct the email", "AR task force"),
    ErrorDef("CON-02", "CON", "Low", "Oman phone number invalid",
             "Contact quality; also used for duplicate checks", "Correct the phone to +968 and 8 digits", "AR task force"),
    ErrorDef("CON-03", "CON", "Low", "No email and no phone",
             "No way to resolve invoice disputes quickly", "Add at least one contact", "AR task force", applies="C"),
    ErrorDef("CON-04", "CON", "High", "Telephone missing for a seller",
             "The seller's telephone is mandatory on every invoice, including self-billed invoices you issue for suppliers",
             "Add the supplier or entity telephone number", "AP task force", rule_ref="IBR-011-OM", applies="VE"),
    # ---- Duplicates
    ErrorDef("DUP-01", "DUP", "High", "Exact duplicate: different codes with the same name, VAT or CR number (within or across entities)",
             "Same party on two codes splits balances and invoices; for suppliers, risk of paying twice",
             "Merge into one surviving code; block the other", "Master data team"),
    ErrorDef("DUP-02", "DUP", "Medium", "Probable duplicate: different codes with a similar name, same phone or Arabic name (within or across entities)",
             "Likely the same party recorded twice", "Review the cluster; merge if confirmed", "Master data team"),
    ErrorDef("DUP-03", "DUP", "Medium", "Same party across entities with conflicting VATIN or name",
             "Group companies deal with the same party under different identities",
             "Agree a golden record and align all entities", "Group master data owner"),
    ErrorDef("DUP-04", "DUP", "Medium", "Possible duplicate: same name but different CR numbers (check CR)",
             "May be one party on two codes, or separate legal entities in the customer's group",
             "Check the CR certificates; merge if it is the same legal entity, otherwise keep both and note why",
             "Master data team"),
    # ---- Lifecycle
    ErrorDef("LIF-01", "LIF", "Low", "Dormant but still active (no transaction in 3+ years)",
             "Not a rejection risk today, but adds noise and fraud exposure",
             "Block the record; exclude it from clean-up effort", "Master data team", applies="CV"),
    ErrorDef("LIF-02", "LIF", "Medium", "Party code missing",
             "Record cannot be referenced reliably in the ERP", "Assign a code", "Master data team", applies="CV"),
    # ---- Supplier tax and payments (vendor master)
    ErrorDef("VND-01", "VND", "High", "Reverse charge flagged on an Omani supplier",
             "Reverse charge invoices for imported services must have a non-Omani seller",
             "Remove the reverse-charge flag or correct the supplier's country", "Tax team",
             rule_ref="IBR-160-OM", applies="V"),
    ErrorDef("VND-02", "VND", "High", "Foreign supplier without a reverse-charge treatment",
             "Services from non-resident suppliers are usually taxed under the reverse charge by the Omani buyer",
             "Record the reverse-charge treatment (Yes / No with reason)", "Tax team", applies="V"),
    ErrorDef("VND-03", "VND", "High", "Foreign supplier without a withholding-tax treatment",
             "10% WHT applies to royalties, management fees, services and similar payments to non-residents without a PE, subject to treaties",
             "Record the WHT category or treaty relief", "Tax team", applies="V"),
    ErrorDef("VND-04", "VND", "Critical", "IBAN invalid (length, country or check digits)",
             "Payments fail or go to the wrong account; Oman IBANs are 23 characters",
             "Obtain a bank letter and correct the IBAN", "Treasury", applies="V"),
    ErrorDef("VND-05", "VND", "Critical", "Same IBAN on different suppliers",
             "Classic sign of bank-detail fraud or a mis-keyed account",
             "Verify both suppliers' bank letters by call-back before any payment", "Treasury", applies="V"),
    ErrorDef("VND-06", "VND", "High", "Bank country differs from the supplier's country",
             "An Omani supplier paid to a foreign account (or the reverse) is a payment-fraud red flag",
             "Confirm the bank details with the supplier by call-back", "Treasury", applies="V"),
    ErrorDef("VND-07", "VND", "Medium", "IBAN missing for an active supplier",
             "Payments need manual bank details each time", "Add the IBAN from a bank letter", "AP task force",
             applies="V"),
    ErrorDef("VND-08", "VND", "High", "Foreign supplier without intermediary bank details",
             "Payment readiness (not an OTA rule): cross-border payments can be returned or delayed",
             "Add the beneficiary bank SWIFT/BIC, intermediary bank name and intermediary SWIFT/BIC from the "
             "supplier's bank letter", "Treasury", applies="V", payment_only=True,
             rule_ref="Payment control"),
    ErrorDef("VND-09", "VND", "Medium", "SWIFT/BIC code malformed",
             "Payment readiness (not an OTA rule): the bank cannot route the payment",
             "Correct the code: 8 or 11 characters, letters 5-6 = bank country", "Treasury", applies="V",
             payment_only=True, rule_ref="ISO 9362"),
]

CATALOGUE = {d.code: d for d in _DEFS}
PAYMENT_ONLY = {d.code for d in _DEFS if d.payment_only}

# ---- Owner list of values (editable in the app's Settings tab)
DEFAULT_OWNERS = list(dict.fromkeys(d.owner for d in _DEFS))
OWNER_OVERRIDES = {}


def owner_of(code: str) -> str:
    """Current owner for an error code: the user's assignment, else the default."""
    return OWNER_OVERRIDES.get(code) or CATALOGUE[code].owner


def set_owner_overrides(mapping: dict):
    OWNER_OVERRIDES.clear()
    OWNER_OVERRIDES.update({k: str(v).strip() for k, v in (mapping or {}).items()
                            if k in CATALOGUE and str(v or "").strip()})


def applies_to(code: str, master_type: str) -> bool:
    return MASTER_TYPES.get(master_type, "C") in CATALOGUE[code].applies


def catalogue_rows(master_type=None):
    """Catalogue as a list of dicts for reporting (optionally only the codes for one master type)."""
    return [
        {
            "Code": d.code,
            "Category": CATEGORIES[d.category],
            "Severity": d.severity,
            "Error": d.title,
            "Fawtara impact": d.fawtara_impact,
            "Official rule": d.rule_ref,
            "How to fix": d.fix,
            "Owner": owner_of(d.code),
            "Auto-fixable": "Yes" if d.auto_fixable else "No",
            "Applies to": ", ".join(k for k, v in MASTER_TYPES.items() if v in d.applies),
        }
        for d in _DEFS if master_type is None or applies_to(d.code, master_type)
    ]
