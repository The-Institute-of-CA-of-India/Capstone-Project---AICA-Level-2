"""Licensing: every kind of good and bad licence, the Activation screen, data never deleted, the
renewal banner, the user limit, the clock-back check and the daily re-check.
Licences here are signed with a THROWAWAY test key for a pretend Machine ID (see conftest.py)."""
import importlib.util
import io
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import duedates as dd
from app import licensing, scheduler
from tests.conftest import (CSRF, TEST_MACHINE, TEST_PRIVATE_KEY, add_user, install_licence, make_licence,
                            mark_setup_done, run_sql)

REAL_MACHINE_ID = licensing.machine_id          # kept before the tests swap in a pretend one
TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: TODAY)


def status_for(text, app, last_seen=None, users=1):
    with app.app_context():
        return licensing.evaluate(text, TODAY, last_seen, this_machine=TEST_MACHINE, users=users)


# ---------------------------------------------------------------- the checks

def test_valid_licence(app):
    status = status_for(make_licence(expiry="2027-03-31", max_users=24), app)
    assert status.valid and status.days_left == 114 and status.payload["firm"] == "Demo & Associates"


def test_expiry_day_itself_is_still_valid(app):
    assert status_for(make_licence(expiry="2026-12-07"), app).valid
    expired = status_for(make_licence(expiry="2026-12-06"), app)
    assert not expired.valid and expired.message.startswith("The licence expired on 06 Dec 2026")


def test_licence_for_another_computer(app):
    status = status_for(make_licence(machine="CD-AAAA-BBBB-CCCC-DDDD"), app)
    assert not status.valid and "made for a different computer (Machine ID CD-AAAA-BBBB-CCCC-DDDD)" in status.message


def test_altered_licence_is_refused(app):
    data = json.loads(make_licence(expiry="2027-03-31"))
    data["payload"]["expiry"] = "2099-12-31"                  # someone types a later date by hand
    assert status_for(json.dumps(data), app).reason == "bad_signature"
    data["payload"]["expiry"] = "2027-03-31"
    data["payload"]["max_users"] = 500                        # ...or more users
    assert status_for(json.dumps(data), app).reason == "bad_signature"


def test_licence_signed_by_someone_else_is_refused(app):
    forged = make_licence(private_key=Ed25519PrivateKey.generate())
    assert status_for(forged, app).reason == "bad_signature"


@pytest.mark.parametrize("text", ["not json", "{}", '{"format": "x", "payload": {}, "signature": "abc"}'])
def test_damaged_files(app, text):
    assert status_for(text, app).reason == "damaged"


def test_no_public_key_built_in(app, monkeypatch):
    monkeypatch.setattr(licensing, "PUBLIC_KEY", "")
    assert status_for(make_licence(), app).reason == "no_key"


def test_clock_turned_back(app):
    assert status_for(make_licence(), app, last_seen="2026-12-08").valid          # 1 day: tolerated
    status = status_for(make_licence(), app, last_seen="2026-12-20")
    assert status.reason == "clock" and "earlier than the last time the app was used (20 Dec 2026)" in status.message


# ---------------------------------------------------------------- the gate and the Activation screen

def test_without_a_licence_every_page_goes_to_activation(app, client):
    run_sql(app, "DELETE FROM licence")
    licensing._cache.clear()
    for page in ("/", "/login", "/setup/", "/clients", "/settings/users"):
        assert client.get(page).headers["Location"].endswith("/activate"), page
    html = client.get("/activate").get_data(as_text=True)
    assert TEST_MACHINE in html and "No licence has been activated" in html and "Copy" in html
    assert client.get("/static/css/style.css").status_code == 200


def test_upload_a_licence(app, client):
    run_sql(app, "DELETE FROM licence")
    licensing._cache.clear()
    bad = client.post("/activate", data={"csrf_token": CSRF, "licence": (io.BytesIO(
        make_licence(machine="CD-AAAA-BBBB-CCCC-DDDD").encode()), "licence.key")}, content_type="multipart/form-data")
    assert bad.status_code == 400 and "made for a different computer" in bad.get_data(as_text=True)
    assert run_sql(app, "SELECT COUNT(*) FROM licence")[0][0] == 0

    good = client.post("/activate", data={"csrf_token": CSRF, "licence": (io.BytesIO(
        make_licence(expiry="2027-03-31").encode()), "licence.key")}, content_type="multipart/form-data")
    assert good.status_code == 302
    assert "/setup/" in client.get("/").headers["Location"]         # next comes the setup wizard
    assert "Licence TEST00000001 activated" in run_sql(app, "SELECT details FROM audit_log WHERE action = 'licence'")[0][0]


def test_data_is_never_deleted_when_the_licence_expires(ready_client, app):
    run_sql(app, "INSERT INTO clients (name, type) VALUES ('Demo Alpha Traders', 'firm')")
    install_licence(app, make_licence(expiry="2026-11-30"))
    assert ready_client.get("/clients").headers["Location"].endswith("/activate")
    assert "expired on 30 Nov 2026" in ready_client.get("/activate").get_data(as_text=True)
    install_licence(app, make_licence(expiry="2027-11-30"))           # renewed
    assert "Demo Alpha Traders" in ready_client.get("/clients").get_data(as_text=True)


def test_checked_at_start_up_and_again_each_new_day(app, monkeypatch):
    with app.app_context():
        assert licensing.current_status().valid
        run_sql(app, "UPDATE licence SET licence_text = ?", (make_licence(expiry="2026-12-07"),))
        assert licensing.current_status().valid                       # same day: the earlier check stands
        monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 8))
        assert licensing.current_status().reason == "expired"         # new day: checked again


# ---------------------------------------------------------------- renewal banner

def test_renewal_banner_for_admins_in_the_last_15_days(app, client, login_as):
    install_licence(app, make_licence(expiry="2026-12-17", contact="+91 90000 00000"))
    login_as("admin")
    html = client.get("/").get_data(as_text=True)
    assert "The licence expires in 10 days (17 Dec 2026). Contact +91 90000 00000 to renew." in html
    login_as("staff")
    assert "licence-banner" not in client.get("/").get_data(as_text=True)
    install_licence(app, make_licence(expiry="2027-01-31"))
    login_as("admin")
    assert "licence-banner" not in client.get("/").get_data(as_text=True)


# ---------------------------------------------------------------- user limit

def test_cannot_add_more_users_than_the_licence_allows(app, client, login_as):
    install_licence(app, make_licence(max_users=2))
    login_as("admin")                                                 # user 1
    form = {"csrf_token": CSRF, "name": "Neha Test", "email": "neha@demo-firm.test", "role": "staff"}
    client.post("/settings/users/new", data=form)                    # user 2 - allowed
    html = client.post("/settings/users/new", data=dict(form, email="ravi@demo-firm.test")).get_data(as_text=True)
    assert "Your licence allows 2 active users and 2 are active" in html
    assert run_sql(app, "SELECT COUNT(*) FROM users")[0][0] == 2


def test_re_enabling_counts_too(app, client, login_as):
    install_licence(app, make_licence(max_users=2))
    login_as("admin")
    add_user(app, "staff", email="neha@demo-firm.test")
    old = add_user(app, "staff", email="old@demo-firm.test", active=0)
    html = client.post(f"/settings/users/{old}/edit", data={"csrf_token": CSRF, "name": "Old", "email": "old@demo-firm.test",
                                                            "role": "staff", "active": "1"}).get_data(as_text=True)
    assert "Your licence allows 2 active users" in html


def test_too_many_users_means_restricted_mode(app, client, login_as):
    login_as("admin")
    staff = add_user(app, "staff")
    add_user(app, "staff")
    install_licence(app, make_licence(max_users=2))                   # 3 active, 2 allowed
    assert client.get("/").status_code == 403
    assert "There are 3 active users but the licence allows 2" in client.get("/").get_data(as_text=True)
    assert client.get("/settings/users").status_code == 200           # admins can fix it
    assert client.get("/settings/licence").status_code == 200
    with client.session_transaction() as session:
        session["user_id"] = staff
    assert client.get("/tasks").status_code == 403


def test_setup_wizard_respects_the_limit(app, client):
    from tests.test_setup_wizard import people, run_steps_1_to_5
    install_licence(app, make_licence(max_users=3))
    run_steps_1_to_5(client, partners=people(2, "Partner", "admin"), staff=people(2, "Staff"))
    html = client.get("/setup/finish").get_data(as_text=True)
    assert "You are adding 4 people. Your licence allows 3 active users" in html


# ---------------------------------------------------------------- settings page and jobs

def test_licence_settings_page(app, client, login_as):
    install_licence(app, make_licence(expiry="2027-03-31", max_users=24))
    login_as("admin")
    html = client.get("/settings/licence").get_data(as_text=True)
    assert "Demo &amp; Associates" in html and "1 active of 24 allowed" in html and TEST_MACHINE in html
    login_as("manager")
    assert client.get("/settings/licence").status_code == 403


def test_reminders_pause_without_a_licence_but_backups_run(app):
    ran = []
    install_licence(app, make_licence(expiry="2026-01-01"))

    def reminders_job():
        ran.append("reminders")

    def backup_job():
        ran.append("backup")
    scheduler._run(app, reminders_job)
    scheduler._run(app, backup_job, needs_licence=False)
    assert ran == ["backup"]


# ---------------------------------------------------------------- this PC and the generator

@pytest.mark.skipif(sys.platform != "win32", reason="Machine ID reads the Windows registry")
def test_real_machine_id_format_and_stable():
    first = REAL_MACHINE_ID()
    assert re.fullmatch(r"CD-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}", first)
    assert REAL_MACHINE_ID() == first


GENERATOR = Path(__file__).resolve().parent.parent / "license_generator.py"


@pytest.mark.skipif(not GENERATOR.exists(), reason="license_generator.py has been moved out of the project (correct)")
def test_generator_licences_are_accepted_by_the_app(app):
    spec = importlib.util.spec_from_file_location("license_generator", GENERATOR)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    licence = generator.make_licence(TEST_PRIVATE_KEY, TEST_MACHINE, "Demo & Associates", date(2027, 3, 31), 24, "x")
    assert generator.canonical_bytes(licence["payload"]) == licensing.canonical_bytes(licence["payload"])
    assert status_for(json.dumps(licence), app).valid
    assert generator.inside_project()                                 # it knows it must be moved
