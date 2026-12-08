"""Forgot password: a 6-digit code emailed to the registered address, then a new password.
No real email is sent (pretend Gmail). Also: the Show password button is on every page."""
import re
from datetime import datetime, timedelta

import pytest
from werkzeug.security import check_password_hash

from app import password_reset as pr
from tests.conftest import CSRF, add_user, mark_setup_done, run_sql

GMAIL = "demo.firm@gmail.com"


@pytest.fixture
def setup(app, monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", GMAIL)
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdefghijklmnop")
    run_sql(app, "INSERT INTO settings (key, value) VALUES ('email_test_mode', '0')")
    mark_setup_done(app)
    sent = []
    monkeypatch.setattr(pr, "send_email", lambda *a, **k: sent.append(k))
    neha = add_user(app, "staff", name="Neha Test", email="neha@demo-firm.test", must_change=1)
    return {"sent": sent, "neha": neha}


def ask_for_code(client, email="neha@demo-firm.test"):
    return client.post("/forgot-password", data={"csrf_token": CSRF, "email": email})


def code_from(sent):
    return re.search(r"code is: (\d{6})", sent[-1]["body"]).group(1)


def reset(client, code, new="Fresh2026ok", confirm=None, email="neha@demo-firm.test"):
    return client.post("/reset-password", data={"csrf_token": CSRF, "email": email, "code": code,
                                                "new_password": new, "confirm_password": confirm or new})


def test_login_page_offers_forgot_password(setup, client):
    html = client.get("/login").get_data(as_text=True)
    assert "Forgot password?" in html and "js/password.js" in html     # reset link + Show password button


def test_full_reset_with_emailed_code(setup, app, client):
    response = ask_for_code(client)
    assert response.headers["Location"].endswith("/reset-password?email=neha@demo-firm.test")
    mail = setup["sent"][0]
    assert mail["to"] == "neha@demo-firm.test" and "password reset code" in mail["subject"]
    stored = run_sql(app, "SELECT value FROM settings WHERE key LIKE 'pw_reset:%'")[0][0]
    assert code_from(setup["sent"]) not in stored                       # only a hash of the code is kept

    assert reset(client, code_from(setup["sent"])).headers["Location"].endswith("/login")
    user = run_sql(app, "SELECT * FROM users WHERE id = ?", (setup["neha"],))[0]
    assert check_password_hash(user["password_hash"], "Fresh2026ok") and user["must_change_password"] == 0
    assert run_sql(app, "SELECT COUNT(*) FROM settings WHERE key LIKE 'pw_reset:%'")[0][0] == 0   # code used up
    assert "password_reset_self" in [r[0] for r in run_sql(app, "SELECT action FROM audit_log")]


def test_unknown_email_gets_the_same_message_and_no_email(setup, client):
    page = client.post("/forgot-password", data={"csrf_token": CSRF, "email": "nobody@demo-firm.test"},
                       follow_redirects=True).get_data(as_text=True)
    assert "If that email belongs to an active Compliance Desk account" in page
    assert setup["sent"] == []


def test_disabled_account_gets_no_code(setup, app, client):
    run_sql(app, "UPDATE users SET active = 0")
    ask_for_code(client)
    assert setup["sent"] == []


def test_wrong_code_five_times_cancels_it(setup, client):
    ask_for_code(client)
    good = code_from(setup["sent"])
    wrong = "000000" if good != "000000" else "111111"
    for _ in range(5):
        assert "wrong or has expired" in reset(client, wrong).get_data(as_text=True)
    assert "wrong or has expired" in reset(client, good).get_data(as_text=True)   # even the right one now fails


def test_code_expires_after_10_minutes(setup, client, monkeypatch):
    ask_for_code(client)
    code = code_from(setup["sent"])
    monkeypatch.setattr(pr, "_now", lambda: datetime.now() + timedelta(minutes=11))
    assert "wrong or has expired" in reset(client, code).get_data(as_text=True)


def test_new_password_rules_apply(setup, client):
    ask_for_code(client)
    html = reset(client, code_from(setup["sent"]), new="abc").get_data(as_text=True)
    assert "Use at least 8 characters" in html
    html = reset(client, code_from(setup["sent"]), new="Fresh2026ok", confirm="Other2026ok").get_data(as_text=True)
    assert "do not match" in html


def test_only_one_code_per_minute(setup, client, monkeypatch):
    ask_for_code(client)
    ask_for_code(client)
    assert len(setup["sent"]) == 1
    monkeypatch.setattr(pr, "_now", lambda: datetime.now() + timedelta(seconds=61))
    ask_for_code(client)
    assert len(setup["sent"]) == 2


def test_reset_also_lifts_a_wrong_password_lock(setup, client):
    from app import auth
    for _ in range(5):
        client.post("/login", data={"csrf_token": CSRF, "email": "neha@demo-firm.test", "password": "wrong"})
    assert auth.is_locked("neha@demo-firm.test")
    ask_for_code(client)
    reset(client, code_from(setup["sent"]))
    assert not auth.is_locked("neha@demo-firm.test")


def test_without_gmail_it_says_ask_an_admin(app, client, monkeypatch):
    mark_setup_done(app)
    html = client.get("/forgot-password").get_data(as_text=True)
    assert "ask an Admin to reset your password" in html


def test_test_mode_sends_the_code_to_the_test_address(setup, app, client):
    run_sql(app, "UPDATE settings SET value = '1' WHERE key = 'email_test_mode'")
    ask_for_code(client)
    assert setup["sent"][0]["to"] == GMAIL and "meant for neha@demo-firm.test" in setup["sent"][0]["subject"]


def test_show_password_button_is_on_every_layout(ready_client):
    for page in ("/change-password", "/settings/gmail"):
        assert "js/password.js" in ready_client.get(page).get_data(as_text=True), page
