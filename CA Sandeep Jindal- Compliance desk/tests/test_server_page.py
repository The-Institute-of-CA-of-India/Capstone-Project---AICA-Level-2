"""Settings -> Server: the address for other PCs and Stop Compliance Desk (the program has no window).
Stopping is replaced by a pretend function here, so the tests never end the test run."""
import time
from pathlib import Path

from tests.conftest import CSRF, run_sql

PROJECT = Path(__file__).resolve().parent.parent


def test_server_page_shows_address_and_data_folder(ready_client, app):
    app.config["PORT"] = 5000
    html = ready_client.get("/settings/server").get_data(as_text=True)
    assert "http://127.0.0.1:5000" in html and "Data folder" in html
    assert "started from source" in html                            # no stop function in tests / python run.py


def test_stop_needs_confirmation_then_stops(ready_client, app):
    stopped = []
    app.config["STOP_FUNCTION"] = lambda: stopped.append("stopped")
    assert "Stop Compliance Desk" in ready_client.get("/settings/server").get_data(as_text=True)

    page = ready_client.post("/settings/server/stop", data={"csrf_token": CSRF}, follow_redirects=True)
    assert "Tick the box to confirm" in page.get_data(as_text=True) and stopped == []

    page = ready_client.post("/settings/server/stop", data={"csrf_token": CSRF, "confirm": "1"})
    assert "Compliance Desk is stopping" in page.get_data(as_text=True)
    time.sleep(2.5)                                                   # the stop happens a moment after the page
    assert stopped == ["stopped"]
    assert run_sql(app, "SELECT action FROM audit_log ORDER BY id DESC")[0][0] == "server_stop"


def test_only_admin_can_stop(app, client, login_as):
    app.config["STOP_FUNCTION"] = lambda: (_ for _ in ()).throw(AssertionError("must not stop"))
    login_as("manager")
    assert client.get("/settings/server").status_code == 403
    assert client.post("/settings/server/stop", data={"csrf_token": CSRF, "confirm": "1"}).status_code == 403


def test_program_is_built_without_a_window_and_has_a_stop_file():
    assert "console=False" in (PROJECT / "compliance_desk.spec").read_text()
    stop_file = (PROJECT / "tools" / "autostart" / "Stop Compliance Desk.bat").read_text()
    assert 'taskkill /F /IM "Compliance Desk.exe"' in stop_file
