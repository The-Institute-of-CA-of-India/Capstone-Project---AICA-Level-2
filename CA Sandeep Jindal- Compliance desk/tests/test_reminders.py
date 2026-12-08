"""Daily reminders: who gets what, one email per person, test mode, 'already sent today',
the Reminders settings page and the scheduler. No real email is sent (pretend Gmail).

Today is pretended to be Monday 7 December 2026; reminder days are 15, 7, 3, 1 and 0.
Neha's open tasks and whether her reminder includes them:
   1 Dec  overdue (6 days late)            yes
   7 Dec  today                            yes
   8 Dec  in 1 day                         yes
   9 Dec  in 2 days                        no  (2 is not a reminder day)
  10 Dec  in 3 days                        yes
   5 Dec  revised to 14 Dec (in 7 days)    yes, and NOT overdue
  22 Dec  in 15 days                       yes
  23 Dec  in 16 days                       no
  20 Nov  but Filed                        no  (done)
"""
from datetime import date, datetime

import pytest

from app import duedates as dd
from app import reminders, scheduler
from tests.conftest import CSRF, add_user, run_sql

GMAIL = "demo.firm@gmail.com"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 7))


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(reminders, "send_email", lambda *a, **k: sent.append(k))
    return sent


@pytest.fixture
def people(app, login_as, monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", GMAIL)
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdefghijklmnop")
    login_as("admin", name="Asha Admin")
    ids = {
        "neha": add_user(app, "staff", name="Neha Test", email="neha@demo-firm.test"),
        "ravi": add_user(app, "staff", name="Ravi Test", email="ravi@demo-firm.test"),
        "mgr": add_user(app, "manager", name="Meera Manager", email="meera@demo-firm.test"),
        "partner": add_user(app, "partner", name="Pat Partner", email="pat@demo-firm.test"),
    }
    run_sql(app, "INSERT INTO firm (id, name) VALUES (1, 'Demo & Associates')")
    run_sql(app, "INSERT INTO clients (name, type) VALUES ('Demo Alpha Traders', 'firm')")

    def task(who, due, status="Pending", revised=None, title=None):
        run_sql(app, "INSERT INTO tasks (client_id, title, original_due, revised_due, status, assigned_to) "
                     "VALUES (1, ?, ?, ?, ?, ?)", (title or f"Task {due}", due, revised, status, ids[who]))

    for due in ("2026-12-01", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-22", "2026-12-23"):
        task("neha", due)
    task("neha", "2026-12-05", revised="2026-12-14", title="Revised task")
    task("neha", "2026-11-20", status="Filed")
    task("ravi", "2026-12-09")                       # nothing on a reminder day -> no email
    task("mgr", "2026-11-30")                        # overdue -> email
    task("partner", "2026-12-07")                    # partners never get reminders
    return ids


def test_who_gets_what(people, app):
    with app.app_context():
        result = {e["user"]["name"]: e for e in reminders.build_reminders(date(2026, 12, 7))}
    assert set(result) == {"Neha Test", "Meera Manager"}
    neha = result["Neha Test"]
    assert [t["original_due"] for t in neha["overdue"]] == ["2026-12-01"]
    assert {days: [t["due"] for t in tasks] for days, tasks in neha["due"].items()} == {
        0: ["2026-12-07"], 1: ["2026-12-08"], 3: ["2026-12-10"], 7: ["2026-12-14"], 15: ["2026-12-22"]}


def test_one_email_per_person_with_grouped_lines(people, app, outbox):
    run_sql(app, "INSERT INTO settings (key, value) VALUES ('email_test_mode', '0')")
    with app.app_context():
        assert reminders.send_reminders(force=True) == "2 reminder emails sent"
    assert sorted(m["to"] for m in outbox) == ["meera@demo-firm.test", "neha@demo-firm.test"]
    neha = next(m for m in outbox if m["to"] == "neha@demo-firm.test")
    assert neha["subject"] == "Your compliance reminders – Mon, 7 Dec 2026 (5 due soon, 1 overdue)"
    body = neha["body"]
    assert body.startswith("Hello Neha,")
    assert "OVERDUE (1)\n• Task 2026-12-01 · Demo Alpha Traders · was due Tue, 1 Dec 2026 (6 days late)" in body
    assert "DUE TODAY (1)" in body and "DUE IN 1 DAY – Tue, 8 Dec 2026 (1)" in body
    assert "• Revised task · Demo Alpha Traders (revised date)" in body
    assert "2026-12-09" not in body and "2026-12-23" not in body
    assert run_sql(app, "SELECT COUNT(*) FROM email_log")[0][0] == 2


def test_test_mode_sends_to_the_test_address(people, app, outbox):
    with app.app_context():
        reminders.send_reminders(force=True)          # test mode is on by default
    assert {m["to"] for m in outbox} == {GMAIL}
    assert all(m["subject"].startswith("[TEST – meant for") for m in outbox)


def test_daily_run_never_sends_twice_in_a_day(people, app, outbox):
    with app.app_context():
        assert "2 reminder emails sent" in reminders.send_reminders()
        assert reminders.send_reminders() == "Already sent today."
        assert "2 reminder emails sent" in reminders.send_reminders(force=True)   # the button always sends
    assert len(outbox) == 4


def test_switched_off(people, app, outbox):
    run_sql(app, "INSERT INTO settings (key, value) VALUES ('reminders_enabled', '0')")
    with app.app_context():
        assert reminders.send_reminders() == "Daily reminders are switched off."
    assert outbox == []


def test_nothing_sent_without_gmail(people, app, outbox, monkeypatch):
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "")
    with app.app_context():
        assert "Gmail is not set up" in reminders.send_reminders()
    assert outbox == [] and run_sql(app, "SELECT value FROM settings WHERE key = 'last_reminder_date'") == []


def test_one_failure_does_not_stop_the_others(people, app, monkeypatch):
    sent = []

    def flaky(*a, **k):
        if "Meera" in k["body"]:
            raise reminders.EmailError("Gmail refused the email.")
        sent.append(k)
    monkeypatch.setattr(reminders, "send_email", flaky)
    with app.app_context():
        result = reminders.send_reminders(force=True)
    assert result.startswith("1 reminder email sent") and "1 failed" in result and len(sent) == 1


# ---------------------------------------------------------------- settings page

def test_reminders_page_preview_and_send_now(people, app, client, outbox):
    html = client.get("/settings/reminders").get_data(as_text=True)
    assert f'data-preview-person="{people["neha"]}"' in html and f'data-preview-person="{people["ravi"]}"' not in html
    page = client.post("/settings/reminders/send-now", data={"csrf_token": CSRF}, follow_redirects=True)
    assert "2 reminder emails sent (test mode)" in page.get_data(as_text=True)
    assert len(outbox) == 2


def test_save_reminder_settings(people, app, client):
    client.post("/settings/reminders", data={"csrf_token": CSRF, "enabled": "1", "time": "08:30", "days": ["7", "1"]})
    settings = {r["key"]: r["value"] for r in run_sql(app, "SELECT key, value FROM settings")}
    assert (settings["reminder_time"], settings["reminder_days"]) == ("08:30", "7,1")
    bad = client.post("/settings/reminders", data={"csrf_token": CSRF, "time": "25:00"}).get_data(as_text=True)
    assert "HH:MM" in bad and "at least one reminder day" in bad


def test_only_admin_sees_reminder_settings(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/reminders").status_code == 403


# ---------------------------------------------------------------- the scheduler

def test_catch_up_window():
    assert scheduler.should_catch_up(datetime(2026, 12, 7, 9, 30), "09:00")
    assert scheduler.should_catch_up(datetime(2026, 12, 7, 11, 59), "09:00")
    assert not scheduler.should_catch_up(datetime(2026, 12, 7, 8, 59), "09:00")
    assert not scheduler.should_catch_up(datetime(2026, 12, 7, 12, 0), "09:00")


def test_scheduler_starts_once_and_follows_time_changes(app, monkeypatch):
    monkeypatch.setattr(scheduler, "_now", lambda: datetime(2026, 12, 7, 7, 0))     # before 9: no catch-up
    try:
        first = scheduler.start_scheduler(app)
        assert scheduler.start_scheduler(app) is first                             # never two schedulers
        job = first.get_job(scheduler.DAILY_REMINDERS)
        assert str(job.trigger) == "cron[hour='9', minute='0']"
        assert first.get_job("catch_up_reminders") is None
        scheduler.reschedule("08:15")
        assert str(first.get_job(scheduler.DAILY_REMINDERS).trigger) == "cron[hour='8', minute='15']"
    finally:
        scheduler.stop_scheduler()
