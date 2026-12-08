"""Admin user management: add, edit, disable, reset password, safety rules and the activity log."""
from werkzeug.security import check_password_hash

from tests.conftest import CSRF, add_user, run_sql

NEW_USER = {"name": "Neha Test", "email": "neha@demo-firm.test", "whatsapp": "98765 43210",
            "designation": "Article", "role": "staff"}


def post(client, url, data=None):
    return client.post(url, data={"csrf_token": CSRF, **(data or {})})


def temp_password_on(html):
    return html.split('class="temp-password">')[1].split("<")[0]


def test_admin_adds_user_and_sees_password_once(ready_client, app):
    run_sql(app, "INSERT INTO settings (key, value) VALUES ('whatsapp_country_code', '91')")
    response = post(ready_client, "/settings/users/new", NEW_USER)
    assert response.headers["Cache-Control"] == "no-store"
    password = temp_password_on(response.get_data(as_text=True))

    user = run_sql(app, "SELECT * FROM users WHERE email = 'neha@demo-firm.test'")[0]
    assert check_password_hash(user["password_hash"], password)
    assert user["must_change_password"] == 1
    assert user["whatsapp"] == "919876543210"
    assert "Created Staff account for neha@demo-firm.test" in \
        run_sql(app, "SELECT details FROM audit_log WHERE action = 'create'")[0]["details"]


def test_duplicate_email_rejected(ready_client, app):
    add_user(app, "staff", email="neha@demo-firm.test")
    html = post(ready_client, "/settings/users/new", NEW_USER).get_data(as_text=True)
    assert "already has this email" in html


def test_admin_changes_role_and_disables_user(ready_client, app):
    user_id = add_user(app, "staff", email="neha@demo-firm.test", name="Neha Test")
    response = post(ready_client, f"/settings/users/{user_id}/edit", {**NEW_USER, "role": "manager"})
    assert response.headers["Location"].endswith("/settings/users")      # no "active" ticked = disabled
    user = run_sql(app, "SELECT role, active FROM users WHERE id = ?", (user_id,))[0]
    assert (user["role"], user["active"]) == ("manager", 0)
    details = run_sql(app, "SELECT details FROM audit_log WHERE action = 'update'")[0]["details"]
    assert "role: staff -> manager" in details and "disabled" in details


def test_admin_cannot_demote_or_disable_self(app, client, login_as):
    me = login_as("admin", name="Asha Admin", email="asha@demo-firm.test")
    data = {"name": "Asha Admin", "email": "asha@demo-firm.test", "role": "staff"}   # no 'active' either
    html = post(client, f"/settings/users/{me}/edit", data).get_data(as_text=True)
    assert "cannot change your own access level" in html
    assert "cannot disable your own account" in html
    assert run_sql(app, "SELECT role, active FROM users WHERE id = ?", (me,))[0][:] == ("admin", 1)


def test_reset_password(ready_client, app):
    user_id = add_user(app, "staff", email="neha@demo-firm.test")
    html = post(ready_client, f"/settings/users/{user_id}/reset-password").get_data(as_text=True)
    password = temp_password_on(html)
    user = run_sql(app, "SELECT * FROM users WHERE id = ?", (user_id,))[0]
    assert check_password_hash(user["password_hash"], password)
    assert user["must_change_password"] == 1


def test_admin_cannot_reset_own_password_here(app, client, login_as):
    me = login_as("admin")
    response = post(client, f"/settings/users/{me}/reset-password")
    assert response.headers["Location"].endswith(f"/settings/users/{me}/edit")


def test_manager_cannot_manage_users(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/users").status_code == 403
    assert post(client, "/settings/users/new", NEW_USER).status_code == 403
    assert run_sql(app, "SELECT COUNT(*) FROM users WHERE email = 'neha@demo-firm.test'")[0][0] == 0


def test_activity_log_lists_changes(ready_client, app):
    post(ready_client, "/settings/users/new", NEW_USER)
    html = ready_client.get("/settings/activity").get_data(as_text=True)
    assert "Created Staff account for neha@demo-firm.test" in html


def test_unknown_user_gives_not_found(ready_client):
    assert ready_client.get("/settings/users/9999/edit").status_code == 404
