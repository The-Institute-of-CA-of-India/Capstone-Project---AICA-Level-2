import os
import math
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT

def number_to_indian_words(num: float) -> str:
    n = int(round(num))
    if n == 0:
        return "Rupees Zero Only"
    ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
            "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
            "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def two_digits(x):
        if x < 20:
            return ones[x]
        return tens[x // 10] + (" " + ones[x % 10] if x % 10 != 0 else "")

    def three_digits(x):
        if x < 100:
            return two_digits(x)
        return ones[x // 100] + " Hundred" + (" " + two_digits(x % 100) if x % 100 != 0 else "")

    parts = []
    crore = n // 10000000
    n %= 10000000
    lakh = n // 100000
    n %= 100000
    thousand = n // 1000
    n %= 1000
    rest = n

    if crore:
        parts.append(two_digits(crore) + " Crore")
    if lakh:
        parts.append(two_digits(lakh) + " Lakh")
    if thousand:
        parts.append(two_digits(thousand) + " Thousand")
    if rest:
        parts.append(three_digits(rest))

    return "Rupees " + " ".join(parts) + " Only"

def run_complete_payroll(
    sample_a_path: str,
    sample_b_path: str,
    sample_c_path: str,
    sample_f_path: str,
    month_label: str,
    output_pdf_dir: str
) -> pd.DataFrame:
    """
    Reads Sample A (Attendance), Sample B (Salary Structure), Sample C (Leave & Statutory),
    and Sample F (Employee Master), executes full Indian statutory payroll calculations,
    and generates Sample D compliant PDF payslips locally.
    """
    os.makedirs(output_pdf_dir, exist_ok=True)

    # Read Sample A (Attendance logs)
    xl_a = pd.ExcelFile(sample_a_path)
    log_sheet = xl_a.sheet_names[0]
    df_logs = pd.read_excel(sample_a_path, sheet_name=log_sheet)

    # Aggregate attendance per Employee_ID
    att_records = []
    for emp_id, grp in df_logs.groupby("Employee_ID", sort=False):
        cal_days = len(grp)
        wo_days = (grp["Attendance_Status"] == "WO").sum()
        present_days = (grp["Attendance_Status"] == "Present").sum()
        pl_days = (grp["Attendance_Status"] == "PL").sum()
        cl_days = (grp["Attendance_Status"] == "CL").sum()
        sl_days = (grp["Attendance_Status"] == "SL").sum()
        lop_days = (grp["Attendance_Status"] == "LOP").sum()
        payable_days = cal_days - lop_days
        ot_hours = pd.to_numeric(grp["Overtime_Hours"], errors="coerce").fillna(0).sum()
        att_records.append({
            "Employee_ID": str(emp_id).strip(),
            "Calendar_Days": int(cal_days),
            "Weekly_Offs": int(wo_days),
            "Present_Days": int(present_days),
            "PL_Availed_Log": float(pl_days),
            "CL_Availed_Log": float(cl_days),
            "SL_Availed_Log": float(sl_days),
            "LOP_Days": float(lop_days),
            "Payable_Days": float(payable_days),
            "Overtime_Hours": float(ot_hours)
        })
    df_att = pd.DataFrame(att_records)

    # Read Sample B (Salary Structure)
    df_sal = pd.read_excel(sample_b_path, sheet_name=0)
    df_sal["Employee_ID"] = df_sal["Employee_ID"].astype(str).str.strip()

    # Read Sample C (Leave & Statutory)
    xl_c = pd.ExcelFile(sample_c_path)
    df_leave = pd.read_excel(sample_c_path, sheet_name=xl_c.sheet_names[0])
    df_leave["Employee_ID"] = df_leave["Employee_ID"].astype(str).str.strip()
    df_stat = pd.read_excel(sample_c_path, sheet_name=xl_c.sheet_names[1]) if len(xl_c.sheet_names) > 1 else pd.DataFrame()
    if not df_stat.empty:
        df_stat["Employee_ID"] = df_stat["Employee_ID"].astype(str).str.strip()

    # Read Sample F (Master Email & Slip Mapping - handle space/underscore column variations)
    df_master = pd.read_excel(sample_f_path, sheet_name=0)
    df_master.columns = [str(c).strip().replace(" ", "_") for c in df_master.columns]
    df_master["Employee_ID"] = df_master["Employee_ID"].astype(str).str.strip()

    # Merge datasets
    df = pd.merge(df_sal, df_att, on="Employee_ID", how="inner")
    df = pd.merge(df, df_leave, on="Employee_ID", how="left", suffixes=("", "_leave"))
    df = pd.merge(df, df_master[["Employee_ID", "Email", "FileName"]], on="Employee_ID", how="left")

    payroll_rows = []
    for _, r in df.iterrows():
        emp_id = r["Employee_ID"]
        emp_name = r["Employee_Name"]
        cal_days = r["Calendar_Days"] if r["Calendar_Days"] > 0 else 30
        pay_days = r["Payable_Days"]
        lop_days = r["LOP_Days"]
        ratio = pay_days / cal_days

        fixed_basic = float(r.get("Basic_Salary", 0))
        fixed_da = float(r.get("DA", 0))
        fixed_hra = float(r.get("HRA", 0))
        fixed_spec = float(r.get("Special_Allowance", 0))
        ot_rate = float(r.get("OT_Hourly_Rate", 0))
        ot_hours = float(r.get("Overtime_Hours", 0))

        earned_basic = round(fixed_basic * ratio)
        earned_da = round(fixed_da * ratio)
        earned_hra = round(fixed_hra * ratio)
        earned_spec = round(fixed_spec * ratio)
        ot_pay = round(ot_hours * ot_rate)
        gross_earnings = earned_basic + earned_da + earned_hra + earned_spec + ot_pay

        # EPF Calculation (12% on Basic + DA, capped at 15,000 if PF_Wage_Cap_15000 == Yes)
        pf_app = str(r.get("PF_Applicable", "Yes")).strip().lower() == "yes"
        pf_cap = str(r.get("PF_Wage_Cap_15000", "Yes")).strip().lower() == "yes"
        pf_wage = earned_basic + earned_da
        if pf_cap:
            pf_wage = min(pf_wage, 15000.0)
        ee_epf = round(pf_wage * 0.12) if pf_app else 0
        er_eps = round(pf_wage * 0.0833) if pf_app else 0
        er_epf = (ee_epf - er_eps) if pf_app else 0
        er_pf_admin = round(pf_wage * 0.01) if pf_app else 0

        # ESIC Calculation (0.75% EE, 3.25% ER if applicable & gross <= 21,000)
        esic_app = str(r.get("ESIC_Applicable", "No")).strip().lower() == "yes"
        fixed_gross = fixed_basic + fixed_da + fixed_hra + fixed_spec
        if esic_app and fixed_gross <= 21000:
            ee_esic = math.ceil(gross_earnings * 0.0075)
            er_esic = math.ceil(gross_earnings * 0.0325)
        else:
            ee_esic = 0
            er_esic = 0

        # Professional Tax (Maharashtra slab: Rs. 200 if gross > 10,000; Rs. 300 in Feb for males if applicable)
        pt_app = str(r.get("PT_Applicable", "Yes")).strip().lower() == "yes"
        gender = str(r.get("Gender", "Male")).strip().lower()
        if not pt_app or gross_earnings <= 7500:
            pt = 0
        elif gender == "female" and gross_earnings <= 25000:
            pt = 0
        else:
            pt = 300 if "feb" in month_label.lower() else 200

        # TDS
        tds = round(float(r.get("Monthly_TDS_Declared", 0)))

        total_withholdings = ee_epf + ee_esic + pt + tds
        net_payable = gross_earnings - total_withholdings

        # Gratuity Provision (4.81% on Basic + DA)
        grat_app = str(r.get("Gratuity_Applicable", "Yes")).strip().lower() == "yes"
        gratuity_prov = round((fixed_basic + fixed_da) * 0.0481) if grat_app else 0

        total_ctc = gross_earnings + er_epf + er_eps + er_pf_admin + er_esic + gratuity_prov

        # Leave balances
        op_pl = float(r.get("Opening_PL", 0))
        pl_acc = float(r.get("PL_Accrued", 1.5))
        pl_av = float(r.get("PL_Availed", r.get("PL_Availed_Log", 0)))
        cl_pl = op_pl + pl_acc - pl_av

        pdf_filename = str(r.get("FileName")) if pd.notna(r.get("FileName")) else f"{emp_id}.pdf"
        if not pdf_filename.lower().endswith(".pdf"):
            pdf_filename += ".pdf"
        pdf_path = os.path.join(output_pdf_dir, pdf_filename)

        row_dict = {
            "Emp_ID": emp_id,
            "Employee_Name": emp_name,
            "Designation": r.get("Designation", ""),
            "Department": r.get("Department", ""),
            "Date_of_Joining": str(r.get("Date_of_Joining", ""))[:10],
            "PAN": r.get("PAN", ""),
            "UAN_No": str(r.get("UAN_No", "")),
            "ESIC_No": str(r.get("ESIC_No", "N/A")),
            "Bank_Name": r.get("Bank_Name", ""),
            "Bank_Account_No": str(r.get("Bank_Account_No", "")),
            "IFSC_Code": r.get("IFSC_Code", ""),
            "Tax_Regime": r.get("Tax_Regime", "New Regime"),
            "Email": r.get("Email", ""),
            "PDF_FileName": pdf_filename,
            "PDF_Path": pdf_path,
            "Calendar_Days": int(cal_days),
            "Payable_Days": int(pay_days),
            "LOP_Days": int(lop_days),
            "Fixed_Basic": fixed_basic,
            "Fixed_DA": fixed_da,
            "Fixed_HRA": fixed_hra,
            "Fixed_Special": fixed_spec,
            "Earned_Basic": earned_basic,
            "Earned_DA": earned_da,
            "Earned_HRA": earned_hra,
            "Earned_Special": earned_spec,
            "Overtime_Pay": ot_pay,
            "Gross_Earnings": gross_earnings,
            "EE_EPF_12pct": ee_epf,
            "EE_ESIC_0_75pct": ee_esic,
            "Prof_Tax_PT": pt,
            "Income_Tax_TDS": tds,
            "Total_Withholdings": total_withholdings,
            "Net_Salary_Payable": net_payable,
            "ER_EPF_3_67pct": er_epf,
            "ER_EPS_8_33pct": er_eps,
            "ER_PF_Admin_1pct": er_pf_admin,
            "ER_ESIC_3_25pct": er_esic,
            "Gratuity_Prov_4_81pct": gratuity_prov,
            "Total_Employer_Cost_CTC": total_ctc,
            "Opening_PL": op_pl,
            "PL_Accrued": pl_acc,
            "PL_Availed": pl_av,
            "Closing_PL": cl_pl
        }
        generate_payslip_pdf(row_dict, month_label, pdf_path)
        payroll_rows.append(row_dict)

    return pd.DataFrame(payroll_rows)

def generate_payslip_pdf(emp: dict, month_label: str, output_path: str):
    """Generates PDF payslip matching Sample D layout."""
    doc = SimpleDocTemplate(output_path, pagesize=A4, rightMargin=28, leftMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = []

    navy = colors.HexColor("#1B365D")
    light_bg = colors.HexColor("#F0F4F8")
    border_grey = colors.HexColor("#CBD5E1")

    title_style = ParagraphStyle("Title", parent=styles["Heading1"], fontSize=14, textColor=colors.white, alignment=TA_CENTER, spaceAfter=2)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=8.5, textColor=colors.white, alignment=TA_CENTER)
    banner_style = ParagraphStyle("Banner", parent=styles["Heading2"], fontSize=10.5, textColor=navy, alignment=TA_CENTER, spaceBefore=4, spaceAfter=4)

    header_data = [
        [Paragraph("<b>APEX TECHNOLOGIES INDIA PVT. LTD.</b>", title_style)],
        [Paragraph("Plot 42, Rajiv Gandhi Infotech Park, Hinjawadi Phase II, Pune - 411057 | GSTIN: 27AABCA1234F1Z5", sub_style)]
    ]
    header_tbl = Table(header_data, colWidths=[539])
    header_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), navy),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
    ]))
    elements.append(header_tbl)

    banner_tbl = Table([[Paragraph(f"<b>PAYSLIP FOR THE MONTH OF {month_label.upper()}</b>", banner_style)]], colWidths=[539])
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light_bg),
        ("BOX", (0, 0), (-1, -1), 0.75, border_grey),
    ]))
    elements.append(banner_tbl)
    elements.append(Spacer(1, 8))

    # Employee Metadata Grid
    meta_data = [
        ["Employee ID:", emp["Emp_ID"], "Employee Name:", emp["Employee_Name"]],
        ["Designation:", emp["Designation"], "Department:", emp["Department"]],
        ["Date of Joining:", emp["Date_of_Joining"], "PAN:", emp["PAN"]],
        ["UAN Number:", emp["UAN_No"], "ESIC Number:", emp["ESIC_No"]],
        ["Bank Name:", emp["Bank_Name"], "Account No./IFSC:", f"{emp['Bank_Account_No']} / {emp['IFSC_Code']}"],
        ["Tax Regime:", emp["Tax_Regime"], "Paid Days / LOP Days:", f"{emp['Payable_Days']} / {emp['LOP_Days']} (Out of {emp['Calendar_Days']})"]
    ]
    meta_tbl = Table(meta_data, colWidths=[105, 164, 110, 160])
    meta_tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1E293B")),
        ("GRID", (0, 0), (-1, -1), 0.5, border_grey),
        ("BACKGROUND", (0, 0), (0, -1), light_bg),
        ("BACKGROUND", (2, 0), (2, -1), light_bg),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(meta_tbl)
    elements.append(Spacer(1, 10))

    # Earnings & Deductions Table
    ed_data = [
        ["EARNINGS", "FIXED (INR)", "EARNED (INR)", "DEDUCTIONS", "AMOUNT (INR)"],
        ["Basic Salary", f"{emp['Fixed_Basic']:,.2f}", f"{emp['Earned_Basic']:,.2f}", "Provident Fund (EPF - 12%)", f"{emp['EE_EPF_12pct']:,.2f}"],
        ["House Rent Allowance (HRA)", f"{emp['Fixed_HRA']:,.2f}", f"{emp['Earned_HRA']:,.2f}", "ESIC Contribution (0.75%)", f"{emp['EE_ESIC_0_75pct']:,.2f}"],
        ["Dearness Allowance (DA)", f"{emp['Fixed_DA']:,.2f}", f"{emp['Earned_DA']:,.2f}", "Professional Tax (Maharashtra)", f"{emp['Prof_Tax_PT']:,.2f}"],
        ["Special Allowance", f"{emp['Fixed_Special']:,.2f}", f"{emp['Earned_Special']:,.2f}", "Income Tax (TDS)", f"{emp['Income_Tax_TDS']:,.2f}"],
        ["Overtime Allowance", "0.00", f"{emp['Overtime_Pay']:,.2f}", "", ""],
        ["TOTAL EARNINGS (A)", f"{(emp['Fixed_Basic']+emp['Fixed_HRA']+emp['Fixed_DA']+emp['Fixed_Special']):,.2f}", f"{emp['Gross_Earnings']:,.2f}", "TOTAL DEDUCTIONS (B)", f"{emp['Total_Withholdings']:,.2f}"]
    ]
    ed_tbl = Table(ed_data, colWidths=[145, 75, 80, 159, 80])
    ed_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, -1), (-1, -1), light_bg),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (1, 0), (2, -1), "RIGHT"),
        ("ALIGN", (4, 0), (4, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, border_grey),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(ed_tbl)
    elements.append(Spacer(1, 10))

    # Net Payable Highlight Box
    net_words = number_to_indian_words(emp["Net_Salary_Payable"])
    net_data = [
        ["NET PAYABLE SALARY (A - B)", f"INR {emp['Net_Salary_Payable']:,.2f}"],
        ["Amount in Words", net_words]
    ]
    net_tbl = Table(net_data, colWidths=[200, 339])
    net_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E0F2FE")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 10),
        ("FONTSIZE", (0, 1), (-1, 1), 8.5),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("BOX", (0, 0), (-1, -1), 0.8, navy),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, border_grey),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(net_tbl)
    elements.append(Spacer(1, 10))

    # Employer Statutory & Leave Summary Side-by-Side
    stat_leave_data = [
        ["EMPLOYER STATUTORY CONTRIBUTIONS (NON-CASH)", "AMOUNT (INR)", "LEAVE BALANCE SUMMARY", "DAYS"],
        ["Employer EPF + EPS Contribution (12%)", f"{(emp['ER_EPF_3_67pct']+emp['ER_EPS_8_33pct']):,.2f}", "Opening Privilege Leave (PL)", f"{emp['Opening_PL']:.1f}"],
        ["PF Admin & EDLI Charges (1%)", f"{emp['ER_PF_Admin_1pct']:,.2f}", "PL Accrued (+) / Availed (-)", f"+{emp['PL_Accrued']:.1f} / -{emp['PL_Availed']:.1f}"],
        ["Monthly Gratuity Provision (4.81%)", f"{emp['Gratuity_Prov_4_81pct']:,.2f}", "Closing Privilege Leave Balance", f"{emp['Closing_PL']:.1f}"]
    ]
    sl_tbl = Table(stat_leave_data, colWidths=[215, 75, 189, 60])
    sl_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), light_bg),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (3, 0), (3, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, border_grey),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(sl_tbl)
    elements.append(Spacer(1, 14))

    footer_style = ParagraphStyle("Footer", parent=styles["Normal"], fontSize=7.5, textColor=colors.HexColor("#64748B"), alignment=TA_CENTER)
    elements.append(Paragraph("This is a computer-generated payslip and does not require a physical signature. For payroll queries, contact payroll@apextechindia.example.", footer_style))

    doc.build(elements)

def generate_sample_e_excel(df_payroll: pd.DataFrame, month_label: str, output_excel_path: str) -> str:
    """Generates Sample E compliant Payroll Register & Statutory Cost Summary Excel workbook."""
    wb = openpyxl.Workbook()
    ws_reg = wb.active
    safe_month = month_label.replace(" ", "")
    ws_reg.title = f"Payroll_Register_{safe_month}"

    navy_fill = PatternFill("solid", fgColor="1B365D")
    sub_fill = PatternFill("solid", fgColor="D9E2EC")
    total_fill = PatternFill("solid", fgColor="F0F4F8")
    white_bold = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    dark_bold = Font(name="Calibri", size=11, bold=True, color="102A43")
    regular_font = Font(name="Calibri", size=10, color="102A43")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1")
    )

    cols = [
        "Emp_ID", "Employee_Name", "Department", "Payable_Days",
        "Earned_Basic", "Earned_DA", "Earned_HRA", "Earned_Special", "Overtime_Pay", "Gross_Earnings",
        "EE_EPF_12pct", "EE_ESIC_0_75pct", "Prof_Tax_PT", "Income_Tax_TDS", "Total_Withholdings", "Net_Salary_Payable",
        "ER_EPF_3_67pct", "ER_EPS_8_33pct", "ER_PF_Admin_1pct", "ER_ESIC_3_25pct", "Gratuity_Prov_4_81pct", "Total_Employer_Cost_CTC"
    ]
    ws_reg.append(cols)
    for col_idx in range(1, len(cols) + 1):
        cell = ws_reg.cell(1, col_idx)
        cell.fill = navy_fill
        cell.font = white_bold
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border

    for idx, r in df_payroll.iterrows():
        row_num = idx + 2
        row_vals = [
            r["Emp_ID"], r["Employee_Name"], r["Department"], r["Payable_Days"],
            r["Earned_Basic"], r["Earned_DA"], r["Earned_HRA"], r["Earned_Special"], r["Overtime_Pay"],
            f"=SUM(E{row_num}:I{row_num})",
            r["EE_EPF_12pct"], r["EE_ESIC_0_75pct"], r["Prof_Tax_PT"], r["Income_Tax_TDS"],
            f"=SUM(K{row_num}:N{row_num})",
            f"=J{row_num}-O{row_num}",
            r["ER_EPF_3_67pct"], r["ER_EPS_8_33pct"], r["ER_PF_Admin_1pct"], r["ER_ESIC_3_25pct"], r["Gratuity_Prov_4_81pct"],
            f"=J{row_num}+SUM(Q{row_num}:U{row_num})"
        ]
        ws_reg.append(row_vals)
        for c_i in range(1, len(cols) + 1):
            c = ws_reg.cell(row_num, c_i)
            c.font = regular_font
            c.border = thin_border
            if c_i >= 5:
                c.number_format = "#,##0.00"

    last_data_row = len(df_payroll) + 1
    tot_row = last_data_row + 1
    tot_vals = ["TOTAL", f"All Employees ({len(df_payroll)})", "", ""]
    for c_i in range(5, len(cols) + 1):
        col_ltr = get_column_letter(c_i)
        tot_vals.append(f"=SUM({col_ltr}2:{col_ltr}{last_data_row})")
    ws_reg.append(tot_vals)
    for c_i in range(1, len(cols) + 1):
        c = ws_reg.cell(tot_row, c_i)
        c.fill = total_fill
        c.font = dark_bold
        c.border = thin_border
        if c_i >= 5:
            c.number_format = "#,##0.00"

    # Sheet 2: Cost_&_Statutory_Summary
    ws_sum = wb.create_sheet(title="Cost_&_Statutory_Summary")
    reg_name = ws_reg.title
    ws_sum.append([f"PAYROLL COST, STATUTORY & WITHHOLDING SUMMARY — {month_label.upper()}", "", ""])
    ws_sum.merge_cells("A1:C1")
    ws_sum["A1"].fill = navy_fill
    ws_sum["A1"].font = white_bold
    ws_sum["A1"].alignment = Alignment(horizontal="center", vertical="center")

    ws_sum.append(["Category / Head", "Formula / Reference", "Amount (INR)"])
    for c_i in range(1, 4):
        ws_sum.cell(2, c_i).fill = sub_fill
        ws_sum.cell(2, c_i).font = dark_bold
        ws_sum.cell(2, c_i).border = thin_border

    summary_rows = [
        ("1. GROSS SALARY BREAKUP", "Section Header", None),
        ("Earned Basic Salary", "Linked to Register", f"={reg_name}!E{tot_row}"),
        ("Earned Dearness Allowance (DA)", "Linked to Register", f"={reg_name}!F{tot_row}"),
        ("Earned House Rent Allowance (HRA)", "Linked to Register", f"={reg_name}!G{tot_row}"),
        ("Earned Special Allowance", "Linked to Register", f"={reg_name}!H{tot_row}"),
        ("Overtime Allowance", "Linked to Register", f"={reg_name}!I{tot_row}"),
        ("Total Gross Salaries (A)", "Linked to Register", "=SUM(C4:C8)"),
        ("2. EMPLOYEE WITHHOLDINGS & DEDUCTIONS", "Section Header", None),
        ("Employee EPF Contribution (12%)", "Linked to Register", f"={reg_name}!K{tot_row}"),
        ("Employee ESIC Contribution (0.75%)", "Linked to Register", f"={reg_name}!L{tot_row}"),
        ("Maharashtra Professional Tax (PT)", "Linked to Register", f"={reg_name}!M{tot_row}"),
        ("Income Tax Withheld (TDS u/s 192)", "Linked to Register", f"={reg_name}!N{tot_row}"),
        ("Total Employee Withholdings (B)", "Linked to Register", "=SUM(C11:C14)"),
        ("3. NET BANK DISBURSEMENT", "Section Header", None),
        ("Net Salary Payable to Employees (A - B)", "Linked to Register", "=C9-C15"),
        ("4. EMPLOYER STATUTORY CONTRIBUTIONS & PROVISIONS", "Section Header", None),
        ("Employer EPF Share (3.67%)", "Linked to Register", f"={reg_name}!Q{tot_row}"),
        ("Employer EPS Pension Share (8.33%)", "Linked to Register", f"={reg_name}!R{tot_row}"),
        ("EPF Admin & EDLI Charges (1.00%)", "Linked to Register", f"={reg_name}!S{tot_row}"),
        ("Employer ESIC Contribution (3.25%)", "Linked to Register", f"={reg_name}!T{tot_row}"),
        ("Monthly Gratuity Provision (4.81% of Basic+DA)", "Linked to Register", f"={reg_name}!U{tot_row}"),
        ("Total Employer Statutory Cost (C)", "Linked to Register", "=SUM(C19:C23)"),
        ("5. TOTAL COMPANY PAYROLL COST (CTC) (A + C)", "Linked to Register", "=C9+C24"),
        ("6. STATUTORY CHALLAN PAYABLES SUMMARY", "Section Header", None),
        ("Total EPFO Challan Payable (EE PF + ER EPF + EPS + Admin)", "Linked to Register", "=C11+C19+C20+C21"),
        ("Total ESIC Challan Payable (EE ESIC + ER ESIC)", "Linked to Register", "=C12+C22"),
        ("Total PT Challan Payable (MahaGSTD)", "Linked to Register", "=C13"),
        ("Total Income Tax TDS Payable (Challan 281)", "Linked to Register", "=C14"),
    ]

    for idx, (head, ref, formula) in enumerate(summary_rows, start=3):
        ws_sum.append([head, ref, formula])
        is_sec = (ref == "Section Header")
        is_tot = head.startswith("Total ") or head.startswith("Net Salary")
        for c_i in range(1, 4):
            cell = ws_sum.cell(idx, c_i)
            cell.border = thin_border
            if is_sec:
                cell.fill = sub_fill
                cell.font = dark_bold
            elif is_tot:
                cell.fill = total_fill
                cell.font = dark_bold
            else:
                cell.font = regular_font
            if c_i == 3 and formula is not None:
                cell.number_format = "#,##0.00"

    for ws in [ws_reg, ws_sum]:
        for col in ws.columns:
            max_len = 0
            col_ltr = get_column_letter(col[0].column)
            for cell in col:
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            ws.column_dimensions[col_ltr].width = min(max(max_len + 4, 14), 48)

    wb.save(output_excel_path)
    return output_excel_path
