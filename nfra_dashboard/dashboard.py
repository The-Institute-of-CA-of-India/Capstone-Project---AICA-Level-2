"""
NFRA Audit Quality Dashboard v1.2
- Audit quality checklist + RBAC + analytics + working-paper reports
- NFRA 2025-26 circulars auto-synced to new clients
- Auto-email report delivery
- JSON import/export for checklist catalogue
- FIXED: pandas 'item' column collision with Series.item() method
Run with: streamlit run nfra_dashboard_v2.py
"""

import streamlit as st
import sqlite3
import hashlib
import secrets
import string
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import os
import json
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import io
import base64
import tempfile
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, PageBreak,
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

# ============================================================
# PAGE CONFIG & CSS
# ============================================================
st.set_page_config(
    page_title="NFRA Audit Quality Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;600;700&display=swap');
    html, body, [class*="css"] { font-family: 'Poppins', sans-serif; }
    .main { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 1rem; }
    .main .block-container {
        background: rgba(255,255,255,0.97); border-radius: 20px; padding: 2rem;
        box-shadow: 0 20px 60px rgba(0,0,0,0.3);
        max-height: 95vh; overflow-y: auto; overflow-x: auto;
    }
    h1 { background: linear-gradient(90deg, #667eea, #f5576c, #f093fb);
         -webkit-background-clip: text; -webkit-text-fill-color: transparent;
         font-weight: 700; font-size: 2.5rem; }
    h2, h3 { color: #4a5568; font-weight: 600; }
    .stButton>button {
        background: linear-gradient(90deg, #667eea, #764ba2); color: white;
        border: none; border-radius: 12px; padding: 0.6rem 1.5rem; font-weight: 600;
        transition: all 0.3s; box-shadow: 0 4px 15px rgba(102,126,234,0.4);
    }
    .stButton>button:hover { transform: translateY(-2px); box-shadow: 0 8px 25px rgba(102,126,234,0.6); }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white; padding: 1.5rem; border-radius: 15px;
        box-shadow: 0 10px 30px rgba(0,0,0,0.2); text-align: center;
    }
    .metric-card h2 { color: white; font-size: 2rem; margin: 0; }
    .metric-card p { margin: 0; font-size: 0.9rem; opacity: 0.9; }
    .login-box {
        background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
        padding: 2rem; border-radius: 20px; color: white;
        box-shadow: 0 20px 50px rgba(245,87,108,0.4);
    }
    .stTextInput>div>div>input, .stSelectbox>div>div>select {
        border-radius: 10px; border: 2px solid #667eea;
    }
    .new-badge {
        background: linear-gradient(135deg,#f093fb,#f5576c); color: white;
        padding: 2px 8px; border-radius: 10px; font-size: 0.7rem;
        font-weight: 700; margin-left: 6px; vertical-align: middle;
    }
    div[data-testid="stSidebar"] { background: linear-gradient(180deg, #4a5568 0%, #2d3748 100%); }
    div[data-testid="stSidebar"] * { color: white; }
</style>
""",
    unsafe_allow_html=True,
)

# ============================================================
# CONSTANTS / SEED DATA
# ============================================================
DB_PATH = "nfra_audit.db"

BASE_CHECKLIST_ITEMS = [
    ("Independence", "Annual independence declarations obtained from all engagement team members", "NFRA-Q-01", "2020-01-01", "Baseline"),
    ("Independence", "Rotation of engagement partner as per applicable rules", "NFRA-Q-02", "2020-01-01", "Baseline"),
    ("Engagement Acceptance", "Client acceptance / continuance documentation completed", "NFRA-Q-03", "2020-01-01", "Baseline"),
    ("Engagement Acceptance", "KYC and AML checks performed", "NFRA-Q-04", "2020-01-01", "Baseline"),
    ("Planning", "Engagement strategy and audit plan documented", "NFRA-Q-05", "2020-01-01", "Baseline"),
    ("Planning", "Risk assessment procedures performed", "NFRA-Q-06", "2020-01-01", "Baseline"),
    ("Execution", "Materiality documented and approved", "NFRA-Q-07", "2020-01-01", "Baseline"),
    ("Execution", "Sufficient appropriate audit evidence obtained", "NFRA-Q-08", "2020-01-01", "Baseline"),
    ("Execution", "Related party transactions verified", "NFRA-Q-09", "2020-01-01", "Baseline"),
    ("Execution", "Going concern assessment documented", "NFRA-Q-10", "2020-01-01", "Baseline"),
    ("Review", "Engagement quality control review completed", "NFRA-Q-11", "2020-01-01", "Baseline"),
    ("Review", "Partner review of working papers completed", "NFRA-Q-12", "2020-01-01", "Baseline"),
    ("Reporting", "Audit report as per applicable standards", "NFRA-Q-13", "2020-01-01", "Baseline"),
    ("Reporting", "Key Audit Matters disclosed appropriately", "NFRA-Q-14", "2020-01-01", "Baseline"),
    ("Documentation", "Working papers archived within 60 days", "NFRA-Q-15", "2020-01-01", "Baseline"),
    ("Documentation", "Audit file retention policy complied", "NFRA-Q-16", "2020-01-01", "Baseline"),
    ("Ethics", "Code of ethics compliance certified", "NFRA-Q-17", "2020-01-01", "Baseline"),
    ("Ethics", "Continuing professional education hours met", "NFRA-Q-18", "2020-01-01", "Baseline"),
]

NFRA_2026_ITEMS = [
    ("Core Audit File — 60-Day Assembly", "Final audit file assembled and archived within 60 days of the auditor's report date (SA 230 / SQC 1)", "NFRA-NF-22/52/2025-01", "2025-12-16", "NF-22/52/2025"),
    ("Core Audit File — 7-Day Submission", "Complete audit file can be submitted to NFRA within 7 days of requisition", "NFRA-NF-22/52/2025-02", "2025-12-16", "NF-22/52/2025"),
    ("Core Audit File — Native Format", "Electronic audit evidence preserved in original native format — no metadata / formula / edit-history loss", "NFRA-NF-22/52/2025-03", "2025-12-16", "NF-22/52/2025"),
    ("Core Audit File — No Post-Signoff Edits", "No post-signoff alterations or backdated additions to the audit file", "NFRA-NF-22/52/2025-04", "2025-12-16", "NF-22/52/2025"),
    ("Core Audit File — 7-Year Retention", "Audit files retained for at least 7 years, or longer if regulatory/legal proceedings ongoing", "NFRA-NF-22/52/2025-05", "2025-12-16", "NF-22/52/2025"),
    ("TCWG — Two-Way Records", "Substantive documented records of two-way communication with TCWG (incl. Audit Committee)", "NFRA-TCWG-2026-01", "2026-01-07", "TCWG Circular 07-Jan-2026"),
    ("TCWG — Biannual Meetings", "At least two substantive meetings per year documenting strategic risks, fraud, internal controls (not superficial slides)", "NFRA-TCWG-2026-02", "2026-01-07", "TCWG Circular 07-Jan-2026"),
    ("Inspection — 90-Day Remediation Plan", "Documented remediation plan submitted to NFRA within 90 days of inspection findings", "NFRA-AQI-2026-01", "2026-04-30", "AQI Guidelines 30-Apr-2026"),
    ("Inspection — 180-Day Execution", "Full remediation completed and documented proof submitted within 180 days", "NFRA-AQI-2026-02", "2026-04-30", "AQI Guidelines 30-Apr-2026"),
    ("Inspection — Deficiency Tracking", "Register of inspection findings and remediation progress maintained and updated", "NFRA-AQI-2026-03", "2026-04-30", "AQI Guidelines 30-Apr-2026"),
    ("Enforcement — Show-Cause Response Readiness", "Documented readiness to respond to NFRA show-cause notices on audit quality / documentation", "NFRA-ENF-2026-01", "2026-11-01", "Enforcement Status Nov-2026"),
    ("Standards — SQM 1 / SA Revisions Readiness", "Gap assessment completed and implementation plan ready for SQM 1 and 40 revised auditing standards", "NFRA-ENF-2026-02", "2026-11-01", "Enforcement Status Nov-2026"),
    ("Form NFRA-2 — Annual Return", "Annual return in Form NFRA-2 filed for reporting period on NFRA-2 Portal", "NFRA-ENF-2026-03", "2026-11-30", "Enforcement Status Nov-2026"),
]

SEED_CIRCULARS = [
    ("NF-22/52/2025", "Core Audit File Mandates — SA 230 / SQC 1", "2025-12-16",
     "60-day assembly; 7-day submission readiness; native-format integrity; no post-signoff edits; 7-year retention.", "Incorporated"),
    ("TCWG Circular 07-Jan-2026", "Effective Communication with Those Charged with Governance", "2026-01-07",
     "Mandatory two-way documentation; minimum two substantive meetings per year.", "Incorporated"),
    ("AQI Guidelines 30-Apr-2026", "Audit Quality Inspection Guidelines (updated)", "2026-04-30",
     "90-day remediation plan; 180-day execution; deficiency tracking.", "Incorporated"),
    ("Enforcement Status Nov-2026", "Enforcement & Legislative Status Update", "2026-11-01",
     "Resumed enforcement on ~100 show-cause notices; pending overhaul of 40 standards incl. SQM 1; Form NFRA-2 filing deadline.", "Incorporated"),
]


# ============================================================
# AUTH HELPERS
# ============================================================
def hash_password(pw, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)
    return hashlib.sha256((salt + pw).encode()).hexdigest() + ":" + salt


def verify_password(pw, stored):
    salt = stored.split(":")[1]
    return hash_password(pw, salt) == stored


def generate_password(length=10):
    chars = string.ascii_letters + string.digits + "!@#$%"
    return "".join(secrets.choice(chars) for _ in range(length))


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


# ============================================================
# DB INIT + MIGRATION
# ============================================================
def _ensure_checklist_columns(conn):
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(checklist)").fetchall()}
    for col, ddl in [("effective_from", "TEXT"), ("source_circular", "TEXT"), ("is_new", "INTEGER DEFAULT 0")]:
        if col not in existing:
            try:
                conn.execute(f"ALTER TABLE checklist ADD COLUMN {col} {ddl}")
            except sqlite3.OperationalError:
                pass
    conn.commit()


def _seed_catalogue_from_code(conn):
    count = conn.execute("SELECT COUNT(*) FROM checklist_catalogue").fetchone()[0]
    if count > 0:
        return
    for cat, item, ref, eff, src in BASE_CHECKLIST_ITEMS + NFRA_2026_ITEMS:
        conn.execute(
            """INSERT OR IGNORE INTO checklist_catalogue
               (category, item, nfra_ref, effective_from, source_circular, is_new, added_by, added_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (cat, item, ref, eff, src, 0 if src == "Baseline" else 1, "system", datetime.now().isoformat()),
        )
    conn.commit()


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL, full_name TEXT, role TEXT NOT NULL,
        password TEXT NOT NULL, must_change INTEGER DEFAULT 1,
        active INTEGER DEFAULT 1, created_at TEXT)""")

    c.execute("""CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
        industry TEXT, engagement_type TEXT, risk_level TEXT, partner TEXT, created_at TEXT)""")

    c.execute("""CREATE TABLE IF NOT EXISTS checklist (
        id INTEGER PRIMARY KEY AUTOINCREMENT, client_id INTEGER, category TEXT,
        item TEXT, nfra_ref TEXT, status TEXT, remarks TEXT,
        updated_by TEXT, updated_at TEXT,
        FOREIGN KEY(client_id) REFERENCES clients(id))""")

    c.execute("""CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, action TEXT,
        details TEXT, ts TEXT)""")

    c.execute("""CREATE TABLE IF NOT EXISTS nfra_circulars (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE, title TEXT,
        issued_on TEXT, summary TEXT, status TEXT, added_by TEXT, added_at TEXT)""")

    c.execute("""CREATE TABLE IF NOT EXISTS checklist_catalogue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT, item TEXT, nfra_ref TEXT UNIQUE,
        effective_from TEXT, source_circular TEXT,
        is_new INTEGER DEFAULT 0, added_by TEXT, added_at TEXT)""")

    c.execute("""CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)""")

    conn.commit()
    _ensure_checklist_columns(conn)
    _seed_catalogue_from_code(conn)

    if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        admin_pw = generate_password()
        c.execute(
            """INSERT INTO users (username, full_name, role, password, must_change, created_at)
               VALUES (?, ?, ?, ?, 1, ?)""",
            ("admin", "System Administrator", "Admin", hash_password(admin_pw), datetime.now().isoformat()),
        )
        print(f"\n>>> INITIAL ADMIN PASSWORD: {admin_pw} <<<\n")

    if c.execute("SELECT COUNT(*) FROM clients").fetchone()[0] == 0:
        for cl in [
            ("Alpha Industries Ltd", "Manufacturing", "Statutory Audit", "High", "CA R. Sharma"),
            ("Beta Finance Corp", "NBFC", "Statutory Audit", "Medium", "CA S. Iyer"),
            ("Gamma Tech Pvt Ltd", "IT Services", "Tax Audit", "Low", "CA A. Mehta"),
            ("Delta Retail Ltd", "Retail", "Internal Audit", "Medium", "CA P. Nair"),
        ]:
            c.execute(
                """INSERT INTO clients (name, industry, engagement_type, risk_level, partner, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (*cl, datetime.now().isoformat()),
            )

    if c.execute("SELECT COUNT(*) FROM nfra_circulars").fetchone()[0] == 0:
        for ref, title, issued, summary, status in SEED_CIRCULARS:
            c.execute(
                """INSERT INTO nfra_circulars
                   (ref, title, issued_on, summary, status, added_by, added_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (ref, title, issued, summary, status, "system", datetime.now().isoformat()),
            )

    conn.commit()
    conn.close()
    _apply_catalogue_migration()


def _apply_catalogue_migration():
    conn = get_db()
    try:
        catalogue = conn.execute("SELECT * FROM checklist_catalogue").fetchall()
        clients = conn.execute("SELECT id FROM clients").fetchall()
        added = 0
        for cl in clients:
            for it in catalogue:
                exists = conn.execute(
                    "SELECT 1 FROM checklist WHERE client_id=? AND nfra_ref=?",
                    (cl["id"], it["nfra_ref"]),
                ).fetchone()
                if not exists:
                    conn.execute(
                        """INSERT INTO checklist
                           (client_id, category, item, nfra_ref, status, remarks,
                            updated_by, updated_at, effective_from, source_circular, is_new)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (cl["id"], it["category"], it["item"], it["nfra_ref"],
                         "Pending", "", "migration", datetime.now().isoformat(),
                         it["effective_from"], it["source_circular"], it["is_new"]),
                    )
                    added += 1
        if added:
            conn.commit()
            conn.execute(
                """INSERT INTO audit_log (username, action, details, ts)
                   VALUES (?,?,?,?)""",
                ("system", "CATALOGUE_MIGRATION",
                 f"Added {added} catalogue items to existing client checklists",
                 datetime.now().isoformat()),
            )
            conn.commit()
    finally:
        conn.close()


def log_action(username, action, details):
    conn = get_db()
    conn.execute(
        "INSERT INTO audit_log (username, action, details, ts) VALUES (?,?,?,?)",
        (username, action, details, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def get_setting(key, default=None):
    conn = get_db()
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key, value):
    conn = get_db()
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
        (key, value, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


# ============================================================
# RBAC
# ============================================================
ROLE_PERMS = {
    "Admin":              {"clients": "CRUD", "checklist": "CRUD", "users": "CRUD", "nfra": "CRUD", "reports": "CRUD", "settings": "CRUD"},
    "Senior Partner":     {"clients": "CRUD", "checklist": "CRUD", "users": "R",    "nfra": "CRUD", "reports": "CRUD", "settings": "R"},
    "In-charge Partner":  {"clients": "R",    "checklist": "CRU",  "users": "R",    "nfra": "R",    "reports": "CR",   "settings": "R"},
    "Article Clerk":      {"clients": "R",    "checklist": "RU",   "users": "N",    "nfra": "R",    "reports": "R",    "settings": "N"},
    "Data Administrator": {"clients": "R",    "checklist": "R",    "users": "R",    "nfra": "CRUD", "reports": "CR",   "settings": "R"},
}


def has_perm(role, module, action):
    return action in ROLE_PERMS.get(role, {}).get(module, "N")


# ============================================================
# EMAIL
# ============================================================
def _smtp_config():
    return {
        "host": get_setting("smtp_host") or os.getenv("SMTP_HOST", ""),
        "port": int(get_setting("smtp_port") or os.getenv("SMTP_PORT", "587")),
        "user": get_setting("smtp_user") or os.getenv("SMTP_USER", ""),
        "password": get_setting("smtp_password") or os.getenv("SMTP_PASSWORD", ""),
        "from_name": get_setting("smtp_from_name") or os.getenv("SMTP_FROM_NAME", "NFRA Audit Dashboard"),
    }


def send_report_email(to_addrs, cc_addrs, subject, body, attachment_bytes, attachment_name, mime_type):
    cfg = _smtp_config()
    if not (cfg["host"] and cfg["user"] and cfg["password"]):
        return False, "SMTP is not configured. Configure it on the ⚙️ Settings page."

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((cfg["from_name"], cfg["user"]))
    msg["To"] = ", ".join(to_addrs)
    if cc_addrs:
        msg["Cc"] = ", ".join(cc_addrs)
    msg.set_content(body or f"Please find attached the NFRA working-paper report: {attachment_name}")

    maintype, subtype = mime_type.split("/", 1)
    msg.add_attachment(attachment_bytes, maintype=maintype, subtype=subtype, filename=attachment_name)

    try:
        if cfg["port"] == 465:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(cfg["host"], cfg["port"], context=context, timeout=30) as s:
                s.login(cfg["user"], cfg["password"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=30) as s:
                s.ehlo()
                s.starttls(context=ssl.create_default_context())
                s.login(cfg["user"], cfg["password"])
                s.send_message(msg)
        return True, f"Email sent to {len(to_addrs) + len(cc_addrs)} recipient(s)."
    except Exception as e:
        return False, f"SMTP error: {e}"


# ============================================================
# SESSION STATE
# ============================================================
for _k, _v in {
    "user": None, "role": None, "must_change": False,
    "selected_client_id": None, "page": "Dashboard", "report_data": None,
}.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v

init_db()

# ============================================================
# LOGIN
# ============================================================
def login_screen():
    st.markdown("<h1 style='text-align:center;'>📊 NFRA Audit Quality Dashboard</h1>", unsafe_allow_html=True)
    st.markdown(
        "<p style='text-align:center; color:#718096;'>Ensuring audit excellence, one checklist at a time</p>",
        unsafe_allow_html=True,
    )
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("<div class='login-box'>", unsafe_allow_html=True)
        st.markdown("### 🔐 Secure Login")
        username = st.text_input("Username", key="login_user")
        password = st.text_input("Password", type="password", key="login_pw")
        if st.button("🚀 Login", use_container_width=True):
            if not username or not password:
                st.error("Please enter username and password.")
                return
            conn = get_db()
            row = conn.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
            conn.close()
            if row and verify_password(password, row["password"]):
                st.session_state.user = row["username"]
                st.session_state.role = row["role"]
                st.session_state.must_change = bool(row["must_change"])
                log_action(username, "LOGIN", "Successful login")
                st.rerun()
            else:
                st.error("❌ Invalid credentials.")
        st.markdown("</div>", unsafe_allow_html=True)


def change_password_screen():
    st.markdown("<h1 style='text-align:center;'>🔑 Mandatory Password Change</h1>", unsafe_allow_html=True)
    st.warning("You must change your initial password before accessing the dashboard.")
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        new_pw = st.text_input("New Password", type="password")
        conf_pw = st.text_input("Confirm New Password", type="password")
        if st.button("✅ Update Password", use_container_width=True):
            if len(new_pw) < 8:
                st.error("Password must be at least 8 characters.")
            elif new_pw != conf_pw:
                st.error("Passwords do not match.")
            else:
                conn = get_db()
                conn.execute(
                    "UPDATE users SET password=?, must_change=0 WHERE username=?",
                    (hash_password(new_pw), st.session_state.user),
                )
                conn.commit()
                conn.close()
                log_action(st.session_state.user, "PASSWORD_CHANGE", "Password updated")
                st.session_state.must_change = False
                st.rerun()


# ============================================================
# DASHBOARD
# ============================================================
def dashboard_page():
    st.markdown("<h1>📈 Audit Quality Overview</h1>", unsafe_allow_html=True)
    conn = get_db()
    clients = pd.read_sql_query("SELECT * FROM clients ORDER BY name", conn)
    checklist = pd.read_sql_query("SELECT * FROM checklist", conn)
    conn.close()

    if clients.empty:
        st.info("No clients yet. Please add a client.")
        return

    total_clients = len(clients)
    total_items = len(checklist)
    passed = len(checklist[checklist["status"] == "Passed"])
    failed = len(checklist[checklist["status"] == "Failed"])
    pending = len(checklist[checklist["status"] == "Pending"])
    compliance = (passed / total_items * 100) if total_items else 0

    new_items = checklist[checklist["is_new"] == 1] if "is_new" in checklist.columns else pd.DataFrame()
    new_total = len(new_items)
    new_passed = len(new_items[new_items["status"] == "Passed"]) if new_total else 0
    new_pct = (new_passed / new_total * 100) if new_total else 0

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(f"<div class='metric-card'><p>Total Clients</p><h2>{total_clients}</h2></div>", unsafe_allow_html=True)
    with c2:
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,#22c55e,#16a34a);'><p>Items Passed</p><h2>{passed}</h2></div>", unsafe_allow_html=True)
    with c3:
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,#ef4444,#dc2626);'><p>Items Failed</p><h2>{failed}</h2></div>", unsafe_allow_html=True)
    with c4:
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,#f59e0b,#d97706);'><p>Pending</p><h2>{pending}</h2></div>", unsafe_allow_html=True)
    with c5:
        color = "#22c55e" if compliance >= 80 else "#f59e0b" if compliance >= 50 else "#ef4444"
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,{color},#1e293b);'><p>Overall Compliance</p><h2>{compliance:.1f}%</h2></div>", unsafe_allow_html=True)

    st.markdown("### 🆕 NFRA 2025-26 Circular Items")
    n1, n2, n3 = st.columns(3)
    with n1:
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,#8b5cf6,#6d28d9);'><p>New Items</p><h2>{new_total}</h2></div>", unsafe_allow_html=True)
    with n2:
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,#f093fb,#f5576c);'><p>Incorporated</p><h2>{new_passed}</h2></div>", unsafe_allow_html=True)
    with n3:
        nc = "#22c55e" if new_pct >= 80 else "#f59e0b" if new_pct >= 50 else "#ef4444"
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,{nc},#1e293b);'><p>New-Items Compliance</p><h2>{new_pct:.1f}%</h2></div>", unsafe_allow_html=True)

    st.markdown("---")
    st.subheader("🔍 Client-Specific Analytics")
    client_names = dict(zip(clients["id"], clients["name"]))
    selected = st.selectbox(
        "Select Client",
        options=list(client_names.keys()),
        format_func=lambda x: client_names[x],
        key="dashboard_client_select",
    )
    st.session_state.selected_client_id = selected

    cl_check = checklist[checklist["client_id"] == selected]
    cl_data = clients[clients["id"] == selected].iloc[0]

    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,#3b82f6,#1d4ed8);'><p>Industry</p><h2 style='font-size:1.3rem;'>{cl_data['industry']}</h2></div>", unsafe_allow_html=True)
    with col_b:
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,#8b5cf6,#6d28d9);'><p>Engagement</p><h2 style='font-size:1.3rem;'>{cl_data['engagement_type']}</h2></div>", unsafe_allow_html=True)
    with col_c:
        risk_color = {"High": "#ef4444", "Medium": "#f59e0b", "Low": "#22c55e"}.get(cl_data["risk_level"], "#64748b")
        st.markdown(f"<div class='metric-card' style='background:linear-gradient(135deg,{risk_color},#1e293b);'><p>Risk Level</p><h2 style='font-size:1.3rem;'>{cl_data['risk_level']}</h2></div>", unsafe_allow_html=True)

    row1a, row1b = st.columns(2)
    with row1a:
        sc = cl_check["status"].value_counts().reset_index()
        sc.columns = ["Status", "Count"]
        fig = px.pie(sc, names="Status", values="Count", hole=0.5, color="Status",
                     color_discrete_map={"Passed": "#22c55e", "Failed": "#ef4444", "Pending": "#f59e0b"},
                     title=f"Status Distribution — {cl_data['name']}")
        fig.update_layout(height=380)
        st.plotly_chart(fig, use_container_width=True)
    with row1b:
        cs = cl_check.groupby(["category", "status"]).size().reset_index(name="Count")
        fig = px.bar(cs, x="category", y="Count", color="status", barmode="stack",
                     title="Category-wise Status",
                     color_discrete_map={"Passed": "#22c55e", "Failed": "#ef4444", "Pending": "#f59e0b"})
        fig.update_layout(height=380, xaxis_title="Category", yaxis_title="Count")
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("🏢 All-Clients Compliance Comparison")
    comp = checklist.groupby(["client_id", "status"]).size().unstack(fill_value=0).reset_index()
    comp = comp.merge(clients[["id", "name"]], left_on="client_id", right_on="id")
    for s in ["Passed", "Failed", "Pending"]:
        if s not in comp:
            comp[s] = 0
    fig = go.Figure()
    fig.add_trace(go.Bar(name="Passed", x=comp["name"], y=comp["Passed"], marker_color="#22c55e"))
    fig.add_trace(go.Bar(name="Failed", x=comp["name"], y=comp["Failed"], marker_color="#ef4444"))
    fig.add_trace(go.Bar(name="Pending", x=comp["name"], y=comp["Pending"], marker_color="#f59e0b"))
    fig.update_layout(barmode="group", height=400, title="Checklist Status by Client",
                      xaxis_title="Client", yaxis_title="Items")
    st.plotly_chart(fig, use_container_width=True)


# ============================================================
# CLIENTS
# ============================================================
def client_management_page():
    st.markdown("<h1>🏢 Client Management</h1>", unsafe_allow_html=True)
    role = st.session_state.role
    conn = get_db()
    clients = pd.read_sql_query("SELECT * FROM clients ORDER BY name", conn)
    conn.close()

    if has_perm(role, "clients", "C"):
        with st.expander("➕ Add New Client", expanded=False):
            with st.form("add_client_form"):
                c1, c2 = st.columns(2)
                with c1:
                    name = st.text_input("Client Name*")
                    industry = st.text_input("Industry")
                with c2:
                    eng = st.selectbox("Engagement Type", ["Statutory Audit", "Tax Audit", "Internal Audit", "Limited Review"])
                    risk = st.selectbox("Risk Level", ["Low", "Medium", "High"])
                    partner = st.text_input("Engagement Partner")
                if st.form_submit_button("Add Client"):
                    if not name.strip():
                        st.error("Client name is required.")
                    else:
                        try:
                            conn = get_db()
                            cur = conn.cursor()
                            cur.execute(
                                """INSERT INTO clients (name, industry, engagement_type, risk_level, partner, created_at)
                                   VALUES (?,?,?,?,?,?)""",
                                (name, industry, eng, risk, partner, datetime.now().isoformat()),
                            )
                            new_id = cur.lastrowid
                            cat_items = cur.execute("SELECT * FROM checklist_catalogue").fetchall()
                            for it in cat_items:
                                cur.execute(
                                    """INSERT INTO checklist
                                       (client_id, category, item, nfra_ref, status, remarks,
                                        updated_by, updated_at, effective_from, source_circular, is_new)
                                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                                    (new_id, it["category"], it["item"], it["nfra_ref"], "Pending", "",
                                     st.session_state.user, datetime.now().isoformat(),
                                     it["effective_from"], it["source_circular"], it["is_new"]),
                                )
                            conn.commit()
                            conn.close()
                            log_action(st.session_state.user, "CLIENT_ADD",
                                       f"Added {name} with {len(cat_items)} catalogue items (auto-sync)")
                            st.success(f"✅ Client '{name}' added with {len(cat_items)} checklist items.")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("Client name already exists.")

    st.subheader("📋 Existing Clients")
    if not clients.empty:
        st.dataframe(clients, use_container_width=True, height=300)
        if st.session_state.role == "Senior Partner":
            st.subheader("🗑️ Delete Client (Senior Partner only)")
            del_name = st.selectbox("Select client to delete", clients["name"].tolist(), key="del_client")
            confirm = st.checkbox("I confirm deletion of this client and its entire checklist")
            if st.button("Delete Client"):
                if confirm:
                    conn = get_db()
                    cid = conn.execute("SELECT id FROM clients WHERE name=?", (del_name,)).fetchone()[0]
                    conn.execute("DELETE FROM checklist WHERE client_id=?", (cid,))
                    conn.execute("DELETE FROM clients WHERE id=?", (cid,))
                    conn.commit()
                    conn.close()
                    log_action(st.session_state.user, "CLIENT_DELETE", f"Deleted client {del_name}")
                    st.success(f"Client '{del_name}' deleted.")
                    st.rerun()
                else:
                    st.warning("Please confirm deletion first.")
        else:
            st.info("🔒 Delete privilege is restricted to Senior Partner.")


# ============================================================
# CHECKLIST  (FIXED item-column collision)
# ============================================================
def checklist_page():
    st.markdown("<h1>✅ Audit Quality Checklist</h1>", unsafe_allow_html=True)
    role = st.session_state.role
    conn = get_db()
    clients = pd.read_sql_query("SELECT id, name FROM clients ORDER BY name", conn)
    conn.close()
    if clients.empty:
        st.warning("Please add a client first.")
        return

    sel_client = st.selectbox(
        "Select Client",
        clients["id"].tolist(),
        format_func=lambda x: clients[clients["id"] == x]["name"].iloc[0],
    )
    conn = get_db()
    df = pd.read_sql_query(
        "SELECT * FROM checklist WHERE client_id=? ORDER BY is_new DESC, category, id",
        conn, params=(sel_client,),
    )
    conn.close()
    if df.empty:
        st.info("No checklist items for this client.")
        return

    fc1, fc2, fc3 = st.columns(3)
    with fc1:
        status_filter = st.multiselect(
            "Status", ["Passed", "Failed", "Pending"],
            default=["Passed", "Failed", "Pending"],
        )
    with fc2:
        cat_filter = st.selectbox(
            "Category", ["All"] + sorted(df["category"].dropna().unique().tolist())
        )
    with fc3:
        only_new = st.checkbox("Only new 2025-26 items", value=False)

    filtered = df[df["status"].isin(status_filter)].copy()
    if cat_filter != "All":
        filtered = filtered[filtered["category"] == cat_filter]
    if only_new and "is_new" in filtered.columns:
        filtered = filtered[filtered["is_new"] == 1]

    display = filtered.copy()
    display["item_display"] = (
        display["item"].fillna("").astype(str)
        + display.get("is_new", pd.Series(0, index=display.index))
                 .fillna(0).astype(int).eq(1)
                 .map({True: " 🆕", False: ""})
    )

    show_cols = [c for c in [
        "category", "item_display", "nfra_ref", "status", "remarks",
        "source_circular", "effective_from", "updated_by", "updated_at",
    ] if c in display.columns]
    st.dataframe(display[show_cols], use_container_width=True, height=400)

    if has_perm(role, "checklist", "U"):
        st.subheader("✏️ Update Checklist Item")
        item_id = st.selectbox(
            "Select item",
            filtered["id"].tolist(),
            format_func=lambda x: (
                f"[{df[df['id'] == x]['nfra_ref'].iloc[0]}] "
                f"{str(df[df['id'] == x]['item'].iloc[0])[:80]}"
            ),
        )
        row = df[df["id"] == item_id].iloc[0]
        new_status = st.selectbox(
            "Status", ["Passed", "Failed", "Pending"],
            index=["Passed", "Failed", "Pending"].index(row["status"]),
        )
        new_remarks = st.text_area("Remarks", value=row["remarks"] or "")
        if st.button("💾 Save Update"):
            conn = get_db()
            conn.execute(
                """UPDATE checklist SET status=?, remarks=?, updated_by=?, updated_at=?
                   WHERE id=?""",
                (new_status, new_remarks, st.session_state.user, datetime.now().isoformat(), item_id),
            )
            conn.commit()
            conn.close()
            log_action(st.session_state.user, "CHECKLIST_UPDATE",
                       f"Item {row['nfra_ref']} → {new_status}")
            st.success("Updated.")
            st.rerun()
    else:
        st.info("🔒 No update rights.")


# ============================================================
# NFRA UPDATES
# ============================================================
def nfra_updates_page():
    st.markdown("<h1>📡 NFRA Updates / Circulars</h1>", unsafe_allow_html=True)
    st.caption("Track circulars, sync to all clients, and import/export the catalogue as JSON.")

    conn = get_db()
    circ = pd.read_sql_query("SELECT * FROM nfra_circulars ORDER BY issued_on DESC", conn)
    cat = pd.read_sql_query("SELECT * FROM checklist_catalogue ORDER BY nfra_ref", conn)
    conn.close()

    st.subheader("📚 Registered Circulars")
    if not circ.empty:
        st.dataframe(circ[["ref", "title", "issued_on", "status", "added_by", "added_at"]],
                     use_container_width=True, height=220)

    can_edit = (
        has_perm(st.session_state.role, "nfra", "U")
        or st.session_state.role in ("Admin", "Data Administrator", "Senior Partner")
    )

    st.markdown("---")
    st.subheader("🔄 Sync Catalogue to All Clients")
    st.markdown("Push every catalogue item into every client where it's missing. "
                "Existing status/remarks are never overwritten.")
    if can_edit:
        if st.button("🚀 Sync Now", use_container_width=False):
            conn = get_db()
            try:
                catalogue = conn.execute("SELECT * FROM checklist_catalogue").fetchall()
                clients = conn.execute("SELECT id FROM clients").fetchall()
                added = 0
                for cl in clients:
                    for it in catalogue:
                        if not conn.execute(
                            "SELECT 1 FROM checklist WHERE client_id=? AND nfra_ref=?",
                            (cl["id"], it["nfra_ref"]),
                        ).fetchone():
                            conn.execute(
                                """INSERT INTO checklist
                                   (client_id, category, item, nfra_ref, status, remarks,
                                    updated_by, updated_at, effective_from, source_circular, is_new)
                                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                                (cl["id"], it["category"], it["item"], it["nfra_ref"],
                                 "Pending", "", st.session_state.user,
                                 datetime.now().isoformat(),
                                 it["effective_from"], it["source_circular"], it["is_new"]),
                            )
                            added += 1
                conn.commit()
                log_action(st.session_state.user, "CATALOGUE_SYNC",
                           f"Synced {added} rows across {len(clients)} clients")
                st.success(f"✅ Added {added} rows across {len(clients)} clients.")
            finally:
                conn.close()
    else:
        st.info("🔒 No permission to sync.")

    st.markdown("---")
    st.subheader("💾 Export Checklist Catalogue (JSON)")
    if not cat.empty:
        export = {
            "catalogue": cat[["category", "item", "nfra_ref", "effective_from",
                              "source_circular", "is_new"]].to_dict(orient="records"),
            "exported_at": datetime.now().isoformat(),
            "count": len(cat),
        }
        st.download_button(
            label="⬇️ Download Catalogue JSON",
            data=json.dumps(export, indent=2, ensure_ascii=False).encode("utf-8"),
            file_name=f"nfra_checklist_catalogue_{datetime.now():%Y%m%d}.json",
            mime="application/json",
            use_container_width=False,
        )

    st.markdown("---")
    st.subheader("📥 Import Checklist Items (JSON)")
    if can_edit:
        up = st.file_uploader("Choose JSON file", type=["json"], key="json_upload")
        apply_now = st.checkbox("Also apply imported items to all existing clients immediately", value=True)
        if up and st.button("📤 Import"):
            try:
                payload = json.load(up)
                items = payload.get("catalogue", []) if isinstance(payload, dict) else payload
                if not isinstance(items, list):
                    st.error("JSON must contain a 'catalogue' array or be an array.")
                else:
                    conn = get_db()
                    added, skipped = 0, 0
                    for it in items:
                        ref = (it.get("nfra_ref") or "").strip()
                        if not ref:
                            skipped += 1
                            continue
                        if conn.execute("SELECT 1 FROM checklist_catalogue WHERE nfra_ref=?", (ref,)).fetchone():
                            skipped += 1
                            continue
                        conn.execute(
                            """INSERT INTO checklist_catalogue
                               (category, item, nfra_ref, effective_from, source_circular,
                                is_new, added_by, added_at)
                               VALUES (?,?,?,?,?,?,?,?)""",
                            (it.get("category", "Imported"), it.get("item", ""), ref,
                             it.get("effective_from", ""), it.get("source_circular", "JSON Import"),
                             1, st.session_state.user, datetime.now().isoformat()),
                        )
                        added += 1
                        if apply_now:
                            for cl in conn.execute("SELECT id FROM clients").fetchall():
                                if not conn.execute(
                                    "SELECT 1 FROM checklist WHERE client_id=? AND nfra_ref=?",
                                    (cl["id"], ref),
                                ).fetchone():
                                    conn.execute(
                                        """INSERT INTO checklist
                                           (client_id, category, item, nfra_ref, status, remarks,
                                            updated_by, updated_at, effective_from, source_circular, is_new)
                                           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                                        (cl["id"], it.get("category", "Imported"),
                                         it.get("item", ""), ref, "Pending", "",
                                         st.session_state.user, datetime.now().isoformat(),
                                         it.get("effective_from", ""),
                                         it.get("source_circular", "JSON Import"), 1),
                                    )
                    conn.commit()
                    conn.close()
                    log_action(st.session_state.user, "JSON_IMPORT",
                               f"Imported {added}; skipped {skipped}; apply_now={apply_now}")
                    st.success(f"✅ Imported {added} new items. Skipped {skipped} duplicates.")
                    st.rerun()
            except Exception as e:
                st.error(f"Import failed: {e}")
    else:
        st.info("🔒 No permission to import.")

    st.markdown("---")
    st.subheader("➕ Add NFRA Circular")
    if can_edit:
        with st.form("nfra_circular_form"):
            c1, c2 = st.columns(2)
            with c1:
                ref = st.text_input("Reference No.*")
                title = st.text_input("Title / Subject*")
            with c2:
                issued = st.date_input("Issued On", datetime.now())
                status = st.selectbox("Status", ["Pending", "Incorporated", "Under Review"])
            summary = st.text_area("Summary / Key Requirements")
            if st.form_submit_button("Add Circular"):
                if not ref.strip() or not title.strip():
                    st.error("Reference and Title are required.")
                else:
                    try:
                        conn = get_db()
                        conn.execute(
                            """INSERT INTO nfra_circulars
                               (ref, title, issued_on, summary, status, added_by, added_at)
                               VALUES (?,?,?,?,?,?,?)""",
                            (ref, title, str(issued), summary, status,
                             st.session_state.user, datetime.now().isoformat()),
                        )
                        conn.commit()
                        conn.close()
                        log_action(st.session_state.user, "NFRA_CIRCULAR_ADD", f"{ref}: {title}")
                        st.success("Circular added.")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("Reference already exists.")
    else:
        st.info("🔒 No permission to add circulars.")

    st.markdown("---")
    st.subheader("📖 Master Catalogue")
    if not cat.empty:
        st.dataframe(
            cat[["nfra_ref", "category", "item", "effective_from", "source_circular", "is_new"]],
            use_container_width=True, height=280,
        )


# ============================================================
# SETTINGS
# ============================================================
def settings_page():
    st.markdown("<h1>⚙️ Settings</h1>", unsafe_allow_html=True)
    if not has_perm(st.session_state.role, "settings", "R"):
        st.warning("🔒 No permission to view settings.")
        return

    st.subheader("📧 SMTP Email Configuration")
    st.caption("Used to auto-email reports. Values saved here override environment variables.")

    with st.form("smtp_form"):
        host = st.text_input("SMTP Host", value=get_setting("smtp_host") or os.getenv("SMTP_HOST", ""), placeholder="smtp.gmail.com")
        port = st.text_input("SMTP Port", value=get_setting("smtp_port") or os.getenv("SMTP_PORT", "587"), placeholder="587 or 465")
        user = st.text_input("SMTP User / From Email", value=get_setting("smtp_user") or os.getenv("SMTP_USER", ""))
        password = st.text_input("SMTP Password / App Password", type="password",
                                 value=get_setting("smtp_password") or os.getenv("SMTP_PASSWORD", ""))
        from_name = st.text_input("From Display Name",
                                  value=get_setting("smtp_from_name") or os.getenv("SMTP_FROM_NAME", "NFRA Audit Dashboard"))

        if has_perm(st.session_state.role, "settings", "U"):
            if st.form_submit_button("💾 Save Settings"):
                set_setting("smtp_host", host)
                set_setting("smtp_port", port)
                set_setting("smtp_user", user)
                set_setting("smtp_password", password)
                set_setting("smtp_from_name", from_name)
                log_action(st.session_state.user, "SMTP_SETTINGS_SAVE", f"host={host}")
                st.success("SMTP settings saved.")
        else:
            st.info("🔒 Read-only access.")

    st.markdown("---")
    st.subheader("🔎 Test SMTP Connection")
    if has_perm(st.session_state.role, "settings", "U"):
        test_to = st.text_input("Send test email to:", placeholder="you@yourfirm.com")
        if st.button("📨 Send Test"):
            if not test_to:
                st.error("Enter a recipient.")
            else:
                ok, msg = send_report_email(
                    [test_to], [], "NFRA Dashboard — SMTP Test",
                    "This is a test email from your NFRA Audit Quality Dashboard.",
                    b"test", "test.txt", "text/plain",
                )
                st.success(msg) if ok else st.error(msg)


# ============================================================
# USERS
# ============================================================
def user_management_page():
    st.markdown("<h1>👥 User Management</h1>", unsafe_allow_html=True)
    role = st.session_state.role
    conn = get_db()
    users = pd.read_sql_query(
        "SELECT id, username, full_name, role, active, created_at FROM users ORDER BY username", conn
    )
    conn.close()

    st.subheader("Existing Users")
    st.dataframe(users, use_container_width=True, height=300)

    if has_perm(role, "users", "C"):
        with st.expander("➕ Create User", expanded=False):
            with st.form("create_user_form"):
                uname = st.text_input("Username*")
                full = st.text_input("Full Name")
                new_role = st.selectbox("Role", list(ROLE_PERMS.keys()))
                if st.form_submit_button("Create User"):
                    if not uname.strip():
                        st.error("Username is required.")
                    else:
                        init_pw = generate_password()
                        try:
                            conn = get_db()
                            conn.execute(
                                """INSERT INTO users
                                   (username, full_name, role, password, must_change, active, created_at)
                                   VALUES (?,?,?,?,1,1,?)""",
                                (uname, full, new_role, hash_password(init_pw), datetime.now().isoformat()),
                            )
                            conn.commit()
                            conn.close()
                            log_action(st.session_state.user, "USER_CREATE", f"{uname} as {new_role}")
                            st.success(f"✅ User '{uname}' created. **Initial Password: `{init_pw}`**")
                        except sqlite3.IntegrityError:
                            st.error("Username already exists.")

    if role == "Admin":
        st.subheader("🔧 Update User Rights")
        sel_user = st.selectbox("Select user", users["username"].tolist())
        new_role = st.selectbox("New Role", list(ROLE_PERMS.keys()), key="update_role")
        new_active = st.selectbox("Active", ["Yes", "No"], key="update_active")
        if st.button("Update User"):
            conn = get_db()
            conn.execute("UPDATE users SET role=?, active=? WHERE username=?",
                         (new_role, 1 if new_active == "Yes" else 0, sel_user))
            conn.commit()
            conn.close()
            log_action(st.session_state.user, "USER_UPDATE",
                       f"{sel_user} → {new_role}, active={new_active}")
            st.success("User updated.")
            st.rerun()

        st.subheader("🔑 Reset Password")
        reset_user = st.selectbox("Reset password for", users["username"].tolist(), key="reset_user")
        if st.button("Generate New Password"):
            newpw = generate_password()
            conn = get_db()
            conn.execute("UPDATE users SET password=?, must_change=1 WHERE username=?",
                         (hash_password(newpw), reset_user))
            conn.commit()
            conn.close()
            log_action(st.session_state.user, "PASSWORD_RESET", reset_user)
            st.success(f"New password for **{reset_user}**: `{newpw}`")

    st.subheader("📜 Audit Trail (last 100)")
    conn = get_db()
    logs = pd.read_sql_query("SELECT * FROM audit_log ORDER BY id DESC LIMIT 100", conn)
    conn.close()
    st.dataframe(logs, use_container_width=True, height=300)


# ============================================================
# REPORT HELPERS
# ============================================================
def _fig_to_png_bytes(fig, width=900, height=500):
    try:
        fig.update_layout(width=width, height=height)
        return fig.to_image(format="png", scale=2)
    except Exception:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            buf = io.BytesIO()
            plt.figure(figsize=(8, 4.5))
            plt.text(0.5, 0.5, "Chart image unavailable\n(install 'kaleido' for embedded Plotly charts)",
                     ha="center", va="center", fontsize=11)
            plt.axis("off")
            plt.savefig(buf, format="png", dpi=140, bbox_inches="tight")
            plt.close()
            return buf.getvalue()
        except Exception:
            return base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
            )


def _build_client_figures(client_row, client_check, all_check, all_clients):
    figs = []

    sc = client_check["status"].value_counts().reset_index()
    sc.columns = ["Status", "Count"]
    pie = px.pie(sc, names="Status", values="Count", hole=0.5, color="Status",
                 color_discrete_map={"Passed": "#22c55e", "Failed": "#ef4444", "Pending": "#f59e0b"},
                 title=f"Status Distribution — {client_row['name']}")
    figs.append(("Audit Status Distribution",
                 "Breakdown of checklist items by current status.",
                 _fig_to_png_bytes(pie)))

    cs = client_check.groupby(["category", "status"]).size().reset_index(name="Count")
    bar = px.bar(cs, x="category", y="Count", color="status", barmode="stack",
                 title="Category-wise Checklist Status",
                 color_discrete_map={"Passed": "#22c55e", "Failed": "#ef4444", "Pending": "#f59e0b"})
    figs.append(("Category-wise Compliance",
                 "Checklist results grouped by audit category.",
                 _fig_to_png_bytes(bar)))

    comp = all_check.groupby(["client_id", "status"]).size().unstack(fill_value=0).reset_index()
    comp = comp.merge(all_clients[["id", "name"]], left_on="client_id", right_on="id")
    for s in ["Passed", "Failed", "Pending"]:
        if s not in comp:
            comp[s] = 0
    cf = go.Figure()
    cf.add_trace(go.Bar(name="Passed", x=comp["name"], y=comp["Passed"], marker_color="#22c55e"))
    cf.add_trace(go.Bar(name="Failed", x=comp["name"], y=comp["Failed"], marker_color="#ef4444"))
    cf.add_trace(go.Bar(name="Pending", x=comp["name"], y=comp["Pending"], marker_color="#f59e0b"))
    cf.update_layout(barmode="group", title="Checklist Status by Client (Firm-wide)",
                     xaxis_title="Client", yaxis_title="Items")
    figs.append(("Firm-wide Comparison",
                 "Comparative view of audit quality across all active clients.",
                 _fig_to_png_bytes(cf)))

    total = len(client_check)
    passed = int((client_check["status"] == "Passed").sum())
    pct = (passed / total * 100) if total else 0
    gauge = go.Figure(go.Indicator(
        mode="gauge+number", value=round(pct, 1), number={"suffix": "%"},
        title={"text": f"Overall Compliance — {client_row['name']}"},
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": "#22c55e" if pct >= 80 else "#f59e0b" if pct >= 50 else "#ef4444"},
            "steps": [
                {"range": [0, 50], "color": "#fee2e2"},
                {"range": [50, 80], "color": "#fef3c7"},
                {"range": [80, 100], "color": "#dcfce7"},
            ],
        },
    ))
    figs.append(("Compliance Gauge",
                 "Single-metric view of overall audit quality compliance.",
                 _fig_to_png_bytes(gauge)))

    if "is_new" in client_check.columns:
        new_df = client_check[client_check["is_new"] == 1]
        if not new_df.empty:
            nc = new_df["status"].value_counts().reset_index()
            nc.columns = ["Status", "Count"]
            nfig = px.bar(nc, x="Status", y="Count", color="Status",
                          title="Compliance on NFRA 2025-26 New Items",
                          color_discrete_map={"Passed": "#22c55e", "Failed": "#ef4444", "Pending": "#f59e0b"})
            figs.append(("NFRA 2025-26 New Items Compliance",
                         "Status of items introduced by the Dec 2025 – Nov 2026 NFRA circulars.",
                         _fig_to_png_bytes(nfig)))
    return figs


def _gather_report_data(client_id):
    conn = get_db()
    clients = pd.read_sql_query("SELECT * FROM clients ORDER BY name", conn)
    all_check = pd.read_sql_query("SELECT * FROM checklist", conn)
    users = pd.read_sql_query("SELECT username, full_name, role FROM users WHERE active=1", conn)
    conn.close()
    client_row = clients[clients["id"] == client_id].iloc[0].to_dict()
    client_check = all_check[all_check["client_id"] == client_id].reset_index(drop=True)
    figs = _build_client_figures(client_row, client_check, all_check, clients)
    return client_row, client_check, all_check, clients, users, figs


def _report_meta(client_row):
    return {
        "generated_by": st.session_state.user,
        "generated_at": datetime.now().strftime("%d-%b-%Y %H:%M:%S"),
        "client": client_row["name"],
        "industry": client_row.get("industry", ""),
        "engagement": client_row.get("engagement_type", ""),
        "risk": client_row.get("risk_level", ""),
        "partner": client_row.get("partner", ""),
    }


# ============================================================
# REPORT GENERATORS
# ============================================================
def generate_word_report(client_id):
    client_row, client_check, _, _, _, figs = _gather_report_data(client_id)
    meta = _report_meta(client_row)
    doc = Document()

    t = doc.add_heading("NFRA Audit Quality — Working Paper Report", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("Report Information", level=1)
    info = doc.add_table(rows=0, cols=2)
    info.style = "Light Grid Accent 1"
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    for k, v in [
        ("Client", meta["client"]), ("Industry", meta["industry"]),
        ("Engagement Type", meta["engagement"]), ("Risk Level", meta["risk"]),
        ("Engagement Partner", meta["partner"]), ("Generated By", meta["generated_by"]),
        ("Generated At", meta["generated_at"]),
    ]:
        cells = info.add_row().cells
        cells[0].text = k
        cells[1].text = str(v)

    doc.add_heading("Executive Summary", level=1)
    total = len(client_check)
    passed = int((client_check["status"] == "Passed").sum())
    failed = int((client_check["status"] == "Failed").sum())
    pending = int((client_check["status"] == "Pending").sum())
    pct = (passed / total * 100) if total else 0
    doc.add_paragraph(
        f"The audit quality checklist for {meta['client']} contains {total} items. "
        f"{passed} Passed, {failed} Failed, {pending} Pending. Compliance = {pct:.1f}%."
    )
    if "is_new" in client_check.columns:
        nd = client_check[client_check["is_new"] == 1]
        if not nd.empty:
            np_ = int((nd["status"] == "Passed").sum())
            doc.add_paragraph(
                f"Of these, {len(nd)} are from NFRA 2025-26 circulars "
                f"({np_} passed, {(np_/len(nd)*100) if len(nd) else 0:.1f}% compliance on new items)."
            )

    doc.add_heading("Analytics & Working-Paper Evidence", level=1)
    doc.add_paragraph("The following charts form part of the audit working papers.")

    tmpdir = tempfile.mkdtemp()
    for i, (title, desc, png) in enumerate(figs, 1):
        doc.add_heading(f"{i}. {title}", level=2)
        doc.add_paragraph(desc)
        p = os.path.join(tmpdir, f"fig_{i}.png")
        with open(p, "wb") as f:
            f.write(png)
        doc.add_picture(p, width=Inches(6.0))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap = doc.add_paragraph(f"Figure {i}: {title}")
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.runs[0].italic = True
        cap.runs[0].font.size = Pt(9)
        cap.runs[0].font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.add_heading("Detailed Checklist", level=1)
    tbl = doc.add_table(rows=1, cols=7)
    tbl.style = "Light Grid Accent 1"
    for j, h in enumerate(["Ref", "Category", "Item", "Status", "Remarks", "Source Circular", "Updated By"]):
        tbl.rows[0].cells[j].text = h
        tbl.rows[0].cells[j].paragraphs[0].runs[0].bold = True
    for _, r in client_check.iterrows():
        row = tbl.add_row().cells
        row[0].text = str(r["nfra_ref"])
        row[1].text = str(r["category"])
        row[2].text = str(r["item"])[:100]
        row[3].text = str(r["status"])
        row[4].text = str(r["remarks"] or "")[:60]
        row[5].text = str(r["source_circular"] if pd.notna(r.get("source_circular")) else "")
        row[6].text = str(r["updated_by"] or "")

    doc.add_paragraph()
    doc.add_paragraph("Prepared by: ____________________________")
    doc.add_paragraph("Reviewed by (Engagement Partner): ____________________________")
    doc.add_paragraph("Date: ____________________________")

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue(), f"{meta['client'].replace(' ', '_')}_NFRA_Report.docx"


def generate_pdf_report(client_id):
    client_row, client_check, _, _, _, figs = _gather_report_data(client_id)
    meta = _report_meta(client_row)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=0.6*inch, rightMargin=0.6*inch,
                            topMargin=0.6*inch, bottomMargin=0.6*inch,
                            title=f"NFRA Report - {meta['client']}")

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleX", parent=styles["Title"], fontSize=18,
                                 textColor=colors.HexColor("#4a148c"), alignment=TA_CENTER, spaceAfter=12)
    h1 = ParagraphStyle("H1X", parent=styles["Heading1"], textColor=colors.HexColor("#667eea"), spaceBefore=14)
    h2 = ParagraphStyle("H2X", parent=styles["Heading2"], textColor=colors.HexColor("#764ba2"), spaceBefore=10)
    body = styles["BodyText"]

    story = [Paragraph("NFRA Audit Quality — Working Paper Report", title_style), Spacer(1, 10)]
    meta_data = [
        ["Client", meta["client"]], ["Industry", meta["industry"]],
        ["Engagement Type", meta["engagement"]], ["Risk Level", meta["risk"]],
        ["Engagement Partner", meta["partner"]], ["Generated By", meta["generated_by"]],
        ["Generated At", meta["generated_at"]],
    ]
    mt = Table(meta_data, colWidths=[1.8*inch, 4.7*inch])
    mt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8eaf6")),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#1a237e")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9fa8da")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(mt)
    story.append(Spacer(1, 16))

    story.append(Paragraph("Executive Summary", h1))
    total = len(client_check)
    passed = int((client_check["status"] == "Passed").sum())
    failed = int((client_check["status"] == "Failed").sum())
    pending = int((client_check["status"] == "Pending").sum())
    pct = (passed / total * 100) if total else 0
    story.append(Paragraph(
        f"The audit quality checklist for <b>{meta['client']}</b> contains "
        f"<b>{total}</b> items. <b>{passed}</b> Passed, <b>{failed}</b> Failed, "
        f"<b>{pending}</b> Pending. Overall compliance = <b>{pct:.1f}%</b>.", body))
    story.append(Spacer(1, 10))

    story.append(Paragraph("Analytics & Working-Paper Evidence", h1))
    story.append(Paragraph("The following charts form part of the audit working papers.", body))
    story.append(Spacer(1, 8))

    tmpdir = tempfile.mkdtemp()
    for i, (title, desc, png) in enumerate(figs, 1):
        story.append(Paragraph(f"{i}. {title}", h2))
        story.append(Paragraph(desc, body))
        story.append(Spacer(1, 4))
        p = os.path.join(tmpdir, f"fig_{i}.png")
        with open(p, "wb") as f:
            f.write(png)
        try:
            story.append(RLImage(p, width=6.4*inch, height=3.6*inch))
        except Exception:
            story.append(Paragraph("[image could not be rendered]", body))
        cap = ParagraphStyle("Cap", parent=body, fontSize=8, textColor=colors.grey, alignment=TA_CENTER)
        story.append(Paragraph(f"Figure {i}: {title}", cap))
        story.append(Spacer(1, 10))
        if i % 2 == 0:
            story.append(PageBreak())

    story.append(Paragraph("Detailed Checklist", h1))
    tbl_data = [["Ref", "Category", "Item", "Status", "Remarks"]]
    for _, r in client_check.iterrows():
        tbl_data.append([
            str(r["nfra_ref"]), str(r["category"]),
            str(r["item"])[:50], str(r["status"]),
            str(r["remarks"] or "")[:25],
        ])
    ct = Table(tbl_data, repeatRows=1,
               colWidths=[1.0*inch, 1.1*inch, 2.3*inch, 0.7*inch, 1.1*inch])
    ct.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#667eea")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
    ]))
    story.append(ct)
    story.append(Spacer(1, 20))

    story.append(Paragraph("Sign-off", h1))
    story.append(Paragraph("Prepared by: ____________________________", body))
    story.append(Paragraph("Reviewed by (Engagement Partner): ____________________________", body))
    story.append(Paragraph("Date: ____________________________", body))

    doc.build(story)
    buf.seek(0)
    return buf.getvalue(), f"{meta['client'].replace(' ', '_')}_NFRA_Report.pdf"


def generate_html_report(client_id):
    client_row, client_check, _, _, _, figs = _gather_report_data(client_id)
    meta = _report_meta(client_row)
    total = len(client_check)
    passed = int((client_check["status"] == "Passed").sum())
    failed = int((client_check["status"] == "Failed").sum())
    pending = int((client_check["status"] == "Pending").sum())
    pct = (passed / total * 100) if total else 0

    def b64(png):
        return base64.b64encode(png).decode()

    figures_html = ""
    for i, (title, desc, png) in enumerate(figs, 1):
        figures_html += (
            f"<div class='figure'><h3>{i}. {title}</h3>"
            f"<p class='desc'>{desc}</p>"
            f"<img src='data:image/png;base64,{b64(png)}' alt='{title}'/>"
            f"<p class='caption'>Figure {i}: {title}</p></div>"
        )

    rows = ""
    for _, r in client_check.iterrows():
        status_class = {"Passed": "pass", "Failed": "fail", "Pending": "pend"}.get(r["status"], "")
        new_badge = " <span class='new'>🆕</span>" if int(r.get("is_new", 0) or 0) == 1 else ""
        src = r["source_circular"] if "source_circular" in r and pd.notna(r.get("source_circular")) else ""
        rows += (
            f"<tr><td>{r['nfra_ref']}</td><td>{r['category']}</td>"
            f"<td>{r['item']}{new_badge}</td>"
            f"<td class='{status_class}'><b>{r['status']}</b></td>"
            f"<td>{r['remarks'] or ''}</td>"
            f"<td>{src}</td>"
            f"<td>{r['updated_by'] or ''}</td></tr>"
        )

    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<title>NFRA Audit Quality Report — {meta['client']}</title>
<style>
  body {{ font-family:'Segoe UI',Arial,sans-serif; margin:0; background:#f4f5fb; color:#333; }}
  .container {{ max-width:1000px; margin:0 auto; background:white; box-shadow:0 10px 40px rgba(0,0,0,0.08); }}
  header {{ background:linear-gradient(135deg,#667eea,#764ba2); color:white; padding:40px; }}
  header h1 {{ margin:0 0 8px; font-size:28px; }}
  main {{ padding:32px 40px; }}
  h2 {{ color:#4a148c; border-bottom:3px solid #667eea; padding-bottom:6px; margin-top:32px; }}
  h3 {{ color:#764ba2; margin-bottom:4px; }}
  .meta {{ width:100%; border-collapse:collapse; margin:10px 0 20px; }}
  .meta th {{ text-align:left; background:#e8eaf6; padding:8px 10px; width:30%; color:#1a237e; }}
  .meta td {{ padding:8px 10px; border-bottom:1px solid #e0e0e0; }}
  .metric {{ display:inline-block; margin:6px 8px 6px 0; padding:12px 20px; border-radius:10px; color:white; font-weight:600; }}
  .m-pass {{ background:linear-gradient(135deg,#22c55e,#16a34a); }}
  .m-fail {{ background:linear-gradient(135deg,#ef4444,#dc2626); }}
  .m-pend {{ background:linear-gradient(135deg,#f59e0b,#d97706); }}
  .m-comp {{ background:linear-gradient(135deg,#667eea,#764ba2); }}
  .figure {{ margin:24px 0; text-align:center; border:1px solid #e5e7eb; border-radius:12px; padding:16px; background:#fafbff; }}
  .figure img {{ max-width:100%; height:auto; border-radius:8px; }}
  .desc {{ color:#6b7280; font-size:13px; }}
  .caption {{ color:#9ca3af; font-size:12px; font-style:italic; margin-top:8px; }}
  table.cl {{ width:100%; border-collapse:collapse; font-size:12px; margin-top:10px; }}
  table.cl th {{ background:#667eea; color:white; padding:8px; text-align:left; }}
  table.cl td {{ padding:6px 8px; border-bottom:1px solid #e5e7eb; }}
  .pass {{ color:#16a34a; }} .fail {{ color:#dc2626; }} .pend {{ color:#d97706; }}
  .new {{ background:linear-gradient(135deg,#f093fb,#f5576c); color:white; padding:1px 6px; border-radius:6px; font-size:9px; }}
  .signoff {{ margin-top:40px; padding-top:20px; border-top:1px dashed #cbd5e1; }}
  .signoff div {{ margin:24px 0; }}
  footer {{ text-align:center; color:#9ca3af; padding:20px; font-size:12px; }}
</style></head><body><div class="container">
<header><h1>NFRA Audit Quality — Working Paper Report</h1>
<p>Client: {meta['client']} &nbsp;|&nbsp; Generated: {meta['generated_at']}</p></header>
<main>
<h2>Report Information</h2>
<table class="meta">
<tr><th>Client</th><td>{meta['client']}</td></tr>
<tr><th>Industry</th><td>{meta['industry']}</td></tr>
<tr><th>Engagement Type</th><td>{meta['engagement']}</td></tr>
<tr><th>Risk Level</th><td>{meta['risk']}</td></tr>
<tr><th>Engagement Partner</th><td>{meta['partner']}</td></tr>
<tr><th>Generated By</th><td>{meta['generated_by']}</td></tr>
<tr><th>Generated At</th><td>{meta['generated_at']}</td></tr>
</table>
<h2>Executive Summary</h2>
<p>The audit quality checklist for <b>{meta['client']}</b> contains <b>{total}</b> items.</p>
<div>
<span class="metric m-pass">✔ Passed: {passed}</span>
<span class="metric m-fail">✘ Failed: {failed}</span>
<span class="metric m-pend">⏳ Pending: {pending}</span>
<span class="metric m-comp">Compliance: {pct:.1f}%</span>
</div>
<h2>Analytics &amp; Working-Paper Evidence</h2>
<p>The following charts form part of the audit working papers.</p>
{figures_html}
<h2>Detailed Checklist</h2>
<table class="cl"><thead><tr><th>Ref</th><th>Category</th><th>Item</th>
<th>Status</th><th>Remarks</th><th>Source Circular</th><th>Updated By</th></tr></thead>
<tbody>{rows}</tbody></table>
<div class="signoff"><h2>Sign-off</h2>
<div>Prepared by: ____________________________</div>
<div>Reviewed by (Engagement Partner): ____________________________</div>
<div>Date: ____________________________</div></div>
</main><footer>Generated by {meta['generated_by']} — NFRA Audit Quality Dashboard</footer>
</div></body></html>"""
    return html.encode("utf-8"), f"{meta['client'].replace(' ', '_')}_NFRA_Report.html"


# ============================================================
# REPORTING PAGE
# ============================================================
def reporting_page():
    st.markdown("<h1>📄 Report Generation</h1>", unsafe_allow_html=True)
    st.caption("Generate a working-paper report and optionally email it.")

    if not has_perm(st.session_state.role, "reports", "C"):
        st.warning("🔒 No permission to generate reports.")
        return

    conn = get_db()
    clients = pd.read_sql_query("SELECT id, name FROM clients ORDER BY name", conn)
    conn.close()
    if clients.empty:
        st.warning("Please add a client first.")
        return

    c1, c2 = st.columns([2, 1])
    with c1:
        sel_id = st.selectbox("Select client", clients["id"].tolist(),
                              format_func=lambda x: clients[clients["id"] == x]["name"].iloc[0],
                              key="report_client")
    with c2:
        fmt = st.selectbox("Report format", ["Word (.docx)", "PDF (.pdf)", "HTML (.html)"])

    st.markdown("### 📊 Report will include")
    st.markdown(
        "- Client metadata, executive summary, compliance %\n"
        "- 4–5 embedded charts\n"
        "- Full checklist table with source circular\n"
        "- Sign-off lines"
    )

    if st.button("🚀 Generate Report", use_container_width=False):
        with st.spinner("Rendering charts and building report…"):
            try:
                if fmt.startswith("Word"):
                    data, fname = generate_word_report(sel_id)
                    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                elif fmt.startswith("PDF"):
                    data, fname = generate_pdf_report(sel_id)
                    mime = "application/pdf"
                else:
                    data, fname = generate_html_report(sel_id)
                    mime = "text/html"
                st.session_state.report_data = {"data": data, "fname": fname, "mime": mime}
                log_action(st.session_state.user, "REPORT_GENERATE", f"{fmt} → {fname}")
                st.success(f"✅ Generated: **{fname}** ({len(data)/1024:.1f} KB)")
            except Exception as e:
                st.error(f"Report generation failed: {e}")
                st.exception(e)

    rd = st.session_state.report_data
    if rd:
        st.download_button(
            label=f"⬇️ Download {rd['fname']}",
            data=rd["data"],
            file_name=rd["fname"],
            mime=rd["mime"],
            use_container_width=True,
        )

        st.markdown("---")
        st.subheader("✉️ Email This Report")
        cfg = _smtp_config()
        if not (cfg["host"] and cfg["user"] and cfg["password"]):
            st.warning("SMTP is not configured. Go to **⚙️ Settings** to configure it, "
                       "or set SMTP_* environment variables.")

        with st.form("email_form"):
            to_field = st.text_input("To (comma-separated)*",
                                     placeholder="partner@yourfirm.com, manager@yourfirm.com")
            cc_field = st.text_input("Cc (optional)", placeholder="")
            subject = st.text_input("Subject", value=f"NFRA Report — {rd['fname'].replace('_NFRA_Report', '')}")
            body = st.text_area("Message",
                                value="Please find attached the NFRA audit quality working-paper report.")
            if st.form_submit_button("📧 Send Email"):
                to_addrs = [x.strip() for x in to_field.split(",") if x.strip()]
                cc_addrs = [x.strip() for x in cc_field.split(",") if x.strip()]
                if not to_addrs:
                    st.error("Enter at least one recipient.")
                else:
                    with st.spinner("Sending…"):
                        ok, msg = send_report_email(to_addrs, cc_addrs, subject, body,
                                                    rd["data"], rd["fname"], rd["mime"])
                    if ok:
                        st.success(msg)
                        log_action(st.session_state.user, "REPORT_EMAIL",
                                   f"{rd['fname']} → {to_addrs + cc_addrs}")
                    else:
                        st.error(msg)
                        log_action(st.session_state.user, "REPORT_EMAIL_FAILED",
                                   f"{rd['fname']}: {msg}")


# ============================================================
# MAIN APP
# ============================================================
if st.session_state.user is None:
    login_screen()
elif st.session_state.must_change:
    change_password_screen()
else:
    with st.sidebar:
        st.markdown("### 👋 Welcome")
        st.markdown(f"**{st.session_state.user}**")
        st.markdown(f"Role: `{st.session_state.role}`")
        st.markdown("---")
        page = st.radio("Navigate", [
            "📈 Dashboard",
            "🏢 Clients",
            "✅ Checklist",
            "📡 NFRA Updates",
            "📄 Reports",
            "👥 Users & Audit Log",
            "⚙️ Settings",
        ])
        st.markdown("---")
        if st.button("🚪 Logout", use_container_width=True):
            log_action(st.session_state.user, "LOGOUT", "")
            for k in ["user", "role", "must_change", "selected_client_id", "report_data"]:
                st.session_state[k] = None if k != "must_change" else False
            st.rerun()

    if page == "📈 Dashboard":
        dashboard_page()
    elif page == "🏢 Clients":
        client_management_page()
    elif page == "✅ Checklist":
        checklist_page()
    elif page == "📡 NFRA Updates":
        nfra_updates_page()
    elif page == "📄 Reports":
        reporting_page()
    elif page == "👥 Users & Audit Log":
        user_management_page()
    elif page == "⚙️ Settings":
        settings_page()
