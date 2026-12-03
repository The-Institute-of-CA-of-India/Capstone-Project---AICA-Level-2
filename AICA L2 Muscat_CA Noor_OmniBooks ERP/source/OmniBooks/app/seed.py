"""Base data every new database starts with, plus the Setup wizard's business-type presets.

seed_base()   - runs once when the database is created: placeholder company, core chart of accounts, VAT codes,
                return lines, payment methods, channels, roles and the four starter users.
apply_setup() - runs from the Setup wizard (or tests/demo): company details, industry chart of accounts and the
                VAT period calendar."""
import json
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

from . import brand
from .permissions import seed_roles

HASH_METHOD = "pbkdf2:sha256"


def hash_password(pw):
    return generate_password_hash(pw, method=HASH_METHOD)


# Accounts the program itself posts to (is_system=1 = cannot be deactivated). Present in every business type.
CORE_ACCOUNTS = [
    ("1000", "Bank - Main current account", "Asset", 0, 1),
    ("1100", "Cash on hand (till)", "Asset", 0, 1),
    ("1110", "Petty cash", "Asset", 0, 1),
    ("1150", "Card clearing", "Asset", 0, 1),
    ("1160", "Online platform / aggregator receivable", "Asset", 0, 1),
    ("1200", "Trade receivables", "Asset", 0, 1),
    ("1300", "Input VAT recoverable", "Asset", 0, 1),
    ("1400", "Prepayments", "Asset", 0, 1),
    ("1500", "Plant & equipment", "Asset", 1, 0),
    ("1510", "Furniture & fittings", "Asset", 1, 0),
    ("1520", "Fit-out / leasehold improvements", "Asset", 1, 0),
    ("1530", "Computers & software", "Asset", 1, 0),
    ("1540", "Motor vehicles", "Asset", 1, 0),
    ("1590", "Accumulated depreciation", "Asset", 0, 1),
    ("2100", "Trade payables", "Liability", 0, 1),
    ("2200", "Output VAT", "Liability", 0, 1),
    ("2210", "VAT payable to OTA", "Liability", 0, 1),
    ("2300", "Accruals & salaries payable", "Liability", 0, 1),
    ("2400", "Owner current account", "Liability", 0, 0),
    ("2500", "Loans", "Liability", 0, 0),
    ("3000", "Share capital", "Equity", 0, 1),
    ("3100", "Retained earnings", "Equity", 0, 1),
    ("4000", "Sales", "Revenue", 0, 1),
    ("4010", "Other sales", "Revenue", 0, 1),
    ("4900", "Other income", "Revenue", 0, 0),
    ("6000", "Rent", "Expense", 0, 1),
    ("6010", "Salaries & wages", "Expense", 0, 1),
    ("6020", "Staff accommodation", "Expense", 0, 1),
    ("6030", "Visa & labour fees", "Expense", 0, 1),
    ("6040", "Utilities (electricity & water)", "Expense", 0, 0),
    ("6060", "Platform / aggregator commission", "Expense", 0, 1),
    ("6070", "Card & bank charges", "Expense", 0, 0),
    ("6080", "Repairs & maintenance", "Expense", 0, 0),
    ("6090", "Licences & government fees", "Expense", 0, 0),
    ("6100", "Marketing & advertising", "Expense", 0, 0),
    ("6120", "Transport & fuel", "Expense", 0, 0),
    ("6130", "Telephone & internet", "Expense", 0, 0),
    ("6140", "Depreciation", "Expense", 0, 1),
    ("6150", "Non-recoverable VAT", "Expense", 0, 1),
    ("6160", "Cash over / short", "Expense", 0, 1),
    ("6170", "Insurance", "Expense", 0, 0),
    ("6180", "Professional fees (audit, legal, accounting)", "Expense", 0, 0),
    ("6190", "Office & stationery", "Expense", 0, 0),
    ("6900", "Miscellaneous", "Expense", 0, 1),
]

# Business-type presets: extra accounts (and renames of the two core sales accounts).
PRESETS = {
    "RESTAURANT": dict(
        label="Restaurant / cafe / catering", sales=("Food sales", "Beverage sales"),
        accounts=[
            ("4020", "Delivery income", "Revenue"), ("4030", "Catering sales", "Revenue"),
            ("5000", "Meat & poultry", "COGS"), ("5010", "Rice & grains", "COGS"), ("5020", "Vegetables & fruit", "COGS"),
            ("5030", "Dairy", "COGS"), ("5040", "Spices & grocery", "COGS"), ("5050", "Beverages (cost)", "COGS"),
            ("5060", "Packaging", "COGS"), ("6050", "Gas / LPG", "Expense"), ("6110", "Cleaning", "Expense")],
        channels=[("DINE_IN", "Dine in", 1), ("TAKEAWAY", "Takeaway", 1), ("DELIVERY", "Own delivery", 0),
                  ("AGGREGATOR", "Aggregator (Talabat etc.)", 0), ("CATERING", "Catering / credit", 1)]),
    "RETAIL": dict(
        label="Retail shop / supermarket", sales=("Sales - goods", "Sales - services"),
        accounts=[
            ("5000", "Purchases - goods for resale", "COGS"), ("5010", "Freight & customs", "COGS"),
            ("5020", "Packaging", "COGS"), ("5090", "Stock adjustments & wastage", "COGS"),
            ("6110", "Cleaning", "Expense"), ("6200", "Security", "Expense")],
        channels=[("COUNTER", "Counter sales", 1), ("ONLINE", "Online orders", 0), ("AGGREGATOR", "Marketplace", 0),
                  ("CREDIT", "Credit customers", 1)]),
    "TRADING": dict(
        label="Trading / wholesale / distribution", sales=("Sales - local", "Sales - export"),
        accounts=[
            ("5000", "Cost of goods sold", "COGS"), ("5010", "Freight inwards & customs duty", "COGS"),
            ("5020", "Clearing & forwarding", "COGS"), ("5090", "Stock adjustments", "COGS"),
            ("6200", "Warehouse rent & handling", "Expense"), ("6210", "Export & shipping costs", "Expense"),
            ("6220", "Sales commission", "Expense")],
        channels=[("WHOLESALE", "Wholesale", 1), ("RETAIL", "Retail counter", 1), ("EXPORT", "Export", 0),
                  ("CREDIT", "Credit customers", 1)]),
    "SERVICES": dict(
        label="Services / consultancy / clinic / salon", sales=("Service fees", "Product sales"),
        accounts=[
            ("5000", "Direct cost of services", "COGS"), ("5010", "Materials & consumables", "COGS"),
            ("5020", "Subcontractors", "COGS"), ("6110", "Cleaning", "Expense"), ("6200", "Software & subscriptions", "Expense"),
            ("6210", "Training & certification", "Expense")],
        channels=[("WALK_IN", "Walk-in", 1), ("APPOINTMENT", "Appointments / contracts", 1), ("ONLINE", "Online", 0),
                  ("CREDIT", "Credit customers", 1)]),
    "CONSTRUCTION": dict(
        label="Contracting / construction / workshop", sales=("Contract revenue", "Maintenance & repairs revenue"),
        accounts=[
            ("5000", "Materials", "COGS"), ("5010", "Site labour & subcontractors", "COGS"),
            ("5020", "Equipment hire", "COGS"), ("5030", "Site expenses", "COGS"),
            ("6200", "Vehicle & machinery running costs", "Expense"), ("6210", "Tools & small equipment", "Expense")],
        channels=[("CONTRACT", "Contracts", 1), ("CASH_JOB", "Cash jobs", 1), ("CREDIT", "Credit customers", 1)]),
    "GENERAL": dict(
        label="General / other business", sales=("Sales", "Other sales"),
        accounts=[("5000", "Cost of sales", "COGS"), ("5010", "Direct materials", "COGS"), ("6110", "Cleaning", "Expense")],
        channels=[("COUNTER", "Counter / walk-in", 1), ("ONLINE", "Online", 0), ("CREDIT", "Credit customers", 1)]),
}

VAT_CODES = [
    ("SR", 500, "Standard rated 5%", 1),
    ("ZR", 0, "Zero rated 0% (e.g. basic food items per Ministerial Decision list - tick per item)", 0),
    ("EX", 0, "Exempt (e.g. residential rent, certain financial services)", 0),
    ("OS", 0, "Out of scope / no VAT (salaries, govt fees, non-registered suppliers, pre-registration)", 0),
    ("RC", 500, "Reverse charge 5% (imported services)", 1),
    ("IM", 500, "Imports of goods 5% (deferred/postponed at customs)", 1),
    ("BL", 500, "Standard rated - input VAT blocked (non-recoverable category)", 0),
]

# Sub-box numbers are left blank on purpose: confirm against the live OTA return form before first filing.
RETURN_LINES = [
    ("S1_SR_VAL", 1, "", "Supplies taxed at standard rate (5%) - taxable value", 10),
    ("S1_SR_VAT", 1, "", "Supplies taxed at standard rate (5%) - VAT", 11),
    ("S1_ZR_VAL", 1, "", "Zero-rated supplies - value", 12),
    ("S1_EX_VAL", 1, "", "Exempt supplies - value", 13),
    ("S2_RC_VAL", 2, "", "Purchases subject to reverse charge - value", 20),
    ("S2_RC_VAT", 2, "", "Purchases subject to reverse charge - VAT", 21),
    ("S3_EXP_VAL", 3, "", "Supplies to countries outside Oman - value", 30),
    ("S4_IM_VAL", 4, "", "Imports of goods (incl. deferred) - value", 40),
    ("S4_IM_VAT", 4, "", "Imports of goods (incl. deferred) - VAT", 41),
    ("S5_DUE", 5, "", "Total VAT due", 50),
    ("S6_PUR_VAL", 6, "", "Purchases (excl. imports & capital) - value", 60),
    ("S6_PUR_VAT", 6, "", "Purchases (excl. imports & capital) - recoverable VAT", 61),
    ("S6_IM_VAT", 6, "", "Imports - recoverable VAT", 62),
    ("S6_CAP_VAL", 6, "", "Capital assets - value", 63),
    ("S6_CAP_VAT", 6, "", "Capital assets - recoverable VAT", 64),
    ("S6_TOTAL", 6, "", "Total input VAT credit", 65),
    ("S7_NET", 7, "", "Net VAT payable / (refundable)", 70),
]

SETTINGS = [
    ("setup_done", "0", "1 once the Setup wizard has been completed"),
    ("business_type", "GENERAL", "Business type chosen in Setup (chart of accounts preset)"),
    ("cash_tolerance", "1000", "Daily cash variance tolerance (baisa)"),
    ("vat_tolerance", "5", "Allowed difference VAT vs 5% x net on SR lines (baisa)"),
    ("approval_threshold", "100000", "Entries by data-entry users at or above this amount need approval (baisa)"),
    ("misc_limit", "20000", "Miscellaneous expense above this is flagged (baisa)"),
    ("tourism_levy", "0", "4% tourism levy on (1) / off (0). Only for franchised/tourist-zone/hotel restaurants"),
    ("expiry_warning_days", "30", "Warn this many days before certificates/licences expire"),
    ("show_developer_credit", "1", "Show the developer credit footer on Excel/PDF exports (1 = yes, 0 = no)"),
    ("invoice_prefix", "INV-", "Prefix for tax invoice numbers"),
    ("auto_backup", "1", "Take a backup automatically when the program closes (1 = yes, 0 = no)"),
    ("backup_copy_dir", "", "Also copy each backup to this folder (e.g. a OneDrive/Google Drive folder or USB drive)"),
    ("lan_mode", "0", "1 = other computers on the office network may open the program in their browser (restart needed)"),
    ("session_minutes", "480", "Log users out after this many minutes of inactivity"),
    ("pos_csv_mapping", json.dumps({
        "rec_no": "Receipt No", "order_no": "Order No", "datetime": "Date", "order_type": "Order Type",
        "table_no": "Table", "waiter": "Waiter", "guest": "Guest", "prepared_by": "Prepared By",
        "item": "Item", "qty": "Qty", "amount": "Amount", "discount": "Total Discount",
        "total": "Total", "paid": "Paid", "change_due": "Change Due",
        "payment_method": "Payment Method", "payment_amount": "Payment Amount"}),
     "Column names in the POS CSV export"),
]

STARTER_USERS = [("admin", "Administrator", "ADMIN"), ("accountant", "Accountant", "ACCOUNTANT"),
                 ("manager", "Manager", "MANAGER"), ("cashier", "Cashier", "CASHIER")]


def seed_base(conn):
    conn.execute("""INSERT INTO company(id, legal_name, trading_name, fy_end) VALUES (1, 'Your Company LLC',
        'Your Business', '12-31')""")
    conn.executemany("INSERT INTO settings(key, value, description) VALUES (?,?,?)", SETTINGS)
    conn.executemany("INSERT INTO accounts(code, name, type, is_capital, is_system) VALUES (?,?,?,?,?)", CORE_ACCOUNTS)
    conn.executemany("INSERT INTO vat_codes(code, rate_bp, description, input_recoverable) VALUES (?,?,?,?)",
                     VAT_CODES)
    conn.executemany("INSERT INTO vat_return_lines(key, section, box, label, sort) VALUES (?,?,?,?,?)",
                     RETURN_LINES)
    conn.executemany("INSERT INTO payment_methods(code, name, clearing_account) VALUES (?,?,?)", [
        ("CASH", "Cash", "1100"), ("CARD", "Card", "1150"), ("BANK", "Bank transfer", "1000"),
        ("AGGREGATOR", "Online platform / aggregator", "1160"), ("CREDIT", "On account (credit customer)", "1200")])
    conn.execute("INSERT INTO bank_accounts(name, bank, account_no_masked, gl_account) VALUES "
                 "('Main current account','(enter bank)','****','1000')")
    seed_roles(conn)
    for u, n, r in STARTER_USERS:
        conn.execute("INSERT INTO users(username, full_name, role, password_hash, must_change) VALUES (?,?,?,?,1)",
                     (u, n, r, hash_password(brand.DEFAULT_PASSWORD)))


# ----------------------------------------------------------------------------------------------- setup wizard
def _period_end(start, cycle):
    if cycle == "MONTHLY":
        nxt = date(start.year + (start.month // 12), start.month % 12 + 1, 1)
    else:                                               # quarterly: end of the calendar quarter containing start
        qm = ((start.month - 1) // 3) * 3 + 4
        nxt = date(start.year + (qm - 1) // 12, (qm - 1) % 12 + 1, 1)
    return nxt - timedelta(days=1)


def generate_periods(conn, first_start, cycle="QUARTERLY", until_year=None):
    """VAT (locking) periods from first_start. The first period runs to the end of its calendar quarter/month so
    later periods line up with the calendar. Existing periods (same start date) are left untouched."""
    first_start = date.fromisoformat(str(first_start)[:10])
    until_year = until_year or (date.today().year + 2)
    s = first_start
    made = 0
    while s.year <= until_year:
        e = _period_end(s, cycle)
        if cycle == "MONTHLY":
            name = f"{s:%b %Y}" if s.day == 1 else f"{s:%d %b}-{e:%d %b %Y} (first period)"
        else:
            q = (e.month - 1) // 3 + 1
            full = s.day == 1 and (s.month - 1) % 3 == 0
            name = f"Q{q} {e.year} ({s:%b}-{e:%b})" if full else f"{s:%d %b}-{e:%d %b %Y} (first period)"
        cur = conn.execute("""INSERT OR IGNORE INTO vat_periods(name, start_date, end_date, due_date)
                              VALUES (?,?,?,?)""", (name, s.isoformat(), e.isoformat(), (e + timedelta(days=30)).isoformat()))
        made += cur.rowcount
        s = e + timedelta(days=1)
    return made


def apply_setup(conn, company: dict, preset="GENERAL", vat_effective=None, period_start=None, cycle="QUARTERLY",
                until_year=None):
    """Company details + industry chart + VAT calendar. Safe to run again (accounts/periods are added, not duplicated)."""
    p = PRESETS.get(preset) or PRESETS["GENERAL"]
    cols = [c for c in ("legal_name", "trading_name", "cr_no", "tin", "vatin", "vat_effective_date", "vat_cert_no",
                        "vat_cert_expiry", "licence_no", "licence_expiry", "lease_no", "lease_expiry", "fy_end",
                        "address", "phone") if c in company]
    if cols:
        conn.execute("UPDATE company SET " + ", ".join(f"{c}=?" for c in cols) + " WHERE id=1",
                     [company[c] or None for c in cols])
    if vat_effective:
        conn.execute("UPDATE company SET vat_effective_date=? WHERE id=1", (vat_effective,))
    conn.execute("UPDATE accounts SET name=? WHERE code='4000'", (p["sales"][0],))
    conn.execute("UPDATE accounts SET name=? WHERE code='4010'", (p["sales"][1],))
    for code, name, typ in p["accounts"]:
        conn.execute("INSERT OR IGNORE INTO accounts(code, name, type, is_capital, is_system) VALUES (?,?,?,0,0)",
                     (code, name, typ))
    for code, name, active in p["channels"]:
        conn.execute("INSERT OR IGNORE INTO sales_channels(code, name, active) VALUES (?,?,?)", (code, name, active))
    conn.execute("UPDATE settings SET value=? WHERE key='business_type'", (preset,))
    start = period_start or vat_effective
    if not start:
        fy = (company.get("fy_end") or "12-31")
        m, d = (int(x) for x in fy.split("-"))
        t = date.today()
        start = date(t.year if (t.month, t.day) > (m, d) else t.year - 1, m, d) + timedelta(days=1)
    generate_periods(conn, start, cycle, until_year)
    conn.execute("UPDATE settings SET value='1' WHERE key='setup_done'")
