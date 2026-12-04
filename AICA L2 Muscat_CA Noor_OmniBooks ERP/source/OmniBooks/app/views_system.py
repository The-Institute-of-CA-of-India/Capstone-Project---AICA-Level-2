"""System screens: setup wizard, licence & subscription, vendor support access, admin password recovery,
roles & permissions, quick search, accountant pack, health check."""
import io
import json
import os
import secrets
import socket
import zipfile
from datetime import date, datetime, timedelta

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file,
                   session, url_for)

from . import brand, licence, login_required, require_perm
from .export import to_xlsx
from .ledger import company, setting, today
from .money import fmt
from .permissions import BUILTIN_ROLES, PERMS
from .seed import PRESETS, apply_setup, hash_password
from .services import reports as RP

bp = Blueprint("sys", __name__)


def _field(name, label, type="text", value=None, options=None, required=False, help=None):
    return dict(name=name, label=label, type=type, value=value, options=options or [], required=required, help=help)


def _save_logo(file):
    if not file or not file.filename:
        return False
    try:
        from PIL import Image
        img = Image.open(file.stream)
        img.thumbnail((600, 600))
        img.convert("RGBA").save(os.path.join(current_app.config["DATA_DIR"], "logo.png"), "PNG")
        return True
    except Exception:
        return False


# ================================================================ setup wizard
@bp.route("/setup", methods=["GET", "POST"])
@login_required(perm="settings")
def setup():
    co = company(g.conn)
    if request.method == "POST":
        f = request.form
        vals = {k: (f.get(k) or "").strip() for k in ("legal_name", "trading_name", "cr_no", "tin", "vatin",
                                                        "vat_cert_no", "vat_cert_expiry", "licence_no", "licence_expiry",
                                                        "lease_no", "lease_expiry", "address", "phone")}
        if not vals["legal_name"]:
            flash("The legal name is required", "error")
        else:
            fy = f.get("fy_end") or "12-31"
            vals["fy_end"] = fy
            vat_eff = (f.get("vat_effective_date") or "").strip() or None
            if f.get("vat_registered") != "1":
                vat_eff, vals["vatin"] = None, ""
            start = (f.get("period_start") or "").strip() or vat_eff
            try:
                apply_setup(g.conn, vals, f.get("business_type") or "GENERAL", vat_eff, start or None,
                            f.get("vat_cycle") or "QUARTERLY")
                if f.get("remove_logo") == "1":
                    p = os.path.join(current_app.config["DATA_DIR"], "logo.png")
                    if os.path.exists(p):
                        os.remove(p)
                _save_logo(request.files.get("logo"))
                flash("Company setup saved. Welcome to " + brand.PRODUCT + "!", "ok")
                return redirect(url_for("main.dashboard"))
            except Exception as e:                      # noqa: BLE001 - shown to the user
                flash(str(e), "error")
    presets = [(k, v["label"]) for k, v in PRESETS.items()]
    return render_template("setup.html", co=co, presets=presets, business_type=setting(g.conn, "business_type", "GENERAL"),
                           first=not g.setup_done)


@bp.route("/company-logo")
def company_logo():
    p = os.path.join(current_app.config["DATA_DIR"], "logo.png")
    if not os.path.isfile(p):
        abort(404)
    return send_file(p, mimetype="image/png", max_age=0)


@bp.route("/company-logo", methods=["POST"])
@login_required(perm="settings")
def company_logo_upload():
    flash("Logo updated" if _save_logo(request.files.get("logo")) else "Choose a PNG or JPG file", "ok")
    return redirect(request.referrer or url_for("sys.setup"))


# ================================================================ licence
@bp.route("/licence", endpoint="licence")
@login_required()
def licence_page():
    st = licence.status(g.conn, testing=current_app.config["TESTING"])
    current_app.config["LIC_CACHE"] = None
    users = g.conn.execute("SELECT username, full_name, role, active FROM users ORDER BY active DESC, username").fetchall()
    return render_template("licence.html", st=st, users=users, lan_url=_lan_url())



@bp.route("/licence/apply", methods=["POST"])
@login_required(perm="licence")
def licence_apply():
    text = request.form.get("key", "")
    f = request.files.get("file")
    if f and f.filename:
        text = f.read().decode("utf-8", errors="replace")
    try:
        data = licence.apply_key(g.conn, text, testing=current_app.config["TESTING"])
        current_app.config["LIC_CACHE"] = None
        flash(f"Licence activated for {data.get('c', '')}: {data.get('u')} user(s) until {data.get('exp')}.", "ok")
    except licence.LicenceError as e:
        flash(str(e), "error")
    return redirect(url_for("sys.licence"))


@bp.route("/licence/remove", methods=["POST"])
@login_required(perm="licence")
def licence_remove():
    licence.remove_key(g.conn)
    current_app.config["LIC_CACHE"] = None
    flash("Licence key removed", "ok")
    return redirect(url_for("sys.licence"))


# ================================================================ vendor support access
@bp.route("/support", methods=["GET", "POST"])
@login_required(perm="support")
def support():
    if request.method == "POST":
        if request.form.get("action") == "enable":
            code = licence.new_challenge(g.conn, "support")
            flash(f"Support request code generated: {code}. Send it with your Installation ID to {brand.EMAIL}.", "ok")
        else:
            licence.clear_challenge(g.conn, "support")
            session.pop("support", None)
            flash("Support access revoked", "ok")
        return redirect(url_for("sys.support"))
    ch = licence.current_challenge(g.conn, "support")
    return render_template("support.html", ch=ch, install_id=licence.install_id())



@bp.route("/support-login", methods=["GET", "POST"])
def support_login():
    """Vendor enters the signed support token (customer must have generated a request code first)."""
    if request.method == "POST":
        try:
            data = licence.verify_signed_request(g.conn, request.form.get("token", ""), "support",
                                                 testing=current_app.config["TESTING"])
            hours = min(int(data.get("h") or 24), 72)
            session.clear()
            session["support"] = dict(exp=(datetime.now() + timedelta(hours=hours)).isoformat(), id=data.get("id", ""),
                                      who=data.get("who", brand.DEVELOPER))
            licence.clear_challenge(g.conn, "support")       # one-time: the code cannot be reused
            g.conn.execute("UPDATE settings SET value=? WHERE key='support_challenge'", ("",))
            flash(f"Support session started for {hours} hours. Every action is recorded in the audit log.", "ok")
            return redirect(url_for("main.dashboard"))
        except licence.LicenceError as e:
            flash(str(e), "error")
    ch = licence.current_challenge(g.conn, "support")
    return render_template("token_form.html", title="Vendor support access",
                           intro="For the software vendor only. The customer's administrator generates a request code "
                                 "under Admin > Support access; the vendor signs it and enters the token here.",
                           pending=ch.get("code"), install_id=licence.install_id(), action=url_for("sys.support_login"))


# ================================================================ admin password recovery
@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    """Locked-out administrator: show a request code, accept the vendor's signed reset token."""
    if request.method == "POST" and request.form.get("action") == "new":
        code = licence.new_challenge(g.conn, "reset")
        flash(f"Reset request code: {code}. Send it with your Installation ID to {brand.EMAIL}.", "ok")
        return redirect(url_for("sys.forgot"))
    if request.method == "POST":
        try:
            data = licence.verify_signed_request(g.conn, request.form.get("token", ""), "reset",
                                                 testing=current_app.config["TESTING"])
            uname = (data.get("user") or "admin").lower()
            u = g.conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
            if not u:
                raise licence.LicenceError(f"User '{uname}' does not exist on this installation")
            temp = "Temp-" + secrets.token_hex(3)
            g.conn.execute("UPDATE users SET password_hash=?, must_change=1, active=1, failed_logins=0, locked_until=NULL "
                           "WHERE id=?", (hash_password(temp), u["id"]))
            licence.clear_challenge(g.conn, "reset")
            return render_template("token_form.html", title="Password reset", done=True, username=uname, temp=temp)
        except licence.LicenceError as e:
            flash(str(e), "error")
    ch = licence.current_challenge(g.conn, "reset")
    return render_template("token_form.html", title="Forgotten administrator password",
                           intro="Any user's password can be reset by an administrator under Admin > Users. If no "
                                 "administrator can log in, generate a request code here and send it to the vendor "
                                 "with your Installation ID. You will receive a one-time reset token.",
                           pending=ch.get("code"), install_id=licence.install_id(), action=url_for("sys.forgot"),
                           allow_new=True)


# ================================================================ roles & permissions
@bp.route("/admin/roles")
@login_required(perm="users")
def roles():
    rows = g.conn.execute("SELECT r.*, (SELECT COUNT(*) FROM users u WHERE u.role=r.code AND u.active=1) n "
                          "FROM roles r ORDER BY rank DESC, code").fetchall()
    return render_template("roles.html", rows=rows, PERMS=PERMS)


@bp.route("/admin/roles/<code>", methods=["GET", "POST"])
@login_required(perm="users")
def role_edit(code):
    row = None if code == "new" else g.conn.execute("SELECT * FROM roles WHERE code=?", (code,)).fetchone()
    if code != "new" and not row:
        abort(404)
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        desc = (request.form.get("description") or "").strip()
        perms = [p for p in PERMS if request.form.get("p_" + p)]
        rank = int(request.form.get("rank") or 1)
        active = 1 if request.form.get("active", "1") == "1" else 0
        try:
            if code == "ADMIN":
                raise ValueError("The Administrator role cannot be changed")
            if not name:
                raise ValueError("Give the role a name")
            if code == "new":
                newcode = "".join(ch for ch in (request.form.get("code") or "").upper() if ch.isalnum() or ch == "_")
                if not newcode:
                    raise ValueError("Give the role a code (letters, numbers, underscore)")
                g.conn.execute("INSERT INTO roles(code, name, description, perms, rank, is_system, active) VALUES (?,?,?,?,?,0,1)",
                               (newcode, name, desc, json.dumps(perms), rank))
            else:
                if row["is_system"] and not active:
                    raise ValueError("Built-in roles cannot be deactivated")
                g.conn.execute("UPDATE roles SET name=?, description=?, perms=?, rank=?, active=? WHERE code=?",
                               (name, desc, json.dumps(perms), rank, active, code))
            flash("Role saved", "ok")
            return redirect(url_for("sys.roles"))
        except Exception as e:                           # noqa: BLE001
            flash(str(e), "error")
    cur = set(json.loads(row["perms"])) if row else set()
    groups = {}
    for k, (grp, label) in PERMS.items():
        groups.setdefault(grp, []).append((k, label))
    return render_template("role_form.html", row=row, code=code, groups=groups, cur=cur)


# ================================================================ quick search
@bp.route("/search")
@login_required()
def search():
    q = (request.args.get("q") or "").strip()
    out = []
    if len(q) >= 2:
        like = f"%{q}%"
        c = g.conn
        if "purchases" in g.perms or "reports" in g.perms:
            for r in c.execute("""SELECT p.id, p.inv_date, p.supplier_inv_no, p.total, s.name FROM purchase_invoices p
                                  JOIN suppliers s ON s.id=p.supplier_id WHERE p.supplier_inv_no LIKE ? OR s.name LIKE ?
                                  ORDER BY p.inv_date DESC LIMIT 20""", (like, like)):
                out.append(("Supplier invoice", f"{r['name']} - {r['supplier_inv_no']}", r["inv_date"], r["total"],
                            url_for("main.doc", dtype="purchase_invoice", did=r["id"])))
        if "sales" in g.perms or "reports" in g.perms:
            for r in c.execute("""SELECT i.id, i.date, i.inv_no, i.total, cu.name FROM sales_invoices i
                                  JOIN customers cu ON cu.id=i.customer_id WHERE i.inv_no LIKE ? OR cu.name LIKE ?
                                  ORDER BY i.date DESC LIMIT 20""", (like, like)):
                out.append(("Tax invoice", f"{r['inv_no']} - {r['name']}", r["date"], r["total"],
                            url_for("main.doc", dtype="sales_invoice", did=r["id"])))
            for r in c.execute("SELECT * FROM pos_receipts WHERE rec_no LIKE ? ORDER BY date DESC LIMIT 20", (like,)):
                out.append(("POS receipt", f"{r['rec_no']} {r['order_type'] or ''}", r["date"], r["gross"],
                            url_for("main.receipts", **{"from": r["date"], "to": r["date"]})))
        if "masters" in g.perms:
            for r in c.execute("SELECT * FROM suppliers WHERE name LIKE ? OR vatin LIKE ? LIMIT 20", (like, like)):
                out.append(("Supplier", r["name"], r["vatin"] or "", None, url_for("main.admin_edit", t="suppliers", key=r["id"])))
            for r in c.execute("SELECT * FROM customers WHERE name LIKE ? OR vatin LIKE ? LIMIT 20", (like, like)):
                out.append(("Customer", r["name"], r["vatin"] or "", None, url_for("main.admin_edit", t="customers", key=r["id"])))
        for r in c.execute("SELECT * FROM accounts WHERE code LIKE ? OR name LIKE ? LIMIT 20", (like, like)):
            out.append(("Account", f"{r['code']} {r['name']}", r["type"], None,
                        url_for("main.report", name="gl", account=r["code"])))
        for r in c.execute("SELECT * FROM journal_entries WHERE je_no LIKE ? OR narrative LIKE ? ORDER BY id DESC LIMIT 20",
                           (like, like)):
            out.append(("Journal", f"{r['je_no']} {r['narrative'] or ''}", r["date"], None, url_for("main.journal", jid=r["id"])))
    return render_template("search.html", q=q, results=out)


# ================================================================ accountant pack
@bp.route("/reports/pack")
@login_required(perm="reports")
def report_pack():
    """One zip with the trial balance, P&L, balance sheet, cash flow, general ledger, ageing and VAT audit file."""
    t = date.today()
    d_from = request.args.get("from") or t.replace(month=1, day=1).isoformat()
    d_to = request.args.get("to") or today()
    co = company(g.conn)
    line = f"{co['legal_name']}" + (f" t/a {co['trading_name']}" if co["trading_name"] else "") + \
           (f" - VATIN {co['vatin']}" if co["vatin"] else "")
    credit = brand.CREDIT if setting(g.conn, "show_developer_credit", "1") == "1" else ""
    logo = os.path.join(current_app.config["DATA_DIR"], "logo.png")
    logo = logo if os.path.isfile(logo) else None
    reps = [("01_Trial_balance", RP.trial_balance(g.conn, d_to)),
            ("02_Profit_and_loss", RP.profit_and_loss(g.conn, d_from, d_to)),
            ("03_Balance_sheet", RP.balance_sheet(g.conn, d_to)),
            ("04_Cash_flow", RP.cash_flow(g.conn, d_from, d_to)),
            ("05_General_ledger", RP.general_ledger_all(g.conn, d_from, d_to)),
            ("06_Supplier_ageing", RP.ageing(g.conn, "supplier", d_to)),
            ("07_Customer_ageing", RP.ageing(g.conn, "customer", d_to)),
            ("08_VAT_audit_file", RP.vat_audit_report(g.conn, d_from, d_to)),
            ("09_Expense_analysis", RP.expense_analysis(g.conn, d_from, d_to))]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, rep in reps:
            z.writestr(f"{name}.xlsx", to_xlsx(rep, line, credit, logo))
        z.writestr("README.txt", f"{brand.PRODUCT} accountant pack\n{line}\nPeriod {d_from} to {d_to}\n"
                                 f"Exported {datetime.now():%d/%m/%Y %H:%M}\n")
    buf.seek(0)
    return send_file(buf, download_name=f"Accountant_pack_{d_from}_{d_to}.zip", as_attachment=True,
                     mimetype="application/zip")


# ================================================================ misc
def _lan_url():
    if setting(g.conn, "lan_mode", "0") != "1":
        return None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        ip = socket.gethostbyname(socket.gethostname())
    return f"http://{ip}:{request.host.split(':')[-1] if ':' in request.host else 80}/"


@bp.route("/health")
def health():
    return jsonify(product=brand.PRODUCT, version=brand.VERSION, ok=True)
