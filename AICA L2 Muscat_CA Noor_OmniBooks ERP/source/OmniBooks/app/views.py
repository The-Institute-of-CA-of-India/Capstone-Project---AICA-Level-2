"""All screens. Business rules live in app/services; views only parse forms and render."""
import io
import json
import os
import sqlite3
import time
import uuid
from datetime import date, datetime, timedelta

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from . import admin_table_perm, brand, login_required
from .backup import make_backup, restore_backup
from .db import verify_audit_chain
from .export import to_pdf, to_xlsx
from .ledger import PostingError, balance, company, is_locked, period_for, setting, today
from .licence import user_limit_message
from .permissions import LEGACY
from .seed import hash_password
from .money import fmt, parse
from .services import cash as C
from .services import controls as X
from .services import purchases as P
from .services import reports as RP
from .services import sales as S
from .services import vat as V
from .services.refs import DOC_TABLE, LABELS, doc_ref

bp = Blueprint("main", __name__)
ERRORS = (PostingError, ValueError, sqlite3.IntegrityError, KeyError)


# ================================================================ helpers
def F(name, label, type="text", value=None, options=None, required=False, help=None, step=None):
    return dict(name=name, label=label, type=type, value=value, options=options or [], required=required,
                help=help, step=step)


def form_page(title, fields, submit="Save", intro=None, back=None, enctype=None):
    return render_template("form.html", title=title, fields=fields, submit=submit, intro=intro, back=back,
                           enctype=enctype)


def fv(name, default=""):
    return (request.form.get(name) or default).strip()


def fmoney(name):
    return parse(request.form.get(name))


def arg_dates(default_from=None, default_to=None):
    t = date.today()
    d_from = request.args.get("from") or default_from or t.replace(day=1).isoformat()
    d_to = request.args.get("to") or default_to or t.isoformat()
    return d_from, d_to


def accounts(types=None, capital=None):
    q = "SELECT code, name, type FROM accounts WHERE active=1"
    rows = g.conn.execute(q + " ORDER BY code").fetchall()
    out = []
    for r in rows:
        if types and r["type"] not in types:
            continue
        out.append((r["code"], f"{r['code']} {r['name']}"))
    return out


def vat_opts():
    return [(r["code"], f"{r['code']} - {r['description'][:40]}") for r in
            g.conn.execute("SELECT * FROM vat_codes WHERE active=1")]


def supplier_opts():
    return [(r["id"], r["name"] + ("" if r["vatin"] else "  (no VATIN)")) for r in
            g.conn.execute("SELECT * FROM suppliers WHERE active=1 ORDER BY name")]


def customer_opts():
    return [(r["id"], r["name"]) for r in g.conn.execute("SELECT * FROM customers WHERE active=1 ORDER BY name")]


def report_credit():
    from .brand import CREDIT
    return CREDIT if setting(g.conn, "show_developer_credit", "1") == "1" else ""


def company_line():
    c = company(g.conn)
    parts = [c["legal_name"] or ""]
    if c["trading_name"] and c["trading_name"] != c["legal_name"]:
        parts[0] += f" t/a {c['trading_name']}"
    if c["vatin"]:
        parts.append(f"VATIN {c['vatin']}")
    if c["cr_no"]:
        parts.append(f"CR {c['cr_no']}")
    return " - ".join(parts)


def logo_file():
    p = os.path.join(current_app.config["DATA_DIR"], "logo.png")
    return p if os.path.isfile(p) else None


def report_response(report, filters=None, actions=None):
    f = request.args.get("format")
    safe = "".join(ch if ch.isalnum() else "_" for ch in report["title"])[:40]
    if f == "xlsx":
        return send_file(io.BytesIO(to_xlsx(report, company_line(), report_credit(), logo_file())), download_name=f"{safe}.xlsx", as_attachment=True,
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if f == "pdf":
        return send_file(io.BytesIO(to_pdf(report, company_line(), report_credit(), logo_file())), download_name=f"{safe}.pdf", as_attachment=True,
                         mimetype="application/pdf")
    return render_template("table.html", r=report, filters=filters or [], actions=actions or [])


def date_filters(d_from, d_to):
    return [F("from", "From", "date", d_from), F("to", "To", "date", d_to)]


def save_upload(field="attachment"):
    f = request.files.get(field)
    if not f or not f.filename:
        return None
    return P.save_attachment(g.conn, current_app.config["DATA_DIR"], f.filename, f.read(), f.mimetype)


def collect_lines(fields, required="net"):
    """Read parallel arrays name[] from the form into dict rows; skip rows where `required` is blank."""
    cols = {f: request.form.getlist(f + "[]") for f in fields}
    n = max((len(v) for v in cols.values()), default=0)
    rows = []
    for i in range(n):
        row = {f: (cols[f][i].strip() if i < len(cols[f]) else "") for f in fields}
        if row.get(required):
            rows.append(row)
    return rows


# ================================================================ auth
@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user and request.method == "GET":
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        u = g.conn.execute("SELECT * FROM users WHERE username=?", (fv("username").lower(),)).fetchone()
        now_s = datetime.now().isoformat(timespec="seconds")
        if u and u["locked_until"] and u["locked_until"] > now_s:
            flash("Too many wrong attempts - this account is locked for a few minutes", "error")
        elif u and u["active"] and check_password_hash(u["password_hash"], request.form.get("password", "")):
            over = user_limit_message(g.conn, current_app.lic_status(g.conn), adding=0)
            role = g.roles.get(u["role"]) or g.roles.get(LEGACY.get(u["role"], "")) or {}
            if over and "users" not in role.get("perms", set()):
                flash(over + " Only an administrator can log in until this is resolved.", "error")
            else:
                session.clear()
                session["uid"] = u["id"]
                session["ts"] = time.time()
                g.conn.execute("UPDATE users SET last_login=?, failed_logins=0, locked_until=NULL WHERE id=?",
                               (now_s, u["id"]))
                if over:
                    flash(over, "warn")
                nxt = request.args.get("next") or ""
                return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("main.dashboard"))
        else:
            if u:
                n = (u["failed_logins"] or 0) + 1
                lock = (datetime.now() + timedelta(minutes=15)).isoformat(timespec="seconds") if n >= 5 else None
                g.conn.execute("UPDATE users SET failed_logins=?, locked_until=? WHERE id=?",
                               (0 if lock else n, lock, u["id"]))
            flash("Wrong username or password", "error")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("main.login"))


@bp.route("/password", methods=["GET", "POST"])
@login_required()
def password():
    if request.method == "POST":
        p1, p2 = request.form.get("p1", ""), request.form.get("p2", "")
        if len(p1) < 6 or p1 != p2:
            flash("Passwords must match and be at least 6 characters", "error")
        elif p1 == brand.DEFAULT_PASSWORD:
            flash("Choose a password different from the default", "error")
        elif g.user["id"] == 0:
            flash("A support session has no password", "error")
        else:
            g.conn.execute("UPDATE users SET password_hash=?, must_change=0 WHERE id=?",
                           (hash_password(p1), g.user["id"]))
            flash("Password changed", "ok")
            return redirect(url_for("main.dashboard"))
    return form_page("Change your password", [F("p1", "New password", "password", required=True),
                                              F("p2", "Repeat new password", "password", required=True)])


# ================================================================ dashboard
@bp.route("/")
@login_required()
def dashboard():
    t = today()
    conn = g.conn
    sales_today = conn.execute("""SELECT COALESCE(SUM(gross),0), COUNT(*) FROM pos_receipts WHERE date=?""",
                               (t,)).fetchone()
    man_today = conn.execute("SELECT COALESCE(SUM(gross),0) FROM daily_sales WHERE date=? AND status='POSTED'",
                             (t,)).fetchone()[0]
    m_from = date.today().replace(day=1).isoformat()
    pnl = RP.pnl_figures(conn, m_from, t)
    p = period_for(conn, t)
    vat = V.compute_return(conn, p["start_date"], min(t, p["end_date"])) if p else None
    open_periods = conn.execute("""SELECT * FROM vat_periods WHERE status='OPEN' AND end_date < ? ORDER BY start_date""",
                                (t,)).fetchall()
    exc = [e for e in X.find_exceptions(conn) if not e["reviewed"]]
    pending = conn.execute("SELECT COUNT(*) FROM approvals WHERE decision IS NULL").fetchone()[0]
    last7 = conn.execute("""SELECT date, SUM(gross) g FROM (SELECT date, gross FROM pos_receipts WHERE status='POSTED'
        UNION ALL SELECT date, gross FROM daily_sales WHERE status='POSTED'
        UNION ALL SELECT date, total FROM sales_invoices WHERE status='POSTED') WHERE date >= ? GROUP BY date ORDER BY date""",
                         ((date.today() - timedelta(days=13)).isoformat(),)).fetchall()
    y_from = date.today().replace(month=1, day=1).isoformat()
    ytd = RP.pnl_figures(conn, y_from, t)
    pos = dict(cash=balance(conn, "1100") + balance(conn, "1110"), bank=balance(conn, "1000"),
               card=balance(conn, "1150"), receivables=balance(conn, "1200"), payables=-balance(conn, "2100"),
               vat_net=-(balance(conn, "2200") + balance(conn, "1300") + balance(conn, "2210")))
    top = conn.execute("""SELECT l.item, SUM(l.amount) g, COUNT(*) n FROM pos_receipt_lines l JOIN pos_receipts r
        ON r.id=l.receipt_id WHERE r.date >= ? AND r.status='POSTED' GROUP BY l.item ORDER BY g DESC LIMIT 5""",
                       ((date.today() - timedelta(days=30)).isoformat(),)).fetchall()
    recent = conn.execute("""SELECT id, je_no, date, source_type, source_id, narrative FROM journal_entries
                             ORDER BY id DESC LIMIT 8""").fetchall()
    score = X.compliance_score(exc, pending, open_periods)
    return render_template("dashboard.html", sales_today=sales_today[0] + man_today, receipts_today=sales_today[1],
                           pnl=pnl, ytd=ytd, pos=pos, top=top, recent=recent, score=score, labels=LABELS,
                           period=p, vat=vat, open_periods=open_periods, exc_count=len(exc),
                           exc_by_code=_count_by(exc), pending=pending, warnings=X.expiry_warnings(conn),
                           last7=last7, m_from=m_from, y_from=y_from)


def _count_by(exc):
    out = {}
    for e in exc:
        out[e["code"]] = out.get(e["code"], 0) + 1
    return sorted(out.items())


# ================================================================ documents & journals
LINES = {"purchase_invoice": ("purchase_invoice_lines", "invoice_id"),
         "sales_invoice": ("sales_invoice_lines", "invoice_id"),
         "daily_sales": ("daily_sales_lines", "daily_sales_id")}


@bp.route("/doc/<dtype>/<int:did>")
@login_required()
def doc(dtype, did):
    table = DOC_TABLE.get(dtype)
    if not table:
        abort(404)
    row = g.conn.execute(f"SELECT * FROM {table} WHERE id=?", (did,)).fetchone()
    if not row:
        abort(404)
    lines = []
    if dtype in LINES:
        lt, fk = LINES[dtype]
        lines = [dict(r) for r in g.conn.execute(f"SELECT * FROM {lt} WHERE {fk}=?", (did,))]
    if dtype == "pos_day":
        lines = [dict(r) for r in g.conn.execute("""SELECT rec_no, receipt_datetime, order_type, prepared_by, gross,
            discount, net, vat FROM pos_receipts WHERE date=? AND batch_id=? ORDER BY rec_seq""",
                                                 (row["date"], row["batch_id"]))]
    jes = g.conn.execute("SELECT * FROM journal_entries WHERE source_type=? AND source_id=? ORDER BY id",
                         (dtype, did)).fetchall()
    jlines = {je["id"]: g.conn.execute("""SELECT jl.*, a.name FROM journal_lines jl JOIN accounts a
        ON a.code=jl.account WHERE je_id=?""", (je["id"],)).fetchall() for je in jes}
    hist = g.conn.execute("SELECT * FROM audit_log WHERE table_name=? AND row_id=? ORDER BY id", (table, did)).fetchall()
    att = None
    if "attachment_id" in row.keys() and row["attachment_id"]:
        att = g.conn.execute("SELECT * FROM attachments WHERE id=?", (row["attachment_id"],)).fetchone()
    voidable = dtype in P.VOIDABLE and row["status"] == "POSTED"
    ref = doc_ref(g.conn, dtype, did)
    return render_template("doc.html", dtype=dtype, label=LABELS.get(dtype, dtype), row=dict(row), lines=lines,
                           jes=jes, jlines=jlines, hist=hist, att=att, voidable=voidable, ref=ref)


@bp.route("/doc/<dtype>/<int:did>/void", methods=["POST"])
@login_required("APPROVER")
def doc_void(dtype, did):
    try:
        P.void_document(g.conn, dtype, did, fv("reason"))
        flash("Document voided and reversed in the ledger", "ok")
    except ERRORS as e:
        flash(str(e), "error")
    return redirect(url_for("main.doc", dtype=dtype, did=did))


@bp.route("/journal/<int:jid>")
@login_required()
def journal(jid):
    je = g.conn.execute("SELECT * FROM journal_entries WHERE id=?", (jid,)).fetchone()
    if not je:
        abort(404)
    if je["source_type"] in DOC_TABLE and je["source_id"]:
        return redirect(url_for("main.doc", dtype=je["source_type"], did=je["source_id"]))
    lines = g.conn.execute("""SELECT jl.*, a.name FROM journal_lines jl JOIN accounts a ON a.code=jl.account
        WHERE je_id=?""", (jid,)).fetchall()
    return render_template("doc.html", dtype=je["source_type"], label=LABELS.get(je["source_type"], ""),
                           row=dict(je), lines=[], jes=[je], jlines={je["id"]: lines}, hist=[], att=None,
                           voidable=False, ref=dict(ref=je["je_no"], party="", vatin=""))


@bp.route("/attachment/<int:aid>")
@login_required()
def attachment(aid):
    a = g.conn.execute("SELECT * FROM attachments WHERE id=?", (aid,)).fetchone()
    if not a:
        abort(404)
    folder = os.path.join(current_app.config["DATA_DIR"], "attachments")
    ext = os.path.splitext(a["original_name"] or "")[1].lower()[:8]
    return send_file(os.path.join(folder, a["sha256"] + ext), download_name=a["original_name"])


# ================================================================ purchases
@bp.route("/purchases")
@login_required()
def purchases():
    d_from, d_to = arg_dates((date.today() - timedelta(days=60)).isoformat())
    rows, links = [], {}
    for r in g.conn.execute("""SELECT p.*, s.name FROM purchase_invoices p JOIN suppliers s ON s.id=p.supplier_id
        WHERE inv_date BETWEEN ? AND ? ORDER BY inv_date DESC, p.id DESC""", (d_from, d_to)):
        links[len(rows)] = url_for("main.doc", dtype="purchase_invoice", did=r["id"])
        rows.append([r["inv_date"], r["name"], r["supplier_inv_no"], r["net"], r["vat"], r["total"], r["status"],
                     "Yes" if r["attachment_id"] else "-", r["source"]])
    rep = RP.R("Supplier invoices", f"{d_from} to {d_to}",
               [("Date", "date"), ("Supplier", "text"), ("Invoice no.", "text"), ("Net", "money"), ("VAT", "money"),
                ("Total", "money"), ("Status", "text"), ("Copy", "text"), ("Source", "text")], rows, links=links)
    return report_response(rep, date_filters(d_from, d_to), [("New supplier invoice", url_for("main.purchase_new"))])


@bp.route("/purchases/new", methods=["GET", "POST"])
@login_required()
def purchase_new():
    if request.method == "POST":
        try:
            lines = [dict(account=l["account"], description=l["description"], net=parse(l["net"]),
                          vat_code=l["vat_code"], vat=parse(l["vat"]) if l["vat"] else None)
                     for l in collect_lines(["account", "description", "net", "vat_code", "vat"])]
            att = save_upload()
            iid = P.create_purchase_invoice(g.conn, g.user["role"], int(fv("supplier_id") or 0), fv("supplier_inv_no"),
                                            fv("inv_date"), lines, fv("due_date") or None, att)
            st = g.conn.execute("SELECT status FROM purchase_invoices WHERE id=?", (iid,)).fetchone()[0]
            flash("Saved - waiting for manager approval" if st == "PENDING" else "Invoice posted", "ok")
            return redirect(url_for("main.doc", dtype="purchase_invoice", did=iid))
        except ERRORS as e:
            flash(str(e), "error")
    sups = {r["id"]: dict(account=r["default_account"], vat=r["default_vat_code"], vatin=r["vatin"] or "")
            for r in g.conn.execute("SELECT * FROM suppliers")}
    return render_template("lines_form.html", mode="purchase", title="New supplier invoice",
                           suppliers=supplier_opts(), sup_defaults=json.dumps(sups),
                           accounts=accounts(["COGS", "Expense", "Asset"]), vat=vat_opts(), today=today(),
                           form=request.form)


@bp.route("/approvals", methods=["GET", "POST"])
@login_required("APPROVER")
def approvals():
    if request.method == "POST":
        try:
            P.decide_approval(g.conn, int(fv("approval_id")), fv("decision") == "approve", fv("comment"))
            flash("Decision recorded", "ok")
        except ERRORS as e:
            flash(str(e), "error")
        return redirect(url_for("main.approvals"))
    rows = g.conn.execute("""SELECT a.*, p.inv_date, p.supplier_inv_no, p.total, s.name FROM approvals a
        JOIN purchase_invoices p ON p.id=a.doc_id JOIN suppliers s ON s.id=p.supplier_id
        WHERE a.decision IS NULL ORDER BY a.id""").fetchall()
    done = g.conn.execute("SELECT * FROM approvals WHERE decision IS NOT NULL ORDER BY id DESC LIMIT 30").fetchall()
    return render_template("approvals.html", rows=rows, done=done)


@bp.route("/payments/new", methods=["GET", "POST"])
@login_required("APPROVER")
def payment_new():
    if request.method == "POST":
        try:
            pid = P.supplier_payment(g.conn, int(fv("supplier_id")), fv("date"), fmoney("amount"), fv("method"),
                                     fv("reference"))
            flash("Payment posted", "ok")
            return redirect(url_for("main.doc", dtype="supplier_payment", did=pid))
        except ERRORS as e:
            flash(str(e), "error")
    return form_page("Pay a supplier", [
        F("supplier_id", "Supplier", "select", fv("supplier_id"), supplier_opts(), True),
        F("date", "Date", "date", fv("date") or today(), required=True),
        F("amount", "Amount (OMR)", "money", fv("amount"), required=True),
        F("method", "Paid from", "select", fv("method", "BANK"), [("BANK", "Bank"), ("CASH", "Cash (till)"),
                                                                 ("PETTY", "Petty cash")]),
        F("reference", "Reference (cheque / transfer no.)", value=fv("reference"))])


@bp.route("/petty")
@login_required()
def petty():
    d_from, d_to = arg_dates((date.today() - timedelta(days=60)).isoformat())
    rows, links = [], {}
    for r in g.conn.execute("SELECT * FROM petty_cash_vouchers WHERE date BETWEEN ? AND ? ORDER BY date DESC, id DESC",
                            (d_from, d_to)):
        links[len(rows)] = url_for("main.doc", dtype="petty_cash_voucher", did=r["id"])
        rows.append([r["date"], r["voucher_no"], r["payee"], r["description"], r["account"], r["net"], r["vat"],
                     r["approver_name"], r["status"]])
    from .ledger import balance
    rep = RP.R("Petty cash vouchers", f"{d_from} to {d_to}. Petty cash balance now: {fmt(balance(g.conn, '1110'))}",
               [("Date", "date"), ("Voucher", "text"), ("Payee", "text"), ("Description", "text"),
                ("Account", "text"), ("Net", "money"), ("VAT", "money"), ("Approved by", "text"),
                ("Status", "text")], rows, links=links)
    return report_response(rep, date_filters(d_from, d_to), [("New voucher", url_for("main.petty_new")),
                                                            ("Top up petty cash", url_for("main.petty_topup"))])


@bp.route("/petty/new", methods=["GET", "POST"])
@login_required()
def petty_new():
    if request.method == "POST":
        try:
            vid = P.petty_cash_voucher(g.conn, fv("date"), fv("payee"), fv("account"), fv("description"),
                                       fmoney("net"), fv("vat_code"), fmoney("vat") if fv("vat") else None,
                                       fv("approver_name"), fv("supplier_vatin"), save_upload(), fv("paid_from"))
            flash("Voucher posted", "ok")
            return redirect(url_for("main.doc", dtype="petty_cash_voucher", did=vid))
        except ERRORS as e:
            flash(str(e), "error")
    return form_page("Petty cash voucher", [
        F("date", "Date", "date", fv("date") or today(), required=True),
        F("payee", "Paid to", value=fv("payee"), required=True),
        F("supplier_vatin", "Payee VATIN (only if a VAT tax invoice was received)", value=fv("supplier_vatin")),
        F("account", "Expense account", "select", fv("account"), accounts(["COGS", "Expense"]), True),
        F("description", "What for", value=fv("description"), required=True),
        F("net", "Amount before VAT (OMR)", "money", fv("net"), required=True),
        F("vat_code", "VAT code", "select", fv("vat_code", "OS"), vat_opts()),
        F("vat", "VAT (OMR) - leave blank to calculate 5%", "money", fv("vat")),
        F("paid_from", "Paid from", "select", fv("paid_from", "1110"), [("1110", "Petty cash box"),
                                                                       ("1100", "Till (cash sales)")]),
        F("approver_name", "Approved by (name)", value=fv("approver_name"), required=True),
        F("attachment", "Receipt photo / PDF", "file")], enctype="multipart/form-data")


@bp.route("/petty/topup", methods=["GET", "POST"])
@login_required("APPROVER")
def petty_topup():
    if request.method == "POST":
        try:
            tid = P.petty_cash_topup(g.conn, fv("date"), fmoney("amount"), fv("from_account"), fv("note"))
            flash("Top-up posted", "ok")
            return redirect(url_for("main.doc", dtype="petty_cash_topup", did=tid))
        except ERRORS as e:
            flash(str(e), "error")
    return form_page("Top up petty cash", [
        F("date", "Date", "date", today(), required=True), F("amount", "Amount (OMR)", "money", required=True),
        F("from_account", "From", "select", "1000", [("1000", "Bank"), ("1100", "Till cash")]),
        F("note", "Note")])


@bp.route("/recurring", methods=["GET", "POST"])
@login_required("ACCOUNTANT")
def recurring():
    if request.method == "POST":
        try:
            made = P.run_recurring(g.conn, fv("month"))
            flash(f"{len(made)} recurring invoice(s) posted for {fv('month')}", "ok")
        except ERRORS as e:
            flash(str(e), "error")
        return redirect(url_for("main.recurring"))
    rows = [[r["name"], r["sname"], r["account"], r["net"], r["vat_code"], r["day_of_month"], r["start_date"],
             r["end_date"], r["last_run_month"] or "-"] for r in g.conn.execute(
        "SELECT t.*, s.name sname FROM recurring_templates t JOIN suppliers s ON s.id=t.supplier_id WHERE t.active=1")]
    rep = RP.R("Recurring entries", "Run once per month. Edit templates under Admin > Recurring templates.",
               [("Template", "text"), ("Supplier", "text"), ("Account", "text"), ("Net", "money"), ("VAT", "text"),
                ("Day", "int"), ("From", "date"), ("To", "date"), ("Last run", "text")], rows)
    return render_template("table.html", r=rep, filters=[], actions=[],
                           post_form=dict(label="Run for month", fields=[F("month", "Month", "month",
                                                                           date.today().strftime("%Y-%m"))]))


@bp.route("/payroll", methods=["GET", "POST"])
@login_required("ACCOUNTANT")
def payroll():
    if request.method == "POST":
        try:
            pid = P.payroll_journal(g.conn, fv("month"), fmoney("gross_wages"), fmoney("allowances"),
                                    fmoney("accommodation"), fmoney("visa_fees"), fv("paid_from"), fv("note"))
            flash("Payroll journal posted", "ok")
            return redirect(url_for("main.doc", dtype="payroll", did=pid))
        except ERRORS as e:
            flash(str(e), "error")
    rows, links = [], {}
    for r in g.conn.execute("SELECT * FROM payroll_journals ORDER BY month DESC"):
        links[len(rows)] = url_for("main.doc", dtype="payroll", did=r["id"])
        rows.append([r["month"], r["gross_wages"], r["allowances"], r["accommodation"], r["visa_fees"], r["status"]])
    rep = RP.R("Payroll journals", "Monthly summary only (no payslips). Out of scope for VAT.",
               [("Month", "text"), ("Wages", "money"), ("Allowances", "money"), ("Accommodation", "money"),
                ("Visa/labour fees", "money"), ("Status", "text")], rows, links=links)
    return render_template("table.html", r=rep, filters=[], actions=[], post_form=dict(label="Post payroll", fields=[
        F("month", "Month", "month", date.today().strftime("%Y-%m")), F("gross_wages", "Gross wages", "money"),
        F("allowances", "Allowances", "money"), F("accommodation", "Staff accommodation", "money"),
        F("visa_fees", "Visa & labour fees", "money"),
        F("paid_from", "Paid from", "select", "1000", [("1000", "Bank"), ("1100", "Cash"), ("2300", "Accrued (unpaid)")]),
        F("note", "Note")]))


@bp.route("/assets", methods=["GET", "POST"])
@login_required("ACCOUNTANT")
def assets():
    if request.method == "POST":
        try:
            if fv("action") == "depreciate":
                P.run_depreciation(g.conn, fv("month"))
                flash(f"Depreciation posted for {fv('month')}", "ok")
            else:
                P.add_asset(g.conn, fv("tag"), fv("description"), fv("account"), fmoney("cost"), fv("in_service_date"),
                            int(fv("life_months") or 0))
                flash("Asset added", "ok")
        except ERRORS as e:
            flash(str(e), "error")
        return redirect(url_for("main.assets"))
    rows = []
    for a in g.conn.execute("SELECT * FROM fixed_assets WHERE active=1 ORDER BY tag"):
        done = g.conn.execute("SELECT month FROM depreciation_runs").fetchall()
        acc = sum(P.asset_depreciation_for_month(a, m["month"]) for m in done)
        rows.append([a["tag"], a["description"], a["account"], a["in_service_date"], a["life_months"], a["cost"], acc,
                     a["cost"] - acc])
    runs = ", ".join(r["month"] for r in g.conn.execute("SELECT month FROM depreciation_runs ORDER BY month"))
    rep = RP.R("Fixed asset register", f"Straight-line, full month from in-service month. Runs done: {runs or 'none'}",
               [("Tag", "text"), ("Description", "text"), ("Account", "text"), ("In service", "date"),
                ("Life (months)", "int"), ("Cost", "money"), ("Accum. depn", "money"), ("NBV", "money")], rows)
    return render_template("table.html", r=rep, filters=[], actions=[], post_forms=[
        dict(label="Add asset", fields=[F("action", "", "hidden", "add"), F("tag", "Tag", required=True),
                                        F("description", "Description", required=True),
                                        F("account", "Asset account", "select", None,
                                          [(r["code"], f"{r['code']} {r['name']}") for r in
                                           g.conn.execute("SELECT * FROM accounts WHERE is_capital=1")]),
                                        F("cost", "Cost excl. VAT", "money", required=True),
                                        F("in_service_date", "In service from", "date", today()),
                                        F("life_months", "Useful life (months)", "int", "60")]),
        dict(label="Run depreciation", fields=[F("action", "", "hidden", "depreciate"),
                                               F("month", "Month", "month", date.today().strftime("%Y-%m"))])])


# ================================================================ sales
PREVIEW_DIR = "pos_previews"


@bp.route("/sales/pos-import", methods=["GET", "POST"])
@login_required()
def pos_import():
    pdir = os.path.join(current_app.config["DATA_DIR"], PREVIEW_DIR)
    os.makedirs(pdir, exist_ok=True)
    if request.method == "POST" and fv("token"):
        token = "".join(ch for ch in fv("token") if ch.isalnum())
        path = os.path.join(pdir, token + ".csv")
        try:
            with open(path, "rb") as f:
                content = f.read()
            pv = S.parse_pos_csv(g.conn, content)
            batch = S.import_pos(g.conn, pv, fv("file_name"))
            os.remove(path)
            flash(f"Imported {len(pv['receipts'])} receipts ({pv['date_from']} to {pv['date_to']}), batch {batch}",
                  "ok")
            return redirect(url_for("main.receipts", **{"from": pv["date_from"], "to": pv["date_to"]}))
        except (OSError,) + ERRORS as e:
            flash(str(e), "error")
            return redirect(url_for("main.pos_import"))
    preview = token = name = None
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename:
            flash("Choose the CSV file exported from the POS", "error")
        else:
            content = f.read()
            preview = S.parse_pos_csv(g.conn, content)
            token = uuid.uuid4().hex
            name = f.filename
            with open(os.path.join(pdir, token + ".csv"), "wb") as out:
                out.write(content)
    batches = g.conn.execute("SELECT * FROM pos_import_batches ORDER BY id DESC LIMIT 15").fetchall()
    return render_template("pos_import.html", preview=preview, token=token, name=name, batches=batches,
                           mapping=json.loads(setting(g.conn, "pos_csv_mapping", "{}")))


@bp.route("/sales/pos-mapping", methods=["POST"])
@login_required("ACCOUNTANT")
def pos_mapping():
    m = json.loads(setting(g.conn, "pos_csv_mapping", "{}"))
    for k in list(m.keys()):
        m[k] = fv("map_" + k)
    g.conn.execute("UPDATE settings SET value=? WHERE key='pos_csv_mapping'", (json.dumps(m),))
    flash("Column mapping saved", "ok")
    return redirect(url_for("main.pos_import"))


@bp.route("/sales/receipts")
@login_required()
def receipts():
    d_from, d_to = arg_dates()
    rows = [[r["date"], r["rec_no"], r["receipt_datetime"][11:], r["order_type"], r["table_no"], r["prepared_by"],
             r["pays"], r["gross"], r["net"], r["vat"]] for r in g.conn.execute("""
        SELECT r.*, (SELECT group_concat(method || ' ' || printf('%.3f', amount/1000.0), ', ')
                     FROM pos_receipt_payments WHERE receipt_id=r.id) pays
        FROM pos_receipts r WHERE date BETWEEN ? AND ? ORDER BY rec_seq""", (d_from, d_to))]
    rows.append(["", "TOTAL", "", "", "", "", "", sum(r[7] for r in rows), sum(r[8] for r in rows),
                 sum(r[9] for r in rows)])
    rep = RP.R("POS receipts", f"{d_from} to {d_to}. VAT = gross x 5/105, rounded per receipt.",
               [("Date", "date"), ("Receipt", "text"), ("Time", "text"), ("Order type", "text"), ("Table", "text"),
                ("By", "text"), ("Payment", "text"), ("Gross", "money"), ("Net", "money"), ("VAT", "money")], rows,
               {len(rows) - 1})
    return report_response(rep, date_filters(d_from, d_to), [("Import POS file", url_for("main.pos_import"))])


@bp.route("/sales/daily", methods=["GET", "POST"])
@login_required()
def daily_sales():
    if request.method == "POST":
        try:
            lines = [dict(channel=l["channel"], payment_method=l["payment_method"], revenue_account=l["account"],
                          gross=parse(l["gross"]), discount=parse(l["discount"]), refunds=parse(l["refunds"]),
                          vat_code=l["vat_code"])
                     for l in collect_lines(["channel", "payment_method", "account", "gross", "discount", "refunds",
                                             "vat_code"], "gross")]
            did = S.manual_daily_sales(g.conn, fv("date"), lines, fv("note"))
            flash("Daily sales posted", "ok")
            return redirect(url_for("main.doc", dtype="daily_sales", did=did))
        except ERRORS as e:
            flash(str(e), "error")
    return render_template("lines_form.html", mode="daily", title="Manual daily sales (from Z-report)",
                           channels=[(r["code"], r["name"]) for r in
                                     g.conn.execute("SELECT * FROM sales_channels WHERE active=1")],
                           methods=[("CASH", "Cash"), ("CARD", "Card"), ("AGGREGATOR", "Aggregator"),
                                    ("BANK", "Bank transfer")],
                           accounts=accounts(["Revenue"]), vat=vat_opts(), today=today(), form=request.form)


@bp.route("/sales/invoices")
@login_required()
def sales_invoices():
    d_from, d_to = arg_dates((date.today() - timedelta(days=90)).isoformat())
    rows, links = [], {}
    for r in g.conn.execute("""SELECT i.*, c.name, (SELECT COALESCE(SUM(total),0) FROM credit_notes n
        WHERE n.invoice_id=i.id) cn FROM sales_invoices i JOIN customers c ON c.id=i.customer_id
        WHERE i.date BETWEEN ? AND ? ORDER BY seq DESC""", (d_from, d_to)):
        links[len(rows)] = url_for("main.doc", dtype="sales_invoice", did=r["id"])
        rows.append([r["date"], r["inv_no"], r["name"], r["net"], r["vat"], r["total"], r["cn"]])
    rep = RP.R("Tax invoices (credit customers)", f"{d_from} to {d_to}",
               [("Date", "date"), ("Invoice", "text"), ("Customer", "text"), ("Net", "money"), ("VAT", "money"),
                ("Total", "money"), ("Credited", "money")], rows, links=links)
    return report_response(rep, date_filters(d_from, d_to), [("New tax invoice", url_for("main.sales_invoice_new")),
                                                            ("Receive payment", url_for("main.customer_receipt_new"))])


@bp.route("/sales/invoices/new", methods=["GET", "POST"])
@login_required()
def sales_invoice_new():
    if request.method == "POST":
        try:
            lines = [dict(description=l["description"], qty=l["qty"] or "1", unit_price=parse(l["unit_price"]),
                          discount=parse(l["discount"]), revenue_account=l["account"], vat_code=l["vat_code"])
                     for l in collect_lines(["description", "qty", "unit_price", "discount", "account", "vat_code"],
                                            "unit_price")]
            iid = S.create_sales_invoice(g.conn, int(fv("customer_id") or 0), fv("date"), lines, fv("supply_date"),
                                         fv("notes"))
            flash("Tax invoice created", "ok")
            return redirect(url_for("main.invoice_print", iid=iid))
        except ERRORS as e:
            flash(str(e), "error")
    return render_template("lines_form.html", mode="sales", title="New tax invoice", customers=customer_opts(),
                           accounts=accounts(["Revenue"]), vat=vat_opts(), today=today(), form=request.form)


@bp.route("/sales/invoices/<int:iid>/print")
@login_required()
def invoice_print(iid):
    inv = g.conn.execute("""SELECT i.*, c.name cname, c.vatin cvatin, c.address caddr FROM sales_invoices i
        JOIN customers c ON c.id=i.customer_id WHERE i.id=?""", (iid,)).fetchone()
    if not inv:
        abort(404)
    lines = g.conn.execute("SELECT * FROM sales_invoice_lines WHERE invoice_id=?", (iid,)).fetchall()
    cns = g.conn.execute("SELECT * FROM credit_notes WHERE invoice_id=?", (iid,)).fetchall()
    return render_template("invoice_print.html", inv=inv, lines=lines, cns=cns)


@bp.route("/sales/invoices/<int:iid>/credit", methods=["GET", "POST"])
@login_required("APPROVER")
def credit_note_new(iid):
    inv = g.conn.execute("SELECT * FROM sales_invoices WHERE id=?", (iid,)).fetchone()
    if request.method == "POST":
        try:
            S.create_credit_note(g.conn, iid, fv("date"), fv("reason"), fmoney("net") if fv("net") else None)
            flash("Credit note issued", "ok")
            return redirect(url_for("main.invoice_print", iid=iid))
        except ERRORS as e:
            flash(str(e), "error")
    return form_page(f"Credit note against {inv['inv_no']}", [
        F("date", "Date", "date", today(), required=True),
        F("net", "Amount to credit, before VAT (blank = full remaining amount)", "money"),
        F("reason", "Reason (mandatory)", "textarea", required=True)],
        intro="Tax invoices are never deleted or edited. Corrections are made with a credit note.")


@bp.route("/sales/receipt/new", methods=["GET", "POST"])
@login_required()
def customer_receipt_new():
    if request.method == "POST":
        try:
            rid = S.customer_receipt(g.conn, int(fv("customer_id")), fv("date"), fmoney("amount"), fv("method"),
                                     fv("reference"))
            flash("Receipt posted", "ok")
            return redirect(url_for("main.doc", dtype="customer_receipt", did=rid))
        except ERRORS as e:
            flash(str(e), "error")
    return form_page("Payment received from a credit customer", [
        F("customer_id", "Customer", "select", None, customer_opts(), True),
        F("date", "Date", "date", today()), F("amount", "Amount (OMR)", "money", required=True),
        F("method", "Received by", "select", "BANK", [("BANK", "Bank"), ("CASH", "Cash"), ("CARD", "Card")]),
        F("reference", "Reference")])


@bp.route("/sales/aggregator", methods=["GET", "POST"])
@login_required()
def aggregator():
    if request.method == "POST":
        try:
            sid = S.aggregator_statement(g.conn, fv("platform"), fv("period_from"), fv("period_to"),
                                         fv("statement_date"), fmoney("gross_sales"), fmoney("commission"),
                                         fmoney("commission_vat"), fmoney("other_fees"), fmoney("other_fees_vat"),
                                         fmoney("payout"), fv("platform_vatin"), fv("sales_in_pos") == "1",
                                         save_upload())
            flash("Statement posted", "ok")
            return redirect(url_for("main.doc", dtype="aggregator_statement", did=sid))
        except ERRORS as e:
            flash(str(e), "error")
    rows, links = [], {}
    for r in g.conn.execute("SELECT * FROM aggregator_statements ORDER BY statement_date DESC"):
        links[len(rows)] = url_for("main.doc", dtype="aggregator_statement", did=r["id"])
        rows.append([r["statement_date"], r["platform"], f"{r['period_from']}..{r['period_to']}", r["gross_sales"],
                     r["commission"] + r["other_fees"], r["commission_vat"] + r["other_fees_vat"], r["payout"],
                     "Yes" if r["sales_in_pos"] else "No", r["status"]])
    rep = RP.R("Online platform / aggregator statements", "Gross customer sales are revenue; commission is an expense.",
               [("Date", "date"), ("Platform", "text"), ("Period", "text"), ("Gross sales", "money"),
                ("Commission+fees", "money"), ("VAT on fees", "money"), ("Payout", "money"), ("Sales in POS?", "text"),
                ("Status", "text")], rows, links=links)
    return render_template("table.html", r=rep, filters=[], actions=[], post_form=dict(
        label="Enter a statement", enctype="multipart/form-data", fields=[
            F("platform", "Platform", value="Talabat"), F("period_from", "Period from", "date"),
            F("period_to", "Period to", "date"), F("statement_date", "Statement date", "date", today()),
            F("gross_sales", "Gross customer sales incl. VAT", "money"), F("commission", "Commission (excl. VAT)", "money"),
            F("commission_vat", "VAT on commission", "money"), F("other_fees", "Other fees (excl. VAT)", "money"),
            F("other_fees_vat", "VAT on other fees", "money"), F("payout", "Net payout to bank", "money"),
            F("platform_vatin", "Platform VATIN (from their tax invoice)"),
            F("sales_in_pos", "These orders are already in the POS import", "select", "0", [("0", "No"), ("1", "Yes")]),
            F("attachment", "Statement PDF", "file")]))


# ================================================================ bank & cash
@bp.route("/bank", methods=["GET", "POST"])
@login_required("ACCOUNTANT")
def bank():
    if request.method == "POST":
        f = request.files.get("file")
        try:
            if not f or not f.filename:
                raise PostingError("Choose a CSV file")
            a, s = C.import_bank_csv(g.conn, int(fv("bank_account_id") or 1), f.read(), f.filename)
            flash(f"{a} line(s) imported, {s} already present", "ok")
        except ERRORS as e:
            flash(str(e), "error")
        return redirect(url_for("main.bank"))
    show = request.args.get("show", "unmatched")
    q = "SELECT * FROM bank_statement_lines" + (" WHERE matched_je_line IS NULL" if show == "unmatched" else "")
    rows, links = [], {}
    for r in g.conn.execute(q + " ORDER BY date DESC LIMIT 500"):
        links[len(rows)] = url_for("main.bank_match", lid=r["id"])
        rows.append([r["date"], r["description"], r["amount"], "Matched" if r["matched_je_line"] else "Open"])
    from .ledger import balance
    rep = RP.R("Bank statement lines", f"Showing {show}. Ledger balance of 1000 Bank: {fmt(balance(g.conn, '1000'))}. "
                                      "Click a line to match it.",
               [("Date", "date"), ("Description", "text"), ("Amount", "money"), ("Status", "text")], rows, links=links)
    return render_template("table.html", r=rep, filters=[F("show", "Show", "select", show,
                                                           [("unmatched", "Unmatched"), ("all", "All")])],
                           actions=[], post_form=dict(label="Import bank CSV", enctype="multipart/form-data", fields=[
                               F("bank_account_id", "Bank account", "select", "1",
                                 [(r["id"], r["name"]) for r in g.conn.execute("SELECT * FROM bank_accounts")]),
                               F("file", "CSV file (Date, Description, Amount or Debit/Credit)", "file")]))


@bp.route("/bank/match/<int:lid>", methods=["GET", "POST"])
@login_required("ACCOUNTANT")
def bank_match(lid):
    if request.method == "POST":
        try:
            if fv("je_line"):
                C.match_line(g.conn, lid, int(fv("je_line")))
            else:
                C.post_from_bank_line(g.conn, lid, fv("account"), fv("vat_code") or "OS", fv("description"),
                                      fv("supplier_vatin"))
            flash("Bank line matched", "ok")
            return redirect(url_for("main.bank"))
        except ERRORS as e:
            flash(str(e), "error")
    bl, cands = C.match_candidates(g.conn, lid)
    return render_template("bank_match.html", bl=bl, cands=cands, accounts=accounts(), vat=vat_opts())


@bp.route("/cash/count", methods=["GET", "POST"])
@login_required()
def cash_count():
    d = request.values.get("date") or today()
    if request.method == "POST":
        try:
            cid, var = C.cash_count(g.conn, d, fmoney("deposited"), fmoney("cash_left"), g.user["full_name"],
                                    fv("note"))
            flash(f"Cash count saved. Variance: {fmt(var)} ({'short' if var < 0 else 'over' if var > 0 else 'nil'})",
                  "ok" if abs(var) <= int(setting(g.conn, "cash_tolerance", 1000)) else "warn")
            return redirect(url_for("main.cash_counts"))
        except ERRORS as e:
            flash(str(e), "error")
    pos_cash, payouts = C.pos_cash_for_day(g.conn, d), C.till_payouts_for_day(g.conn, d)
    return form_page(f"Daily cash count - {d}", [
        F("date", "Date", "date", d),
        F("deposited", "Cash deposited to bank (OMR)", "money", required=True),
        F("cash_left", "Cash left in till above the fixed float (OMR)", "money", "0"),
        F("note", "Note / explanation")],
        intro=f"Cash sales from POS for {d}: {fmt(pos_cash)}. Paid out of the till (vouchers): {fmt(payouts)}. "
              f"Expected to deposit / keep: {fmt(pos_cash - payouts)}. Change the date above and reload to see "
              "another day.")


@bp.route("/cash/counts")
@login_required()
def cash_counts():
    d_from, d_to = arg_dates((date.today() - timedelta(days=31)).isoformat())
    rows = [[r["date"], r["pos_cash_sales"], r["till_payouts"], r["deposited"], r["cash_counted"], r["variance"],
             r["counted_by"], r["note"]] for r in
            g.conn.execute("SELECT * FROM cash_counts WHERE date BETWEEN ? AND ? ORDER BY date DESC", (d_from, d_to))]
    rep = RP.R("Daily cash reconciliation", "Variance = cash left - (POS cash - till payouts - deposited). "
                                            "Negative = short.",
               [("Date", "date"), ("POS cash", "money"), ("Till payouts", "money"), ("Deposited", "money"),
                ("Left in till", "money"), ("Variance", "money"), ("Counted by", "text"), ("Note", "text")], rows)
    return report_response(rep, date_filters(d_from, d_to), [("Record cash count", url_for("main.cash_count"))])


@bp.route("/journal/new", methods=["GET", "POST"])
@login_required("ACCOUNTANT")
def manual_journal():
    if request.method == "POST":
        try:
            lines = [dict(account=l["account"], debit=parse(l["debit"]), credit=parse(l["credit"]),
                          description=l["description"])
                     for l in collect_lines(["account", "debit", "credit", "description"], "account")]
            jid = C.manual_journal(g.conn, fv("date"), fv("narrative"), lines)
            flash("Journal posted", "ok")
            return redirect(url_for("main.journal", jid=jid))
        except ERRORS as e:
            flash(str(e), "error")
    return render_template("lines_form.html", mode="journal", title="Manual journal (accountant only)",
                           accounts=accounts(), today=today(), form=request.form)


# ================================================================ reports
@bp.route("/reports/<name>")
@login_required("APPROVER")
def report(name):
    conn = g.conn
    if name == "pnl":
        d_from, d_to = arg_dates()
        c_from, c_to = request.args.get("cfrom"), request.args.get("cto")
        rep = RP.profit_and_loss(conn, d_from, d_to, c_from or None, c_to or None)
        return report_response(rep, date_filters(d_from, d_to) + [F("cfrom", "Compare from", "date", c_from),
                                                                  F("cto", "Compare to", "date", c_to)])
    if name == "tb":
        d_to = request.args.get("to") or today()
        return report_response(RP.trial_balance(conn, d_to), [F("to", "As at", "date", d_to)])
    if name == "bs":
        d_to = request.args.get("to") or today()
        return report_response(RP.balance_sheet(conn, d_to), [F("to", "As at", "date", d_to)])
    if name == "cashflow":
        d_from, d_to = arg_dates()
        return report_response(RP.cash_flow(conn, d_from, d_to), date_filters(d_from, d_to))
    if name == "gl":
        d_from, d_to = arg_dates()
        acct = request.args.get("account") or "1000"
        return report_response(RP.general_ledger(conn, acct, d_from, d_to),
                               [F("account", "Account", "select", acct, accounts())] + date_filters(d_from, d_to))
    if name in ("supplier_ageing", "customer_ageing"):
        d_to = request.args.get("to") or today()
        return report_response(RP.ageing(conn, name.split("_")[0], d_to), [F("to", "As at", "date", d_to)])
    if name in ("supplier_ledger", "customer_ledger"):
        kind = name.split("_")[0]
        opts = supplier_opts() if kind == "supplier" else customer_opts()
        pid = request.args.get("party") or (str(opts[0][0]) if opts else "0")
        d_to = request.args.get("to") or today()
        return report_response(RP.party_ledger(conn, kind, int(pid), d_to),
                               [F("party", kind.title(), "select", pid, opts), F("to", "To", "date", d_to)])
    if name == "sales":
        d_from, d_to = arg_dates()
        by = request.args.get("by", "day")
        return report_response(RP.sales_analysis(conn, d_from, d_to, by), date_filters(d_from, d_to) + [
            F("by", "Analyse by", "select", by, [("day", "Day"), ("channel", "Order type"), ("payment", "Payment method"),
                                                 ("weekday", "Day of week"), ("item", "Item"), ("staff", "Staff")])])
    if name == "expenses":
        d_from, d_to = arg_dates()
        by = request.args.get("by", "account")
        return report_response(RP.expense_analysis(conn, d_from, d_to, by), date_filters(d_from, d_to) + [
            F("by", "Analyse by", "select", by, [("account", "Account"), ("supplier", "Supplier / payee")])])
    if name == "vat_audit":
        d_from, d_to = arg_dates()
        return report_response(RP.vat_audit_report(conn, d_from, d_to), date_filters(d_from, d_to))
    abort(404)


@bp.route("/reports")
@login_required("APPROVER")
def reports_index():
    return render_template("reports.html")


# ================================================================ VAT
@bp.route("/vat")
@login_required("APPROVER")
def vat_periods():
    rows, links = [], {}
    for p in g.conn.execute("SELECT * FROM vat_periods ORDER BY start_date"):
        links[len(rows)] = url_for("main.vat_return", pid=p["id"])
        r = V.compute_return(g.conn, p["start_date"], p["end_date"]) if p["start_date"] <= today() else None
        rows.append([p["name"], p["start_date"], p["end_date"], p["due_date"], p["status"],
                     r["totals"]["S5_DUE"] if r else None, r["totals"]["S6_TOTAL"] if r else None,
                     r["totals"]["S7_NET"] if r else None, ("OK" if r["recon"]["ok"] else "CHECK") if r else "",
                     p["ota_reference"] or "", p["note"] or ""])
    rep = RP.R("VAT periods", "Click a period for the return working. Periods are set up under Admin > VAT periods.",
               [("Period", "text"), ("From", "date"), ("To", "date"), ("Due", "date"), ("Status", "text"),
                ("VAT due", "money"), ("Input VAT", "money"), ("Net payable", "money"), ("Ledger tie-out", "text"),
                ("OTA ref", "text"), ("Note", "text")], rows, links=links)
    return report_response(rep)


@bp.route("/vat/return/<int:pid>")
@login_required("APPROVER")
def vat_return(pid):
    p = V.period(g.conn, pid)
    r = V.compute_return(g.conn, p["start_date"], p["end_date"])
    lines = g.conn.execute("SELECT * FROM vat_return_lines ORDER BY sort").fetchall()
    if request.args.get("format"):
        rows = [[l["section"], l["box"], l["label"], r["totals"][l["key"]]] for l in lines]
        for k, lab in (("MEMO_IN_BLOCKED_VAT", "Memo: input VAT not recoverable (blocked / no valid tax invoice)"),
                       ("MEMO_IN_ZR_EX_VAL", "Memo: zero-rated / exempt purchases"),
                       ("MEMO_OUT_OS_VAL", "Memo: out-of-scope sales (e.g. before registration)")):
            rows.append(["", "", lab, r["totals"][k]])
        rep = RP.R(f"VAT return working - {p['name']}", f"{p['start_date']} to {p['end_date']}",
                   [("Section", "int"), ("Box", "text"), ("Description", "text"), ("Amount", "money")], rows,
                   notes=[f"Ledger tie-out: {'OK' if r['recon']['ok'] else 'DOES NOT RECONCILE'}",
                          "Box numbers: confirm against the live OTA return form."])
        return report_response(rep)
    return render_template("vat_return.html", p=p, r=r, lines=lines)


@bp.route("/vat/return/<int:pid>/drill/<key>")
@login_required("APPROVER")
def vat_drill(pid, key):
    p = V.period(g.conn, pid)
    r = V.compute_return(g.conn, p["start_date"], p["end_date"])
    rows, links = [], {}
    for l in r["drill"].get(key, []):
        ref = doc_ref(g.conn, l["source_type"], l["source_id"])
        links[len(rows)] = url_for("main.journal", jid=l["je_id"])
        rows.append([l["date"], l["je_no"], ref["label"], ref["ref"], ref["party"], ref["vatin"], l["account"],
                     l["vat_code"], l["vat_base"], l["vat_amount"]])
    rows.append(["", "", "", "", "", "", "", "TOTAL", sum(x[8] for x in rows), sum(x[9] for x in rows)])
    rep = RP.R(f"VAT drill-down {key} - {p['name']}", "Every transaction behind the figure",
               [("Date", "date"), ("Entry", "text"), ("Type", "text"), ("Ref", "text"), ("Party", "text"),
                ("VATIN", "text"), ("Account", "text"), ("Code", "text"), ("Net", "money"), ("VAT", "money")], rows,
               {len(rows) - 1}, links)
    return report_response(rep)


@bp.route("/vat/file/<int:pid>", methods=["POST"])
@login_required("ACCOUNTANT")
def vat_file(pid):
    try:
        V.file_period(g.conn, pid, fv("ota_reference"))
        flash("Period marked as filed and locked. Corrections now go into the current period as adjustments.", "ok")
    except ERRORS as e:
        flash(str(e), "error")
    return redirect(url_for("main.vat_return", pid=pid))


# ================================================================ controls
@bp.route("/exceptions", methods=["GET", "POST"])
@login_required("APPROVER")
def exceptions():
    if request.method == "POST":
        try:
            g.conn.execute("""INSERT INTO exception_reviews(rule_code, ref, reviewed_by, comment, reviewed_at)
                VALUES (?,?,?,?,?)""", (fv("code"), fv("ref"), g.user["username"], fv("comment"),
                                        datetime.now().strftime("%Y-%m-%d %H:%M")))
            flash("Marked as reviewed", "ok")
        except ERRORS as e:
            flash(str(e), "error")
        return redirect(url_for("main.exceptions", show=request.args.get("show", "open")))
    show = request.args.get("show", "open")
    ex = X.find_exceptions(g.conn)
    if show == "open":
        ex = [e for e in ex if not e["reviewed"]]
    return render_template("exceptions.html", ex=ex, show=show, rules=X.RULES)


@bp.route("/checklist", methods=["GET", "POST"])
@login_required("APPROVER")
def checklist():
    month = request.values.get("month") or date.today().strftime("%Y-%m")
    if request.method == "POST":
        item = fv("item")
        if item == "SIGNOFF" and "signoff" not in g.perms:
            flash("Only the accountant can sign off", "error")
        else:
            try:
                g.conn.execute("""INSERT INTO close_checklist(month, item_code, done_by, done_at, note)
                    VALUES (?,?,?,?,?)""", (month, item, g.user["username"], datetime.now().strftime("%Y-%m-%d %H:%M"),
                                            fv("note")))
            except sqlite3.IntegrityError:
                flash("Already ticked", "warn")
        return redirect(url_for("main.checklist", month=month))
    done = {r["item_code"]: r for r in g.conn.execute("SELECT * FROM close_checklist WHERE month=?", (month,))}
    m_from, m_to = month + "-01", P.month_end(month)
    hints = {
        "RECURRING": "Run" if not g.conn.execute("SELECT 1 FROM recurring_templates WHERE last_run_month>=?",
                                                 (month,)).fetchone() else "Done",
        "PAYROLL": "Done" if g.conn.execute("SELECT 1 FROM payroll_journals WHERE month=? AND status='POSTED'",
                                            (month,)).fetchone() else "Not posted",
        "DEPRECIATION": "Done" if g.conn.execute("SELECT 1 FROM depreciation_runs WHERE month=?",
                                                 (month,)).fetchone() else "Not run",
        "SALES": f"{sum(1 for e in X.find_exceptions(g.conn) if e['code'] == 'E05' and e['date'] and m_from <= e['date'] <= m_to)} day(s) missing",
        "BANK": f"{g.conn.execute('SELECT COUNT(*) FROM bank_statement_lines WHERE matched_je_line IS NULL AND date BETWEEN ? AND ?', (m_from, m_to)).fetchone()[0]} unmatched line(s)",
    }
    return render_template("checklist.html", month=month, items=X.CHECKLIST, done=done, hints=hints)


@bp.route("/audit")
@login_required("ACCOUNTANT")
def audit():
    q, args = "SELECT * FROM audit_log WHERE 1=1", []
    for k in ("table_name", "username", "action"):
        if request.args.get(k):
            q += f" AND {k}=?"
            args.append(request.args[k])
    if request.args.get("from"):
        q += " AND ts >= ?"
        args.append(request.args["from"])
    rows = g.conn.execute(q + " ORDER BY id DESC LIMIT 300", args).fetchall()
    verify = verify_audit_chain(g.conn) if request.args.get("verify") else None
    tables = [r[0] for r in g.conn.execute("SELECT DISTINCT table_name FROM audit_log ORDER BY 1")]
    return render_template("audit.html", rows=rows, verify=verify, tables=tables, args=request.args)


@bp.route("/ping")
def ping():
    """Heartbeat from open windows; the desktop launcher uses it to know when to shut down."""
    import time
    current_app.config["LAST_PING"] = time.time()
    return ("", 204)


@bp.route("/about")
@login_required()
def about():
    return render_template("about.html")


@bp.route("/compliance")
@login_required()
def compliance():
    return render_template("compliance.html")


# ================================================================ admin (generic masters)
ADMIN = {
    "suppliers": dict(title="Suppliers", key="id", fields=[
        ("name", "Name", "text"), ("vatin", "VATIN (blank = not VAT-registered)", "text"), ("phone", "Phone", "text"),
        ("default_account", "Default account", "account"), ("default_vat_code", "Default VAT code", "vat"),
        ("payment_terms_days", "Payment terms (days)", "int"), ("active", "Active", "bool")]),
    "customers": dict(title="Credit customers", key="id", fields=[
        ("name", "Name", "text"), ("vatin", "VATIN", "text"), ("address", "Address", "text"),
        ("phone", "Phone", "text"), ("credit_limit", "Credit limit (OMR)", "money"), ("active", "Active", "bool")]),
    "accounts": dict(title="Chart of accounts", key="code", fields=[
        ("code", "Code", "text"), ("name", "Name", "text"),
        ("type", "Type", ["Asset", "Liability", "Equity", "Revenue", "COGS", "Expense"]),
        ("is_capital", "Fixed-asset account", "bool"), ("active", "Active", "bool")]),
    "vat_codes": dict(title="VAT codes", key="code", nonew=True, fields=[
        ("code", "Code", "ro"), ("rate_bp", "Rate (basis points, 500=5%)", "ro"), ("description", "Description", "text"),
        ("input_recoverable", "Input recoverable", "ro"), ("active", "Active", "bool")]),
    "vat_return_lines": dict(title="VAT return box labels", key="key", nonew=True, fields=[
        ("key", "Key", "ro"), ("section", "Section", "ro"), ("box", "Box no. (from OTA form)", "text"),
        ("label", "Label", "text")]),
    "vat_periods": dict(title="VAT periods", key="id", fields=[
        ("name", "Name", "text"), ("start_date", "Start", "date"), ("end_date", "End", "date"),
        ("due_date", "Due date", "date"), ("note", "Note", "text"), ("status", "Status", "ro")]),
    "settings": dict(title="Settings", key="key", nonew=True, fields=[
        ("key", "Key", "ro"), ("value", "Value", "text"), ("description", "Description", "ro")]),
    "pos_item_map": dict(title="POS item mapping", key="pos_item_name", fields=[
        ("pos_item_name", "POS item name (exact)", "text"), ("revenue_account", "Revenue account", "revaccount"),
        ("vat_code", "VAT code", "vat")]),
    "recurring_templates": dict(title="Recurring templates", key="id", fields=[
        ("name", "Name", "text"), ("supplier_id", "Supplier", "supplier"), ("account", "Account", "account"),
        ("description", "Description", "text"), ("net", "Amount excl. VAT", "money"), ("vat_code", "VAT code", "vat"),
        ("day_of_month", "Day of month", "int"), ("start_date", "From", "date"), ("end_date", "To", "date"),
        ("active", "Active", "bool")]),
    "users": dict(title="Users", key="id", fields=[
        ("username", "Username", "text"), ("full_name", "Full name", "text"), ("email", "E-mail", "text"),
        ("role", "Role", "role"), ("active", "Active", "bool"), ("last_login", "Last login", "ro")]),
    "sales_channels": dict(title="Sales channels", key="code", fields=[
        ("code", "Code", "text"), ("name", "Name", "text"), ("active", "Active", "bool")]),
    "bank_accounts": dict(title="Bank accounts", key="id", fields=[
        ("name", "Name", "text"), ("bank", "Bank", "text"), ("account_no_masked", "Account no. (last 4)", "text"),
        ("gl_account", "Ledger account", "account")]),
    "company": dict(title="Company details", key="id", nonew=True, fields=[
        ("legal_name", "Legal name", "text"), ("trading_name", "Trading name", "text"), ("cr_no", "CR no.", "text"),
        ("tin", "TIN", "text"), ("vatin", "VATIN", "text"), ("vat_effective_date", "VAT effective date", "date"),
        ("vat_cert_no", "VAT certificate no.", "text"), ("vat_cert_expiry", "VAT certificate valid to", "date"),
        ("licence_no", "Municipality licence", "text"), ("licence_expiry", "Licence expiry", "date"),
        ("lease_no", "Lease contract", "text"), ("lease_expiry", "Lease expiry", "date"),
        ("address", "Address", "text"), ("phone", "Phone", "text")]),
}


def _admin_field(t, col, label, kind, value):
    if kind == "role":
        return F(col, label, "select", value, [(c, r["name"]) for c, r in g.roles.items() if c not in LEGACY], True,
                 help="Roles and their permissions are managed under Admin > Roles")
    if kind == "account":
        return F(col, label, "select", value, accounts())
    if kind == "revaccount":
        return F(col, label, "select", value, accounts(["Revenue"]))
    if kind == "vat":
        return F(col, label, "select", value, vat_opts())
    if kind == "supplier":
        return F(col, label, "select", value, supplier_opts())
    if kind == "bool":
        return F(col, label, "select", str(value if value is not None else 1), [("1", "Yes"), ("0", "No")])
    if isinstance(kind, list):
        return F(col, label, "select", value, [(k, k) for k in kind])
    if kind == "money":
        return F(col, label, "money", fmt(value) if value is not None else "")
    if kind == "ro":
        return F(col, label, "readonly", value)
    return F(col, label, {"int": "int", "date": "date"}.get(kind, "text"), value)


@bp.route("/admin")
@login_required(perm="masters")
def admin_index():
    return render_template("admin.html", tables=ADMIN)


@bp.route("/admin/<t>")
@login_required(perm="masters")
def admin_list(t):
    cfg = ADMIN.get(t) or abort(404)
    admin_table_perm(t)
    rows, links = [], {}
    for r in g.conn.execute(f"SELECT * FROM {t}"):
        links[len(rows)] = url_for("main.admin_edit", t=t, key=r[cfg["key"]])
        rows.append([fmt(r[c]) if k == "money" else r[c] for c, _, k in cfg["fields"]])
    rep = RP.R(cfg["title"], "Click a row to edit. Records are deactivated, not deleted.",
               [(lab, "text") for _, lab, _ in cfg["fields"]], rows, links=links)
    acts = [] if cfg.get("nonew") else [("Add new", url_for("main.admin_edit", t=t, key="new"))]
    return report_response(rep, actions=acts)


@bp.route("/admin/<t>/<key>", methods=["GET", "POST"])
@login_required(perm="masters")
def admin_edit(t, key):
    cfg = ADMIN.get(t) or abort(404)
    admin_table_perm(t)
    row = None if key == "new" else g.conn.execute(f"SELECT * FROM {t} WHERE {cfg['key']}=?", (key,)).fetchone()
    if key != "new" and not row:
        abort(404)
    if t == "vat_periods" and row and row["status"] == "FILED":
        flash("A filed period cannot be changed", "error")
        return redirect(url_for("main.admin_list", t=t))
    if request.method == "POST":
        vals = {}
        for col, lab, kind in cfg["fields"]:
            if kind == "ro":
                continue
            v = request.form.get(col, "")
            vals[col] = parse(v) if kind == "money" else (int(v) if kind in ("int", "bool") and v != "" else (v.strip() or None))
        try:
            if t == "pos_item_map" and key != "new":
                g.conn.execute("DELETE FROM pos_item_map WHERE pos_item_name=?", (key,))
                key = "new"
            if t == "users":
                vals["username"] = (vals.get("username") or "").lower()
                if not vals["username"].isalnum():
                    raise ValueError("Username: letters and numbers only")
                becoming_active = int(vals.get("active") or 0) == 1
                was_active = bool(row and row["active"])
                if becoming_active and (key == "new" or not was_active):
                    msg = user_limit_message(g.conn, current_app.lic_status(g.conn), adding=1)
                    if msg:
                        raise ValueError(msg)
                if row and not becoming_active and row["id"] == g.user["id"]:
                    raise ValueError("You cannot deactivate your own account")
                if row and row["role"] == "ADMIN" and (not becoming_active or vals.get("role") != "ADMIN") and \
                        g.conn.execute("SELECT COUNT(*) FROM users WHERE role='ADMIN' AND active=1").fetchone()[0] <= 1:
                    raise ValueError("At least one active Administrator must remain")
            if key == "new":
                if t == "users":
                    vals["password_hash"] = hash_password(brand.DEFAULT_PASSWORD)
                cols = ", ".join(vals)
                g.conn.execute(f"INSERT INTO {t}({cols}) VALUES ({', '.join('?' * len(vals))})", list(vals.values()))
                flash("Added" + (f" - initial password is {brand.DEFAULT_PASSWORD} (must be changed at first login)"
                                 if t == "users" else ""), "ok")
            else:
                sets = ", ".join(f"{c}=?" for c in vals)
                g.conn.execute(f"UPDATE {t} SET {sets} WHERE {cfg['key']}=?", list(vals.values()) + [key])
                flash("Saved", "ok")
            return redirect(url_for("main.admin_list", t=t))
        except ERRORS as e:
            flash(str(e), "error")
    fields = [_admin_field(t, c, lab, k, (request.form.get(c) if request.method == "POST" else (row[c] if row else None)))
              for c, lab, k in cfg["fields"]]
    extra = None
    if t == "users" and row:
        extra = url_for("main.admin_reset_pw", uid=row["id"])
    if t == "pos_item_map" and key == "new" and request.args.get("item"):
        fields[0]["value"] = request.args["item"]
    return render_template("form.html", title=f"{cfg['title']} - {'new' if key == 'new' else key}", fields=fields,
                           submit="Save", back=url_for("main.admin_list", t=t), reset_pw=extra)


@bp.route("/admin/users/<int:uid>/reset", methods=["POST"])
@login_required(perm="users")
def admin_reset_pw(uid):
    g.conn.execute("UPDATE users SET password_hash=?, must_change=1, failed_logins=0, locked_until=NULL WHERE id=?",
                   (hash_password(brand.DEFAULT_PASSWORD), uid))
    flash(f"Password reset to {brand.DEFAULT_PASSWORD} - the user must change it at next login", "ok")
    return redirect(url_for("main.admin_list", t="users"))


# ================================================================ backup / restore
@bp.route("/backup", methods=["GET", "POST"])
@login_required(perm="backup")
def backup():
    bdir = current_app.config["BACKUP_DIR"]
    os.makedirs(bdir, exist_ok=True)
    if request.method == "POST" and fv("action") == "backup":
        dest = make_backup(current_app.config["DB_PATH"], current_app.config["DATA_DIR"], bdir,
                           setting(g.conn, "backup_copy_dir") or None)
        flash(f"Backup created: {os.path.basename(dest)}", "ok")
        return redirect(url_for("main.backup"))
    if request.method == "POST" and fv("action") == "download":
        name = os.path.basename(fv("file"))
        path = os.path.join(bdir, name)
        if not (name.endswith(".zip") and os.path.exists(path)):
            abort(404)
        return send_file(path, download_name=name, as_attachment=True)
    if request.method == "POST" and fv("action") == "restore":
        name = os.path.basename(fv("file"))
        path = os.path.join(bdir, name)
        up = request.files.get("upload")
        if up and up.filename:
            path = os.path.join(bdir, "uploaded_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".zip")
            up.save(path)
            name = os.path.basename(path)
        if not (name.endswith(".zip") and os.path.exists(path)):
            flash("Backup not found", "error")
            return redirect(url_for("main.backup"))
        g.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        g.conn.close()
        g.pop("conn")
        try:
            restore_backup(path, current_app.config["DB_PATH"], current_app.config["DATA_DIR"], bdir)
        except ValueError as e:
            flash(str(e), "error")
            return redirect(url_for("main.backup"))
        current_app.config["LIC_CACHE"] = None
        session.clear()
        flash(f"Restored from {name}. Please log in again.", "ok")
        return redirect(url_for("main.login"))
    files = []
    for f in sorted((f for f in os.listdir(bdir) if f.endswith(".zip")), reverse=True):
        st = os.stat(os.path.join(bdir, f))
        files.append(dict(name=f, size=st.st_size, when=datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M")))
    return render_template("backup.html", files=files, bdir=bdir, copy_dir=setting(g.conn, "backup_copy_dir") or "",
                           auto=setting(g.conn, "auto_backup", "1") == "1")
