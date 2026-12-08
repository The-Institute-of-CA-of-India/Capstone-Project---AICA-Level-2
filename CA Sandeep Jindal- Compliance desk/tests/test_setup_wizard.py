"""Setup wizard tests: redirects, validation, no user limits, Excel import, .env writing and Finish.
All people, emails and numbers are fictional."""
import io
import json
from pathlib import Path

from openpyxl import Workbook, load_workbook
from werkzeug.security import check_password_hash

from app import setup_wizard
from app.db import connect
from app.emails import EmailError
from tests.conftest import CSRF
from tests.test_validators import make_gstin

FIRM = {
    "name": "Demo & Associates", "frn": "012345C", "gstin": make_gstin("27ABCDE1234F1Z"),
    "pan": "ABCDE1234F", "email": "office@demo-firm.test", "phone": "+91 22 1234 5678",
    "address": "1 Test Street, Mumbai 400001", "start_fy": "2026-27",
}


def post(client, url, data=None, **kwargs):
    """Submit a form the way the browser does, including the CSRF token."""
    return client.post(url, data={"csrf_token": CSRF, **(data or {})}, **kwargs)


def people(n, prefix, role=None):
    """Form data for n people: name=[...], email=[...] etc."""
    data = {
        "name": [f"{prefix} {i}" for i in range(1, n + 1)],
        "email": [f"{prefix.lower()}{i}@demo-firm.test" for i in range(1, n + 1)],
        "whatsapp": ["98765 4321" + str(i % 10) for i in range(1, n + 1)],
        "designation": ["Associate"] * n,
    }
    if role:
        data["role"] = [role] * n
    return data


BOXES = {"enabled": ["gst_returns", "tds_returns", "itr"], "custom_name": ["Professional tax"],
         "custom_colour": ["#0E7490"], "show_revised": "1"}
COMMS = {"gmail_address": "demo.firm@gmail.com", "gmail_app_password": "abcd efgh ijkl mnop",
         "country_code": "91", "backup_folder": "", "backup_time": "20:00",
         "reminder_days": ["15", "3", "0"]}


def run_steps_1_to_5(client, partners=None, staff=None):
    post(client, "/setup/step/1", FIRM)
    post(client, "/setup/step/2", partners or people(1, "Partner", "admin"))
    post(client, "/setup/step/3", staff or people(2, "Staff"))
    post(client, "/setup/step/4", BOXES)
    return post(client, "/setup/step/5", COMMS)


def query(app, sql, params=()):
    conn = connect(app.config["DATABASE"])
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def draft(app):
    row = query(app, "SELECT value FROM settings WHERE key = 'wizard_draft'")
    return json.loads(row[0]["value"]) if row else None


# ---------------------------------------------------------------- redirects & security

def test_every_page_goes_to_wizard_until_setup_done(client):
    response = client.get("/clients")
    assert response.status_code == 302 and "/setup/" in response.headers["Location"]


def test_cannot_skip_ahead(client):
    response = client.get("/setup/step/4")
    assert response.headers["Location"].endswith("/setup/step/1")


def test_form_without_csrf_token_is_refused(app):
    response = app.test_client().post("/setup/step/1", data=FIRM)
    assert response.status_code == 400


# ---------------------------------------------------------------- validation

def test_firm_errors_are_shown_and_nothing_saved(client, app):
    html = post(client, "/setup/step/1", {**FIRM, "pan": "BAD", "email": "nope"}).get_data(as_text=True)
    assert "PAN should look like" in html and "valid office email" in html
    assert draft(app) is None


def test_gstin_must_contain_firm_pan(client):
    html = post(client, "/setup/step/1", {**FIRM, "pan": "ZZZZZ9999Z"}).get_data(as_text=True)
    assert "does not contain the firm" in html


def test_at_least_one_admin_required(client):
    post(client, "/setup/step/1", FIRM)
    html = post(client, "/setup/step/2", people(2, "Partner", "manager")).get_data(as_text=True)
    assert "At least one person must have Admin access" in html


def test_duplicate_email_rejected(client):
    post(client, "/setup/step/1", FIRM)
    data = people(2, "Partner", "admin")
    data["email"] = ["same@demo-firm.test", "SAME@demo-firm.test"]
    html = post(client, "/setup/step/2", data).get_data(as_text=True)
    assert "used more than once" in html


def test_staff_email_cannot_repeat_a_partner_email(client):
    post(client, "/setup/step/1", FIRM)
    post(client, "/setup/step/2", people(1, "Partner", "admin"))
    staff = people(1, "Staff")
    staff["email"] = ["partner1@demo-firm.test"]
    html = post(client, "/setup/step/3", staff).get_data(as_text=True)
    assert "used more than once" in html


def test_no_limit_on_admins_or_staff(client, app):
    # 6 partners/admins and 30 staff - more than the old 4 / 20 limits.
    response = run_steps_1_to_5(client, partners=people(6, "Partner", "admin"), staff=people(30, "Staff"))
    assert response.headers["Location"].endswith("/setup/finish")
    d = draft(app)
    assert len(d["partners"]) == 6 and len(d["staff"]) == 30


# ---------------------------------------------------------------- step 5: Gmail & .env

def test_gmail_password_goes_to_env_file_not_database(client, app):
    run_steps_1_to_5(client)
    env_text = Path(app.config["ENV_FILE"]).read_text()
    assert "GMAIL_APP_PASSWORD=abcdefghijklmnop" in env_text      # spaces removed
    assert "GMAIL_ADDRESS=demo.firm@gmail.com" in env_text
    everything_in_db = json.dumps([dict(r) for r in query(app, "SELECT * FROM settings")])
    assert "abcdefghijklmnop" not in everything_in_db


def test_wrong_length_app_password_rejected(client):
    post(client, "/setup/step/1", FIRM)
    post(client, "/setup/step/2", people(1, "Partner", "admin"))
    post(client, "/setup/step/3", people(1, "Staff"))
    post(client, "/setup/step/4", BOXES)
    html = post(client, "/setup/step/5", {**COMMS, "gmail_app_password": "short"}).get_data(as_text=True)
    assert "16 letters" in html


def test_send_test_email_uses_typed_details(client, monkeypatch):
    sent = {}
    monkeypatch.setattr(setup_wizard, "send_email",
                        lambda address, password, to, subject, body: sent.update(address=address, password=password, to=to))
    result = post(client, "/setup/test-email", {"gmail_address": "demo.firm@gmail.com",
                                                 "gmail_app_password": "abcd efgh ijkl mnop"}).get_json()
    assert result["ok"] is True
    assert sent == {"address": "demo.firm@gmail.com", "password": "abcdefghijklmnop", "to": "demo.firm@gmail.com"}


def test_send_test_email_shows_gmail_error(client, monkeypatch):
    def fail(*args, **kwargs):
        raise EmailError("Gmail rejected the login.")
    monkeypatch.setattr(setup_wizard, "send_email", fail)
    result = post(client, "/setup/test-email", {"gmail_address": "demo.firm@gmail.com",
                                                 "gmail_app_password": "abcdefghijklmnop"}).get_json()
    assert result == {"ok": False, "message": "Gmail rejected the login."}


# ---------------------------------------------------------------- staff Excel import

def test_template_download_has_headings(client):
    post(client, "/setup/step/1", FIRM)
    response = client.get("/setup/staff-template")
    sheet = load_workbook(io.BytesIO(response.data)).worksheets[0]
    assert [c.value for c in sheet[1]] == ["Name", "Email", "WhatsApp", "Designation"]


def test_staff_import_from_excel(client, app):
    post(client, "/setup/step/1", FIRM)
    post(client, "/setup/step/2", people(1, "Partner", "admin"))

    wb = Workbook()
    ws = wb.active
    ws.append(["Name", "Email Address", "Mobile Number", "Designation"])   # slightly different headings
    ws.append(["Asha Test", "ASHA@demo-firm.test", 9876543210, "Article"])  # phone typed as a number
    ws.append([None, None, None, None])                                     # blank row ignored
    ws.append(["Ravi Test", "ravi@demo-firm.test", None, None])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    response = post(client, "/setup/staff-import", {"file": (buffer, "staff.xlsx")},
                    content_type="multipart/form-data")
    assert response.headers["Location"].endswith("/setup/step/3")
    staff = draft(app)["staff"]
    assert [s["name"] for s in staff] == ["Asha Test", "Ravi Test"]
    assert staff[0]["email"] == "asha@demo-firm.test" and staff[0]["whatsapp"] == "9876543210"
    assert list(Path(app.config["UPLOAD_FOLDER"]).iterdir()) == []   # uploaded file deleted


def test_staff_import_rejects_non_excel(client):
    post(client, "/setup/step/1", FIRM)
    post(client, "/setup/step/2", people(1, "Partner", "admin"))
    response = post(client, "/setup/staff-import", {"file": (io.BytesIO(b"hello"), "staff.csv")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert "Please choose an Excel file" in response.get_data(as_text=True)


# ---------------------------------------------------------------- finish

def test_finish_creates_everything_and_locks_wizard(client, app):
    run_steps_1_to_5(client, partners={**people(2, "Partner"), "role": ["admin", "partner"]})
    assert "Demo &amp; Associates" in client.get("/setup/finish").get_data(as_text=True)

    html = post(client, "/setup/finish").get_data(as_text=True)
    assert "shown only once" in html

    # Firm and 4 users (2 partners + 2 staff), each forced to change the temporary password.
    assert query(app, "SELECT name FROM firm")[0]["name"] == "Demo & Associates"
    users = query(app, "SELECT * FROM users ORDER BY id")
    assert [u["role"] for u in users] == ["admin", "partner", "staff", "staff"]
    assert all(u["must_change_password"] == 1 for u in users)
    assert users[0]["whatsapp"] == "919876543211"      # country code added for wa.me links

    # The temporary password on screen matches the stored (hashed) one.
    first_password = html.split('class="temp-password">')[1].split("<")[0]
    assert check_password_hash(users[0]["password_hash"], first_password)
    assert first_password not in json.dumps([dict(u) for u in users])  # only the hash is stored

    # Boxes: 3 standard on, the rest off, plus the custom box.
    enabled = {r["name"] for r in query(app, "SELECT name FROM modules WHERE enabled = 1")}
    assert enabled == {"GST returns", "TDS returns", "Income tax returns", "Professional tax"}

    settings = {r["key"]: r["value"] for r in query(app, "SELECT key, value FROM settings")}
    assert settings["setup_complete"] == "1"
    assert settings["reminder_days"] == "15,3,0"
    assert "wizard_draft" not in settings
    assert query(app, "SELECT COUNT(*) AS n FROM audit_log")[0]["n"] == 5   # 4 users + setup complete

    # Wizard is now locked; the dashboard asks for login, and the login page shows the firm name.
    assert client.get("/setup/step/1").headers["Location"].endswith("/")
    login_page = client.get("/", follow_redirects=True).get_data(as_text=True)
    assert "Log in" in login_page and "Demo &amp; Associates" in login_page


def test_finish_blocked_while_steps_incomplete(client):
    post(client, "/setup/step/1", FIRM)
    response = post(client, "/setup/finish")
    assert response.headers["Location"].endswith("/setup/step/2")
