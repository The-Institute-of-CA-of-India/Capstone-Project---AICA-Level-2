"""Compliance Desk - application factory.

create_app() builds and configures the Flask app. run.py calls it to start the server,
and the tests call it with a temporary database.
"""
import os
import secrets
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, redirect, render_template, request, url_for

from . import csrf, db

HEALTH_TEXT = "Compliance Desk OK"


def base_dir():
    """The folder holding data/ and .env.
    - Packaged as "Compliance Desk.exe" (PyInstaller sets sys.frozen): the folder of the exe,
      so the data sits next to the program and survives updates of the program files.
    - Run from source (python run.py): the project folder."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = base_dir()


def create_app(test_config=None):
    load_dotenv(BASE_DIR / ".env")  # reads secrets such as SECRET_KEY into environment variables

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or _temporary_secret_key(),
        DATABASE=str(BASE_DIR / "data" / "compliance.db"),
        ENV_FILE=str(BASE_DIR / ".env"),                # the setup wizard writes Gmail details here
        UPLOAD_FOLDER=str(BASE_DIR / "data" / "uploads"),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),  # staff are logged out after 8 hours
        SESSION_COOKIE_HTTPONLY=True,                   # page scripts cannot read the login cookie
        SESSION_COOKIE_SAMESITE="Lax",                  # other websites cannot reuse the login cookie
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,            # reject uploads larger than 10 MB
    )
    if test_config:
        app.config.update(test_config)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    csrf.init_app(app)   # refuse any form submitted without our secret token

    from . import auth
    from .dashboard import bp as pages_bp, visible_nav_items
    from .setup_wizard import bp as setup_bp, is_setup_complete
    from .users import bp as admin_bp
    from .clients import bp as clients_bp
    from .client_import import bp as client_import_bp
    from .rules_admin import bp as rules_bp
    from .tasks import bp as tasks_bp
    from .boxes_admin import bp as boxes_bp
    from .notices import bp as notices_bp
    from .reports import bp as reports_bp
    from .email_screen import bp as email_bp
    from .email_settings import bp as email_settings_bp
    from .reminders import bp as reminders_bp
    from .special_tasks import bp as special_bp
    from .email_tasks import bp as email_tasks_bp
    from .backup import bp as backup_bp
    from . import licensing
    from .firm_settings import bp as firm_bp
    from .custom_rules import bp as custom_rules_bp
    from .password_reset import bp as reset_bp
    from .server_info import bp as server_bp
    from .tasks import month_end, quarter_end
    for blueprint in (auth.bp, pages_bp, setup_bp, admin_bp, clients_bp, client_import_bp, rules_bp,
                      tasks_bp, boxes_bp, notices_bp, reports_bp, email_bp, email_settings_bp,
                      reminders_bp, special_bp, email_tasks_bp, backup_bp, licensing.bp, firm_bp,
                      custom_rules_bp, reset_bp, server_bp):
        app.register_blueprint(blueprint)

    # Checks before every request, in this order:
    # 1. CSRF token (registered above)  2. valid licence?  3. setup finished?
    # 4. logged in? (auth.init_app)  5. within the licence's user limit?
    licensing.init_app(app)                         # also checks the licence once at start-up
    app.before_request(licensing.licence_gate)

    @app.before_request
    def send_to_setup_until_done():
        """Until the setup wizard is finished, every page leads to the wizard."""
        endpoint = request.endpoint
        if endpoint is None or endpoint in licensing.OPEN_ENDPOINTS or endpoint.startswith("setup."):
            return None
        if not is_setup_complete():
            return redirect(url_for("setup.start"))
        return None

    auth.init_app(app)
    app.before_request(licensing.user_limit_gate)

    @app.template_filter("nice_date")
    def nice_date(value, weekday=False):
        """'2026-12-11' -> '11 Dec 2026' (or 'Fri, 11 Dec 2026' with weekday=True)."""
        if not value:
            return "—"
        day = date.fromisoformat(value) if isinstance(value, str) else value
        text = f"{day.day} {day:%b %Y}"
        return f"{day:%a}, {text}" if weekday else text

    @app.get("/health")
    def health():
        """Lets the launcher see that Compliance Desk (and not another program) is on this port."""
        return HEALTH_TEXT, 200, {"Content-Type": "text/plain; charset=utf-8"}

    @app.errorhandler(404)
    def page_not_found(_error):
        return render_template("errors/404.html"), 404

    @app.context_processor
    def layout_values():
        """Values every page template needs (sidebar menu, firm name, footer year)."""
        user = getattr(g, "user", None)
        is_admin = bool(user) and user["role"] == "admin"
        return {
            "nav_items": visible_nav_items(user["role"]) if user else [],
            "firm_name": _firm_name(),
            "current_year": date.today().year,
            # Admins see when the last Google Drive backup was made (like the mockup's "Database synced").
            "last_backup_at": db.get_setting("last_backup_at", "") if is_admin else None,
            # Pending tasks due after this month are "Upcoming"; after this quarter, "Later" (see tasks.py).
            "upcoming_after": month_end() if user else None,
            "later_after": quarter_end() if user else None,
        }

    return app


def _firm_name():
    """Firm name for the sidebar; a placeholder until the setup wizard is completed."""
    row = db.get_db().execute("SELECT name FROM firm WHERE id = 1").fetchone()
    return row["name"] if row else "[Your Firm Name] & Co."


def _temporary_secret_key():
    """Used only if .env has no SECRET_KEY: works, but everyone is logged out on restart."""
    print("WARNING: SECRET_KEY missing in .env - using a temporary key.")
    return secrets.token_hex(32)
