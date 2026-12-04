"""OmniBooks - bookkeeping, VAT and P&L for small businesses. Flask application factory."""
import os
import secrets
import time
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

from . import brand, licence
from .db import connect, init_db, set_user
from .money import fmt
from .permissions import ADMIN_TABLE_PERMS, ENDPOINT_PERMS, LEGACY, Rank, load_roles

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = brand.APP_ID.upper()                 # OMNI_DATA / OMNI_DB environment variables
LEGACY_RANK = {"ENTRY": 1, "APPROVER": 2, "ACCOUNTANT": 3, "ADMIN": 4, "CASHIER": 1, "MANAGER": 2, "VIEWER": 0}

# Screens that stay reachable when the licence is blocked (so the customer can enter a key or take a backup)
OPEN_WHEN_BLOCKED = {"static", "login", "logout", "ping", "licence", "licence_apply", "licence_remove", "backup",
                     "about", "password", "forgot", "support_login", "company_logo", "health"}
OPEN_BEFORE_SETUP = OPEN_WHEN_BLOCKED | {"setup", "company_logo_upload", "support", "support_toggle"}


def _ep(endpoint):
    return (endpoint or "").split(".")[-1]


def create_app(db_path=None, data_dir=None, testing=False):
    data_dir = data_dir or os.environ.get(f"{ENV}_DATA") or os.path.join(ROOT, "data")
    os.makedirs(data_dir, exist_ok=True)
    db_path = db_path or os.environ.get(f"{ENV}_DB") or os.path.join(data_dir, "books.db")
    app = Flask(__name__)
    key_file = os.path.join(data_dir, "secret.key")
    if not os.path.exists(key_file):
        with open(key_file, "w") as f:
            f.write(secrets.token_hex(32))
    app.secret_key = open(key_file).read().strip()
    import json as _json
    app.jinja_env.filters["fromjson"] = _json.loads
    app.config.update(DB_PATH=db_path, DATA_DIR=data_dir, TESTING=testing, MAX_CONTENT_LENGTH=20 * 1024 * 1024,
                      BACKUP_DIR=os.path.join(os.path.dirname(data_dir), "backups"), LIC_CACHE=None,
                      SESSION_COOKIE_SAMESITE="Lax")
    c = connect(db_path)
    init_db(c)
    c.close()

    def lic_status(conn):
        """Licence status, recomputed at most once a minute."""
        cached = app.config.get("LIC_CACHE")
        if cached and time.time() - cached[0] < 60 and not testing:
            return cached[1]
        st = licence.status(conn, testing=testing)
        app.config["LIC_CACHE"] = (time.time(), st)
        return st

    app.lic_status = lic_status

    @app.before_request
    def open_db():
        g.conn = connect(app.config["DB_PATH"])
        g.user = None
        g.perms = set()
        g.roles = load_roles(g.conn)
        g.support = False
        ep = _ep(request.endpoint)
        # --- session: inactivity timeout
        try:
            minutes = int(g.conn.execute("SELECT value FROM settings WHERE key='session_minutes'").fetchone()[0])
        except Exception:
            minutes = 480
        last = session.get("ts")
        if last and ep not in ("static", "ping") and time.time() - last > minutes * 60:
            session.clear()
            flash("You were logged out after a period of inactivity.", "warn")
        if ep not in ("static", "ping"):
            session["ts"] = time.time()
        # --- who is logged in
        sup = session.get("support")
        if sup and datetime.fromisoformat(sup["exp"]) > datetime.now():
            g.user = dict(id=0, username="support", full_name=f"Vendor support ({sup.get('who', brand.DEVELOPER)})",
                          role="ADMIN", must_change=0, active=1)
            g.support = True
            set_user(g.conn, f"support:{sup.get('id', '')}")
        elif sup:
            session.pop("support", None)
        elif session.get("uid"):
            u = g.conn.execute("SELECT * FROM users WHERE id=? AND active=1", (session["uid"],)).fetchone()
            if u:
                g.user = u
                set_user(g.conn, u["username"])
        if g.user:
            role = g.roles.get(g.user["role"]) or g.roles.get(LEGACY.get(g.user["role"], ""))
            g.perms = set(role["perms"]) if role else set()
        # --- licence gate
        g.lic = lic_status(g.conn)
        if g.lic["blocked"] and ep not in OPEN_WHEN_BLOCKED and request.endpoint:
            if ep != "licence":
                flash(g.lic["message"], "error")
            return redirect(url_for("sys.licence"))
        # --- first-run setup gate
        g.setup_done = (g.conn.execute("SELECT value FROM settings WHERE key='setup_done'").fetchone() or ["1"])[0] == "1"
        if g.user and not g.setup_done and ep not in OPEN_BEFORE_SETUP and request.endpoint:
            if "settings" in g.perms:
                return redirect(url_for("sys.setup"))
            flash("The company setup has not been completed yet. Please ask the administrator to finish it.", "warn")
        # --- module permission
        need = ENDPOINT_PERMS.get(ep)
        if need and g.user and need not in g.perms:
            abort(403)

    @app.teardown_request
    def close_db(exc):
        c = g.pop("conn", None)
        if c is not None:
            c.close()

    @app.context_processor
    def inject():
        conn = getattr(g, "conn", None)
        co = conn.execute("SELECT * FROM company WHERE id=1").fetchone() if conn else None
        ca_logo = next((f for f in ("ca_logo.png", "ca_logo.jpg", "ca_logo.svg")
                        if os.path.exists(os.path.join(app.static_folder, f))), None)
        rank = Rank({code: r["rank"] for code, r in getattr(g, "roles", {}).items()})
        rank.update({k: v for k, v in LEGACY_RANK.items() if k not in rank})
        has_logo = os.path.isfile(os.path.join(app.config["DATA_DIR"], "logo.png"))
        return dict(fmt=fmt, user=getattr(g, "user", None), company=co, rank=rank, version=brand.VERSION, brand=brand,
                    ca_logo=ca_logo, lic=getattr(g, "lic", None), has=lambda p: p in getattr(g, "perms", set()),
                    perms=getattr(g, "perms", set()), roles=getattr(g, "roles", {}),
                    company_logo=(url_for("sys.company_logo") if has_logo else url_for("static", filename="product_logo.png")),
                    has_company_logo=has_logo, is_support=getattr(g, "support", False),
                    setup_done=getattr(g, "setup_done", True), now=datetime.now())

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403, title="No access",
                               text="Your role does not include this screen. Ask the administrator if you need it."), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404, title="Not found", text="That page does not exist."), 404

    from . import views, views_system
    app.register_blueprint(views.bp)
    app.register_blueprint(views_system.bp)
    return app


def login_required(min_role="ENTRY", perm=None):
    """Login + optional minimum role rank (legacy names accepted) + optional permission key."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not g.user:
                return redirect(url_for("main.login", next=request.path))
            if g.user["must_change"] and _ep(request.endpoint) not in ("password", "logout"):
                flash("Please set your own password before continuing.", "warn")
                return redirect(url_for("main.password"))
            need = perm or ENDPOINT_PERMS.get(_ep(request.endpoint))
            if need:                                   # permission-mapped screen: the role's ticks decide
                if need not in g.perms:
                    abort(403)
            else:                                      # unmapped screen: legacy minimum-rank rule
                role = g.roles.get(g.user["role"]) or g.roles.get(LEGACY.get(g.user["role"], ""))
                my_rank = role["rank"] if role else LEGACY_RANK.get(g.user["role"], 0)
                if my_rank < LEGACY_RANK.get(min_role, 0):
                    abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def require_perm(perm):
    if perm not in g.perms:
        abort(403)


def admin_table_perm(table):
    require_perm(ADMIN_TABLE_PERMS.get(table, "masters"))
