"""Phase 1 checks: database created correctly and every menu page opens."""
from app import db
from app.dashboard import NAV_ITEMS

EXPECTED_TABLES = {
    "firm", "users", "modules", "compliance_rules", "due_date_overrides", "clients",
    "client_compliances", "tasks", "email_templates", "email_log", "notices",
    "settings", "licence", "audit_log",
}


def test_all_tables_created(app):
    conn = db.connect(app.config["DATABASE"])
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    conn.close()
    assert EXPECTED_TABLES <= names


def test_schema_version_recorded(app):
    conn = db.connect(app.config["DATABASE"])
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    conn.close()


def test_default_modules_seeded_once(app):
    # Running the setup a second time (e.g. app restart) must not duplicate the boxes.
    db.init_db(app.config["DATABASE"])
    conn = db.connect(app.config["DATABASE"])
    count = conn.execute("SELECT COUNT(*) FROM modules").fetchone()[0]
    conn.close()
    assert count == len(db.DEFAULT_MODULES) + 3 == 11    # 8 standard + ROC, EPF & ESIC, FCRA (version 5)


def test_every_menu_page_opens(ready_client):
    # ready_client is an Admin, who may open every page.
    for item in NAV_ITEMS:
        response = ready_client.get(item.url)
        assert response.status_code == 200, item.url
        assert item.label.encode() in response.data


def test_dashboard_shows_module_boxes(ready_client):
    html = ready_client.get("/").get_data(as_text=True)
    assert "GST returns" in html and "Income tax notices" in html
    assert "[Your Firm Name] &amp; Co." in html   # placeholder until setup wizard runs


def test_invalid_task_status_rejected(app):
    # The database itself refuses a status that is not in the agreed list.
    import sqlite3
    import pytest
    conn = db.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO tasks (title, status) VALUES ('x', 'Done')")
    conn.close()
