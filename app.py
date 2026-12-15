import base64
import getpass
import hashlib
import io
import json
import os
import smtplib
import socket
import subprocess
import sys
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

# Optional local suite modules if present in the same directory
try:
    import payroll_engine  # type: ignore
except Exception:
    payroll_engine = None

try:
    import email_dispatcher  # type: ignore
except Exception:
    email_dispatcher = None

try:
    import generate_license  # type: ignore
except Exception:
    generate_license = None

APP_DIR = Path(__file__).resolve().parent


def _safe_username() -> str:
    try:
        user = os.environ.get("USERNAME") or getpass.getuser() or "user"
    except Exception:
        user = "user"
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in user.strip())
    return cleaned or "user"


def _is_dir_writable(target: Path) -> bool:
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / f".write_test_{os.getpid()}_{_safe_username()}.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def _user_local_base() -> Path:
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        return Path(local_app) / "ApexPayroll" / _safe_username()
    return Path.home() / f".apexpayroll_{_safe_username()}"


def _resolve_writable_dir(env_var: str, default_subpath: str, fallback_subpath: str) -> Path:
    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        candidate = Path(env_val).expanduser().resolve()
        if _is_dir_writable(candidate):
            return candidate
    app_candidate = (APP_DIR / default_subpath).resolve()
    if _is_dir_writable(app_candidate):
        return app_candidate
    user_candidate = (_user_local_base() / fallback_subpath).resolve()
    user_candidate.mkdir(parents=True, exist_ok=True)
    return user_candidate


def _resolve_license_file() -> Path:
    env_val = os.environ.get("PAYROLL_LICENSE_FILE", "").strip()
    if env_val:
        return Path(env_val).expanduser().resolve()
    app_lic = (APP_DIR / "license.json").resolve()
    if app_lic.exists() or _is_dir_writable(APP_DIR):
        return app_lic
    user_lic = (_user_local_base() / "license.json").resolve()
    user_lic.parent.mkdir(parents=True, exist_ok=True)
    return user_lic


DATA_DIR = _resolve_writable_dir("PAYROLL_DATA_DIR", "data", "data")
OUTPUT_DIR = _resolve_writable_dir("PAYROLL_OUTPUT_DIR", "output", "output")
SLIPS_DIR = (OUTPUT_DIR / "salary_slips").resolve()
LICENSE_FILE = _resolve_license_file()


def _default_rdp_port() -> int:
    env_port = os.environ.get("PAYROLL_PORT", "").strip()
    if env_port.isdigit():
        return int(env_port)
    offset = sum(ord(c) for c in _safe_username()) % 200
    return 8520 + offset


DEFAULT_PORT = _default_rdp_port()


@st.cache_resource
def get_active_port(preferred_port: int) -> int:
    """Return preferred_port if free on 127.0.0.1, otherwise scan or pick a free OS port."""
    candidates = [int(preferred_port), 8520] + list(range(8521, 8750))
    for port in candidates:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _get_session_id() -> str:
    try:
        ctx = get_script_run_ctx()
        if ctx and getattr(ctx, "session_id", None):
            return str(ctx.session_id)[:8]
    except Exception:
        pass
    return f"{_safe_username()}_local"


for folder in (DATA_DIR, OUTPUT_DIR, SLIPS_DIR):
    folder.mkdir(parents=True, exist_ok=True)


def compute_sha256_license(company_name: str, salt: str = "APEX_INDIA_OFFLINE_2026") -> str:
    payload = f"{company_name.strip().upper()}::{salt}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest().upper()


def load_license_status() -> tuple[bool, str]:
    search_paths = [LICENSE_FILE]
    fallback_app_lic = (APP_DIR / "license.json").resolve()
    fallback_user_lic = (_user_local_base() / "license.json").resolve()
    for p in (fallback_app_lic, fallback_user_lic):
        if p not in search_paths:
            search_paths.append(p)

    existing_path = next((p for p in search_paths if p.exists()), None)
    if existing_path is None:
        return False, "No license.json found. Activate an offline SHA-256 license key."
    try:
        data = json.loads(existing_path.read_text(encoding="utf-8"))
        company = str(data.get("company_name", "")).strip()
        key = str(data.get("license_key", "")).strip().upper()
        if company and key and key == compute_sha256_license(company):
            return True, f"Licensed to: {company}"
        return False, "License key mismatch in license.json."
    except Exception as exc:
        return False, f"Invalid license.json: {exc}"


def save_license(company_name: str, license_key: str) -> Path:
    payload = {
        "company_name": company_name.strip(),
        "license_key": license_key.strip().upper(),
        "activated_at": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        LICENSE_FILE.parent.mkdir(parents=True, exist_ok=True)
        LICENSE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return LICENSE_FILE
    except Exception:
        user_target = (_user_local_base() / "license.json").resolve()
        user_target.parent.mkdir(parents=True, exist_ok=True)
        user_target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return user_target


def authenticate_user(username: str, password: str) -> str | None:
    credentials = {
        "admin": ("admin123", "Admin"),
        "hr_user": ("user123", "User"),
    }
    user_key = username.strip().lower()
    if user_key in credentials and credentials[user_key][0] == password:
        return credentials[user_key][1]
    return None


def _number_to_indian_words(amount: float) -> str:
    ones = [
        "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
        "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
        "Seventeen", "Eighteen", "Nineteen",
    ]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def two_digits(n: int) -> str:
        if n < 20:
            return ones[n]
        return f"{tens[n // 10]} {ones[n % 10]}".strip()

    def three_digits(n: int) -> str:
        if n >= 100:
            rem = n % 100
            return f"{ones[n // 100]} Hundred" + (f" {two_digits(rem)}" if rem else "")
        return two_digits(n)

    rupees = int(round(amount))
    if rupees == 0:
        return "Rupees Zero Only"

    parts = []
    crore = rupees // 10000000
    rupees %= 10000000
    lakh = rupees // 100000
    rupees %= 100000
    thousand = rupees // 1000
    rest = rupees % 1000

    if crore:
        parts.append(f"{two_digits(crore)} Crore")
    if lakh:
        parts.append(f"{two_digits(lakh)} Lakh")
    if thousand:
        parts.append(f"{two_digits(thousand)} Thousand")
    if rest:
        parts.append(three_digits(rest))

    return f"Rupees {' '.join(parts)} Only"


def _format_period_heading(period_label: str) -> str:
    try:
        dt = datetime.strptime(period_label.strip(), "%Y-%m")
        return dt.strftime("%B %Y").upper()
    except Exception:
        return period_label.upper()


def _normalize_id_col(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "Emp_ID" not in df.columns and "Employee_ID" in df.columns:
        df["Emp_ID"] = df["Employee_ID"]
    if "Name" not in df.columns and "Employee_Name" in df.columns:
        df["Name"] = df["Employee_Name"]
    if "Emp_ID" in df.columns:
        df["Emp_ID"] = df["Emp_ID"].astype(str).str.strip()
    return df


def _read_uploaded_or_path(file_obj) -> dict[str, pd.DataFrame]:
    if isinstance(file_obj, (str, Path)):
        p = Path(file_obj)
        if p.suffix.lower() == ".csv":
            return {"Sheet1": pd.read_csv(p)}
        xls = pd.ExcelFile(p)
        return {s: pd.read_excel(xls, sheet_name=s) for s in xls.sheet_names}
    name = getattr(file_obj, "name", "")
    if name.lower().endswith(".csv"):
        return {"Sheet1": pd.read_csv(file_obj)}
    xls = pd.ExcelFile(file_obj)
    return {s: pd.read_excel(xls, sheet_name=s) for s in xls.sheet_names}


def _parse_attendance_sheets(att_sheets: dict[str, pd.DataFrame]) -> pd.DataFrame:
    for sname, df in att_sheets.items():
        if "Monthly_Attendance_Summary" in sname or ("Present_Days" in df.columns and "Date" not in df.columns):
            out = _normalize_id_col(df)
            if "Payable_Days" in out.columns and "Calendar_Days" in out.columns:
                out["Payable_Days"] = out["Payable_Days"].fillna(
                    out["Calendar_Days"] - out.get("LOP_Days", 0).fillna(0)
                )
            return out

    first_df = next(iter(att_sheets.values()))
    logs = _normalize_id_col(first_df)
    if "Date" in logs.columns and "Emp_ID" in logs.columns:
        agg_rows = []
        for emp_id, grp in logs.groupby("Emp_ID", sort=False):
            cal_days = int(len(grp))
            status_col = grp.get("Attendance_Status", pd.Series(dtype=str)).astype(str).str.strip().str.lower()
            wo_days = int((status_col.isin(["wo", "weekly off", "holiday"])).sum())
            lop_days = float((status_col.isin(["lop", "absent", "unpaid leave"])).sum())
            paid_leaves = float((status_col.isin(["pl", "cl", "sl", "paid leave", "leave"])).sum())
            present_days = float((status_col.isin(["present", "half day", "od"])).sum())
            payable_days = max(0.0, float(cal_days) - lop_days)
            ot_hours = float(pd.to_numeric(grp.get("Overtime_Hours", 0), errors="coerce").fillna(0).sum())
            emp_name = grp["Name"].dropna().iloc[0] if "Name" in grp.columns and not grp["Name"].dropna().empty else ""
            agg_rows.append({
                "Emp_ID": emp_id,
                "Employee_Name": emp_name,
                "Calendar_Days": cal_days,
                "Weekly_Offs": wo_days,
                "Present_Days": present_days,
                "Paid_Leaves": paid_leaves,
                "LOP_Days": lop_days,
                "Payable_Days": payable_days,
                "Total_Overtime_Hours": ot_hours,
            })
        return pd.DataFrame(agg_rows)
    return _normalize_id_col(first_df)


def _flag_yes(val, default: bool = True) -> bool:
    if pd.isna(val):
        return default
    s = str(val).strip().lower()
    if s in ("no", "false", "0", "n", "exempt"):
        return False
    if s in ("yes", "true", "1", "y", "applicable"):
        return True
    return default


def calculate_indian_payroll_row(row: pd.Series) -> dict:
    basic = float(row.get("Basic_Salary", row.get("Basic", 0)) or 0)
    da = float(row.get("DA", 0) or 0)
    hra = float(row.get("HRA", basic * 0.40) or 0)
    special_allowance = float(row.get("Special_Allowance", 0) or 0)
    ot_rate = float(row.get("OT_Hourly_Rate", 0) or 0)
    ot_hours = float(row.get("Total_Overtime_Hours", row.get("Overtime_Hours", 0)) or 0)

    cal_days = float(row.get("Calendar_Days", row.get("Total_Days", 30)) or 30)
    if pd.notna(row.get("Payable_Days")):
        payable_days = float(row.get("Payable_Days"))
    elif pd.notna(row.get("LOP_Days")):
        payable_days = max(0.0, cal_days - float(row.get("LOP_Days") or 0))
    elif pd.notna(row.get("Present_Days")) and "Weekly_Offs" not in row:
        payable_days = float(row.get("Present_Days"))
    else:
        payable_days = cal_days

    lop_days = max(0.0, round(cal_days - payable_days, 2))
    lop_factor = max(0.0, min(1.0, payable_days / cal_days)) if cal_days > 0 else 1.0

    earned_basic = round(basic * lop_factor, 2)
    earned_da = round(da * lop_factor, 2)
    earned_hra = round(hra * lop_factor, 2)
    earned_special = round(special_allowance * lop_factor, 2)
    overtime_pay = round(ot_rate * ot_hours, 2)

    fixed_gross = round(basic + da + hra + special_allowance, 2)
    gross_monthly = round(earned_basic + earned_da + earned_hra + earned_special + overtime_pay, 2)

    pf_applicable = _flag_yes(row.get("PF_Applicable"), default=True)
    pf_wage_cap = _flag_yes(row.get("PF_Wage_Cap_15000"), default=True)
    pf_base = earned_basic + earned_da
    if pf_applicable:
        epf_wage = min(pf_base, 15000.0) if pf_wage_cap else pf_base
        employee_epf = round(epf_wage * 0.12, 2)
        employer_eps = round(min(epf_wage, 15000.0) * 0.0833, 2)
        employer_epf_share = round(employee_epf - employer_eps, 2)
        employer_pf_admin = round(epf_wage * 0.01, 2)
        employer_epf_total = round(employer_epf_share + employer_eps + employer_pf_admin, 2)
    else:
        employee_epf = 0.0
        employer_eps = 0.0
        employer_epf_share = 0.0
        employer_pf_admin = 0.0
        employer_epf_total = 0.0

    esic_flag = row.get("ESIC_Applicable")
    if pd.notna(esic_flag):
        esic_applicable = _flag_yes(esic_flag, default=(fixed_gross <= 21000.0))
    else:
        esic_applicable = fixed_gross <= 21000.0

    if esic_applicable and fixed_gross <= 21000.0:
        employee_esic = round(gross_monthly * 0.0075, 2)
        employer_esic = round(gross_monthly * 0.0325, 2)
    else:
        employee_esic = 0.0
        employer_esic = 0.0

    pt_applicable = _flag_yes(row.get("PT_Applicable"), default=True)
    pt = 200.0 if (pt_applicable and gross_monthly > 10000.0) else 0.0

    if pd.notna(row.get("Monthly_TDS_Declared")):
        tds_monthly = round(float(row.get("Monthly_TDS_Declared") or 0), 2)
    else:
        annual_gross = gross_monthly * 12.0
        tds_monthly = round(((annual_gross - 300000.0) * 0.05) / 12.0, 2) if annual_gross > 300000.0 else 0.0

    grat_applicable = _flag_yes(row.get("Gratuity_Applicable"), default=True)
    gratuity_accrual = round((basic + da) * 0.0481, 2) if grat_applicable else 0.0

    total_deductions = round(employee_epf + employee_esic + pt + tds_monthly, 2)
    net_pay = round(gross_monthly - total_deductions, 2)
    ctc_monthly = round(gross_monthly + employer_epf_total + employer_esic + gratuity_accrual, 2)

    return {
        "Calendar_Days": int(cal_days),
        "Payable_Days": payable_days,
        "LOP_Days": lop_days,
        "Fixed_Basic": round(basic, 2),
        "Fixed_DA": round(da, 2),
        "Fixed_HRA": round(hra, 2),
        "Fixed_Special": round(special_allowance, 2),
        "Fixed_Gross": fixed_gross,
        "Earned_Basic": earned_basic,
        "Earned_DA": earned_da,
        "Earned_HRA": earned_hra,
        "Earned_Special": earned_special,
        "Overtime_Pay": overtime_pay,
        "Gross_Earnings": gross_monthly,
        "Employee_EPF": employee_epf,
        "Employer_EPF_Share": employer_epf_share,
        "Employer_EPS": employer_eps,
        "Employer_PF_Admin": employer_pf_admin,
        "Employer_EPF": employer_epf_total,
        "Employee_ESIC": employee_esic,
        "Employer_ESIC": employer_esic,
        "Professional_Tax": pt,
        "TDS_Monthly": tds_monthly,
        "Gratuity_Accrual": gratuity_accrual,
        "Total_Deductions": total_deductions,
        "Net_Pay": net_pay,
        "Monthly_CTC": ctc_monthly,
    }


def generate_text_slip(emp_row: pd.Series, period_label: str) -> Path:
    emp_id = str(emp_row.get("Emp_ID", emp_row.get("Employee_ID", "EMP"))).strip()
    raw_name = str(emp_row.get("Name", emp_row.get("Employee_Name", "Employee"))).strip()
    safe_name = raw_name.replace(" ", "_")
    slip_path = SLIPS_DIR / f"Salary_Slip_{emp_id}_{safe_name}_{period_label}.txt"
    lines = [
        "APEX TECHNOLOGIES INDIA PVT. LTD.",
        "Plot 42, Rajiv Gandhi Infotech Park, Hinjawadi Phase II, Pune - 411057 | GSTIN: 27AABCA1234F1Z5",
        f"PAYSLIP FOR THE MONTH OF {_format_period_heading(period_label)}",
        f"Employee ID: {emp_id} | Name: {raw_name}",
        f"Designation: {emp_row.get('Designation', 'N/A')} | Department: {emp_row.get('Department', 'N/A')}",
        f"PAN: {emp_row.get('PAN', 'N/A')} | UAN: {emp_row.get('UAN_No', 'N/A')}",
        f"Gross Earnings: INR {float(emp_row.get('Gross_Earnings', 0)):,.2f}",
        f"EPF (Employee): INR {float(emp_row.get('Employee_EPF', 0)):,.2f}",
        f"ESIC (Employee): INR {float(emp_row.get('Employee_ESIC', 0)):,.2f}",
        f"Professional Tax: INR {float(emp_row.get('Professional_Tax', 0)):,.2f}",
        f"TDS: INR {float(emp_row.get('TDS_Monthly', 0)):,.2f}",
        f"Total Deductions: INR {float(emp_row.get('Total_Deductions', 0)):,.2f}",
        f"Net Payable Salary: INR {float(emp_row.get('Net_Pay', 0)):,.2f}",
    ]
    slip_path.write_text("\n".join(lines), encoding="utf-8")
    return slip_path


def generate_professional_pdf_slip(
    emp_row: pd.Series,
    period_label: str,
    company_name: str = "APEX TECHNOLOGIES INDIA PVT. LTD.",
    pdf_path: Path | None = None,
) -> Path:
    emp_id = str(emp_row.get("Emp_ID", emp_row.get("Employee_ID", "EMP"))).strip()
    raw_name = str(emp_row.get("Name", emp_row.get("Employee_Name", "Employee"))).strip()
    safe_name = raw_name.replace(" ", "_")
    if pdf_path is None:
        pdf_path = SLIPS_DIR / f"Salary_Slip_{emp_id}_{safe_name}_{period_label}.pdf"
    pdf_path = Path(pdf_path)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    page_w, page_h = A4
    margin = 14 * mm
    usable_w = page_w - 2 * margin

    navy = colors.HexColor("#1B436B")
    sub_banner_bg = colors.HexColor("#D9E2F3")
    zebra_bg = colors.HexColor("#F8FAFC")
    total_bg = colors.HexColor("#EAEFF7")
    border_grey = colors.HexColor("#B8C4D4")
    muted_text = colors.HexColor("#4A5568")

    y = page_h - 18 * mm

    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 15)
    c.drawCentredString(page_w / 2, y, company_name.upper())
    y -= 5.5 * mm

    c.setFillColor(muted_text)
    c.setFont("Helvetica", 8.5)
    c.drawCentredString(
        page_w / 2,
        y,
        "Plot 42, Rajiv Gandhi Infotech Park, Hinjawadi Phase II, Pune - 411057 | GSTIN: 27AABCA1234F1Z5",
    )
    y -= 5 * mm

    banner_h = 8 * mm
    c.setFillColor(sub_banner_bg)
    c.rect(margin, y - banner_h, usable_w, banner_h, stroke=0, fill=1)
    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(page_w / 2, y - 5.6 * mm, f"PAYSLIP FOR THE MONTH OF {_format_period_heading(period_label)}")
    y -= (banner_h + 3 * mm)

    def _clean_str(val, default="N/A") -> str:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return default
        s = str(val).strip()
        if s.endswith(".0") and s[:-2].isdigit():
            s = s[:-2]
        return s if s and s.lower() != "nan" else default

    doj_raw = _clean_str(emp_row.get("Date_of_Joining"))
    if " " in doj_raw:
        doj_raw = doj_raw.split(" ")[0]

    acct_no = _clean_str(emp_row.get("Bank_Account_No"))
    ifsc = _clean_str(emp_row.get("IFSC_Code"))
    acct_ifsc = f"{acct_no} / {ifsc}" if (acct_no != "N/A" or ifsc != "N/A") else "N/A"

    cal_days = int(float(emp_row.get("Calendar_Days", 30) or 30))
    pay_days = float(emp_row.get("Payable_Days", cal_days) or cal_days)
    lop_days = float(emp_row.get("LOP_Days", 0) or 0)
    pay_days_str = f"{int(pay_days) if pay_days.is_integer() else pay_days} / {int(lop_days) if lop_days.is_integer() else lop_days} (Out of {cal_days})"

    meta_rows = [
        ["Employee ID:", emp_id, "Employee Name:", raw_name],
        ["Designation:", _clean_str(emp_row.get("Designation")), "Department:", _clean_str(emp_row.get("Department"))],
        ["Date of Joining:", doj_raw, "PAN:", _clean_str(emp_row.get("PAN"))],
        ["UAN Number:", _clean_str(emp_row.get("UAN_No")), "ESIC Number:", _clean_str(emp_row.get("ESIC_No"))],
        ["Bank Name:", _clean_str(emp_row.get("Bank_Name")), "Account No. / IFSC:", acct_ifsc],
        ["Tax Regime:", _clean_str(emp_row.get("Tax_Regime"), "New Regime"), "Paid Days / LOP Days:", pay_days_str],
    ]
    meta_widths = [usable_w * 0.19, usable_w * 0.31, usable_w * 0.21, usable_w * 0.29]
    meta_table = Table(meta_rows, colWidths=meta_widths, rowHeights=[6.3 * mm] * len(meta_rows))
    meta_table.setStyle(
        TableStyle([
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
            ("FONTNAME", (3, 0), (3, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.2),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1A202C")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("GRID", (0, 0), (-1, -1), 0.5, border_grey),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, zebra_bg]),
        ])
    )
    _, meta_h = meta_table.wrap(usable_w, page_h)
    meta_table.drawOn(c, margin, y - meta_h)
    y -= (meta_h + 4.5 * mm)

    def _fmt(v) -> str:
        return f"{float(v or 0):,.2f}"

    ed_rows = [
        ["EARNINGS", "FIXED (INR)", "EARNED (INR)", "DEDUCTIONS", "AMOUNT (INR)"],
        ["Basic Salary", _fmt(emp_row.get("Fixed_Basic", emp_row.get("Basic_Salary", 0))), _fmt(emp_row.get("Earned_Basic", 0)), "Provident Fund (EPF - 12%)", _fmt(emp_row.get("Employee_EPF", 0))],
        ["House Rent Allowance (HRA)", _fmt(emp_row.get("Fixed_HRA", emp_row.get("HRA", 0))), _fmt(emp_row.get("Earned_HRA", 0)), "ESIC Contribution (0.75%)", _fmt(emp_row.get("Employee_ESIC", 0))],
        ["Dearness Allowance (DA)", _fmt(emp_row.get("Fixed_DA", emp_row.get("DA", 0))), _fmt(emp_row.get("Earned_DA", 0)), "Professional Tax (Maharashtra)", _fmt(emp_row.get("Professional_Tax", 0))],
        ["Special Allowance", _fmt(emp_row.get("Fixed_Special", emp_row.get("Special_Allowance", 0))), _fmt(emp_row.get("Earned_Special", 0)), "Income Tax (TDS)", _fmt(emp_row.get("TDS_Monthly", 0))],
        ["Overtime Allowance", "0.00", _fmt(emp_row.get("Overtime_Pay", 0)), "", ""],
        [
            "TOTAL EARNINGS (A)",
            _fmt(emp_row.get("Fixed_Gross", 0)),
            _fmt(emp_row.get("Gross_Earnings", 0)),
            "TOTAL DEDUCTIONS (B)",
            _fmt(emp_row.get("Total_Deductions", 0)),
        ],
    ]
    ed_widths = [usable_w * 0.27, usable_w * 0.13, usable_w * 0.13, usable_w * 0.32, usable_w * 0.15]
    ed_table = Table(ed_rows, colWidths=ed_widths, rowHeights=[7 * mm] + [6.3 * mm] * 5 + [7 * mm])
    ed_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.3),
            ("FONTNAME", (0, 1), (-1, -2), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -2), 8.2),
            ("BACKGROUND", (0, -1), (-1, -1), total_bg),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, -1), (-1, -1), 8.5),
            ("ALIGN", (1, 0), (2, -1), "RIGHT"),
            ("ALIGN", (4, 0), (4, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("GRID", (0, 0), (-1, -1), 0.5, border_grey),
            ("LINEAFTER", (2, 0), (2, -1), 1.0, navy),
        ])
    )
    _, ed_h = ed_table.wrap(usable_w, page_h)
    ed_table.drawOn(c, margin, y - ed_h)
    y -= (ed_h + 4.5 * mm)

    net_pay_val = float(emp_row.get("Net_Pay", 0) or 0)
    words_str = _number_to_indian_words(net_pay_val)
    net_rows = [
        ["NET PAYABLE SALARY (A - B)", "", f"INR {net_pay_val:,.2f}"],
        ["Amount in Words", words_str, ""],
    ]
    net_widths = [usable_w * 0.25, usable_w * 0.52, usable_w * 0.23]
    net_table = Table(net_rows, colWidths=net_widths, rowHeights=[7.5 * mm, 6.8 * mm])
    net_table.setStyle(
        TableStyle([
            ("SPAN", (0, 0), (1, 0)),
            ("SPAN", (1, 1), (2, 1)),
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9.5),
            ("ALIGN", (2, 0), (2, 0), "RIGHT"),
            ("BACKGROUND", (0, 1), (-1, 1), zebra_bg),
            ("FONTNAME", (0, 1), (0, 1), "Helvetica-Oblique"),
            ("FONTNAME", (1, 1), (2, 1), "Helvetica-BoldOblique"),
            ("FONTSIZE", (0, 1), (-1, 1), 8.1),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("GRID", (0, 0), (-1, -1), 0.5, border_grey),
        ])
    )
    _, net_h = net_table.wrap(usable_w, page_h)
    net_table.drawOn(c, margin, y - net_h)
    y -= (net_h + 4.5 * mm)

    er_epf_combined = float(emp_row.get("Employer_EPF_Share", 0) or 0) + float(emp_row.get("Employer_EPS", 0) or 0)
    if er_epf_combined == 0 and float(emp_row.get("Employer_EPF", 0) or 0) > 0:
        er_epf_combined = float(emp_row.get("Employer_EPF", 0) or 0)
    er_admin = float(emp_row.get("Employer_PF_Admin", 0) or 0)
    er_esic = float(emp_row.get("Employer_ESIC", 0) or 0)
    er_grat = float(emp_row.get("Gratuity_Accrual", 0) or 0)

    open_pl = float(emp_row.get("Opening_PL", 0) or 0)
    pl_acc = float(emp_row.get("PL_Accrued", 0) or 0)
    pl_av = float(emp_row.get("PL_Availed", 0) or 0)
    close_pl = float(emp_row.get("Closing_PL", open_pl + pl_acc - pl_av))

    open_cl = float(emp_row.get("Opening_CL", 0) or 0)
    cl_av = float(emp_row.get("CL_Availed", 0) or 0)
    close_cl = float(emp_row.get("Closing_CL", open_cl - cl_av))

    open_sl = float(emp_row.get("Opening_SL", 0) or 0)
    sl_av = float(emp_row.get("SL_Availed", 0) or 0)
    close_sl = float(emp_row.get("Closing_SL", open_sl - sl_av))

    stat_rows = [
        ["EMPLOYER STATUTORY (NON-CASH)", "AMOUNT (INR)", f"LEAVE SUMMARY ({_format_period_heading(period_label)})", "DAYS"],
        ["Employer EPF + EPS (12%)", _fmt(er_epf_combined), "Opening Privilege Leave (PL)", f"{open_pl:.1f}"],
        ["PF Admin & EDLI Charges (1%)", _fmt(er_admin), "PL Accrued (+) / Availed (-)", f"+{pl_acc:.1f} / -{pl_av:.1f}"],
        ["Employer ESIC (3.25%)", _fmt(er_esic), "Closing PL Balance", f"{close_pl:.1f}"],
        ["Monthly Gratuity Provision (4.81%)", _fmt(er_grat), "Closing CL / SL Balance", f"CL: {close_cl:.1f} | SL: {close_sl:.1f}"],
    ]
    stat_widths = [usable_w * 0.37, usable_w * 0.16, usable_w * 0.32, usable_w * 0.15]
    stat_table = Table(stat_rows, colWidths=stat_widths, rowHeights=[6.8 * mm] + [6.0 * mm] * 4)
    stat_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), sub_banner_bg),
            ("TEXTCOLOR", (0, 0), (-1, 0), navy),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 7.8),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -1), 8.0),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("ALIGN", (3, 0), (3, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("GRID", (0, 0), (-1, -1), 0.5, border_grey),
            ("LINEAFTER", (1, 0), (1, -1), 1.0, navy),
        ])
    )
    _, stat_h = stat_table.wrap(usable_w, page_h)
    stat_table.drawOn(c, margin, y - stat_h)
    y -= (stat_h + 7 * mm)

    c.setFillColor(muted_text)
    c.setFont("Helvetica", 8)
    c.drawString(
        margin,
        y,
        "This is a computer-generated payslip and does not require a physical signature. For payroll queries, contact payroll@apextechindia.example.",
    )

    c.save()
    return pdf_path


def txt_slip_to_pdf(txt_path: Path, pdf_path: Path | None = None) -> Path:
    txt_path = Path(txt_path)
    pdf_path = txt_path.with_suffix(".pdf") if pdf_path is None else Path(pdf_path)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    lines = txt_path.read_text(encoding="utf-8").splitlines()
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    _, height = A4
    y = height - 60

    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y, "SALARY SLIP")
    y -= 28

    c.setFont("Helvetica", 10.5)
    for line in lines:
        if y < 60:
            c.showPage()
            c.setFont("Helvetica", 10.5)
            y = height - 60
        c.drawString(50, y, line)
        y -= 18

    c.save()
    return pdf_path


def build_updated_leave_statutory_workbook(
    result_df: pd.DataFrame,
    period_label: str,
    raw_stat_sheets: dict[str, pd.DataFrame] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, bytes]:
    leave_rows = []
    for _, r in result_df.iterrows():
        emp_id = str(r.get("Emp_ID", "")).strip()
        emp_name = str(r.get("Name", "")).strip()
        open_pl = float(r.get("Opening_PL", 0) or 0)
        open_cl = float(r.get("Opening_CL", 0) or 0)
        open_sl = float(r.get("Opening_SL", 0) or 0)
        pl_acc = float(r.get("PL_Accrued", 1.5) or 0)
        pl_av = float(r.get("PL_Availed", 0) or 0)
        cl_av = float(r.get("CL_Availed", 0) or 0)
        sl_av = float(r.get("SL_Availed", 0) or 0)
        lop = float(r.get("LOP_Days", 0) or 0)
        close_pl = round(open_pl + pl_acc - pl_av, 2)
        close_cl = round(open_cl - cl_av, 2)
        close_sl = round(open_sl - sl_av, 2)

        leave_rows.append({
            "Employee_ID": emp_id,
            "Employee_Name": emp_name,
            "Period": period_label,
            "Opening_PL": open_pl,
            "Opening_CL": open_cl,
            "Opening_SL": open_sl,
            "PL_Accrued": pl_acc,
            "PL_Availed": pl_av,
            "CL_Availed": cl_av,
            "SL_Availed": sl_av,
            "LOP_Days": lop,
            "Closing_PL": close_pl,
            "Closing_CL": close_cl,
            "Closing_SL": close_sl,
        })
    updated_leave_df = pd.DataFrame(leave_rows)

    stat_rows = []
    for _, r in result_df.iterrows():
        emp_id = str(r.get("Emp_ID", "")).strip()
        emp_name = str(r.get("Name", "")).strip()
        doj = str(r.get("Date_of_Joining", "")).split(" ")[0]
        yrs_service = float(r.get("Completed_Years_Service", 0) or 0)
        basic_da = float(r.get("Fixed_Basic", 0) or 0) + float(r.get("Fixed_DA", 0) or 0)
        eligible = "Yes" if yrs_service >= 5.0 else "No (Provision Only)"
        accrued_gratuity = round((basic_da * 15.0 / 26.0) * round(yrs_service, 0), 2)
        monthly_grat = float(r.get("Gratuity_Accrual", round(basic_da * 0.0481, 2)) or 0)

        prev_ee_pf = float(r.get("Cumulative_PF_Employee_YTD", 0) or 0)
        prev_er_pf = float(r.get("Cumulative_PF_Employer_YTD", 0) or 0)
        curr_ee_pf = float(r.get("Employee_EPF", 0) or 0)
        curr_er_pf = float(r.get("Employer_EPF_Share", 0) or 0) + float(r.get("Employer_EPS", 0) or 0)

        fixed_gross = float(r.get("Fixed_Gross", 0) or 0)
        esic_note = "Applicable (Gross <= 21,000)" if fixed_gross <= 21000.0 else "Exempt (Gross > 21,000)"
        pt_amt = float(r.get("Professional_Tax", 0) or 0)
        pt_note = f"Rs. {int(pt_amt)}/month deducted" if pt_amt > 0 else "Exempt (Gross <= Rs. 10,000)"

        stat_rows.append({
            "Employee_ID": emp_id,
            "Employee_Name": emp_name,
            "Date_of_Joining": doj,
            "Completed_Years_Service": yrs_service,
            "Last_Drawn_Basic_DA": basic_da,
            "Gratuity_Eligible_5Yrs": eligible,
            "Accrued_Gratuity_Liability": accrued_gratuity,
            "Monthly_Gratuity_Provision_4_81pct": monthly_grat,
            "Prior_PF_Employee_YTD": prev_ee_pf,
            "Current_Month_EE_EPF": curr_ee_pf,
            "Updated_PF_Employee_YTD": round(prev_ee_pf + curr_ee_pf, 2),
            "Prior_PF_Employer_YTD": prev_er_pf,
            "Current_Month_ER_EPF_EPS": curr_er_pf,
            "Updated_PF_Employer_YTD": round(prev_er_pf + curr_er_pf, 2),
            "Current_Month_PT": pt_amt,
            "Current_Month_TDS": float(r.get("TDS_Monthly", 0) or 0),
            "ESIC_Wage_Ceiling_Check": esic_note,
            "Maharashtra_PT_Slab_Note": pt_note,
        })
    updated_stat_df = pd.DataFrame(stat_rows)

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="1B436B", end_color="1B436B", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    zebra_fill = PatternFill(start_color="F4F7FA", end_color="F4F7FA", fill_type="solid")
    thin_side = Side(border_style="thin", color="CBD5E1")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    def _write_sheet(ws, df_sheet: pd.DataFrame):
        ws.append(list(df_sheet.columns))
        for col_idx in range(1, len(df_sheet.columns) + 1):
            cell = ws.cell(1, col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = cell_border
        ws.row_dimensions[1].height = 26

        for row_idx, row_vals in enumerate(df_sheet.itertuples(index=False), start=2):
            ws.append(list(row_vals))
            for col_idx, val in enumerate(row_vals, start=1):
                cell = ws.cell(row_idx, col_idx)
                cell.border = cell_border
                if row_idx % 2 == 1:
                    cell.fill = zebra_fill
                if isinstance(val, float):
                    cell.number_format = "#,##0.00"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                elif isinstance(val, int):
                    cell.number_format = "#,##0"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")

        for col_idx, col_name in enumerate(df_sheet.columns, start=1):
            max_len = max([len(str(col_name))] + [len(str(v)) for v in df_sheet[col_name].fillna("")])
            ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 5, 32)
        ws.freeze_panes = "A2"

    ws_leave = wb.active
    ws_leave.title = f"Leave_Register_{period_label}"
    _write_sheet(ws_leave, updated_leave_df)

    ws_stat = wb.create_sheet(title="Statutory_Master_&_Gratuity")
    _write_sheet(ws_stat, updated_stat_df)

    buf = io.BytesIO()
    wb.save(buf)
    return updated_leave_df, updated_stat_df, buf.getvalue()


def send_slip_email_smtp(
    recipient_email: str,
    subject: str,
    body: str,
    pdf_path: Path,
    smtp_host: str,
    smtp_port: int,
    sender_email: str,
    smtp_password: str = "",
    use_tls: bool = True,
) -> None:
    msg = EmailMessage()
    msg["From"] = sender_email
    msg["To"] = recipient_email
    msg["Subject"] = subject
    msg.set_content(body)

    pdf_bytes = Path(pdf_path).read_bytes()
    msg.add_attachment(
        pdf_bytes,
        maintype="application",
        subtype="pdf",
        filename=Path(pdf_path).name,
    )

    with smtplib.SMTP(smtp_host, int(smtp_port), timeout=30) as server:
        if use_tls:
            server.starttls()
        if smtp_password:
            server.login(sender_email, smtp_password)
        server.send_message(msg)


def send_slip_via_apps_script(
    webapp_url: str,
    token: str,
    recipient_email: str,
    subject: str,
    body: str,
    pdf_path: Path,
    timeout: int = 30,
) -> dict:
    pdf_file = Path(pdf_path)
    pdf_b64 = base64.b64encode(pdf_file.read_bytes()).decode("ascii")

    payload = {
        "token": token,
        "recipient": recipient_email,
        "subject": subject,
        "body": body,
        "filename": pdf_file.name,
        "pdf_base64": pdf_b64,
    }

    req = urllib.request.Request(
        url=webapp_url.strip(),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_text = resp.read().decode("utf-8")
        if not raw_text.strip():
            raise RuntimeError("Apps Script returned an empty response. Redeploy Web App with a New Version.")
        result = json.loads(raw_text)

    if not result.get("ok"):
        raise RuntimeError(result.get("error", "Apps Script returned ok=false"))
    return result


def main() -> None:
    st.set_page_config(
        page_title="Apex Offline Payroll Suite (India)",
        page_icon="💼",
        layout="wide",
    )

    st.session_state.setdefault("logged_in", False)
    st.session_state.setdefault("username", "")
    st.session_state.setdefault("role", "User")
    st.session_state.setdefault("company_name", "APEX TECHNOLOGIES INDIA PVT. LTD.")
    st.session_state.setdefault("payroll_df", None)
    st.session_state.setdefault("generated_txt_slips", [])
    st.session_state.setdefault("generated_pdf_slips", [])
    st.session_state.setdefault("updated_leave_df", None)
    st.session_state.setdefault("updated_stat_df", None)
    st.session_state.setdefault("updated_reg_bytes", None)
    st.session_state.setdefault("updated_reg_path", "")

    st.title("Apex Offline Payroll Suite — India")
    active_port = get_active_port(DEFAULT_PORT)
    session_tag = _get_session_id()
    rdp_user = _safe_username()
    st.caption(
        f"Local URL: http://127.0.0.1:{active_port} • RDP User: {rdp_user} • Session: {session_tag} • "
        f"Output: `{OUTPUT_DIR}`"
    )

    with st.sidebar:
        st.header("License & Access")
        lic_ok, lic_msg = load_license_status()
        if lic_ok:
            st.success(lic_msg)
            st.session_state["company_name"] = lic_msg.replace("Licensed to:", "").strip()
        else:
            st.warning(lic_msg)

        with st.expander("Offline License Activation", expanded=not lic_ok):
            lic_company = st.text_input("Company Name", value="Apex Technologies India Pvt. Ltd.")
            lic_key = st.text_input("SHA-256 License Key", type="password")
            col_a, col_b = st.columns(2)
            with col_a:
                if st.button("Activate Key", use_container_width=True):
                    if lic_company.strip() and lic_key.strip():
                        saved_to = save_license(lic_company, lic_key)
                        st.success(f"License saved to {saved_to.name}.")
                        st.rerun()
                    else:
                        st.error("Enter both Company Name and License Key.")
            with col_b:
                if st.button("Generate Demo Key", use_container_width=True):
                    st.code(compute_sha256_license(lic_company), language="text")

        st.divider()
        if not st.session_state["logged_in"]:
            st.subheader("Role-Based Sign In")
            login_user = st.text_input("Username", value="admin")
            login_pass = st.text_input("Password", type="password", value="admin123")
            if st.button("Sign In", type="primary", use_container_width=True):
                role = authenticate_user(login_user, login_pass)
                if role:
                    st.session_state["logged_in"] = True
                    st.session_state["username"] = login_user.strip()
                    st.session_state["role"] = role
                    st.rerun()
                else:
                    st.error("Invalid credentials. Try admin / admin123 or hr_user / user123.")
        else:
            st.success(f"Signed in as **{st.session_state['username']}** ({st.session_state['role']})")
            if st.button("Sign Out", use_container_width=True):
                st.session_state["logged_in"] = False
                st.session_state["username"] = ""
                st.session_state["role"] = "User"
                st.rerun()

    if not st.session_state["logged_in"]:
        st.info("Please sign in from the left sidebar to access the 3-stage payroll workflow.")
        return

    is_admin = st.session_state["role"] == "Admin"
    pay_period = st.selectbox("Payroll Period", ["2026-12", "2026-11", "2026-10"], index=0)

    stage1_tab, stage2_tab, stage3_tab = st.tabs([
        "Stage 1: Run Payroll & PDF Slips",
        "Stage 2: Email PDF Dispatch",
        "Stage 3: Financial Data (Samples E & F)",
    ])

    with stage1_tab:
        st.subheader("Sample Inputs: Attendance (Sample A), Salary Structure (Sample B), Leave/Statutory (Sample C)")
        col1, col2, col3 = st.columns(3)
        with col1:
            att_file = st.file_uploader("Sample A — Biometric Attendance (CSV/XLSX)", type=["csv", "xlsx"])
        with col2:
            sal_file = st.file_uploader("Sample B — Salary Structure (CSV/XLSX)", type=["csv", "xlsx"])
        with col3:
            stat_file = st.file_uploader("Sample C — Leave & Statutory Register (CSV/XLSX)", type=["csv", "xlsx"])

        auto_pdf = st.checkbox("Automatically generate corporate PDF salary slips", value=True)

        if st.button("Run Payroll & Generate Slips (Sample D)", type="primary"):
            if sal_file is not None:
                sal_sheets = _read_uploaded_or_path(sal_file)
                sal_df = _normalize_id_col(next(iter(sal_sheets.values())))
            else:
                sal_df = pd.DataFrame([
                    {
                        "Emp_ID": "EMP001", "Name": "Aarav Kulkarni", "Designation": "Senior Software Engineer",
                        "Department": "Technology", "Date_of_Joining": "2021-04-12", "PAN": "ABCPK1234F",
                        "UAN_No": "101234567890", "Bank_Name": "HDFC Bank", "Bank_Account_No": "50100234567891",
                        "IFSC_Code": "HDFC0000104", "Tax_Regime": "New Regime", "Email": "aigodboleoffice@gmail.com",
                        "Basic_Salary": 62500, "DA": 0, "HRA": 25000, "Special_Allowance": 37500,
                        "Present_Days": 30, "Total_Days": 30, "Monthly_TDS_Declared": 8500,
                    },
                    {
                        "Emp_ID": "EMP002", "Name": "Sneha Deshmukh", "Designation": "Accounts & Compliance Executive",
                        "Department": "Finance", "Date_of_Joining": "2022-08-01", "PAN": "BCGPD5678M",
                        "UAN_No": "101234567891", "Bank_Name": "ICICI Bank", "Bank_Account_No": "501234567",
                        "IFSC_Code": "ICIC0000005", "Tax_Regime": "New Regime", "Email": "sneha.deshmukh@example.com",
                        "Basic_Salary": 22500, "DA": 2250, "HRA": 9000, "Special_Allowance": 11250,
                        "Present_Days": 30, "Total_Days": 30, "Monthly_TDS_Declared": 0,
                    },
                    {
                        "Emp_ID": "EMP003", "Name": "Rohan Jadhav", "Designation": "Operations Coordinator",
                        "Department": "Operations", "Date_of_Joining": "2023-02-15", "PAN": "DEFGJ9012R",
                        "UAN_No": "101234567892", "Bank_Name": "State Bank of India", "Bank_Account_No": "30987654321",
                        "IFSC_Code": "SBIN0000454", "Tax_Regime": "New Regime", "Email": "rohan.jadhav@example.com",
                        "Basic_Salary": 10000, "DA": 1500, "HRA": 4000, "Special_Allowance": 4000,
                        "Present_Days": 29, "Total_Days": 30, "Monthly_TDS_Declared": 0,
                    },
                ])

            if att_file is not None:
                att_sheets = _read_uploaded_or_path(att_file)
                att_df = _parse_attendance_sheets(att_sheets)
                if "Emp_ID" in sal_df.columns and "Emp_ID" in att_df.columns:
                    att_cols = [c for c in att_df.columns if c not in ("Employee_Name", "Name")]
                    sal_df = sal_df.drop(columns=[c for c in att_cols if c != "Emp_ID"], errors="ignore").merge(
                        att_df[att_cols], on="Emp_ID", how="left"
                    )

            raw_stat_sheets = None
            if stat_file is not None:
                raw_stat_sheets = _read_uploaded_or_path(stat_file)
                for sname, sdf in raw_stat_sheets.items():
                    norm_sdf = _normalize_id_col(sdf)
                    if "Emp_ID" in sal_df.columns and "Emp_ID" in norm_sdf.columns:
                        merge_cols = [c for c in norm_sdf.columns if c not in ("Employee_Name", "Name", "Date_of_Joining", "LOP_Days")]
                        sal_df = sal_df.drop(columns=[c for c in merge_cols if c != "Emp_ID"], errors="ignore").merge(
                            norm_sdf[merge_cols], on="Emp_ID", how="left"
                        )

            calc_rows = [calculate_indian_payroll_row(r) for _, r in sal_df.iterrows()]
            calc_df = pd.DataFrame(calc_rows)
            result_df = pd.concat([sal_df.drop(columns=[c for c in calc_df.columns if c in sal_df.columns], errors="ignore").reset_index(drop=True), calc_df], axis=1)
            st.session_state["payroll_df"] = result_df

            upd_leave_df, upd_stat_df, upd_reg_bytes = build_updated_leave_statutory_workbook(
                result_df, pay_period, raw_stat_sheets
            )
            upd_reg_path = OUTPUT_DIR / f"Updated_Leave_and_Statutory_Register_{pay_period}.xlsx"
            upd_reg_path.write_bytes(upd_reg_bytes)
            st.session_state["updated_leave_df"] = upd_leave_df
            st.session_state["updated_stat_df"] = upd_stat_df
            st.session_state["updated_reg_bytes"] = upd_reg_bytes
            st.session_state["updated_reg_path"] = str(upd_reg_path)

            txt_list = []
            pdf_list = []
            for _, emp_row in result_df.iterrows():
                txt_path = generate_text_slip(emp_row, pay_period)
                txt_list.append(str(txt_path))
                if auto_pdf:
                    pdf_path = generate_professional_pdf_slip(emp_row, pay_period)
                    pdf_list.append(str(pdf_path))

            st.session_state["generated_txt_slips"] = txt_list
            st.session_state["generated_pdf_slips"] = pdf_list
            st.success(
                f"Payroll processed for {len(result_df)} employees. "
                f"PDF Slips saved in `{SLIPS_DIR}` and Updated Register saved to `{upd_reg_path}`."
            )

        if st.session_state["payroll_df"] is not None:
            st.markdown("### Processed Payroll Register")
            st.dataframe(st.session_state["payroll_df"], use_container_width=True)

            if st.session_state["generated_pdf_slips"]:
                st.markdown("### Generated Corporate PDF Salary Slips (Sample D)")
                slip_cols = st.columns(min(len(st.session_state["generated_pdf_slips"]), 5))
                for idx, p_str in enumerate(st.session_state["generated_pdf_slips"]):
                    p_obj = Path(p_str)
                    if p_obj.exists():
                        with slip_cols[idx % len(slip_cols)]:
                            st.download_button(
                                label=f"Download {p_obj.name}",
                                data=p_obj.read_bytes(),
                                file_name=p_obj.name,
                                mime="application/pdf",
                                key=f"dl_slip_{idx}",
                            )

            if st.session_state["updated_reg_bytes"] is not None:
                st.divider()
                st.markdown("### Updated Leave & Statutory Register (Post-Payroll Output)")
                st.download_button(
                    label=f"Download Updated Leave & Statutory Register ({pay_period}).xlsx",
                    data=st.session_state["updated_reg_bytes"],
                    file_name=f"Updated_Leave_and_Statutory_Register_{pay_period}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                )
                tab_l, tab_s = st.tabs(["Updated Leave Balances", "Updated Statutory & Gratuity YTD"])
                with tab_l:
                    st.dataframe(st.session_state["updated_leave_df"], use_container_width=True)
                with tab_s:
                    st.dataframe(st.session_state["updated_stat_df"], use_container_width=True)

    with stage2_tab:
        st.subheader("Automated PDF Salary Slip Email Dispatch")
        if not is_admin:
            st.warning("Only Admin users can dispatch emails or configure sending settings.")

        stage2_master = st.file_uploader(
            "Sample F — Employee Master Email Sheet (CSV/XLSX)",
            type=["csv", "xlsx"],
            key="stage2_master_uploader",
        )
        if stage2_master is not None and st.session_state["payroll_df"] is not None:
            m_sheets = _read_uploaded_or_path(stage2_master)
            m_df = _normalize_id_col(next(iter(m_sheets.values())))
            if "Emp_ID" in m_df.columns and "Email" in m_df.columns:
                p_df = st.session_state["payroll_df"].drop(columns=["Email"], errors="ignore").merge(
                    m_df[["Emp_ID", "Email"]].drop_duplicates("Emp_ID"), on="Emp_ID", how="left"
                )
                st.session_state["payroll_df"] = p_df
                st.caption("Recipient Email Preview (merged from Sample F):")
                st.dataframe(p_df[["Emp_ID", "Name", "Email", "Net_Pay"]], use_container_width=True)

        dispatch_mode = st.radio(
            "Dispatch Method",
            ["Google Apps Script Webhook", "Direct SMTP"],
            horizontal=True,
        )

        webapp_url = ""
        script_token = ""
        smtp_host = "smtp.gmail.com"
        smtp_port = 587
        sender_email = "payrolltesticaiproject@gmail.com"
        smtp_password = ""
        use_tls = True

        if dispatch_mode == "Google Apps Script Webhook":
            st.caption("Sends PDF slips through your deployed Google Apps Script web app as `payrolltesticaiproject@gmail.com`.")
            webapp_url = st.text_input(
                "Apps Script Web App URL",
                placeholder="https://script.google.com/macros/s/.../exec",
            )
            script_token = st.text_input(
                "Shared Token (must match SHARED_TOKEN in Code.gs)",
                type="password",
            )
        else:
            col_s1, col_s2 = st.columns(2)
            with col_s1:
                smtp_host = st.text_input("SMTP Server", value="smtp.gmail.com")
                smtp_port = st.number_input("SMTP Port", min_value=1, max_value=65535, value=587)
                sender_email = st.text_input("Sender Email", value="payrolltesticaiproject@gmail.com")
            with col_s2:
                smtp_password = st.text_input("SMTP Password / App Password", type="password", value="")
                use_tls = st.checkbox("Use STARTTLS", value=True)

        dry_run = st.checkbox("Simulate Dispatch (Dry Run Log Only)", value=True)

        if st.button("Dispatch PDF Salary Slips", type="primary", disabled=not is_admin):
            if st.session_state["payroll_df"] is None:
                st.error("Run Stage 1 payroll first before dispatching slips.")
            elif not dry_run and dispatch_mode == "Google Apps Script Webhook" and not webapp_url.strip():
                st.error("Paste your deployed Google Apps Script Web App URL first.")
            else:
                log_rows = []
                for _, r in st.session_state["payroll_df"].iterrows():
                    emp_id = str(r.get("Emp_ID", "EMP")).strip()
                    raw_name = str(r.get("Name", "Employee")).strip()
                    emp_name = raw_name.replace(" ", "_")
                    recipient = str(r.get("Email", "")).strip()
                    if recipient.lower() == "nan":
                        recipient = ""

                    pdf_path = SLIPS_DIR / f"Salary_Slip_{emp_id}_{emp_name}_{pay_period}.pdf"
                    if not pdf_path.exists():
                        generate_text_slip(r, pay_period)
                        pdf_path = generate_professional_pdf_slip(r, pay_period, pdf_path=pdf_path)

                    subject = f"Salary Slip — {pay_period} ({raw_name})"
                    body = (
                        f"Dear {raw_name},\n\n"
                        f"Please find attached your official PDF salary slip for {pay_period}.\n\n"
                        "Regards,\nPayroll Team\nApex Technologies India Pvt. Ltd."
                    )

                    if dry_run:
                        status = f"Simulated (Dry Run via {dispatch_mode}) — Attachment: {pdf_path.name}"
                    elif not recipient:
                        status = "Skipped — Missing recipient Email"
                    else:
                        try:
                            if dispatch_mode == "Google Apps Script Webhook":
                                res = send_slip_via_apps_script(
                                    webapp_url=webapp_url,
                                    token=script_token,
                                    recipient_email=recipient,
                                    subject=subject,
                                    body=body,
                                    pdf_path=pdf_path,
                                )
                                status = f"Sent via Apps Script to {res.get('sent_to', recipient)}"
                            else:
                                send_slip_email_smtp(
                                    recipient_email=recipient,
                                    subject=subject,
                                    body=body,
                                    pdf_path=pdf_path,
                                    smtp_host=smtp_host,
                                    smtp_port=int(smtp_port),
                                    sender_email=sender_email,
                                    smtp_password=smtp_password,
                                    use_tls=use_tls,
                                )
                                status = f"Sent via SMTP to {recipient}"
                        except Exception as exc:
                            status = f"Failed: {exc}"

                    log_rows.append({
                        "Timestamp": datetime.now().isoformat(timespec="seconds"),
                        "Emp_ID": emp_id,
                        "Recipient": recipient,
                        "Period": pay_period,
                        "PDF_File": pdf_path.name,
                        "Net_Pay": r.get("Net_Pay", 0),
                        "Status": status,
                    })

                log_df = pd.DataFrame(log_rows)
                log_path = OUTPUT_DIR / f"email_dispatch_log_{pay_period}.csv"
                log_df.to_csv(log_path, index=False)
                st.success(f"Dispatch step finished. Log saved to: {log_path}")
                st.dataframe(log_df, use_container_width=True)

    with stage3_tab:
        st.subheader("Financial Cost Summary (Sample E) & Employee Master Data (Sample F)")
        master_file = st.file_uploader("Sample F — Employee Master Data (CSV/XLSX)", type=["csv", "xlsx"])
        if master_file is not None:
            master_df = pd.read_csv(master_file) if master_file.name.endswith(".csv") else pd.read_excel(master_file)
            st.markdown("**Employee Master Data (Sample F)**")
            st.dataframe(master_df, use_container_width=True)

        if st.button("Generate Financial Summary (Sample E)"):
            if st.session_state["payroll_df"] is None:
                st.error("Please run Stage 1 payroll first to generate financial cost totals.")
            else:
                df = st.session_state["payroll_df"]
                summary_data = {
                    "Metric": [
                        "Pay Period",
                        "Headcount",
                        "Total Gross Earnings",
                        "Total Employee EPF",
                        "Total Employer EPF (incl. EPS & Admin)",
                        "Total Employee ESIC",
                        "Total Employer ESIC",
                        "Total Professional Tax",
                        "Total Monthly TDS",
                        "Total Gratuity Accrual",
                        "Total Net Pay",
                        "Total Monthly CTC",
                    ],
                    "Value": [
                        pay_period,
                        int(len(df)),
                        round(float(df["Gross_Earnings"].sum()), 2),
                        round(float(df["Employee_EPF"].sum()), 2),
                        round(float(df["Employer_EPF"].sum()), 2),
                        round(float(df["Employee_ESIC"].sum()), 2),
                        round(float(df["Employer_ESIC"].sum()), 2),
                        round(float(df["Professional_Tax"].sum()), 2),
                        round(float(df["TDS_Monthly"].sum()), 2),
                        round(float(df["Gratuity_Accrual"].sum()), 2),
                        round(float(df["Net_Pay"].sum()), 2),
                        round(float(df["Monthly_CTC"].sum()), 2),
                    ],
                }
                summary_df = pd.DataFrame(summary_data)
                summary_path = OUTPUT_DIR / f"Sample_E_Financial_Summary_{pay_period}.xlsx"
                summary_df.to_excel(summary_path, index=False)

                st.success(f"Financial Summary (Sample E) generated locally: {summary_path}")
                st.dataframe(summary_df, use_container_width=True)
                st.download_button(
                    label=f"Download {summary_path.name}",
                    data=summary_path.read_bytes(),
                    file_name=summary_path.name,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )


def _launch_streamlit_if_direct() -> None:
    port = get_active_port(_default_rdp_port())
    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(Path(__file__).resolve()),
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.headless=false",
        "--browser.gatherUsageStats=false",
    ]
    subprocess.run(cmd, cwd=str(APP_DIR))


if __name__ == "__main__":
    try:
        from streamlit.runtime import exists as st_runtime_exists
        if st_runtime_exists():
            main()
        else:
            _launch_streamlit_if_direct()
    except Exception:
        main()
