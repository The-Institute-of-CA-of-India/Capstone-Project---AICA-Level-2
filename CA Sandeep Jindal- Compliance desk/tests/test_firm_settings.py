"""Settings -> Firm details: same checks as the setup wizard, changes logged, Admin only."""
from tests.conftest import CSRF, run_sql
from tests.test_validators import make_gstin

FIRM = {"name": "Demo & Associates", "frn": "012345C", "gstin": "", "pan": "ZZZFA1234B",
        "email": "office@demo-firm.test", "phone": "+91 22 1234 5678", "address": "1 Test Street", "start_fy": "2026-27"}


def test_admin_edits_firm_details(ready_client, app):
    run_sql(app, "INSERT INTO firm (id, name, email, start_fy) VALUES (1, 'Old Name', 'old@demo-firm.test', '2026-27')")
    page = ready_client.get("/settings/firm").get_data(as_text=True)
    assert 'value="Old Name"' in page

    gstin = make_gstin("27ZZZFA1234B1Z")
    ready_client.post("/settings/firm", data={"csrf_token": CSRF, **FIRM, "gstin": gstin})
    firm = run_sql(app, "SELECT * FROM firm")[0]
    assert (firm["name"], firm["gstin"], firm["pan"]) == ("Demo & Associates", gstin, "ZZZFA1234B")
    assert "name: Old Name -> Demo & Associates" in run_sql(
        app, "SELECT details FROM audit_log WHERE table_name = 'firm'")[0][0]
    assert "Demo &amp; Associates" in ready_client.get("/").get_data(as_text=True)      # sidebar shows it


def test_firm_details_are_checked(ready_client, app):
    run_sql(app, "INSERT INTO firm (id, name, email, start_fy) VALUES (1, 'Old Name', 'old@demo-firm.test', '2026-27')")
    html = ready_client.post("/settings/firm", data={"csrf_token": CSRF, **FIRM, "pan": "BAD", "email": "x"}).get_data(as_text=True)
    assert "PAN should look like" in html and "valid office email" in html
    assert run_sql(app, "SELECT name FROM firm")[0][0] == "Old Name"


def test_only_admin_edits_firm_details(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/firm").status_code == 403
