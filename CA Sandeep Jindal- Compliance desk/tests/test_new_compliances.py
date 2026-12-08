"""ROC / LLP / EPF-ESIC / FCRA compliances, the half-yearly pattern, the version 5 upgrade,
"+ Add a compliance", changing one task's due date, and "Upcoming" tasks.
Today is pretended to be Monday 7 December 2026 (FY 2026-27)."""
from datetime import date

import pytest

from app import db as dbmod
from app import duedates as dd
from tests.conftest import CSRF, add_user, run_sql
from tests.test_dashboard import add_task, module_id, stats


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 7))


def rule_id(app, name):
    return run_sql(app, "SELECT id FROM compliance_rules WHERE name = ?", (name,))[0]["id"]


# ---------------------------------------------------------------- half-yearly and the new lists

def test_half_yearly_msme1():
    periods = dd.periods_for("half_yearly:10-31,04-30", 2026)
    assert [(p.key, p.label, p.due) for p in periods] == [
        ("2026-27-H1", "H1 2026-27 (Apr–Sep)", date(2026, 10, 31)),
        ("2026-27-H2", "H2 2026-27 (Oct–Mar)", date(2027, 4, 30))]
    assert dd.describe("half_yearly:10-31,04-30") == "Apr–Sep: 31 Oct; Oct–Mar: 30 Apr"


def test_new_compliances_and_boxes_exist(app):
    boxes = {r["code"]: r["name"] for r in run_sql(app, "SELECT code, name FROM modules")}
    assert (boxes["roc"], boxes["epf_esic"], boxes["fcra"]) == ("ROC filings", "EPF & ESIC", "FCRA")
    rule = run_sql(app, "SELECT * FROM compliance_rules WHERE name = 'MSME-1 (half-yearly)'")[0]
    assert (rule["frequency"], rule["needs_verification"], rule["applies_to"]) == ("half-yearly", 1, "company")
    assert run_sql(app, "SELECT due_rule FROM compliance_rules WHERE name = 'EPF contribution and ECR'")[0][0] == "monthly:15"


def test_client_form_offers_roc_for_a_company(ready_client, app):
    html = ready_client.get("/clients/new").get_data(as_text=True)
    assert "AOC-4 (financial statements)" in html and "EPF contribution and ECR" in html and "FCRA FC-4" in html
    assert "+ ROC company" in html and "+ EPF &amp; ESIC" in html and "+ FCRA" in html
    aoc4, llp11 = rule_id(app, "AOC-4 (financial statements)"), rule_id(app, "LLP Form 11 (annual return)")
    response = ready_client.post("/clients/new", data={
        "csrf_token": CSRF, "name": "Demo Kappa Infra Pvt Ltd", "type": "company", "pan": "ZZZCK1234L",
        "email": "kappa@example.com", "rule_ids": [str(aoc4)]})
    assert response.status_code == 302
    titles = [r["title"] for r in run_sql(app, "SELECT title FROM tasks")]
    assert titles == ["AOC-4 (financial statements) – FY 2025-26"] or "AOC-4 (financial statements) – FY 2026-27" in titles
    bad = ready_client.post("/clients/new", data={
        "csrf_token": CSRF, "name": "Demo Other Pvt Ltd", "type": "company", "pan": "ZZZCO1234L",
        "email": "o@example.com", "rule_ids": [str(llp11)]}).get_data(as_text=True)
    assert "does not apply to a company" in bad                       # LLP forms are only for LLPs


# ---------------------------------------------------------------- the version 5 upgrade

OLD_RULES_TABLE = """CREATE TABLE r_old (id INTEGER PRIMARY KEY, module_id INTEGER NOT NULL REFERENCES modules(id),
 name TEXT NOT NULL, frequency TEXT NOT NULL CHECK (frequency IN ('monthly', 'quarterly', 'yearly', 'one-off')),
 due_rule TEXT NOT NULL, applies_to TEXT, needs_verification INTEGER NOT NULL DEFAULT 1,
 active INTEGER NOT NULL DEFAULT 1, notes TEXT);"""


def test_upgrade_from_version_4_keeps_data_and_reuses_the_roc_box(tmp_path):
    """Build a database as Phase 7-12 left it (version 4, firm's own 'ROC filings' custom box,
    a client ticked for GSTR-1), then start the new version on it."""
    path = str(tmp_path / "v4.db")
    dbmod.init_db(path)
    conn = dbmod.connect(path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("DELETE FROM compliance_rules WHERE module_id IN (SELECT id FROM modules WHERE code IN ('roc','epf_esic','fcra'))")
    conn.execute("DELETE FROM modules WHERE code IN ('roc', 'epf_esic', 'fcra')")
    # Put back the old table definition (without 'half-yearly') the safe SQLite way.
    conn.executescript("BEGIN;" + OLD_RULES_TABLE + "INSERT INTO r_old SELECT * FROM compliance_rules;"
                       "DROP TABLE compliance_rules; ALTER TABLE r_old RENAME TO compliance_rules; COMMIT;")
    conn.execute("INSERT INTO modules (code, name, colour, enabled, is_custom, sort_order) "
                 "VALUES ('custom_ab12', 'ROC filings', '#4F46E5', 1, 1, 9)")
    conn.execute("INSERT INTO clients (name, type) VALUES ('Demo Alpha', 'firm')")
    gstr1 = conn.execute("SELECT id FROM compliance_rules WHERE name = 'GSTR-1 (monthly)'").fetchone()[0]
    conn.execute("INSERT INTO client_compliances (client_id, rule_id) VALUES (1, ?)", (gstr1,))
    conn.execute("PRAGMA user_version = 4")
    conn.commit()
    conn.close()

    dbmod.init_db(path)                                               # the upgrade
    conn = dbmod.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == dbmod.SCHEMA_VERSION
    assert "half-yearly" in conn.execute("SELECT sql FROM sqlite_master WHERE name = 'compliance_rules'").fetchone()[0]
    assert conn.execute("SELECT COUNT(*) FROM compliance_rules").fetchone()[0] == 29
    roc = conn.execute("SELECT * FROM modules WHERE code = 'roc'").fetchone()
    assert (roc["name"], roc["colour"], roc["is_custom"]) == ("ROC filings", "#4F46E5", 0)   # the firm's box, kept
    assert conn.execute("SELECT COUNT(*) FROM modules WHERE name = 'ROC filings'").fetchone()[0] == 1
    assert conn.execute("SELECT rule_id FROM client_compliances").fetchone()[0] == gstr1      # link kept
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()


# ---------------------------------------------------------------- + Add a compliance

def own_rule_form(**changes):
    data = {"csrf_token": CSRF, "name": "Professional tax return", "module_id": "1",
            "applies_to": ["company", "firm"], "pattern": "monthly", "day": "30", "date1": "", "date2": "",
            "date3": "", "date4": "", "action": "save"}
    data.update(changes)
    return data


def test_add_preview_edit_and_delete_own_compliance(ready_client, app):
    preview = ready_client.post("/settings/rules/new", data=own_rule_form(action="preview")).get_data(as_text=True)
    assert "30th of next month" in preview and "Dec 2026 – Sat, 30 Jan 2027" in preview
    assert run_sql(app, "SELECT COUNT(*) FROM compliance_rules WHERE name = 'Professional tax return'")[0][0] == 0

    ready_client.post("/settings/rules/new", data=own_rule_form())
    rule = run_sql(app, "SELECT * FROM compliance_rules WHERE name = 'Professional tax return'")[0]
    assert (rule["due_rule"], rule["frequency"], rule["needs_verification"]) == ("monthly:30", "monthly", 0)
    assert "Professional tax return" in ready_client.get("/clients/new").get_data(as_text=True)
    assert "Your compliance" in ready_client.get("/settings/rules").get_data(as_text=True)

    ready_client.post(f"/settings/rules/{rule['id']}/edit",
                      data=own_rule_form(pattern="half_yearly", date1="31-10", date2="30-04"))
    assert run_sql(app, "SELECT due_rule FROM compliance_rules WHERE id = ?", (rule["id"],))[0][0] == "half_yearly:10-31,04-30"

    ready_client.post(f"/settings/rules/{rule['id']}/delete", data={"csrf_token": CSRF})
    assert run_sql(app, "SELECT COUNT(*) FROM compliance_rules WHERE id = ?", (rule["id"],))[0][0] == 0


def test_own_compliance_checks(ready_client, app):
    html = ready_client.post("/settings/rules/new", data=own_rule_form(
        name="GSTR-1 (monthly)", applies_to=[], pattern="yearly", date1="31-02")).get_data(as_text=True)
    assert "name of a standard compliance" in html and "Tick at least one client type" in html
    assert "Enter 1 date as DD-MM" in html


def test_cannot_delete_own_compliance_with_tasks_or_edit_a_standard_one(ready_client, app):
    ready_client.post("/settings/rules/new", data=own_rule_form())
    rid = rule_id(app, "Professional tax return")
    run_sql(app, "INSERT INTO tasks (title, rule_id, period, original_due) VALUES ('PT – Nov', ?, '2026-11', '2026-12-30')", (rid,))
    page = ready_client.post(f"/settings/rules/{rid}/delete", data={"csrf_token": CSRF}, follow_redirects=True)
    assert "cannot be deleted" in page.get_data(as_text=True)
    assert ready_client.get(f"/settings/rules/{rule_id(app, 'GSTR-1 (monthly)')}/edit").status_code == 404


# ---------------------------------------------------------------- one task's due date

def test_manager_changes_one_tasks_due_date(app, client, login_as):
    login_as("manager")
    run_sql(app, "INSERT INTO tasks (title, original_due) VALUES ('AOC-4 – FY 2025-26', '2026-10-30')")
    tid = run_sql(app, "SELECT id FROM tasks")[0]["id"]
    client.post(f"/tasks/{tid}", data={"csrf_token": CSRF, "status": "Pending", "remarks": "", "assigned_to": "",
                                       "due_date": "2026-11-15"})
    task = run_sql(app, "SELECT * FROM tasks")[0]
    assert (task["original_due"], task["revised_due"]) == ("2026-10-30", "2026-11-15")
    assert "Original: 30 Oct 2026" in client.get(f"/tasks/{tid}").get_data(as_text=True)
    client.post(f"/tasks/{tid}", data={"csrf_token": CSRF, "status": "Pending", "remarks": "", "assigned_to": "",
                                       "due_date": "2026-10-30"})
    assert run_sql(app, "SELECT revised_due FROM tasks")[0][0] is None              # back to the standard date


def test_staff_cannot_change_due_dates(app, client, login_as):
    me = login_as("staff")
    run_sql(app, "INSERT INTO tasks (title, original_due, assigned_to) VALUES ('X', '2026-12-20', ?)", (me,))
    tid = run_sql(app, "SELECT id FROM tasks")[0]["id"]
    client.post(f"/tasks/{tid}", data={"csrf_token": CSRF, "status": "Pending", "remarks": "", "due_date": "2027-01-31"})
    assert run_sql(app, "SELECT revised_due FROM tasks")[0][0] is None


# ---------------------------------------------------------------- Active / Upcoming / Later

@pytest.fixture
def year_of_tasks(app, login_as):
    """Admin logged in; GST tasks spread over the year. Today = 7 Dec 2026 (quarter Oct–Dec)."""
    login_as("admin")
    add_task(app, "gst_returns", "2026-12-20", title="Due this month")
    add_task(app, "gst_returns", "2027-01-31", title="Due next quarter")
    add_task(app, "gst_returns", "2027-07-31", title="ITR far away")
    add_task(app, "gst_returns", "2027-03-15", "In progress", title="Started early")
    return app


def test_only_this_month_is_active_and_later_quarters_are_hidden(year_of_tasks, client):
    s = stats(client.get("/").get_data(as_text=True))
    assert s["box-gst_returns-open"] == "2"                          # this month's + the started one
    assert "box-gst_returns-upcoming" not in s                       # December is the quarter's last month
    page = client.get("/tasks").get_data(as_text=True)
    assert "Due this month" in page and "Started early" in page
    assert "Due next quarter" not in page and "ITR far away" not in page
    everything = client.get("/tasks?status=open").get_data(as_text=True)
    assert "ITR far away" in everything and 'st-upcoming">Later' in everything


def test_view_moves_on_with_the_month_and_quarter(year_of_tasks, client, monkeypatch):
    # (Time only moves forwards here: turning the clock back would trip the licence's clock check.)
    monkeypatch.setattr(dd, "today", lambda: date(2026, 11, 2))      # November: December is later this quarter
    s = stats(client.get("/").get_data(as_text=True))
    assert (s["box-gst_returns-open"], s["box-gst_returns-upcoming"]) == ("1", "1 upcoming")
    assert 'st-upcoming">Upcoming' in client.get("/tasks?status=upcoming").get_data(as_text=True)

    monkeypatch.setattr(dd, "today", lambda: date(2027, 1, 1))       # 1 January: new month AND new quarter
    s = stats(client.get("/").get_data(as_text=True))
    assert s["box-gst_returns-open"] == "3"                          # Jan task + overdue Dec task + started one
    upcoming = client.get("/tasks?status=upcoming").get_data(as_text=True)
    assert "Started early" not in upcoming                           # started work is always active


def test_quarter_and_month_ends():
    from app.tasks import month_end, quarter_end
    assert (month_end(date(2027, 2, 10)), quarter_end(date(2027, 2, 10))) == ("2027-02-28", "2027-03-31")
    assert (month_end(date(2026, 5, 1)), quarter_end(date(2026, 5, 1))) == ("2026-05-31", "2026-06-30")


def test_calendar_shows_only_the_current_month(year_of_tasks, client):
    html = client.get("/calendar?month=2027-07").get_data(as_text=True)    # asking for July is ignored
    assert "December 2026" in html and "ITR far away" not in html
    assert "Previous month" not in html and "Next month" not in html


def test_client_page_hides_deadlines_after_this_quarter(year_of_tasks, client, app):
    client_id = run_sql(app, "SELECT id FROM clients")[0]["id"]
    html = client.get(f"/clients/{client_id}").get_data(as_text=True)
    assert "Due this month" in html and "Started early" in html and "ITR far away" not in html
