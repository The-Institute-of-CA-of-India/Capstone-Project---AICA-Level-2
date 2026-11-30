"""Which master-data field feeds which PINT OM 1.0.1 invoice field, and the
official rules that check it. Shown as the 'Field map' sheet of every report.

IBT numbers follow the PINT / EN 16931 business-term numbering used in the
OTA rule texts; BTOM terms are Oman-specific.
"""

FIELD_MAP = [
    # field, label, buyer term (customer master), seller term (vendor / own entity), rules, required when
    ("name_en", "Legal name", "IBT-044 Buyer name", "IBT-027 Seller name", "ibr-006, ibr-007",
     "Always"),
    ("vatin", "VAT number (VATIN)", "IBT-048 Buyer VAT identifier; IBT-049 electronic address (scheme 0248)",
     "IBT-031 Seller VAT identifier; IBT-034 electronic address (scheme 0248)",
     "IBR-003-OM, IBR-006-OM, IBR-016-OM, IBR-017-OM", "Seller: always (except import / RCM self-invoices). Buyer: registered parties"),
    ("cr_number", "CR number", "IBT-046 Buyer identifier (type CR)", "IBT-029 Seller identifier (type CR)",
     "IBR-016-OM, CL-06-OM", "Buyer without a VATIN on a full tax invoice"),
    ("id_scheme", "Identifier type", "IBT-046-1 Buyer identifier scheme", "IBT-029-1 Seller identifier scheme",
     "CL-06-OM", "Whenever an identifier is given (CR, TIN, CID, PASNUM, OTHID, ICID, SZLN)"),
    ("id_value", "Identifier value", "IBT-046 Buyer identifier", "IBT-029 Seller identifier",
     "IBR-016-OM, IBR-151-OM, IBR-152-OM, IBR-153-OM", "No VATIN; free-zone party (SZLN); importer (ICID)"),
    ("address", "Address line 1", "IBT-050 Buyer address line 1", "IBT-035 Seller address line 1",
     "IBR-019-OM, IBR-010-OM", "Full tax invoice (buyer); always (seller)"),
    ("address_line2", "Address line 2", "IBT-051 Buyer address line 2", "IBT-036 Seller address line 2",
     "IBR-019-OM, IBR-010-OM", "Full tax invoice (buyer); always (seller)"),
    ("address_line3", "Address line 3", "IBT-163 Buyer address line 3", "IBT-162 Seller address line 3",
     "IBR-019-OM, IBR-010-OM", "Full tax invoice (buyer); always (seller)"),
    ("city", "City", "IBT-052 Buyer city", "IBT-037 Seller city", "IBR-019-OM, IBR-010-OM",
     "Full tax invoice (buyer); always (seller)"),
    ("postal_code", "Post code", "IBT-053 Buyer post code", "IBT-038 Seller post code",
     "IBR-019-OM, IBR-010-OM", "Full tax invoice (buyer); always (seller)"),
    ("country", "Country", "IBT-055 Buyer country code", "IBT-040 Seller country code",
     "ibr-009, ibr-011, IBR-020-OM, IBR-160-OM", "Always"),
    ("zone", "Zone (Mainland / free zone)", "BTOM-026 Buyer country subdivision code",
     "BTOM-024 Seller country subdivision code", "CL-13-OM, IBR-150-OM", "Special zone supplies"),
    ("phone", "Telephone", "IBT-057 Buyer contact telephone", "IBT-042 Seller contact telephone",
     "IBR-011-OM", "Always for the seller (including self-billing)"),
    ("email", "Email", "IBT-058 Buyer contact email", "IBT-043 Seller contact email", "", "Optional"),
    ("party_type", "Party type", "Drives transaction type BTOM-001 (full or simplified invoice)",
     "Drives transaction type BTOM-001", "IBR-016-OM, IBR-019-OM", "Always (decides which rules apply)"),
    ("iban", "IBAN", "", "IBT-084 Payment account identifier", "", "Supplier payments (vendor master)"),
    ("reverse_charge", "Reverse charge", "", "Transaction type 'Import of services (RCM)'", "IBR-160-OM",
     "Foreign suppliers of services"),
    ("name_ar", "Arabic name", "Not an invoice field", "Not an invoice field", "",
     "Supports matching and Arabic invoice copies"),
]


def field_map_rows(mapping: dict, master_type: str):
    seller = master_type in ("Vendor", "Own entity")
    rows = []
    for field, lab, buyer, sell, rules, when in FIELD_MAP:
        term = sell if seller else buyer
        if not term or (field in ("iban", "reverse_charge") and master_type != "Vendor"):
            continue
        rows.append({"Master field": lab, "Column in your file": mapping.get(field, "(not found)"),
                     "Invoice field (PINT OM 1.0.1)": term, "Official rules": rules, "Required when": when})
    return rows
