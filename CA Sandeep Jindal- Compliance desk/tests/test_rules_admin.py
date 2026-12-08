"""Rules & revised dates and Generate tasks screens, plus tasks created from the client screens."""
from datetime import date

import pytest

from app import duedates as dd
from tests.conftest import CSRF, run_sql
from tests.test_duedates import make_client


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 5))


def rule_id(app, name):
    return run_sql(app, "SELECT id FROM compliance_rules WHERE name = ?", (name,))[0]["id"]


def post(client, url, data=None):
    return client.post(url, data={"csrf_token": CSRF, **(data or {})})


def test_only_admin_opens_rules_screens(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/rules").status_code == 403
    assert client.get("/settings/generate-tasks").status_code == 403


def test_rules_page_lists_rules_in_plain_words(ready_client):
    html = ready_client.get("/settings/rules").get_data(as_text=True)
    assert "29 rules still need checking" in html
    assert "20th of next month" in html and "15 Jun, 15 Sep, 15 Dec, 15 Mar" in html


def test_mark_rule_as_checked(ready_client, app):
    rid = rule_id(app, "GSTR-1 (monthly)")
    post(ready_client, f"/settings/rules/{rid}/checked")
    rule = run_sql(app, "SELECT * FROM compliance_rules WHERE id = ?", (rid,))[0]
    assert rule["needs_verification"] == 0 and rule["notes"].startswith("Checked by")
    assert run_sql(app, "SELECT action FROM audit_log")[-1]["action"] == "verify"


def test_switched_off_rule_creates_no_tasks(ready_client, app):
    make_client(app, ["GSTR-1 (monthly)"])
    post(ready_client, f"/settings/rules/{rule_id(app, 'GSTR-1 (monthly)')}/active")
    html = ready_client.get("/settings/generate-tasks?fy=2026&past=1").get_data(as_text=True)
    assert "Nothing new to create" in html


def test_generate_tasks_for_a_year(ready_client, app):
    make_client(app, ["GSTR-3B (monthly)"])
    html = ready_client.get("/settings/generate-tasks?fy=2026").get_data(as_text=True)
    assert "5 new tasks for FY 2026-27" in html                       # Nov 2026 to Mar 2027 only
    assert "12 new tasks" in ready_client.get("/settings/generate-tasks?fy=2026&past=1").get_data(as_text=True)

    post(ready_client, "/settings/generate-tasks", {"fy": "2026", "past": "1"})
    assert run_sql(app, "SELECT COUNT(*) FROM tasks")[0][0] == 12
    post(ready_client, "/settings/generate-tasks", {"fy": "2026", "past": "1"})     # again: nothing new
    assert run_sql(app, "SELECT COUNT(*) FROM tasks")[0][0] == 12


def test_revised_date_through_the_screen(ready_client, app):
    rid = rule_id(app, "GSTR-1 (monthly)")
    make_client(app, ["GSTR-1 (monthly)"])
    post(ready_client, "/settings/generate-tasks", {"fy": "2026", "past": "1"})

    too_early = post(ready_client, "/settings/revised-dates",
                     {"fy": "2026", "target": f"{rid}|2026-11", "revised_date": "2026-12-10"})
    assert "must be later than the standard date (11 Dec 2026)" in \
        ready_client.get(too_early.headers["Location"]).get_data(as_text=True)

    post(ready_client, "/settings/revised-dates", {"fy": "2026", "target": f"{rid}|2026-11",
                                                   "revised_date": "2026-12-14", "notification_ref": "N/12/2026"})
    task = run_sql(app, "SELECT * FROM tasks WHERE period = '2026-11'")[0]
    assert (task["original_due"], task["revised_due"]) == ("2026-12-11", "2026-12-14")

    page = ready_client.get("/settings/rules").get_data(as_text=True)
    assert "1 open task updated" in page
    assert "Original: 11 Dec 2026" in page and "Revised: Mon, 14 Dec 2026" in page and "Nov 2026" in page

    override_id = run_sql(app, "SELECT id FROM due_date_overrides")[0]["id"]
    post(ready_client, f"/settings/revised-dates/{override_id}/delete")
    assert run_sql(app, "SELECT revised_due FROM tasks WHERE period = '2026-11'")[0][0] is None


def test_adding_a_client_creates_deadlines_and_page_shows_them(ready_client, app):
    gstr3b = rule_id(app, "GSTR-3B (monthly)")
    response = ready_client.post("/clients/new", data={
        "csrf_token": CSRF, "name": "Demo Alpha Traders", "type": "firm", "pan": "ZZZFA1234B",
        "email": "demo.alpha@example.com", "rule_ids": [str(gstr3b)]})
    page = ready_client.get(response.headers["Location"]).get_data(as_text=True)
    assert "5 upcoming deadlines created" in page
    assert "GSTR-3B (monthly) – Nov 2026" in page and "Sun, 20 Dec 2026" in page


def test_import_creates_deadlines(ready_client, app):
    from tests.test_client_import import GOOD, accept_mapping, upload, xlsx_file
    upload(ready_client, xlsx_file([GOOD]))          # GOOD client: TDS = Yes, ITR-3/4
    accept_mapping(ready_client)
    post(ready_client, "/clients/import/confirm")
    assert run_sql(app, "SELECT COUNT(*) FROM tasks")[0][0] > 0
