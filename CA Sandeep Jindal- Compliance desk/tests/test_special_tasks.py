"""Special tasks: + Assign, the WhatsApp step, 'WhatsApp opened' on the dashboard, and roles."""
from datetime import date
from urllib.parse import unquote

import pytest

from app import duedates as dd
from tests.conftest import CSRF, add_user, run_sql


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 7))


@pytest.fixture
def setup(app, login_as):
    login_as("manager", name="Asha Manager")
    neha = add_user(app, "staff", name="Neha Test")
    run_sql(app, "UPDATE users SET whatsapp = '919876543210' WHERE id = ?", (neha,))
    run_sql(app, "INSERT INTO clients (name, type) VALUES ('Demo Alpha Traders', 'firm')")
    return {"neha": neha, "client": run_sql(app, "SELECT id FROM clients")[0]["id"]}


def assign(client, setup, **changes):
    data = {"csrf_token": CSRF, "title": "Bank reconciliation", "assigned_to": str(setup["neha"]),
            "due": "2026-12-11", "client_id": str(setup["client"]), "notes": "Before the partner's review"}
    data.update(changes)
    return client.post("/tasks/special/new", data=data)


def test_assign_then_open_whatsapp(setup, app, client):
    response = assign(client, setup)
    task = run_sql(app, "SELECT * FROM tasks")[0]
    assert (task["is_special"], task["assigned_to"], task["notes"]) == (1, setup["neha"], "Before the partner's review")
    assert response.headers["Location"].endswith(f"/tasks/special/{task['id']}/whatsapp")

    # Before WhatsApp is opened, the dashboard says so.
    assert "WhatsApp not sent yet" in client.get("/").get_data(as_text=True)
    step = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Open WhatsApp to Neha" in step and "Hi Neha, a special task has been assigned to you by Asha" in step

    opened = client.post(f"/tasks/special/{task['id']}/whatsapp", data={"csrf_token": CSRF})
    link = opened.headers["Location"]
    assert link.startswith("https://wa.me/919876543210?text=")
    message = unquote(link.split("text=")[1])
    assert "*Bank reconciliation*" in message and "Client: Demo Alpha Traders" in message
    assert "Due: Friday, 11 December 2026" in message and "Notes: Before the partner's review" in message

    status = run_sql(app, "SELECT whatsapp_status FROM tasks")[0][0]
    assert status.startswith("WhatsApp opened · ")
    dashboard = client.get("/").get_data(as_text=True)
    assert "WhatsApp opened · " in dashboard and "Asha → Neha" in dashboard
    assert run_sql(app, "SELECT action FROM audit_log ORDER BY id DESC")[0][0] == "whatsapp_alert"


def test_assign_form_checks(setup, client):
    html = assign(client, setup, title="", assigned_to="", due="").get_data(as_text=True)
    assert "Enter what needs to be done" in html and "Choose who should do it" in html and "Enter the due date" in html


def test_staff_without_whatsapp_number(setup, app, client):
    run_sql(app, "UPDATE users SET whatsapp = NULL WHERE id = ?", (setup["neha"],))
    assign(client, setup)
    task_id = run_sql(app, "SELECT id FROM tasks")[0]["id"]
    assert "has no WhatsApp number" in client.get(f"/tasks/special/{task_id}/whatsapp").get_data(as_text=True)
    link = client.post(f"/tasks/special/{task_id}/whatsapp", data={"csrf_token": CSRF}).headers["Location"]
    assert link.startswith("https://wa.me/?text=")          # WhatsApp will ask to choose the contact


def test_special_task_page_offers_send_again(setup, app, client):
    assign(client, setup)
    task_id = run_sql(app, "SELECT id FROM tasks")[0]["id"]
    client.post(f"/tasks/special/{task_id}/whatsapp", data={"csrf_token": CSRF})
    page = client.get(f"/tasks/{task_id}").get_data(as_text=True)
    assert "Send WhatsApp again" in page and "WhatsApp opened · " in page


def test_staff_cannot_assign(app, client, login_as):
    login_as("staff")
    assert client.get("/tasks/special/new").status_code == 403
    assert "+ Assign" not in client.get("/").get_data(as_text=True)
