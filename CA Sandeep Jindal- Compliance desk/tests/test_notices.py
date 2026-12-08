"""Notices register: the linked task follows the next date (reply -> hearing -> done), checks and roles.
Today is pretended to be Monday 7 December 2026. All data is fictional."""
from datetime import date

import pytest

from app import duedates as dd
from tests.conftest import CSRF, add_user, run_sql


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 7))


@pytest.fixture
def setup(app, login_as):
    """Admin logged in; one client assigned to staff member Neha."""
    login_as("admin")
    neha = add_user(app, "staff", name="Neha Test")
    run_sql(app, "INSERT INTO clients (name, type, assigned_user_id) VALUES ('Demo Alpha Traders', 'firm', ?)", (neha,))
    client_id = run_sql(app, "SELECT id FROM clients")[0]["id"]
    return {"neha": neha, "client": client_id}


def notice_form(setup, **changes):
    data = {"csrf_token": CSRF, "client_id": str(setup["client"]), "module": "GST",
            "reference_no": "asmt-10/2026/0123", "section": "ASMT-10", "date_received": "2026-11-28",
            "reply_due": "2026-12-12", "hearing_date": "2026-12-20", "assigned_to": str(setup["neha"]),
            "status": "Open", "remarks": ""}
    data.update(changes)
    return data


def add_notice(client, setup, **changes):
    return client.post("/notices/new", data=notice_form(setup, **changes))


def notice_and_task(app):
    notice = run_sql(app, "SELECT * FROM notices")[0]
    task = run_sql(app, "SELECT * FROM tasks WHERE id = ?", (notice["task_id"],))[0]
    return notice, task


def as_user(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


# ---------------------------------------------------------------- adding a notice

def test_adding_a_notice_creates_its_reply_task(setup, app, client):
    assert "/notices/" in add_notice(client, setup).headers["Location"]
    notice, task = notice_and_task(app)
    assert (notice["status"], notice["reference_no"]) == ("Open", "ASMT-10/2026/0123")
    assert task["title"] == "Reply to GST notice ASMT-10/2026/0123 – Demo Alpha Traders"
    assert (task["original_due"], task["status"], task["assigned_to"]) == ("2026-12-12", "Pending", setup["neha"])
    box = run_sql(app, "SELECT code FROM modules WHERE id = ?", (task["module_id"],))[0]["code"]
    assert box == "gst_notices"
    # The dashboard's GST notices box counts it.
    assert 'data-stat="box-gst_notices-open">1<' in client.get("/").get_data(as_text=True)


def test_income_tax_notice_with_only_a_hearing(setup, app, client):
    add_notice(client, setup, module="IT", reference_no="", section="Sec 143(2)", reply_due="")
    _, task = notice_and_task(app)
    assert task["title"] == "Hearing – Income-tax notice – Demo Alpha Traders"
    assert task["original_due"] == "2026-12-20"


def test_notice_form_checks(setup, client):
    html = add_notice(client, setup, client_id="", reply_due="", hearing_date="").get_data(as_text=True)
    assert "Choose the client" in html and "Enter the reply due date or the hearing date" in html
    html = add_notice(client, setup, reply_due="2026-11-01").get_data(as_text=True)
    assert "cannot be before the date the notice was received" in html


# ---------------------------------------------------------------- the task follows the next date

def test_filing_the_reply_task_moves_notice_to_its_hearing_then_closes_it(setup, app, client):
    add_notice(client, setup)
    _, task = notice_and_task(app)
    as_user(client, setup["neha"])                                   # staff do the work through the task
    client.post(f"/tasks/{task['id']}/status", data={"csrf_token": CSRF, "status": "Filed"})
    notice, task = notice_and_task(app)
    assert notice["status"] == "Reply filed"
    assert task["title"].startswith("Hearing – GST notice") and task["original_due"] == "2026-12-20"
    assert task["status"] == "Pending"

    client.post(f"/tasks/{task['id']}/status", data={"csrf_token": CSRF, "status": "Filed"})
    notice, task = notice_and_task(app)
    assert notice["status"] == "Closed" and task["status"] == "Closed"


def test_reply_filed_without_hearing_marks_task_filed(setup, app, client):
    add_notice(client, setup, hearing_date="")
    notice, _ = notice_and_task(app)
    client.post(f"/notices/{notice['id']}/edit", data=notice_form(setup, hearing_date="", status="Reply filed"))
    _, task = notice_and_task(app)
    assert task["status"] == "Filed" and task["completed_at"] is not None


def test_editing_dates_and_staff_updates_the_task(setup, app, client):
    add_notice(client, setup)
    ravi = add_user(app, "staff", name="Ravi Test")
    notice, _ = notice_and_task(app)
    client.post(f"/notices/{notice['id']}/edit", data=notice_form(setup, reply_due="2026-12-15", assigned_to=str(ravi)))
    _, task = notice_and_task(app)
    assert (task["original_due"], task["assigned_to"]) == ("2026-12-15", ravi)
    assert "reply due: 2026-12-12 -> 2026-12-15" in \
        run_sql(app, "SELECT details FROM audit_log WHERE table_name = 'notices' AND action = 'update'")[0][0]


def test_closing_the_notice_closes_the_task(setup, app, client):
    add_notice(client, setup)
    notice, _ = notice_and_task(app)
    client.post(f"/notices/{notice['id']}/edit", data=notice_form(setup, status="Closed"))
    _, task = notice_and_task(app)
    assert task["status"] == "Closed"
    assert "Demo Alpha" not in client.get("/notices").get_data(as_text=True).split("<tbody>")[-1]   # hidden by default


# ---------------------------------------------------------------- who sees what

def test_staff_see_only_their_clients_notices_read_only(setup, app, client):
    add_notice(client, setup)
    other = add_user(app, "staff")
    run_sql(app, "INSERT INTO clients (name, type, assigned_user_id) VALUES ('Demo Other', 'firm', ?)", (other,))
    other_client = run_sql(app, "SELECT id FROM clients WHERE name = 'Demo Other'")[0]["id"]
    add_notice(client, setup, client_id=str(other_client), assigned_to=str(other), reference_no="X-2")
    mine, theirs = (r["id"] for r in run_sql(app, "SELECT id FROM notices ORDER BY id"))

    as_user(client, setup["neha"])
    html = client.get("/notices").get_data(as_text=True)
    assert "Demo Alpha Traders" in html and "Demo Other" not in html and "+ Add notice" not in html
    assert client.get(f"/notices/{mine}").status_code == 200
    assert client.get(f"/notices/{theirs}").status_code == 404
    assert client.get("/notices/new").status_code == 403
    assert client.get(f"/notices/{mine}/edit").status_code == 403


def test_partner_has_no_notices_screen(app, client, login_as):
    login_as("partner")
    assert client.get("/notices").status_code == 403


def test_client_page_lists_notices(setup, client):
    add_notice(client, setup)
    html = client.get(f"/clients/{setup['client']}").get_data(as_text=True)
    assert "ASMT-10/2026/0123" in html and "+ Add notice" in html
