"""Login, logout, forced password change, 8-hour timeout, lock-out and who-can-open-what."""
from datetime import datetime, timedelta

import pytest

from app import auth
from app.dashboard import NAV_ITEMS
from tests.conftest import CSRF, PASSWORD, add_user, mark_setup_done, run_sql


def log_in(client, email, password=PASSWORD, next_page=None):
    data = {"csrf_token": CSRF, "email": email, "password": password}
    if next_page:
        data["next"] = next_page
    response = client.post("/login", data=data)
    # Login starts a fresh session (a safety measure), which removes the form token.
    # A real browser gets a new one on the next page; the test browser is given it here.
    with client.session_transaction() as session:
        session.setdefault("_csrf_token", CSRF)
    return response


def move_clock(monkeypatch, **delta):
    """Pretend the given amount of time has passed (e.g. hours=8)."""
    later = datetime.now() + timedelta(**delta)
    monkeypatch.setattr(auth, "_now", lambda: later)


@pytest.fixture
def ready(app):
    mark_setup_done(app)
    return app


# ---------------------------------------------------------------- logging in

def test_login_page_waits_for_setup(client):
    assert "/setup/" in client.get("/login").headers["Location"]


def test_pages_need_login(ready, client):
    response = client.get("/tasks")
    assert response.headers["Location"].endswith("/login?next=/tasks")


def test_correct_login_goes_to_requested_page(ready, client):
    add_user(ready, "admin", email="asha@demo-firm.test")
    response = log_in(client, "ASHA@demo-firm.test", next_page="/tasks")   # email case does not matter
    assert response.headers["Location"].endswith("/tasks")
    assert client.get("/").status_code == 200
    assert run_sql(ready, "SELECT last_login FROM users")[0]["last_login"] is not None


def test_wrong_password_and_unknown_email_give_same_message(ready, client):
    add_user(ready, "staff", email="ravi@demo-firm.test")
    wrong_password = log_in(client, "ravi@demo-firm.test", "nope").get_data(as_text=True)
    unknown_email = log_in(client, "nobody@demo-firm.test").get_data(as_text=True)
    assert "Email or password is incorrect." in wrong_password
    assert "Email or password is incorrect." in unknown_email
    actions = [r["action"] for r in run_sql(ready, "SELECT action FROM audit_log")]
    assert actions == ["login_failed", "login_failed"]


def test_link_to_another_website_is_ignored_after_login(ready, client):
    add_user(ready, "admin", email="asha@demo-firm.test")
    response = log_in(client, "asha@demo-firm.test", next_page="//evil.example.com")
    assert response.headers["Location"] == "/"


def test_locked_for_15_minutes_after_5_wrong_passwords(ready, client, monkeypatch):
    add_user(ready, "staff", email="ravi@demo-firm.test")
    for _ in range(5):
        log_in(client, "ravi@demo-firm.test", "wrong")
    blocked = log_in(client, "ravi@demo-firm.test")          # even the right password is refused now
    assert "Too many wrong attempts" in blocked.get_data(as_text=True)

    move_clock(monkeypatch, minutes=16)
    assert log_in(client, "ravi@demo-firm.test").status_code == 302


def test_disabled_account_cannot_log_in(ready, client):
    add_user(ready, "staff", email="old@demo-firm.test", active=0)
    html = log_in(client, "old@demo-firm.test").get_data(as_text=True)
    assert "has been disabled" in html


def test_login_form_without_csrf_token_is_refused(ready):
    response = ready.test_client().post("/login", data={"email": "a@b.test", "password": "x"})
    assert response.status_code == 400


# ---------------------------------------------------------------- passwords

def test_password_rules():
    assert auth.password_problems("Demo1234pass") == []
    assert "Use at least 8 characters." in auth.password_problems("ab12")
    assert "Include at least one number." in auth.password_problems("onlyletters")
    assert "Include at least one letter." in auth.password_problems("12345678")


def test_temporary_password_must_be_changed_first(ready, client):
    add_user(ready, "staff", email="new@demo-firm.test", password="TEMP-1234-ABCD", must_change=1)
    assert log_in(client, "new@demo-firm.test", "TEMP-1234-ABCD").status_code == 302
    assert client.get("/tasks").headers["Location"].endswith("/change-password")

    form = {"csrf_token": CSRF, "current_password": "TEMP-1234-ABCD"}
    weak = client.post("/change-password", data={**form, "new_password": "abc", "confirm_password": "abc"})
    assert "at least 8 characters" in weak.get_data(as_text=True)
    mismatch = client.post("/change-password", data={**form, "new_password": "Good1234", "confirm_password": "Good12345"})
    assert "do not match" in mismatch.get_data(as_text=True)

    done = client.post("/change-password", data={**form, "new_password": "Good1234", "confirm_password": "Good1234"})
    assert done.headers["Location"] == "/"
    assert client.get("/tasks").status_code == 200
    assert run_sql(ready, "SELECT must_change_password FROM users")[0][0] == 0
    assert "password_change" in [r["action"] for r in run_sql(ready, "SELECT action FROM audit_log")]


# ---------------------------------------------------------------- session ends

def test_logged_out_after_8_hours(ready, client, monkeypatch):
    add_user(ready, "staff", email="ravi@demo-firm.test")
    log_in(client, "ravi@demo-firm.test")
    move_clock(monkeypatch, hours=7, minutes=59)
    assert client.get("/").status_code == 200
    move_clock(monkeypatch, hours=8, minutes=1)
    response = client.get("/", follow_redirects=True)
    assert "8 hours have passed" in response.get_data(as_text=True)


def test_disabled_while_logged_in_is_thrown_out(ready, client):
    add_user(ready, "staff", email="ravi@demo-firm.test")
    log_in(client, "ravi@demo-firm.test")
    run_sql(ready, "UPDATE users SET active = 0")
    assert "/login" in client.get("/").headers["Location"]


def test_logout(ready, client):
    add_user(ready, "staff", email="ravi@demo-firm.test")
    log_in(client, "ravi@demo-firm.test")
    assert client.get("/logout").status_code == 405           # a plain link cannot log you out
    client.post("/logout", data={"csrf_token": CSRF})
    assert "/login" in client.get("/").headers["Location"]


# ---------------------------------------------------------------- who can open what

EXPECTED_ACCESS = {
    "admin":   {"/", "/clients", "/calendar", "/tasks", "/email", "/notices", "/reports", "/settings"},
    "manager": {"/", "/clients", "/calendar", "/tasks", "/email", "/notices", "/reports"},
    "partner": {"/", "/reports"},
    "staff":   {"/", "/clients", "/calendar", "/tasks", "/email", "/notices"},
}
ALL_PAGES = {"/", "/clients", "/calendar", "/tasks", "/email", "/notices", "/reports",
             "/settings", "/settings/users", "/settings/users/new", "/settings/activity"}


@pytest.mark.parametrize("role", ["admin", "manager", "partner", "staff"])
def test_each_role_opens_only_its_pages(role, login_as, client):
    login_as(role)
    allowed = EXPECTED_ACCESS[role] | ({"/settings/users", "/settings/users/new", "/settings/activity"}
                                       if role == "admin" else set())
    for page in ALL_PAGES:
        expected = 200 if page in allowed else 403
        assert client.get(page).status_code == expected, f"{role} -> {page}"


@pytest.mark.parametrize("role", ["admin", "manager", "partner", "staff"])
def test_sidebar_shows_only_allowed_pages(role, login_as, client):
    login_as(role)
    html = client.get("/").get_data(as_text=True)
    for item in NAV_ITEMS:
        shown = f">{item.label}</a>" in html
        assert shown == (role in item.roles), f"{role} sidebar: {item.label}"
