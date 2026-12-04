"""Roles and permissions.

A role is a named set of permission keys (stored as JSON in the roles table) plus a rank used for the
legacy "minimum role" checks. Built-in roles are seeded; the Admin can add custom roles and tailor them
module by module under Admin > Roles.
"""
import json
from collections import OrderedDict

# permission key -> (group, label)
PERMS = OrderedDict([
    ("sales", ("Sales", "Record sales: POS import, daily sales, tax invoices, customer receipts, aggregators")),
    ("sales_credit", ("Sales", "Issue credit notes")),
    ("purchases", ("Purchases", "Enter supplier invoices and petty cash vouchers")),
    ("payments", ("Purchases", "Pay suppliers and top up petty cash")),
    ("approvals", ("Purchases", "Approve or reject pending documents")),
    ("void", ("Controls", "Void documents (posts a reversal)")),
    ("cash", ("Cash & bank", "Daily cash counts and cash reconciliation")),
    ("bank", ("Cash & bank", "Import bank statements and reconcile")),
    ("journals", ("Accounting", "Manual journals and recurring entries")),
    ("payroll", ("Accounting", "Post payroll journals")),
    ("assets", ("Accounting", "Fixed assets and depreciation")),
    ("reports", ("Reports", "Financial and management reports, exports")),
    ("vat", ("VAT", "View VAT periods and return working")),
    ("vat_file", ("VAT", "Mark a VAT period as filed and lock it")),
    ("controls", ("Controls", "Exceptions dashboard and month-end checklist")),
    ("signoff", ("Controls", "Month-end sign-off")),
    ("audit", ("Controls", "View and verify the audit log")),
    ("masters", ("Administration", "Masters: suppliers, customers, chart of accounts, VAT codes, POS mapping")),
    ("users", ("Administration", "Users and roles")),
    ("settings", ("Administration", "Company details, settings, VAT periods")),
    ("licence", ("Administration", "Licence and subscription")),
    ("backup", ("Administration", "Backup and restore")),
    ("support", ("Administration", "Allow or revoke vendor support access")),
])

ALL = list(PERMS)

ACCOUNTING = ["sales", "sales_credit", "purchases", "payments", "approvals", "void", "cash", "bank", "journals",
              "payroll", "assets", "reports", "vat", "vat_file", "controls", "signoff", "audit", "masters"]

# code -> (name, description, perms, rank)
BUILTIN_ROLES = OrderedDict([
    ("ADMIN", ("Administrator", "Owner / administrator: everything, including users, settings, licence and backup",
               ALL, 4)),
    ("ACCOUNTANT", ("Accountant", "All accounting and VAT work, masters and the audit log", ACCOUNTING, 3)),
    ("MANAGER", ("Manager / approver", "Approves documents, pays suppliers, issues credit notes, reads reports",
                 ["sales", "sales_credit", "purchases", "payments", "approvals", "void", "cash", "reports", "vat",
                  "controls"], 2)),
    ("CASHIER", ("Cashier / data entry", "Records sales, cash counts and supplier invoices (large ones go for approval)",
                 ["sales", "purchases", "cash"], 1)),
    ("VIEWER", ("Viewer / auditor", "Read-only access to reports and VAT workings", ["reports", "vat"], 0)),
])

# Old role codes used by the first version of the program
LEGACY = {"ENTRY": "CASHIER", "APPROVER": "MANAGER"}

# Which permission each screen (Flask endpoint, without the blueprint prefix) needs. Screens not listed only
# need a login (dashboard, document view, about, password, licence status ...).
ENDPOINT_PERMS = {
    "pos_import": "sales", "pos_mapping": "masters", "receipts": "sales", "daily_sales": "sales",
    "sales_invoices": "sales", "sales_invoice_new": "sales", "invoice_print": "sales",
    "credit_note_new": "sales_credit", "customer_receipt_new": "sales", "aggregator": "sales",
    "purchases": "purchases", "purchase_new": "purchases", "petty": "purchases", "petty_new": "purchases",
    "payment_new": "payments", "petty_topup": "payments", "approvals": "approvals", "doc_void": "void",
    "cash_count": "cash", "cash_counts": "cash", "bank": "bank", "bank_match": "bank",
    "manual_journal": "journals", "recurring": "journals", "payroll": "payroll", "assets": "assets",
    "report": "reports", "reports_index": "reports", "report_pack": "reports",
    "vat_periods": "vat", "vat_return": "vat", "vat_drill": "vat", "vat_file": "vat_file",
    "exceptions": "controls", "checklist": "controls", "audit": "audit",
    "admin_index": "masters", "admin_list": "masters", "admin_edit": "masters", "admin_reset_pw": "users",
    "roles": "users", "role_edit": "users", "setup": "settings", "company_logo_upload": "settings",
    "licence_apply": "licence", "licence_remove": "licence", "backup": "backup", "support": "support",
}
# admin tables that need more than "masters"
ADMIN_TABLE_PERMS = {"users": "users", "company": "settings", "settings": "settings", "vat_periods": "settings",
                     "bank_accounts": "settings"}


def perms_of(role_row):
    """Permission set of a roles-table row (sqlite Row or dict)."""
    if not role_row:
        return set()
    try:
        return set(json.loads(role_row["perms"] or "[]"))
    except (ValueError, TypeError):
        return set()


def seed_roles(conn):
    for code, (name, desc, perms, rank) in BUILTIN_ROLES.items():
        conn.execute("""INSERT OR IGNORE INTO roles(code, name, description, perms, rank, is_system)
                        VALUES (?,?,?,?,?,1)""", (code, name, desc, json.dumps(perms), rank))


def load_roles(conn):
    """{code: {name, perms:set, rank}} for every active role, legacy codes mapped."""
    out = {}
    for r in conn.execute("SELECT * FROM roles WHERE active=1"):
        out[r["code"]] = dict(code=r["code"], name=r["name"], perms=perms_of(r), rank=r["rank"] or 0,
                              is_system=r["is_system"])
    for old, new in LEGACY.items():
        if new in out:
            out[old] = out[new]
    return out


class Rank(dict):
    """rank[role] that never raises (unknown role = 0) - used by templates."""

    def __missing__(self, key):
        return 0
