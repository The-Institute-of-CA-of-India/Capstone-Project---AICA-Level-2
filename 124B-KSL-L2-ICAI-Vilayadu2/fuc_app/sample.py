"""Builds the Vilayadu Foundation reference case (Kelikkai Tamilnadu, FY 2025-26) from the existing workbook.

Only facts present in the existing workbooks / letters are filled. Everything the client has not yet supplied
(PAN, CSR-1, CIN, MoU date, bank details, UDIN, dates ...) is left blank so the app flags it.
"""
import os

from .importer import import_budget, import_table, read_grid, detect_header, sheet_names
from .schema import blank_project

UC_FOUNDATION = ("is a not-for-profit company incorporated under Section 8 of the Act and is a wholly-owned subsidiary "
                 "of the Company, established to undertake charitable activities allowed under laws in India and to "
                 "carry on such activities / projects / programmes as may be allowed from time to time under the "
                 "provisions of the Act.")


def build_vilayadu(folder):
    p = blank_project()
    xl = os.path.join(folder, "Vilayadu Foundation.xlsx")
    names = sheet_names(xl)
    bsheet = next(n for n in names if n.lower().startswith("ask_budget"))
    vsheet = next(n for n in names if n.lower().startswith("vouching"))

    p["budget"], _ = import_budget(read_grid(xl, bsheet))
    g = read_grid(xl, vsheet)
    hdr, mp = detect_header(g, "vouching")
    p["vouching"], _ = import_table("vouching", g, hdr, mp)

    p["entity"].update(name="Vilayadu Foundation", reg_office="Koramangala\nBangalore - 560030",
                       software="Tally", books_form="both physically and in computerized system",
                       accounting_basis="Mercantile", audited=False)
    p["donor"].update(company_name="Life Support Company", company_short="LSC",
                      foundation_used=True, foundation_name="Life Support Company Foundation",
                      foundation_addr="Aerocity, New Delhi", foundation_description=UC_FOUNDATION,
                      fee_mode="Fixed amount per agreement", fee_amount="50382", fee_rate="10",
                      fee_text="Program Management fees, (10% of the budgeted cost excluding Program Management fees), "
                               "as per agreement")
    p["project"].update(title="Kelikkai Tamilnadu", start="2025-04-01", end="2027-03-31",
                        period_start="2025-04-01", period_end="2026-03-31", budget_total="1307404", corpus=False)
    # NB: the workbook uses budget / 2 for the reporting-period budget; it is carried here as a placeholder
    # to be replaced by the approved phasing (P6).
    p["phasing"] = [{"fy": "2025-26", "amount": "653702"}, {"fy": "2026-27", "amount": "653702"}]
    p["receipts"] = [{"date": "2025-07-31", "amount": "653702", "bank": "", "utr": "", "tranche": "1",
                      "verified": False}]
    p["funds"].update(total_admin_annual="120915.6", admin_months="5", received_prior="0")
    p["mgmt"].update(unspent_option="Excess set off against funds of next financial year",
                     unspent_reason="The excess arose because expenditure on the Project during the year exceeded "
                                    "the funds received.")
    p["engagement"].update(firm_name="ABC & Co", firm_frn="11111A", firm_addr="Lower Parel\nBengaluru - 560077",
                           partner_name="K Subbalakshmi", partner_mno="218614", el_date="2025-04-01")
    return p
