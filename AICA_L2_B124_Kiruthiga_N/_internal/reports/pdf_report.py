"""Professional CA-grade PDF Income Tax Computation Statement using ReportLab (CATaxEdge)."""

from __future__ import annotations

from datetime import date
import io
from typing import List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from core.models import TaxCase
from core.tax_rules import SECTION_MAP


def _rs(val: float | int) -> str:
    v = float(val or 0.0)
    neg = v < 0
    s = f"{round(abs(v)):.0f}"
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        ind = ",".join(groups) + "," + last3
    else:
        ind = s
    return f"-Rs. {ind}" if neg else f"Rs. {ind}"


NAVY = colors.HexColor("#1E3A5F")
BLUE = colors.HexColor("#2E6BA6")
LIGHT_BLUE = colors.HexColor("#EAF2F8")
LIGHT_GREY = colors.HexColor("#F4F6F9")
BORDER_GREY = colors.HexColor("#CBD5E1")
GREEN_BG = colors.HexColor("#E8F5E9")
GREEN_TXT = colors.HexColor("#1B5E20")
TEXT_DARK = colors.HexColor("#1E293B")
TEXT_MUTED = colors.HexColor("#64748B")


def _styled_table(data: List[List], col_widths: List[float], header_rows: int = 1, align_right_cols: tuple = ()) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=header_rows)
    cmds = [
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.6),
        ("TEXTCOLOR", (0, 0), (-1, -1), TEXT_DARK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GREY),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
    ]
    if header_rows > 0:
        cmds.extend(
            [
                ("BACKGROUND", (0, 0), (-1, header_rows - 1), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, header_rows - 1), colors.white),
                ("FONTNAME", (0, 0), (-1, header_rows - 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, header_rows - 1), 7.6),
            ]
        )
    for r in range(header_rows, len(data)):
        if r % 2 == 1:
            cmds.append(("BACKGROUND", (0, r), (-1, r), LIGHT_GREY))
    for c in align_right_cols:
        cmds.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    tbl.setStyle(TableStyle(cmds))
    return tbl


def generate_pdf_report(case: TaxCase, comparison: dict, adv_tax: dict, selected_regime: str) -> bytes:
    """Generate a downloadable CATaxEdge PDF report with full workings for all five heads."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=13 * mm,
        rightMargin=13 * mm,
        topMargin=13 * mm,
        bottomMargin=13 * mm,
        title=f"CATaxEdge - Tax Computation - {case.profile.name}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=16, textColor=NAVY, alignment=0, spaceAfter=2)
    subtitle_style = ParagraphStyle("Subtitle", parent=styles["Normal"], fontName="Helvetica", fontSize=8.3, textColor=TEXT_MUTED, spaceAfter=5)
    sec_heading = ParagraphStyle("SecHeading", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10, textColor=BLUE, spaceBefore=9, spaceAfter=3)
    sub_heading = ParagraphStyle("SubHeading", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8.2, textColor=NAVY, spaceBefore=5, spaceAfter=2)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=7.6, textColor=TEXT_DARK, leading=10.5)
    small_muted = ParagraphStyle("SmallMuted", parent=styles["Normal"], fontName="Helvetica", fontSize=6.9, textColor=TEXT_MUTED, leading=9.2)

    old_res = comparison["old"]
    new_res = comparison["new"]
    meta = comparison["metadata"]
    p = case.profile
    page_w = 184 * mm

    story = []

    # Header Banner
    story.append(Paragraph("CATaxEdge – Income Tax Computation Statement", title_style))
    story.append(Paragraph(
        f"Tax Period: <b>{meta['tax_period']}</b> | Assessment Year: <b>{meta['ay_label']}</b> | "
        f"Primary Legislation: <b>{meta['legislation']}</b>",
        subtitle_style,
    ))
    story.append(HRFlowable(width="100%", thickness=1.5, color=NAVY, spaceAfter=6))

    # 1. Taxpayer Details
    story.append(Paragraph("1. Taxpayer Details", sec_heading))
    tp_rows = [
        ["Name of Assessee", p.name, "PAN", p.pan.upper()],
        ["Category", p.category, "Date of Birth / Age", f"{p.dob.strftime('%d-%b-%Y') if p.dob else 'Not entered'} ({old_res['age']} yrs)"],
        ["Residential Status", p.residential_status, "Business / Prof. Income", "Yes" if p.has_business_income else "No"],
        ["Active Regime View", f"{selected_regime} Regime", "Recommended Regime", f"{comparison['recommended_regime']} Regime (Saves {_rs(comparison['tax_savings'])})"],
    ]
    tp_tbl = Table(tp_rows, colWidths=[38 * mm, 54 * mm, 41 * mm, 51 * mm])
    tp_tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT_BLUE),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GREY),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.append(tp_tbl)

    # 2. Summary of Five Heads
    story.append(Paragraph("2. Summary of Total Income – All Five Heads", sec_heading))
    head_data = [
        ["Head of Income", "Old Regime", "New Regime", "Key Remarks"],
        ["A. Income from Salary", _rs(old_res["salary"]["taxable_salary"]), _rs(new_res["salary"]["taxable_salary"]),
         f"Std. Ded: {_rs(old_res['salary']['standard_deduction'])} (Old) / {_rs(new_res['salary']['standard_deduction'])} (New)"],
        ["B. Income from House Property", _rs(old_res["house_property"]["taxable_hp_income"]), _rs(new_res["house_property"]["taxable_hp_income"]),
         f"{len(case.properties)} property(ies)"],
        ["C. Business / Profession", _rs(old_res["business"]["taxable_business_income"]), _rs(new_res["business"]["taxable_business_income"]),
         old_res["business"]["mode"]],
        ["D. Capital Gains (incl. Special Rate)", _rs(old_res["capital_gains"]["total_capital_gains_gti"]), _rs(new_res["capital_gains"]["total_capital_gains_gti"]),
         f"Special Rate: {_rs(old_res['capital_gains']['special_rate_cg_total'])}"],
        ["E. Income from Other Sources", _rs(old_res["other_sources"]["total_other_sources"]), _rs(new_res["other_sources"]["total_other_sources"]),
         "Incl. bank, FD, dividend, fam. pension"],
        ["Gross Total Income (GTI)", _rs(old_res["gross_total_income"]), _rs(new_res["gross_total_income"]), "Sum of 5 heads after loss rules"],
    ]
    ht = _styled_table(head_data, [60 * mm, 32 * mm, 32 * mm, 60 * mm], header_rows=1, align_right_cols=(1, 2))
    ht.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE)]))
    story.append(ht)

    # 3. DETAILED WORKINGS FOR ALL FIVE HEADS
    story.append(Paragraph("3. Detailed Income Workings – All Five Heads", sec_heading))

    # 3A. Salary
    so, sn = old_res["salary"], new_res["salary"]
    story.append(Paragraph("A. Income from Salary", sub_heading))
    sal_rows = [
        ["Component", "Old Regime", "New Regime"],
        ["Basic Salary", _rs(case.salary.basic_salary), _rs(case.salary.basic_salary)],
        ["DA (Forming Part) + DA (Not Forming Part)", _rs(case.salary.da_forming_part + case.salary.da_not_forming_part), _rs(case.salary.da_forming_part + case.salary.da_not_forming_part)],
        ["HRA Received", _rs(case.salary.hra_received), _rs(case.salary.hra_received)],
        ["Special Allowance / Bonus / Other Allowances", _rs(case.salary.special_allowance + case.salary.bonus_commission + case.salary.other_taxable_allowances), _rs(case.salary.special_allowance + case.salary.bonus_commission + case.salary.other_taxable_allowances)],
        ["Perquisites / Gratuity / Leave Encashment / Pension / Other", _rs(case.salary.perquisites + case.salary.gratuity_received + case.salary.leave_encashment_received + case.salary.pension + case.salary.other_salary_income), _rs(case.salary.perquisites + case.salary.gratuity_received + case.salary.leave_encashment_received + case.salary.pension + case.salary.other_salary_income)],
        ["Gross Salary", _rs(so["gross_salary"]), _rs(sn["gross_salary"])],
        ["Less: Exempt HRA / Gratuity / Leave / Other", _rs(so["total_exemptions"]), _rs(sn["total_exemptions"])],
        ["Less: Standard Deduction", _rs(so["standard_deduction"]), _rs(sn["standard_deduction"])],
        ["Less: Professional Tax", _rs(so["professional_tax"]), _rs(sn["professional_tax"])],
        ["Taxable Income from Salary", _rs(so["taxable_salary"]), _rs(sn["taxable_salary"])],
    ]
    st_tbl = _styled_table(sal_rows, [114 * mm, 35 * mm, 35 * mm], header_rows=1, align_right_cols=(1, 2))
    st_tbl.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE)]))
    story.append(st_tbl)

    # 3B. House Property
    story.append(Paragraph("B. Income / Loss from House Property", sub_heading))
    hp_old_list = old_res["house_property"]["properties"]
    hp_new_list = new_res["house_property"]["properties"]
    if hp_old_list:
        hp_rows = [["Property", "Type", "GAV", "NAV", "30% Ded.", "Int. (Old)", "Int. (New)", "Old Inc.", "New Inc."]]
        for r_o, r_n in zip(hp_old_list, hp_new_list):
            hp_rows.append([
                r_o["label"][:28], r_o["effective_type"][:14],
                _rs(r_o["gav"]), _rs(r_o["nav"]), _rs(r_o["std_deduction_30pct"]),
                _rs(r_o["interest_allowed"]), _rs(r_n["interest_allowed"]),
                _rs(r_o["income_or_loss"]), _rs(r_n["income_or_loss"]),
            ])
        hp_rows.append([
            "Total Taxable HP Income (after loss cap)", "", "", "", "", "", "",
            _rs(old_res["house_property"]["taxable_hp_income"]),
            _rs(new_res["house_property"]["taxable_hp_income"]),
        ])
        hpt = _styled_table(hp_rows, [38 * mm, 21 * mm, 17 * mm, 17 * mm, 17 * mm, 18 * mm, 18 * mm, 19 * mm, 19 * mm], header_rows=1, align_right_cols=(2, 3, 4, 5, 6, 7, 8))
        hpt.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE)]))
        story.append(hpt)
    else:
        story.append(Paragraph("No house properties entered (Nil).", body))

    # 3C. Business or Profession
    story.append(Paragraph("C. Profits & Gains from Business or Profession", sub_heading))
    bd = old_res["business"]["details"]
    biz_rows = [["Particulars", "Value / Amount"]]
    for k, v in bd.items():
        val_str = _rs(v) if isinstance(v, (int, float)) and "pct" not in k else (f"{v}%" if "pct" in k else str(v))
        biz_rows.append([k.replace("_", " ").title(), val_str])
    biz_rows.append(["Taxable Business / Professional Income", _rs(old_res["business"]["taxable_business_income"])])
    bt = _styled_table(biz_rows, [120 * mm, 64 * mm], header_rows=1, align_right_cols=(1,))
    bt.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE)]))
    story.append(bt)

    # 3D. Capital Gains
    story.append(Paragraph("D. Capital Gains (Assets & Summary Buckets)", sub_heading))
    cg_data = old_res["capital_gains"]
    cg_rows = [["Asset / Bucket", "Category / Class", "Net Sale", "Cost / Exemp.", "Taxable Gain", "Tax Rule"]]
    for a in cg_data["assets"]:
        cg_rows.append([
            a["label"][:32],
            f"{a['category'][:14]} ({a['classification']})",
            _rs(a["net_consideration"]),
            _rs(a["plain_cost"] + a["exemption_claimed"]),
            _rs(a["final_gain"]),
            a["tax_option"][:28],
        ])
    cg_rows.extend([
        ["Equity STCG (111A / 196)", "STCG", "-", "-", _rs(cg_data["stcg_111a"]), "20% Special Rate"],
        ["Equity LTCG > Rs. 1.25L (112A / 198)", "LTCG", "-", _rs(cg_data["ltcg_112a_exemption"]), _rs(cg_data["ltcg_112a_taxable"]), "12.5% Special Rate"],
        ["LTCG Other Assets (112 / 197)", "LTCG", "-", "-", _rs(cg_data["ltcg_112_std"]), "12.5% No Indexation"],
        ["LTCG Grandfathered w/ Indexation", "LTCG", "-", "-", _rs(cg_data["ltcg_112_idx20"]), "20% w/ Indexation"],
        ["Normal-Rate STCG", "STCG", "-", "-", _rs(cg_data["normal_stcg"]), "Slab Rate"],
        ["Total Capital Gains in GTI", "", "", "", _rs(cg_data["total_capital_gains_gti"]), ""],
    ])
    cgt = _styled_table(cg_rows, [45 * mm, 29 * mm, 24 * mm, 24 * mm, 25 * mm, 37 * mm], header_rows=1, align_right_cols=(2, 3, 4))
    cgt.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE)]))
    story.append(cgt)

    # 3E. Income from Other Sources
    story.append(Paragraph("E. Income from Other Sources", sub_heading))
    oo, on = old_res["other_sources"], new_res["other_sources"]
    os_rows = [
        ["Component", "Old Regime", "New Regime"],
        ["Savings Bank Interest", _rs(oo["savings_bank_interest"]), _rs(on["savings_bank_interest"])],
        ["Fixed Deposit Interest", _rs(oo["fd_interest"]), _rs(on["fd_interest"])],
        ["Dividend Income", _rs(oo["dividend_income"]), _rs(on["dividend_income"])],
        ["Family Pension (Gross)", _rs(oo["family_pension_gross"]), _rs(on["family_pension_gross"])],
        ["Less: Family Pension Deduction (57(iia)/93(1)(d))", _rs(oo["family_pension_deduction"]), _rs(on["family_pension_deduction"])],
        ["Other Interest Income", _rs(oo["other_interest"]), _rs(on["other_interest"])],
        ["Other Taxable Income", _rs(oo["other_taxable_income"]), _rs(on["other_taxable_income"])],
        ["Total Income from Other Sources", _rs(oo["total_other_sources"]), _rs(on["total_other_sources"])],
    ]
    ost = _styled_table(os_rows, [114 * mm, 35 * mm, 35 * mm], header_rows=1, align_right_cols=(1, 2))
    ost.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE)]))
    story.append(ost)

    # 4. Deductions
    story.append(Paragraph("4. Deductions (Chapter VI-A / Income-tax Act, 2025)", sec_heading))
    ded_rows = [["Deduction", "Claimed", "Old Allowed", "New Allowed", "Statutory Ref"]]
    for oi, ni in zip(old_res["deductions"]["items"], new_res["deductions"]["items"]):
        if oi["claimed"] > 0 or oi["allowed"] > 0 or ni["allowed"] > 0:
            ded_rows.append([oi["code"] + " - " + oi["label"][:28], _rs(oi["claimed"]), _rs(oi["allowed"]), _rs(ni["allowed"]), oi["reference"][:32]])
    ded_rows.append(["Total Eligible Deductions", _rs(old_res["deductions"]["total_claimed"]), _rs(old_res["total_deductions"]), _rs(new_res["total_deductions"]), ""])
    dt = _styled_table(ded_rows, [56 * mm, 26 * mm, 26 * mm, 26 * mm, 50 * mm], header_rows=1, align_right_cols=(1, 2, 3))
    dt.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE)]))
    story.append(dt)

    # 5. Old vs New Tax Comparison
    story.append(Paragraph("5. Tax Computation & Old vs New Regime Comparison", sec_heading))
    cmp_rows = [
        ["Particulars", "Old Regime", "New Regime"],
        ["Gross Total Income", _rs(old_res["gross_total_income"]), _rs(new_res["gross_total_income"])],
        ["Exemptions (Salary / Fam. Pension)", _rs(old_res["total_exemptions"]), _rs(new_res["total_exemptions"])],
        ["Deductions (Chapter VI-A / 2025 Act)", _rs(old_res["total_deductions"]), _rs(new_res["total_deductions"])],
        ["Total Taxable Income (Rounded u/s 288A)", _rs(old_res["total_taxable_income"]), _rs(new_res["total_taxable_income"])],
        ["Tax on Normal-Rate Income (Slabs)", _rs(old_res["normal_tax"]), _rs(new_res["normal_tax"])],
        ["Tax on Special-Rate Capital Gains", _rs(old_res["special_cg_tax"]), _rs(new_res["special_cg_tax"])],
        ["Less: Rebate (Sec. 87A / Sec. 156)", _rs(old_res["rebate"]), _rs(new_res["rebate"])],
        ["Add: Surcharge (after Marginal Relief)", _rs(old_res["surcharge"]), _rs(new_res["surcharge"])],
        ["Add: Health & Education Cess (4%)", _rs(old_res["cess"]), _rs(new_res["cess"])],
        ["Total Tax Liability (Rounded u/s 288B)", _rs(old_res["total_tax_liability"]), _rs(new_res["total_tax_liability"])],
        ["Less: TDS & TCS Credits", _rs(old_res["total_tds_tcs"]), _rs(new_res["total_tds_tcs"])],
        ["Net Tax Payable / (Refundable) before Int./Fee", _rs(old_res["net_tax_payable"]), _rs(new_res["net_tax_payable"])],
    ]
    ct = _styled_table(cmp_rows, [108 * mm, 38 * mm, 38 * mm], header_rows=1, align_right_cols=(1, 2))
    rec_col = 2 if comparison["recommended_regime"] == "New" else 1
    ct.setStyle(TableStyle([
        ("FONTNAME", (0, 4), (-1, 4), "Helvetica-Bold"),
        ("FONTNAME", (0, 10), (-1, 10), "Helvetica-Bold"),
        ("FONTNAME", (0, 12), (-1, 12), "Helvetica-Bold"),
        ("BACKGROUND", (0, 10), (-1, 10), LIGHT_BLUE),
        ("BACKGROUND", (rec_col, 10), (rec_col, 12), GREEN_BG),
        ("TEXTCOLOR", (rec_col, 10), (rec_col, 12), GREEN_TXT),
    ]))
    story.append(ct)
    story.append(Spacer(1, 3))
    story.append(Paragraph(
        f"<b>Recommendation:</b> The <b>{comparison['recommended_regime']} Tax Regime</b> is lower by <b>{_rs(comparison['tax_savings'])}</b>."
        + (f" <i>{comparison['business_note']}</i>" if comparison.get("business_note") else ""),
        body,
    ))

    # 6. Advance Tax Schedule
    story.append(Paragraph(f"6. Advance Tax Instalment Schedule ({selected_regime} Regime)", sec_heading))
    if adv_tax["exemption_reason"]:
        story.append(Paragraph(f"<i>{adv_tax['exemption_reason']}</i>", body))
    inst_rows = [["Instalment", "Due Date", "Target %", "Cum. Target", "Cum. Paid", "Shortfall", "Int. 234C/425"]]
    for row in adv_tax["instalments"]:
        inst_rows.append([
            row["instalment"],
            row["due_date"].strftime("%d-%b-%Y"),
            f"{row['target_pct']}%",
            _rs(row["cumulative_target"]),
            _rs(row["cumulative_paid"]),
            _rs(row["shortfall"]),
            _rs(row["interest_234c"]),
        ])
    story.append(_styled_table(inst_rows, [32 * mm, 24 * mm, 16 * mm, 28 * mm, 28 * mm, 28 * mm, 28 * mm], header_rows=1, align_right_cols=(2, 3, 4, 5, 6)))

    # 7. Interest, Late Filing Fee & Final Position
    story.append(Paragraph("7. Interest, Late Filing Fee (234F / Sec. 428) & Final Tax Payable", sec_heading))
    int_rows = [
        ["Component", "Section Reference", "Amount"],
        ["Delay in Filing Return Interest", adv_tax["labels"]["sec_234a"], _rs(adv_tax["interest_234a"])],
        ["Default in Advance Tax Interest", adv_tax["labels"]["sec_234b"], _rs(adv_tax["interest_234b"])],
        ["Deferment of Advance Tax Interest", adv_tax["labels"]["sec_234c"], _rs(adv_tax["interest_234c"])],
        ["Late Filing Fee (Beyond Due Date)", adv_tax["labels"]["sec_234f"], _rs(adv_tax["fee_234f"])],
        ["Total Interest & Late Filing Fee", "", _rs(adv_tax["total_interest_and_fees"])],
        ["Assessed Tax (Total Tax - TDS - TCS)", "", _rs(adv_tax["assessed_tax"])],
        ["Less: Advance Tax & Self-Assessment Paid", "", _rs(adv_tax["total_direct_paid"])],
        [
            "Final Net Tax Payable / (Refund Due)",
            "",
            _rs(adv_tax["final_tax_payable"] if adv_tax["final_tax_payable"] > 0 else -adv_tax["refund_due"]),
        ],
    ]
    itbl = _styled_table(int_rows, [76 * mm, 68 * mm, 40 * mm], header_rows=1, align_right_cols=(2,))
    itbl.setStyle(TableStyle([
        ("FONTNAME", (0, 5), (-1, 5), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BLUE),
    ]))
    story.append(itbl)

    # 8. Statutory References
    story.append(Paragraph("8. Key Statutory References (1961 Act vs 2025 Act)", sec_heading))
    ref_keys = ["new_regime", "standard_deduction", "hra", "hp_annual_value", "hp_deductions", "presumptive", "stcg_equity", "ltcg_other", "ltcg_equity", "rebate", "234A", "234B", "234C", "234F"]
    ref_rows = [["Provision", "IT Act, 1961", "IT Act, 2025"]]
    for k in ref_keys:
        m = SECTION_MAP[k]
        ref_rows.append([m.topic, m.act_1961, m.act_2025])
    story.append(_styled_table(ref_rows, [84 * mm, 46 * mm, 54 * mm], header_rows=1))

    story.append(Spacer(1, 5))
    for n in adv_tax["notes"]:
        story.append(Paragraph(n, small_muted))
    story.append(Spacer(1, 3))
    story.append(Paragraph(
        f"Generated by <b>CATaxEdge</b> on {date.today().strftime('%d-%b-%Y')}. "
        "All tax, interest, and late filing fee computations are performed deterministically in Python. "
        "Verify final return filings with a practicing Chartered Accountant.",
        small_muted,
    ))

    doc.build(story)
    return buf.getvalue()
