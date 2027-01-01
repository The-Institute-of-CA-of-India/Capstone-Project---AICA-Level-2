"""Multi-worksheet formatted Excel export using OpenPyXL (CATaxEdge)."""

from __future__ import annotations

import io
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.models import TaxCase
from core.tax_rules import SECTION_MAP


HEADER_FILL = PatternFill("solid", fgColor="1E3A5F")
SUB_FILL = PatternFill("solid", fgColor="EAF2F8")
GREEN_FILL = PatternFill("solid", fgColor="E8F5E9")
ZEBRA_FILL = PatternFill("solid", fgColor="F8FAFC")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10, name="Calibri")
TITLE_FONT = Font(bold=True, color="1E3A5F", size=13, name="Calibri")
BOLD_FONT = Font(bold=True, size=10, name="Calibri")
REGULAR_FONT = Font(size=10, name="Calibri")
THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)
INR_FMT = '"₹"#,##0.00;-"₹"#,##0.00;"-"'


def _style_sheet(ws, title: str, headers: list[str], rows: list[list], currency_cols: tuple = (), total_last_row: bool = False):
    ws.append([title])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(headers)))
    ws.cell(1, 1).font = TITLE_FONT
    ws.row_dimensions[1].height = 24
    ws.append([])

    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(3, c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="right" if c in currency_cols else "left", vertical="center")
        cell.border = THIN_BORDER
    ws.row_dimensions[3].height = 20

    for idx, r in enumerate(rows, start=4):
        ws.append(r)
        is_total = total_last_row and (idx == len(rows) + 3)
        for c in range(1, len(headers) + 1):
            cell = ws.cell(idx, c)
            cell.border = THIN_BORDER
            cell.font = BOLD_FONT if is_total else REGULAR_FONT
            if is_total:
                cell.fill = SUB_FILL
            elif idx % 2 == 1:
                cell.fill = ZEBRA_FILL
            if c in currency_cols and isinstance(cell.value, (int, float)):
                cell.number_format = INR_FMT
                cell.alignment = Alignment(horizontal="right")
            else:
                cell.alignment = Alignment(horizontal="left", wrap_text=True)

    # Auto-fit column widths
    for c in range(1, len(headers) + 1):
        max_len = len(str(headers[c - 1]))
        for r_idx in range(4, ws.max_row + 1):
            v = ws.cell(r_idx, c).value
            if v is not None:
                max_len = max(max_len, min(48, len(str(v))))
        ws.column_dimensions[get_column_letter(c)].width = max(14, max_len + 4)

    ws.freeze_panes = "A4"


def generate_excel_report(case: TaxCase, comparison: dict, adv_tax: dict, selected_regime: str) -> bytes:
    """Create multi-worksheet Excel workbook covering all 5 heads, deductions, tax, advance tax & interest."""
    wb = Workbook()
    old_res = comparison["old"]
    new_res = comparison["new"]
    meta = comparison["metadata"]
    p = case.profile

    # Sheet 1: Summary & Tax Comparison
    ws1 = wb.active
    ws1.title = "Tax Comparison"
    cmp_rows = [
        ["Taxpayer Name", p.name, ""],
        ["PAN", p.pan.upper(), ""],
        ["Tax Period / Legislation", f"{meta['tax_period']} | {meta['legislation']}", ""],
        ["Assessment Year", meta["ay_label"], ""],
        ["Recommended Regime", f"{comparison['recommended_regime']} Regime (Savings: ₹{comparison['tax_savings']:,.0f})", ""],
        ["", "", ""],
        ["Gross Total Income", old_res["gross_total_income"], new_res["gross_total_income"]],
        ["Exemptions (Salary / Family Pension)", old_res["total_exemptions"], new_res["total_exemptions"]],
        ["Deductions (Chapter VI-A / 2025 Act)", old_res["total_deductions"], new_res["total_deductions"]],
        ["Total Taxable Income (Rounded)", old_res["total_taxable_income"], new_res["total_taxable_income"]],
        ["Tax on Normal-Rate Income (Slabs)", old_res["normal_tax"], new_res["normal_tax"]],
        ["Tax on Special-Rate Capital Gains", old_res["special_cg_tax"], new_res["special_cg_tax"]],
        ["Less: Rebate (Sec. 87A / 156)", old_res["rebate"], new_res["rebate"]],
        ["Add: Surcharge (after Marginal Relief)", old_res["surcharge"], new_res["surcharge"]],
        ["Add: Health & Education Cess (4%)", old_res["cess"], new_res["cess"]],
        ["Total Tax Liability", old_res["total_tax_liability"], new_res["total_tax_liability"]],
        ["Less: TDS & TCS", old_res["total_tds_tcs"], new_res["total_tds_tcs"]],
        ["Net Tax Payable / (Refundable)", old_res["net_tax_payable"], new_res["net_tax_payable"]],
    ]
    _style_sheet(ws1, "CATaxEdge – Old vs New Regime Tax Comparison", ["Particulars", "Old Regime (₹)", "New Regime (₹)"], cmp_rows, currency_cols=(2, 3), total_last_row=True)
    rec_col = 3 if comparison["recommended_regime"] == "New" else 2
    for r in range(19, 22):
        ws1.cell(r, rec_col).fill = GREEN_FILL

    # Sheet 2: Salary
    ws_sal = wb.create_sheet("Salary")
    so, sn = old_res["salary"], new_res["salary"]
    s_rows = [
        ["Basic Salary", case.salary.basic_salary, case.salary.basic_salary],
        ["DA (Forming Part)", case.salary.da_forming_part, case.salary.da_forming_part],
        ["DA (Not Forming Part)", case.salary.da_not_forming_part, case.salary.da_not_forming_part],
        ["HRA Received", case.salary.hra_received, case.salary.hra_received],
        ["Special Allowance", case.salary.special_allowance, case.salary.special_allowance],
        ["Bonus & Commission", case.salary.bonus_commission, case.salary.bonus_commission],
        ["Other Taxable Allowances", case.salary.other_taxable_allowances, case.salary.other_taxable_allowances],
        ["Perquisites", case.salary.perquisites, case.salary.perquisites],
        ["Gratuity Received", case.salary.gratuity_received, case.salary.gratuity_received],
        ["Leave Encashment Received", case.salary.leave_encashment_received, case.salary.leave_encashment_received],
        ["Pension", case.salary.pension, case.salary.pension],
        ["Other Salary Income", case.salary.other_salary_income, case.salary.other_salary_income],
        ["Gross Salary", so["gross_salary"], sn["gross_salary"]],
        ["Less: Exempt HRA", so["hra_exemption"], sn["hra_exemption"]],
        ["Less: Exempt Gratuity / Leave / Other", so["gratuity_exempt"] + so["leave_encashment_exempt"] + so["other_exemptions"], sn["gratuity_exempt"] + sn["leave_encashment_exempt"]],
        ["Less: Standard Deduction", so["standard_deduction"], sn["standard_deduction"]],
        ["Less: Professional Tax", so["professional_tax"], sn["professional_tax"]],
        ["Taxable Income from Salary", so["taxable_salary"], sn["taxable_salary"]],
    ]
    _style_sheet(ws_sal, "Head A – Income from Salary", ["Component", "Old Regime (₹)", "New Regime (₹)"], s_rows, currency_cols=(2, 3), total_last_row=True)

    # Sheet 3: House Property
    ws_hp = wb.create_sheet("House Property")
    hp_rows = []
    for r_o, r_n in zip(old_res["house_property"]["properties"], new_res["house_property"]["properties"]):
        hp_rows.append([
            r_o["label"], r_o["effective_type"], r_o["ownership_pct"],
            r_o["gav"], r_o["nav"], r_o["std_deduction_30pct"],
            r_o["interest_allowed"], r_n["interest_allowed"],
            r_o["income_or_loss"], r_n["income_or_loss"],
        ])
    hp_rows.append([
        "Total Taxable HP Income (after loss cap)", "", "", "", "", "", "", "",
        old_res["house_property"]["taxable_hp_income"], new_res["house_property"]["taxable_hp_income"],
    ])
    _style_sheet(
        ws_hp,
        "Head B – Income / Loss from House Property",
        ["Property", "Type", "Own %", "GAV", "NAV", "30% Ded.", "Int. (Old)", "Int. (New)", "Income (Old)", "Income (New)"],
        hp_rows,
        currency_cols=(4, 5, 6, 7, 8, 9, 10),
        total_last_row=True,
    )

    # Sheet 4: Business or Profession
    ws_biz = wb.create_sheet("Business & Profession")
    bd = old_res["business"]["details"]
    biz_rows = [[k.replace("_", " ").title(), v] for k, v in bd.items()]
    biz_rows.append(["Taxable Business / Professional Income", old_res["business"]["taxable_business_income"]])
    _style_sheet(ws_biz, "Head C – Profits & Gains from Business or Profession", ["Particulars", "Value / Amount (₹)"], biz_rows, currency_cols=(2,), total_last_row=True)

    # Sheet 5: Capital Gains
    ws_cg = wb.create_sheet("Capital Gains")
    cg_rows = []
    for a in old_res["capital_gains"]["assets"]:
        cg_rows.append([
            a["label"], a["category"], a["purchase_date"].isoformat(), a["sale_date"].isoformat(),
            a["classification"], a["net_consideration"], a["plain_cost"],
            a["exemption_claimed"], a["final_gain"], a["tax_option"],
        ])
    cg_data = old_res["capital_gains"]
    cg_rows.extend([
        ["Summary – Equity STCG (111A / 196)", "", "", "", "STCG", "", "", "", cg_data["stcg_111a"], "20%"],
        ["Summary – Equity LTCG Taxable > ₹1.25L (112A / 198)", "", "", "", "LTCG", "", "", cg_data["ltcg_112a_exemption"], cg_data["ltcg_112a_taxable"], "12.5%"],
        ["Summary – LTCG Other Assets (112 / 197)", "", "", "", "LTCG", "", "", "", cg_data["ltcg_112_std"], "12.5%"],
        ["Summary – LTCG Grandfathered w/ Indexation", "", "", "", "LTCG", "", "", "", cg_data["ltcg_112_idx20"], "20% w/ Index"],
        ["Total Capital Gains in GTI", "", "", "", "", "", "", "", cg_data["total_capital_gains_gti"], ""],
    ])
    _style_sheet(
        ws_cg,
        "Head D – Capital Gains Computation",
        ["Asset", "Category", "Buy Date", "Sale Date", "Type", "Net Sale", "Cost", "Exemption", "Taxable Gain", "Tax Rule"],
        cg_rows,
        currency_cols=(6, 7, 8, 9),
        total_last_row=True,
    )

    # Sheet 6: Other Sources
    ws_os = wb.create_sheet("Other Sources")
    oo, on = old_res["other_sources"], new_res["other_sources"]
    os_rows = [
        ["Savings Bank Interest", oo["savings_bank_interest"], on["savings_bank_interest"]],
        ["Fixed Deposit Interest", oo["fd_interest"], on["fd_interest"]],
        ["Dividend Income", oo["dividend_income"], on["dividend_income"]],
        ["Family Pension (Gross)", oo["family_pension_gross"], on["family_pension_gross"]],
        ["Less: Family Pension Deduction (57(iia)/93(1)(d))", oo["family_pension_deduction"], on["family_pension_deduction"]],
        ["Other Interest Income", oo["other_interest"], on["other_interest"]],
        ["Other Taxable Income", oo["other_taxable_income"], on["other_taxable_income"]],
        ["Total Income from Other Sources", oo["total_other_sources"], on["total_other_sources"]],
    ]
    _style_sheet(ws_os, "Head E – Income from Other Sources", ["Component", "Old Regime (₹)", "New Regime (₹)"], os_rows, currency_cols=(2, 3), total_last_row=True)

    # Sheet 7: Deductions
    ws_ded = wb.create_sheet("Deductions")
    ded_rows = []
    for oi, ni in zip(old_res["deductions"]["items"], new_res["deductions"]["items"]):
        ded_rows.append([oi["code"], oi["label"], oi["reference"], oi["claimed"], oi["allowed"], ni["allowed"], oi["reason"] + " | New: " + ni["reason"]])
    ded_rows.append(["TOTAL", "Total Eligible Deductions", "", old_res["deductions"]["total_claimed"], old_res["total_deductions"], new_res["total_deductions"], ""])
    _style_sheet(ws_ded, "Deductions (Old vs New Regime)", ["Code", "Description", "Reference", "Claimed", "Allowed (Old)", "Allowed (New)", "Eligibility Remarks"], ded_rows, currency_cols=(4, 5, 6), total_last_row=True)

    # Sheet 8: Advance Tax & Interest
    ws_at = wb.create_sheet("Advance Tax & Interest")
    at_rows = []
    for row in adv_tax["instalments"]:
        at_rows.append([
            row["instalment"],
            row["due_date"].isoformat(),
            f"{row['target_pct']}%",
            row["cumulative_target"],
            row["incremental_target"],
            row["cumulative_paid"],
            row["shortfall"],
            row["months"],
            row["interest_234c"],
        ])
    at_rows.extend([
        ["", "", "", "", "", "", "", "", ""],
        ["Summary – Total Interest u/s " + adv_tax["labels"]["sec_234a"], adv_tax["filing_date"].isoformat(), "", adv_tax["base_234a"], "", "", "", adv_tax["months_234a"], adv_tax["interest_234a"]],
        ["Summary – Total Interest u/s " + adv_tax["labels"]["sec_234b"], "", "", adv_tax["assessed_tax"], "", adv_tax["advance_tax_paid"], "", "", adv_tax["interest_234b"]],
        ["Summary – Total Interest u/s " + adv_tax["labels"]["sec_234c"], "", "", "", "", "", "", "", adv_tax["interest_234c"]],
        ["Summary – Late Filing Fee u/s " + adv_tax["labels"]["sec_234f"], adv_tax["filing_date"].isoformat(), "", "", "", "", "", "", adv_tax["fee_234f"]],
        ["Final Net Tax Payable / (Refund Due)", "", "", "", "", "", "", "", adv_tax["final_tax_payable"] if adv_tax["final_tax_payable"] > 0 else -adv_tax["refund_due"]],
    ])
    _style_sheet(
        ws_at,
        f"Advance Tax & Interest Workings ({selected_regime} Regime)",
        ["Instalment / Item", "Date", "Target %", "Cum. Target / Base", "Incremental", "Paid", "Shortfall", "Months", "Interest (₹)"],
        at_rows,
        currency_cols=(4, 5, 6, 7, 9),
        total_last_row=True,
    )

    # Sheet 9: Section References
    ws_ref = wb.create_sheet("Statutory Mapping")
    ref_rows = [[m.topic, m.act_1961, m.act_2025, "Yes" if m.verified else "Verify", m.notes] for m in SECTION_MAP.values()]
    _style_sheet(ws_ref, "Income-tax Act 1961 vs 2025 Section Mapping", ["Provision", "IT Act, 1961", "IT Act, 2025", "Verified", "Notes"], ref_rows)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
