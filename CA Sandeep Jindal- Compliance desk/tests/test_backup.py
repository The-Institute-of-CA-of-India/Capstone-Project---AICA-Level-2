"""Google Drive backup and restore. Real backup files are made in a temporary 'Drive' folder."""
import shutil
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app import backup, scheduler
from app import duedates as dd
from tests.conftest import CSRF, run_sql


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 7))


@pytest.fixture
def drive(app, ready_client, tmp_path_factory):
    """A separate folder standing in for 'G:\\My Drive\\Compliance Desk Backups'."""
    folder = tmp_path_factory.mktemp("drive")
    run_sql(app, "INSERT OR REPLACE INTO settings (key, value) VALUES ('backup_folder', ?)", (str(folder),))
    return folder


def daily_files(folder):
    return sorted(p.name for p in Path(folder).iterdir() if backup.DAILY_NAME.match(p.name))


def test_back_up_now_makes_a_checked_copy(drive, app, ready_client):
    run_sql(app, "INSERT INTO clients (name, type) VALUES ('Demo Alpha Traders', 'firm')")
    page = ready_client.post("/settings/backup/now", data={"csrf_token": CSRF}, follow_redirects=True)
    assert "Backed up to compliance-" in page.get_data(as_text=True)
    [name] = daily_files(drive)
    copy = sqlite3.connect(drive / name)
    assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert copy.execute("SELECT name FROM clients").fetchone()[0] == "Demo Alpha Traders"
    copy.close()
    assert not list(drive.glob("*.tmp"))                                  # no half-written file left behind
    assert 'class="backup-status"' in ready_client.get("/").get_data(as_text=True)   # sidebar: "Backed up · <time>"


def test_daily_run_once_a_day(drive, app):
    with app.test_request_context():
        assert backup.run_backup().startswith("Backed up to")
        assert backup.run_backup() == "Already backed up today."


def test_folder_problems(app, ready_client, tmp_path):
    run_sql(app, "INSERT OR REPLACE INTO settings (key, value) VALUES ('backup_folder', 'Z:\\no\\such\\folder')")
    with app.test_request_context():
        assert "does not exist" in backup.run_backup(force=True)
        data_folder = str(Path(app.config["DATABASE"]).parent)          # the live data's own folder
        assert "must not be inside the app's data folder" in backup.folder_problem(data_folder)


def test_only_the_newest_30_are_kept(drive):
    for i in range(33):                                                  # 33 daily backups, 1 Nov to 3 Dec
        day = date(2026, 11, 1) + timedelta(days=i)
        (drive / f"compliance-{day.isoformat()}_2000.db").write_bytes(b"x")
    (drive / "compliance-before-restore-2026-01-01_120000.db").write_bytes(b"x")   # never pruned
    removed = backup.prune(drive)
    assert removed == 3 and len(daily_files(drive)) == 30
    assert "compliance-2026-11-01_2000.db" not in daily_files(drive)       # the oldest went
    assert (drive / "compliance-before-restore-2026-01-01_120000.db").exists()


# ---------------------------------------------------------------- restore

def make_backup_with(app, drive, client_name):
    run_sql(app, "INSERT INTO clients (name, type) VALUES (?, 'firm')", (client_name,))
    with app.test_request_context():
        backup.run_backup(force=True)
    return daily_files(drive)[-1]


def test_restore_brings_back_the_backup_after_a_safety_copy(drive, app, ready_client):
    name = make_backup_with(app, drive, "Demo Alpha Traders")
    run_sql(app, "INSERT INTO clients (name, type) VALUES ('Demo Added Later', 'firm')")

    page = ready_client.get(f"/settings/backup/restore/{name}").get_data(as_text=True)
    assert "Type RESTORE to confirm" in page and "In this backup" in page

    wrong = ready_client.post(f"/settings/backup/restore/{name}", data={"csrf_token": CSRF, "confirm": "yes"})
    assert "Type RESTORE" in wrong.get_data(as_text=True)
    assert len(run_sql(app, "SELECT id FROM clients")) == 2                  # nothing changed

    ready_client.post(f"/settings/backup/restore/{name}", data={"csrf_token": CSRF, "confirm": "RESTORE"})
    assert [r["name"] for r in run_sql(app, "SELECT name FROM clients")] == ["Demo Alpha Traders"]
    [safety] = [p for p in drive.iterdir() if backup.SAFETY_NAME.match(p.name)]
    saved = sqlite3.connect(safety)
    assert saved.execute("SELECT COUNT(*) FROM clients").fetchone()[0] == 2  # the pre-restore data is safe
    saved.close()
    assert "restored the backup" in run_sql(app, "SELECT details FROM audit_log WHERE action = 'restore'")[0][0]


def test_newer_version_backup_is_refused(drive, app, ready_client):
    name = make_backup_with(app, drive, "Demo Alpha Traders")
    newer = "compliance-2026-12-31_2000.db"
    shutil.copy(drive / name, drive / newer)
    conn = sqlite3.connect(drive / newer)
    conn.execute("PRAGMA user_version = 99")
    conn.commit()
    conn.close()
    page = ready_client.post(f"/settings/backup/restore/{newer}", data={"csrf_token": CSRF, "confirm": "RESTORE"})
    assert "made by a newer version" in page.get_data(as_text=True)


def test_names_outside_the_backup_folder_are_refused(drive, ready_client):
    assert ready_client.get("/settings/backup/restore/..%5C..%5Cdata%5Ccompliance.db").status_code == 404
    assert ready_client.get("/settings/backup/restore/notes.txt").status_code == 404


def test_only_admin_uses_backup(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/backup").status_code == 403
    assert client.post("/settings/backup/now", data={"csrf_token": CSRF}).status_code == 403


# ---------------------------------------------------------------- scheduler

def test_backup_catch_up_and_all_jobs(app, monkeypatch):
    assert backup_late("20:00", 21) and not backup_late("20:00", 19)
    monkeypatch.setattr(scheduler, "_now", lambda: datetime(2026, 12, 7, 7, 0))   # early: no catch-ups
    try:
        jobs = {j.id for j in scheduler.start_scheduler(app).get_jobs()}
        assert jobs == {scheduler.DAILY_REMINDERS, scheduler.DAILY_BACKUP, scheduler.INBOX_CHECK,
                        scheduler.LICENCE_CHECK}
    finally:
        scheduler.stop_scheduler()


def backup_late(time_text, hour):
    return scheduler.backup_is_late(datetime(2026, 12, 7, hour, 0), time_text)
