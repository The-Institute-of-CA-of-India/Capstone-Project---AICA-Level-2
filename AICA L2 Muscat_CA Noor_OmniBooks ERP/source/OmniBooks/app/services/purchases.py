"""Supplier invoices, payments, petty cash, recurring entries, payroll, fixed assets, depreciation."""
import hashlib
import os
from datetime import date, datetime, timedelta

from ..db import get_user, tx
from ..ledger import (L, PostingError, check_open, is_vat_registered_on, now, post, reverse_source, setting_int,
                      vat_code)
from ..money import div_round, vat_on_net

INPUT_RECOVERABLE_CODES = {"SR", "RC", "IM"}


# ---------------------------------------------------------------- attachments
def save_attachment(conn, data_dir, filename, content: bytes, mime=None):
    if not content:
        return None
    h = hashlib.sha256(content).hexdigest()
    folder = os.path.join(data_dir, "attachments")
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(filename or "")[1].lower()[:8]
    path = os.path.join(folder, h + ext)
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(content)
    r = conn.execute("SELECT id FROM attachments WHERE sha256=?", (h,)).fetchone()
    if r:
        return r["id"]
    cur = conn.execute("""INSERT INTO attachments(sha256, original_name, mime, size, uploaded_by, uploaded_at)
        VALUES (?,?,?,?,?,?)""", (h, filename, mime, len(content), get_user(conn), now()))
    return cur.lastrowid


# ---------------------------------------------------------------- VAT treatment of an input line
def input_line(conn, d, code, net, vat, supplier_vatin):
    """Return (code, vat, recoverable) after applying the rules. vat None -> computed."""
    if not is_vat_registered_on(conn, d):
        return "OS", 0, 0              # before registration: no input VAT claim
    vc = vat_code(conn, code)
    if vc["rate_bp"] == 0:
        return code, 0, 0
    if vat is None:
        vat = vat_on_net(net, vc["rate_bp"])
    if code in ("RC", "IM"):
        return code, vat, 1
    if code == "SR":
        return code, vat, 1 if (supplier_vatin or "").strip() else 0
    return code, vat, 0                # BL and anything else: blocked


def input_lines_to_journal(conn, lines, party_id, party_type="supplier"):
    """lines: dicts(account, description, net, vat_code, vat, vat_recoverable). Returns (journal lines, payable)."""
    out, payable = [], 0
    for ln in lines:
        code, net, vat, rec = ln["vat_code"], ln["net"], ln["vat"], ln["vat_recoverable"]
        meta = dict(vat_code=code, vat_dir="IN", vat_base=net, vat_amount=vat, vat_recoverable=rec)
        desc = ln.get("description")
        if code in ("RC", "IM"):
            out.append(L(ln["account"], net, 0, desc, **meta))
            out.append(L("1300", vat, 0, f"Input VAT ({code})"))
            out.append(L("2200", 0, vat, f"Output VAT ({code})"))
            payable += net
        elif rec:
            out.append(L(ln["account"], net, 0, desc, **meta))
            out.append(L("1300", vat, 0, "Input VAT"))
            payable += net + vat
        elif code == "BL" and vat:
            out.append(L(ln["account"], net, 0, desc, **meta))
            out.append(L("6150", vat, 0, "Blocked input VAT"))
            payable += net + vat
        else:   # SR without valid tax invoice, or ZR/EX/OS: VAT (if any) is a cost
            out.append(L(ln["account"], net + vat, 0, desc, **meta))
            payable += net + vat
    return out, payable


# ---------------------------------------------------------------- supplier invoices
def create_purchase_invoice(conn, role, supplier_id, supplier_inv_no, inv_date, lines, due_date=None,
                            attachment_id=None, source="MANUAL"):
    """lines: list of dict(account, description, net (baisa), vat_code, vat (baisa or None))."""
    sup = conn.execute("SELECT * FROM suppliers WHERE id=?", (supplier_id,)).fetchone()
    if not sup:
        raise PostingError("Choose a supplier")
    supplier_inv_no = (supplier_inv_no or "").strip()
    if not supplier_inv_no:
        raise PostingError("Supplier invoice number is required")
    if conn.execute("SELECT 1 FROM purchase_invoices WHERE supplier_id=? AND supplier_inv_no=?",
                    (supplier_id, supplier_inv_no)).fetchone():
        raise PostingError(f"Invoice {supplier_inv_no} from {sup['name']} is already entered (duplicate blocked).")
    if not lines:
        raise PostingError("Add at least one line")
    check_open(conn, inv_date, "This invoice")
    clean = []
    for ln in lines:
        code, vat, rec = input_line(conn, inv_date, ln["vat_code"], ln["net"], ln.get("vat"), sup["vatin"])
        clean.append(dict(account=ln["account"], description=ln.get("description"), net=ln["net"],
                          vat_code=code, vat=vat, vat_recoverable=rec))
    net = sum(l["net"] for l in clean)
    vat = sum(l["vat"] for l in clean)
    total = net + vat
    if not due_date:
        due_date = (date.fromisoformat(inv_date) + timedelta(days=sup["payment_terms_days"] or 0)).isoformat()
    needs_approval = role in ("ENTRY", "CASHIER", "VIEWER") and total >= setting_int(conn, "approval_threshold", 100000)
    with tx(conn):
        cur = conn.execute("""INSERT INTO purchase_invoices(supplier_id, supplier_inv_no, inv_date, due_date, net,
            vat, total, status, attachment_id, source, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (supplier_id, supplier_inv_no, inv_date, due_date, net, vat, total,
                            "PENDING" if needs_approval else "POSTED", attachment_id, source, get_user(conn), now()))
        inv_id = cur.lastrowid
        for l in clean:
            conn.execute("""INSERT INTO purchase_invoice_lines(invoice_id, account, description, net, vat_code, vat,
                vat_recoverable) VALUES (?,?,?,?,?,?,?)""",
                         (inv_id, l["account"], l["description"], l["net"], l["vat_code"], l["vat"],
                          l["vat_recoverable"]))
        if needs_approval:
            conn.execute("""INSERT INTO approvals(doc_type, doc_id, requested_by, requested_at)
                VALUES ('purchase_invoice', ?, ?, ?)""", (inv_id, get_user(conn), now()))
        else:
            _post_purchase(conn, inv_id)
    return inv_id


def _post_purchase(conn, inv_id):
    inv = conn.execute("SELECT * FROM purchase_invoices WHERE id=?", (inv_id,)).fetchone()
    sup = conn.execute("SELECT * FROM suppliers WHERE id=?", (inv["supplier_id"],)).fetchone()
    lines = [dict(r) for r in conn.execute("SELECT * FROM purchase_invoice_lines WHERE invoice_id=?", (inv_id,))]
    jl, payable = input_lines_to_journal(conn, lines, sup["id"])
    jl.append(L("2100", 0, payable, f"{sup['name']} inv {inv['supplier_inv_no']}", party_type="supplier",
                party_id=sup["id"]))
    post(conn, inv["inv_date"], "purchase_invoice", inv_id, f"{sup['name']} - invoice {inv['supplier_inv_no']}", jl)


def decide_approval(conn, approval_id, approve: bool, comment=""):
    ap = conn.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
    if not ap or ap["decision"]:
        raise PostingError("Approval not found or already decided")
    if ap["requested_by"] == get_user(conn):
        raise PostingError("You cannot approve your own entry (maker-checker)")
    with tx(conn):
        conn.execute("UPDATE approvals SET approver=?, decision=?, decided_at=?, comment=? WHERE id=?",
                     (get_user(conn), "APPROVED" if approve else "REJECTED", now(), comment, approval_id))
        if ap["doc_type"] == "purchase_invoice":
            if approve:
                conn.execute("UPDATE purchase_invoices SET status='POSTED' WHERE id=?", (ap["doc_id"],))
                _post_purchase(conn, ap["doc_id"])
            else:
                conn.execute("UPDATE purchase_invoices SET status='REJECTED', void_reason=? WHERE id=?",
                             (comment or "Rejected by approver", ap["doc_id"]))


# ---------------------------------------------------------------- generic void
VOIDABLE = {
    "purchase_invoice": "purchase_invoices", "supplier_payment": "supplier_payments",
    "petty_cash_voucher": "petty_cash_vouchers", "petty_cash_topup": "petty_cash_topups",
    "payroll": "payroll_journals", "daily_sales": "daily_sales", "customer_receipt": "customer_receipts",
    "aggregator_statement": "aggregator_statements",
}


def void_document(conn, source_type, doc_id, reason):
    if not (reason or "").strip():
        raise PostingError("A reason is required to void a document")
    table = VOIDABLE.get(source_type)
    if not table:
        raise PostingError("This document type cannot be voided. Sales invoices are corrected with a credit note.")
    doc = conn.execute(f"SELECT * FROM {table} WHERE id=?", (doc_id,)).fetchone()
    if not doc or doc["status"] != "POSTED":
        raise PostingError("Only posted documents can be voided")
    with tx(conn):
        reverse_source(conn, source_type, doc_id, reason)
        conn.execute(f"UPDATE {table} SET status='VOID', void_reason=? WHERE id=?", (reason, doc_id))


# ---------------------------------------------------------------- payments, petty cash
METHOD_ACCOUNTS = {"CASH": "1100", "BANK": "1000", "CARD": "1150", "PETTY": "1110"}


def supplier_payment(conn, supplier_id, d, amount, method, reference=""):
    if amount <= 0:
        raise PostingError("Amount must be positive")
    acct = METHOD_ACCOUNTS.get(method)
    if not acct:
        raise PostingError("Choose a payment method")
    sup = conn.execute("SELECT * FROM suppliers WHERE id=?", (supplier_id,)).fetchone()
    with tx(conn):
        cur = conn.execute("""INSERT INTO supplier_payments(supplier_id, date, amount, method, reference, created_by)
            VALUES (?,?,?,?,?,?)""", (supplier_id, d, amount, method, reference, get_user(conn)))
        pid = cur.lastrowid
        post(conn, d, "supplier_payment", pid, f"Payment to {sup['name']} {reference}",
             [L("2100", amount, 0, reference, party_type="supplier", party_id=supplier_id),
              L(acct, 0, amount, f"Payment {sup['name']}")])
    return pid


def petty_cash_voucher(conn, d, payee, account, description, net, code, vat, approver_name, supplier_vatin="",
                       attachment_id=None, paid_from="1110"):
    if not (approver_name or "").strip():
        raise PostingError("Approver name is mandatory for petty cash vouchers")
    check_open(conn, d, "This voucher")
    code, vat, rec = input_line(conn, d, code, net, vat, supplier_vatin)
    with tx(conn):
        n = conn.execute("SELECT COUNT(*) FROM petty_cash_vouchers").fetchone()[0] + 1
        cur = conn.execute("""INSERT INTO petty_cash_vouchers(voucher_no, date, payee, supplier_vatin, account,
            description, net, vat_code, vat, vat_recoverable, paid_from, approver_name, attachment_id, created_by)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (f"PCV-{n:05d}", d, payee, supplier_vatin, account, description, net, code, vat, rec,
                            paid_from, approver_name, attachment_id, get_user(conn)))
        vid = cur.lastrowid
        jl, total = input_lines_to_journal(conn, [dict(account=account, description=f"{payee}: {description}",
                                                       net=net, vat_code=code, vat=vat, vat_recoverable=rec)], None)
        jl.append(L(paid_from, 0, total, f"PCV-{n:05d} {payee}"))
        post(conn, d, "petty_cash_voucher", vid, f"Petty cash PCV-{n:05d} - {payee}", jl)
    return vid


def petty_cash_topup(conn, d, amount, from_account="1000", note=""):
    with tx(conn):
        cur = conn.execute("INSERT INTO petty_cash_topups(date, amount, from_account, note, created_by) VALUES (?,?,?,?,?)",
                           (d, amount, from_account, note, get_user(conn)))
        tid = cur.lastrowid
        post(conn, d, "petty_cash_topup", tid, f"Petty cash top-up {note}",
             [L("1110", amount, 0, "Petty cash top-up"), L(from_account, 0, amount, "Petty cash top-up")])
    return tid


# ---------------------------------------------------------------- recurring entries
def run_recurring(conn, month):
    """month 'YYYY-MM'. Creates one supplier invoice per active template not yet run for that month."""
    created = []
    for t in conn.execute("SELECT * FROM recurring_templates WHERE active=1").fetchall():
        dom = min(int(t["day_of_month"] or 1), 28)
        d = f"{month}-{dom:02d}"
        if t["start_date"] and d < t["start_date"][:8] + "01":
            continue
        if t["end_date"] and d > t["end_date"]:
            continue
        if t["last_run_month"] and t["last_run_month"] >= month:
            continue
        inv_no = f"AUTO-{t['id']}-{month}"
        with tx(conn):
            inv_id = create_purchase_invoice(conn, "ACCOUNTANT", t["supplier_id"], inv_no, d,
                                             [dict(account=t["account"], description=t["description"],
                                                   net=t["net"], vat_code=t["vat_code"], vat=None)],
                                             source="RECURRING")
            conn.execute("UPDATE recurring_templates SET last_run_month=? WHERE id=?", (month, t["id"]))
        created.append(inv_id)
    return created


# ---------------------------------------------------------------- payroll
def payroll_journal(conn, month, gross_wages, allowances=0, accommodation=0, visa_fees=0, paid_from="1000",
                    note=""):
    d = month_end(month)
    with tx(conn):
        cur = conn.execute("""INSERT INTO payroll_journals(month, gross_wages, allowances, accommodation, visa_fees,
            paid_from, note, created_by) VALUES (?,?,?,?,?,?,?,?)""",
                           (month, gross_wages, allowances, accommodation, visa_fees, paid_from, note,
                            get_user(conn)))
        pid = cur.lastrowid
        total = gross_wages + allowances + accommodation + visa_fees
        meta = dict(vat_code="OS", vat_dir="IN")
        post(conn, d, "payroll", pid, f"Payroll {month}", [
            L("6010", gross_wages + allowances, 0, "Salaries & allowances", vat_base=gross_wages + allowances, **meta),
            L("6020", accommodation, 0, "Staff accommodation", vat_base=accommodation, **meta),
            L("6030", visa_fees, 0, "Visa & labour fees", vat_base=visa_fees, **meta),
            L(paid_from, 0, total, f"Payroll {month}")])
    return pid


def month_end(month):
    y, m = map(int, month.split("-"))
    nxt = date(y + (m // 12), m % 12 + 1, 1)
    return (nxt - timedelta(days=1)).isoformat()


# ---------------------------------------------------------------- fixed assets & depreciation
def add_asset(conn, tag, description, account, cost, in_service_date, life_months, purchase_invoice_id=None):
    if not conn.execute("SELECT 1 FROM accounts WHERE code=? AND is_capital=1", (account,)).fetchone():
        raise PostingError("Choose a fixed-asset account (15xx)")
    if life_months <= 0 or cost <= 0:
        raise PostingError("Cost and useful life must be positive")
    cur = conn.execute("""INSERT INTO fixed_assets(tag, description, account, cost, in_service_date, life_months,
        purchase_invoice_id) VALUES (?,?,?,?,?,?,?)""",
                       (tag, description, account, cost, in_service_date, life_months, purchase_invoice_id))
    return cur.lastrowid


def asset_depreciation_for_month(asset, month):
    start = asset["in_service_date"][:7]
    if month < start or (asset["disposed_on"] and month > asset["disposed_on"][:7]):
        return 0
    y1, m1 = map(int, start.split("-"))
    y2, m2 = map(int, month.split("-"))
    k = (y2 - y1) * 12 + (m2 - m1)          # 0-based month index
    life, cost = asset["life_months"], asset["cost"]
    if k >= life:
        return 0
    monthly = div_round(cost, life)
    if k == life - 1:
        return cost - monthly * (life - 1)
    return monthly


def run_depreciation(conn, month):
    if conn.execute("SELECT 1 FROM depreciation_runs WHERE month=?", (month,)).fetchone():
        raise PostingError(f"Depreciation for {month} has already been run")
    lines, total = [], 0
    for a in conn.execute("SELECT * FROM fixed_assets WHERE active=1").fetchall():
        amt = asset_depreciation_for_month(a, month)
        if amt:
            total += amt
            lines.append(L("6140", amt, 0, f"{a['tag']} {a['description']}"))
    if not total:
        raise PostingError("No depreciation due for this month")
    lines.append(L("1590", 0, total, f"Accumulated depreciation {month}"))
    with tx(conn):
        cur = conn.execute("INSERT INTO depreciation_runs(month, amount, run_by, run_at) VALUES (?,?,?,?)",
                           (month, total, get_user(conn), now()))
        rid = cur.lastrowid
        je = post(conn, month_end(month), "depreciation", rid, f"Depreciation {month}", lines)
        conn.execute("UPDATE depreciation_runs SET je_id=? WHERE id=?", (je, rid))
    return rid
