"""Tasks screen: filters, status changes, remarks, bulk change, new task, boxes settings and roles.
Uses the same known tasks as test_dashboard.py (today = Monday 7 December 2026)."""
import re

from tests.conftest import CSRF, add_user, run_sql
from tests.test_dashboard import fixed_today, known_tasks, module_id  # noqa: F401  (pytest fixtures)


def total(client, url):
    return int(re.search(r'data-total="(\d+)"', client.get(url).get_data(as_text=True)).group(1))


def task_id(app, title_part):
    return run_sql(app, "SELECT id FROM tasks WHERE title LIKE ? ORDER BY id", (f"%{title_part}%",))[0]["id"]


def as_user(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


# ---------------------------------------------------------------- filters

def test_filters(known_tasks, app, client):
    neha, ravi = known_tasks
    gst = module_id(app, "gst_returns")
    assert total(client, "/tasks") == 7                                  # active (task 9 is upcoming)
    assert total(client, "/tasks?status=upcoming") == 0                  # task 9 (Jan) is after this quarter
    assert total(client, "/tasks?status=open") == 8                      # everything not filed
    assert total(client, "/tasks?status=all") == 11
    assert total(client, "/tasks?status=Filed") == 2
    assert total(client, f"/tasks?module={gst}") == 4                     # active GST tasks
    assert total(client, f"/tasks?module={gst}&status=open") == 5
    assert total(client, f"/tasks?staff={ravi}") == 2
    assert total(client, "/tasks?staff=none&status=open") == 1
    assert total(client, "/tasks?month=2027-01") == 0                     # task 9 is still upcoming
    assert total(client, "/tasks?month=2027-01&status=open") == 1
    assert total(client, "/tasks?overdue=1") == 2
    assert total(client, "/tasks?week=1") == 4
    assert total(client, "/tasks?date=2026-12-12") == 1                  # the revised date counts
    assert total(client, "/tasks?q=Demo+Gamma") == 1
    assert total(client, "/tasks?status=all&filed=2026-12") == 2


def test_staff_see_and_change_only_their_tasks(known_tasks, app, client):
    neha, ravi = known_tasks
    as_user(client, neha)
    assert total(client, "/tasks") == 5
    ravis_task = task_id(app, "GSTR-1 (monthly)")
    assert client.get(f"/tasks/{ravis_task}").status_code == 404
    assert client.post(f"/tasks/{ravis_task}/status", data={"csrf_token": CSRF, "status": "Filed"}).status_code == 404
    assert client.get("/tasks/new").status_code == 403


# ---------------------------------------------------------------- status changes

def test_filing_records_the_date_and_reopening_clears_it(known_tasks, app, client):
    tid = task_id(app, "gst_returns task – 2026-12-20")
    client.post(f"/tasks/{tid}/status", data={"csrf_token": CSRF, "status": "Filed"})
    task = run_sql(app, "SELECT * FROM tasks WHERE id = ?", (tid,))[0]
    assert task["status"] == "Filed" and task["completed_at"] is not None
    assert "status Pending -> Filed" in run_sql(app, "SELECT details FROM audit_log ORDER BY id DESC")[0][0]

    client.post(f"/tasks/{tid}/status", data={"csrf_token": CSRF, "status": "In progress"})
    assert run_sql(app, "SELECT completed_at FROM tasks WHERE id = ?", (tid,))[0][0] is None


def test_filing_moves_the_dashboard_numbers(known_tasks, app, client):
    """The check described for the owner: file one task, 'Filed this month' +1 and 'open' -1."""
    from tests.test_dashboard import stats
    before = stats(client.get("/").get_data(as_text=True))
    client.post(f"/tasks/{task_id(app, 'gst_returns task – 2026-12-20')}/status",
                data={"csrf_token": CSRF, "status": "Filed"})
    after = stats(client.get("/").get_data(as_text=True))
    assert int(after["strip-filed"]) == int(before["strip-filed"]) + 1
    assert int(after["box-gst_returns-open"]) == int(before["box-gst_returns-open"]) - 1


def test_task_page_updates_remarks_and_reassigns(known_tasks, app, client):
    neha, ravi = known_tasks
    tid = task_id(app, "gst_returns task – 2026-12-01")
    client.post(f"/tasks/{tid}", data={"csrf_token": CSRF, "status": "Awaiting data",
                                       "remarks": "Waiting for bank statements", "assigned_to": str(ravi)})
    task = run_sql(app, "SELECT * FROM tasks WHERE id = ?", (tid,))[0]
    assert (task["status"], task["remarks"], task["assigned_to"]) == ("Awaiting data", "Waiting for bank statements", ravi)
    page = client.get(f"/tasks/{tid}").get_data(as_text=True)
    assert "Waiting for bank statements" in page and "status Pending -&gt; Awaiting data" in page


def test_staff_cannot_reassign(known_tasks, app, client):
    neha, ravi = known_tasks
    as_user(client, neha)
    tid = task_id(app, "gst_returns task – 2026-12-01")
    client.post(f"/tasks/{tid}", data={"csrf_token": CSRF, "status": "In progress", "remarks": "",
                                       "assigned_to": str(ravi)})
    task = run_sql(app, "SELECT * FROM tasks WHERE id = ?", (tid,))[0]
    assert (task["status"], task["assigned_to"]) == ("In progress", neha)


def test_bulk_change(known_tasks, app, client):
    ids = [r["id"] for r in run_sql(app, "SELECT id FROM tasks WHERE title LIKE 'TDS/TCS payment%'")]
    client.post("/tasks/bulk", data={"csrf_token": CSRF, "status": "Filed", "task_ids": [str(i) for i in ids]})
    assert {r["status"] for r in run_sql(app, "SELECT status FROM tasks WHERE title LIKE 'TDS/TCS payment%'")} == {"Filed"}


def test_staff_bulk_change_skips_other_peoples_tasks(known_tasks, app, client):
    neha, ravi = known_tasks
    as_user(client, neha)
    ravis = task_id(app, "GSTR-1 (monthly)")
    mine = task_id(app, "gst_returns task – 2026-12-01")
    client.post("/tasks/bulk", data={"csrf_token": CSRF, "status": "Closed", "task_ids": [str(ravis), str(mine)]})
    statuses = {r["id"]: r["status"] for r in run_sql(app, "SELECT id, status FROM tasks")}
    assert statuses[mine] == "Closed" and statuses[ravis] == "In progress"


# ---------------------------------------------------------------- new task

def test_manager_creates_a_one_off_task(app, client, login_as):
    login_as("manager")
    staff = add_user(app, "staff", name="Neha Test")
    bad = client.post("/tasks/new", data={"csrf_token": CSRF, "title": "", "due": ""}).get_data(as_text=True)
    assert "Enter what needs to be done" in bad and "Enter the due date" in bad
    client.post("/tasks/new", data={"csrf_token": CSRF, "title": "Bank reconciliation – Demo Alpha",
                                    "due": "2026-12-10", "assigned_to": str(staff), "client_id": "",
                                    "module_id": "", "remarks": ""})
    task = run_sql(app, "SELECT * FROM tasks")[0]
    assert (task["title"], task["original_due"], task["assigned_to"], task["rule_id"]) == \
        ("Bank reconciliation – Demo Alpha", "2026-12-10", staff, None)


def test_partner_has_no_tasks_screen(app, client, login_as):
    login_as("partner")
    assert client.get("/tasks").status_code == 403
    assert client.get("/calendar").status_code == 403


# ---------------------------------------------------------------- dashboard boxes settings

def test_add_custom_box_and_switch_a_box_off(ready_client, app):
    ready_client.post("/settings/boxes/new", data={"csrf_token": CSRF, "name": "Professional tax", "colour": "#0E7490"})
    assert "Professional tax" in ready_client.get("/").get_data(as_text=True)

    keep = [str(r["id"]) for r in run_sql(app, "SELECT id FROM modules WHERE code != 'it_notices'")]
    ready_client.post("/settings/boxes", data={"csrf_token": CSRF, "enabled": keep})
    html = ready_client.get("/").get_data(as_text=True)
    assert 'class="module-name">Income tax notices' not in html and "Professional tax" in html

    duplicate = ready_client.post("/settings/boxes/new", data={"csrf_token": CSRF, "name": "roc filings",
                                                               "colour": "#0E7490"}).get_data(as_text=True)
    assert "There is already a box called" in duplicate


def test_only_admin_manages_boxes(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/boxes").status_code == 403
    assert "Add a box" not in client.get("/").get_data(as_text=True)
