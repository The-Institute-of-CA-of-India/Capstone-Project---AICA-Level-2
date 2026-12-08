"""Email to client: templates, how drafts are written, preview = sent email, Send / Gmail draft /
WhatsApp, test mode, roles, template editing and Gmail settings.

No real email is ever sent: Gmail is replaced by pretend functions that only record what they got.
Today is pretended to be Monday 7 December 2026. All names and addresses are fictional."""
import imaplib
from datetime import date
from pathlib import Path
from urllib.parse import unquote

import pytest

from app import duedates as dd
from app import email_screen, emails
from app.whatsapp import wa_link
from tests.conftest import CSRF, add_user, run_sql

GMAIL = "demo.firm@gmail.com"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 7))


@pytest.fixture
def outbox(monkeypatch):
    """Pretend Gmail: records every email 'sent' and every 'draft' saved."""
    box = {"sent": [], "draft": []}
    monkeypatch.setattr(email_screen, "send_email", lambda *a, **k: box["sent"].append(k))
    monkeypatch.setattr(email_screen, "save_gmail_draft", lambda *a, **k: box["draft"].append(k))
    return box


@pytest.fixture
def setup(app, login_as, monkeypatch):
    """Gmail set up, Admin logged in, a firm, staff member Neha and client Demo Mehta assigned to her."""
    monkeypatch.setenv("GMAIL_ADDRESS", GMAIL)
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdefghijklmnop")
    admin = login_as("admin", name="Asha Admin")
    neha = add_user(app, "staff", name="Neha Test", email="neha@demo-firm.test")
    run_sql(app, "UPDATE users SET whatsapp = '919876543210' WHERE id = ?", (neha,))
    run_sql(app, "INSERT INTO firm (id, name) VALUES (1, 'Demo & Associates')")
    run_sql(app, "INSERT INTO clients (name, type, email, mobile, contact_person, assigned_user_id) VALUES "
                 "('Demo Mehta Textiles Pvt Ltd', 'company', 'accounts@mehta.example.com', '915551234567', "
                 "'Mr. Demo Mehta', ?)", (neha,))
    client_id = run_sql(app, "SELECT id FROM clients")[0]["id"]
    topic = run_sql(app, "SELECT id FROM email_templates WHERE topic = 'Tax audit'")[0]["id"]
    return {"admin": admin, "neha": neha, "client": client_id, "topic": topic}


def form(setup, **changes):
    data = {"csrf_token": CSRF, "items_sent": "1", "client_id": str(setup["client"]), "topic": str(setup["topic"]),
            "period": "FY 2025-26", "tone": "first", "reply": "7",
            "item": ["Bank statements for all accounts", "Sales and purchase registers"]}
    data.update(changes)
    return data


def test_mode_off(app):
    run_sql(app, "INSERT OR REPLACE INTO settings (key, value) VALUES ('email_test_mode', '0')")


# ---------------------------------------------------------------- templates and writing

def test_seven_templates_seeded(app):
    rows = run_sql(app, "SELECT topic, checklist FROM email_templates ORDER BY id")
    assert [r["topic"] for r in rows] == ["Tax audit", "Income tax return", "Statutory audit", "Advance tax",
                                          "GST notice reply", "Income tax notice reply", "GST return data"]
    assert all(len(r["checklist"].splitlines()) >= 6 for r in rows)


TEMPLATE = {"topic": "Tax audit", "subject_template": "Tax audit – {period} – documents required",
            "opening_first": "We are starting your tax audit for {period}.",
            "opening_gentle": "A gentle reminder about {period}.", "opening_urgent": "Urgent: {period} {unknown}."}
CLIENT = {"name": "Demo Mehta Textiles", "contact_person": "Mr. Demo Mehta", "email": "a@mehta.example.com"}
STAFF = {"name": "Neha Test", "email": "neha@demo-firm.test", "whatsapp": "919876543210"}


def test_how_an_email_is_written():
    mail = emails.compose_email(TEMPLATE, "first", ["Bank statements", "Stock statement"], CLIENT, STAFF,
                                "Demo & Associates", "FY 2025-26", date(2026, 12, 14))
    assert mail["subject"] == "Tax audit – FY 2025-26 – documents required"
    assert (mail["to_name"], mail["cc_email"]) == ("Mr. Demo Mehta", "neha@demo-firm.test")
    assert mail["body"] == (
        "Dear Mr. Demo Mehta,\n\n"
        "We are starting your tax audit for FY 2025-26.\n\n"
        "Please share the following:\n1. Bank statements\n2. Stock statement\n\n"
        "Kindly send these by Monday, 14 December 2026. You can reply to this email with the documents.\n\n"
        "If anything is unclear, please call Neha on +91 98765 43210.\n\n"
        "Warm regards,\nNeha Test\nDemo & Associates, Chartered Accountants")


def test_tones_and_unknown_placeholders():
    gentle = emails.compose_email(TEMPLATE, "gentle", ["x"], CLIENT, STAFF, "F", "FY 2025-26", date(2026, 12, 14))
    urgent = emails.compose_email(TEMPLATE, "urgent", ["x"], CLIENT, STAFF, "F", "FY 2025-26", date(2026, 12, 14))
    assert "A gentle reminder about FY 2025-26." in gentle["body"]
    assert "Urgent: FY 2025-26 {unknown}." in urgent["body"]          # a typo is left visible, not a crash


def test_empty_period_and_no_items():
    t = dict(TEMPLATE, subject_template="GST notice {period} – documents required for reply")
    mail = emails.compose_email(t, "first", [], dict(CLIENT, contact_person=None), None, "F", "", date(2026, 12, 14))
    assert mail["subject"] == "GST notice – documents required for reply"
    assert mail["body"].startswith("Dear Demo Mehta Textiles,")
    assert "Kindly reply by Monday, 14 December 2026." in mail["body"]
    assert "please reply to this email" in mail["body"] and mail["cc_email"] == ""


def test_suggested_periods(app):
    with app.app_context():
        assert email_screen.default_period("Tax audit") == "AY 2026-27"            # FY 2025-26, older wording
        assert email_screen.default_period("Advance tax") == "Tax year 2026-27"
        assert email_screen.default_period("GST return data") == "Nov 2026"
        assert email_screen.default_period("GST notice reply") == ""


def test_whatsapp_link():
    link = wa_link("+91 55512 34567", "Tax audit – documents\nLine 2 & more")
    assert link.startswith("https://wa.me/915551234567?text=")
    assert unquote(link.split("text=")[1]) == "Tax audit – documents\nLine 2 & more"
    assert wa_link("", "Hi").startswith("https://wa.me/?text=")


# ---------------------------------------------------------------- the screen

def test_page_opens_with_a_ready_draft(setup, client):
    html = client.get(f"/email?client_id={setup['client']}").get_data(as_text=True)
    assert "Draft · <span data-preview-topic>Tax audit</span>" in html
    assert "Mr. Demo Mehta &lt;accounts@mehta.example.com&gt;" in html
    assert "Test mode is on" in html
    assert html.count('class="check-item"') == 8                       # the tax-audit checklist, all ticked


def test_preview_matches_the_email_actually_sent(setup, app, client, outbox):
    test_mode_off(app)
    preview = client.post("/email/preview", data=form(setup, tone="urgent")).get_json()
    client.post("/email/send", data=form(setup, tone="urgent"))
    sent = outbox["sent"][0]
    assert sent["body"] == preview["body"] and sent["subject"] == preview["subject"]
    assert (sent["to"], sent["cc"]) == ("accounts@mehta.example.com", "neha@demo-firm.test")
    assert (sent["to_name"], sent["cc_name"]) == ("Mr. Demo Mehta", "Neha Test")
    log = run_sql(app, "SELECT * FROM email_log")[0]
    assert (log["method"], log["to_address"], log["client_id"]) == ("sent", "accounts@mehta.example.com", setup["client"])
    assert "Sent email 'Tax audit – FY 2025-26" in run_sql(app, "SELECT details FROM audit_log ORDER BY id DESC")[0][0]


def test_test_mode_sends_only_to_the_test_address(setup, app, client, outbox):
    client.post("/email/send", data=form(setup))                      # test mode is on by default
    sent = outbox["sent"][0]
    assert sent["to"] == GMAIL and sent["cc"] is None
    assert sent["subject"].startswith("[TEST – meant for accounts@mehta.example.com] Tax audit")
    assert run_sql(app, "SELECT to_address FROM email_log")[0][0] == GMAIL


def test_save_as_gmail_draft(setup, app, client, outbox):
    client.post("/email/draft", data=form(setup))
    assert len(outbox["draft"]) == 1 and outbox["sent"] == []
    assert run_sql(app, "SELECT method FROM email_log")[0][0] == "draft"


def test_gmail_error_is_shown_and_nothing_logged(setup, app, client, monkeypatch):
    def fail(*a, **k):
        raise emails.EmailError("Gmail rejected the login.")
    monkeypatch.setattr(email_screen, "send_email", fail)
    page = client.post("/email/send", data=form(setup), follow_redirects=True).get_data(as_text=True)
    assert "Gmail rejected the login." in page
    assert run_sql(app, "SELECT COUNT(*) FROM email_log")[0][0] == 0


def test_client_without_email_cannot_be_emailed(setup, app, client, outbox):
    run_sql(app, "UPDATE clients SET email = NULL")
    preview = client.post("/email/preview", data=form(setup)).get_json()
    assert preview["can_send"] is False and "no email address" in preview["problems"][0]
    client.post("/email/send", data=form(setup))
    assert outbox["sent"] == []


def test_gmail_not_set_up(setup, client, monkeypatch):
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "")
    preview = client.post("/email/preview", data=form(setup)).get_json()
    assert "Gmail is not set up yet" in " ".join(preview["problems"])


def test_unticked_items_and_own_items(setup, client):
    body = client.post("/email/preview", data=form(setup, item=["Partner's capital account"])).get_json()["body"]
    assert "1. Partner's capital account" in body and "Bank statements" not in body


def test_share_on_whatsapp_opens_link_and_is_recorded(setup, app, client):
    response = client.post("/email/whatsapp", data=form(setup))
    assert response.headers["Location"].startswith("https://wa.me/915551234567?text=Tax%20audit")
    assert run_sql(app, "SELECT action FROM audit_log ORDER BY id DESC")[0][0] == "whatsapp_share"


def test_client_page_lists_emails(setup, app, client, outbox):
    client.post("/email/send", data=form(setup))
    assert "[TEST – meant for" in client.get(f"/clients/{setup['client']}").get_data(as_text=True)


# ---------------------------------------------------------------- who can use it

def test_staff_email_only_their_own_clients(setup, app, client):
    other = add_user(app, "staff")
    run_sql(app, "INSERT INTO clients (name, type, assigned_user_id) VALUES ('Demo Other', 'firm', ?)", (other,))
    other_client = run_sql(app, "SELECT id FROM clients WHERE name = 'Demo Other'")[0]["id"]
    with client.session_transaction() as session:
        session["user_id"] = setup["neha"]
    html = client.get("/email").get_data(as_text=True)
    assert "Demo Mehta Textiles" in html and "Demo Other" not in html
    assert client.get(f"/email?client_id={other_client}").status_code == 404
    assert client.post("/email/send", data=form(setup, client_id=str(other_client))).status_code == 404


def test_partner_cannot_use_email(app, client, login_as):
    login_as("partner")
    assert client.get("/email").status_code == 403


# ---------------------------------------------------------------- settings

def test_edit_and_restore_a_template(setup, app, client):
    tid = setup["topic"]
    edit = {"csrf_token": CSRF, "subject_template": "Audit {period}", "opening_first": "Hello {client}",
            "opening_gentle": "g", "opening_urgent": "u", "checklist": "One\n\n  Two  \n"}
    client.post(f"/settings/email-templates/{tid}", data=edit)
    row = run_sql(app, "SELECT * FROM email_templates WHERE id = ?", (tid,))[0]
    assert (row["subject_template"], row["checklist"]) == ("Audit {period}", "One\nTwo")

    bad = client.post(f"/settings/email-templates/{tid}", data=dict(edit, opening_first="Hi {clinet}"))
    assert "unknown placeholder: {clinet}" in bad.get_data(as_text=True)

    client.post(f"/settings/email-templates/{tid}/restore", data={"csrf_token": CSRF})
    assert run_sql(app, "SELECT subject_template FROM email_templates WHERE id = ?", (tid,))[0][0] == \
        "Tax audit – {period} – documents required"


def test_gmail_settings_and_test_mode(setup, app, client):
    client.post("/settings/gmail", data={"csrf_token": CSRF, "gmail_address": "new.firm@gmail.com",
                                         "gmail_app_password": "wxyz wxyz wxyz wxyz", "test_mode": "",
                                         "test_address": ""})
    env = Path(app.config["ENV_FILE"]).read_text()
    assert "GMAIL_ADDRESS=new.firm@gmail.com" in env and "GMAIL_APP_PASSWORD=wxyzwxyzwxyzwxyz" in env
    assert run_sql(app, "SELECT value FROM settings WHERE key = 'email_test_mode'")[0][0] == "0"
    settings_text = str([tuple(r) for r in run_sql(app, "SELECT * FROM settings")])
    assert "wxyz" not in settings_text                                  # password never in the database


def test_only_admin_changes_email_settings(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/gmail").status_code == 403
    assert client.get("/settings/email-templates").status_code == 403


# ---------------------------------------------------------------- Gmail drafts by IMAP (pretend server)

class FakeIMAP:
    """Stands in for imaplib.IMAP4_SSL and records what would be sent to Gmail."""
    appended = []

    def __init__(self, host, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        return "OK", []

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"',
                      b'(\\HasNoChildren \\Drafts) "/" "[Gmail]/Entw&APw-rfe"']   # German Gmail's Drafts

    def append(self, folder, flags, when, message):
        FakeIMAP.appended.append((folder, flags, message))
        return "OK", []


def test_draft_goes_into_the_drafts_folder_whatever_its_name(monkeypatch):
    FakeIMAP.appended = []
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    emails.save_gmail_draft(GMAIL, "pw", to="a@example.com", subject="Hello", body="Body text", cc="b@example.com")
    folder, flags, message = FakeIMAP.appended[0]
    assert folder == '"[Gmail]/Entw&APw-rfe"' and flags == "\\Draft"
    assert b"Subject: Hello" in message and b"Cc: b@example.com" in message
