"""Reports: summaries (incl. on time / late) and the three Excel downloads.
Uses the known tasks from test_dashboard.py; today = Monday 7 December 2026, so the default
range is FY 2026-27 (1 Apr 2026 to 31 Mar 2027) and all 11 known tasks fall in it."""
import io
from datetime import datetime

from openpyxl import load_workbook

from app import reports
from tests.conftest import add_user, run_sql
from tests.test_dashboard import fixed_today, known_tasks, module_id  # noqa: F401  (pytest fixtures)


def workbook(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return load_workbook(io.BytesIO(response.data))


def test_summary_by_box_including_on_time_and_late(known_tasks, app):
    with app.test_request_context():
        rows = {r["name"]: dict(r) for r in reports.summary_by_box(reports.read_filters({}))}
    # GST: 7 tasks; 5 open, 2 overdue; filed: task 5 (late: filed 3 Dec, due 20 Nov), task 6 (on time).
    assert rows["GST returns"] == {**rows["GST returns"], "total": 7, "open_count": 5, "overdue": 2,
                                   "done": 2, "on_time": 1, "late": 1}
    # TDS: 4 tasks; 3 open; 1 closed on its due date = on time.
    assert rows["TDS returns"] == {**rows["TDS returns"], "total": 4, "open_count": 3, "overdue": 0,
                                   "done": 1, "on_time": 1, "late": 0}


def test_summary_by_staff(known_tasks, app):
    with app.test_request_context():
        rows = {r["name"]: r["total"] for r in reports.summary_by_staff(reports.read_filters({}))}
    # Neha: tasks 1, 2, 5 and the three TDS = 6. Ravi: 3, 4 and the closed TDS = 3. Not assigned: 6 and 9 = 2.
    assert rows == {"Neha Test": 6, "Ravi Test": 3, "Not assigned": 2}


def test_reports_page_shows_both_summaries(known_tasks, client):
    html = client.get("/reports").get_data(as_text=True)
    assert "1 Apr 2026 to 31 Mar 2027 · 11 tasks" in html
    assert "By box" in html and "By staff" in html and "Neha Test" in html


def test_tasks_excel(known_tasks, app, client):
    wb = workbook(client, "/reports/tasks.xlsx")
    assert wb.sheetnames == ["Tasks", "By box", "By staff"]
    ws = wb["Tasks"]
    headers = [c.value for c in ws[1]]
    assert headers[:5] == ["Client", "PAN", "GSTIN", "Box", "Task"] and "Overdue" in headers
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(rows) == 11
    due_used = headers.index("Due date used")
    assert all(isinstance(r[due_used], datetime) for r in rows)          # real Excel dates
    assert sum(1 for r in rows if r[headers.index("Overdue")] == "Yes") == 2
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref
    assert "Downloaded tasks report" in run_sql(app, "SELECT details FROM audit_log ORDER BY id DESC")[0][0]


def test_tasks_excel_follows_filters(known_tasks, app, client):
    gst = module_id(app, "gst_returns")
    rows = list(workbook(client, f"/reports/tasks.xlsx?module={gst}&status=open")["Tasks"].iter_rows(min_row=2))
    assert len(rows) == 5


def test_notices_and_clients_excel(known_tasks, app, client):
    client_id = run_sql(app, "SELECT id FROM clients LIMIT 1")[0]["id"]
    run_sql(app, "INSERT INTO notices (client_id, module, reference_no, reply_due) VALUES (?, 'GST', 'ASMT-1', '2026-12-12')",
            (client_id,))
    notices = list(workbook(client, "/reports/notices.xlsx")["Notices"].iter_rows(min_row=2, values_only=True))
    assert len(notices) == 1 and notices[0][3] == "GST notice" and notices[0][4] == "ASMT-1"
    clients = list(workbook(client, "/reports/clients.xlsx")["Clients"].iter_rows(min_row=2, values_only=True))
    assert len(clients) == 4                                             # Alpha, Beta, Gamma, Delta


def test_who_can_open_reports(app, client, login_as):
    login_as("partner")
    assert client.get("/reports").status_code == 200
    assert client.get("/reports/tasks.xlsx").status_code == 200
    login_as("staff")
    assert client.get("/reports").status_code == 403
    assert client.get("/reports/clients.xlsx").status_code == 403
