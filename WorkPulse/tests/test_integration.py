"""Server sync (real uvicorn on localhost), browser bridge, reports and data management."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path

import pytest

from workpulse.analytics import Analytics, Period
from workpulse.browser_bridge import BrowserBridge
from workpulse.classifier import Classifier
from workpulse.config import Paths
from workpulse.data_manager import DataManager
from workpulse.database import Database
from workpulse.reports import ReportGenerator
from workpulse.settings import Settings
from workpulse.sync import SyncClient, SyncError
from workpulse.tracker import ActivityTracker

from .fakes import FakeClock, FakeProvider, run

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def populated(tmp_path):
    db = Database(tmp_path / "w.db")
    st = Settings(db)
    clock = FakeClock(datetime.combine(date.today(), datetime.min.time()).timestamp() + 9 * 3600)
    prov = FakeProvider()
    tr = ActivityTracker(db, st, Classifier(db), provider=prov, clock=clock)
    for exe, title, secs in [("excel.exe", "Plan.xlsx - Excel", 600), ("chrome.exe", "Cats - YouTube - Google Chrome", 300),
                             ("winword.exe", "Memo.docx - Word", 400)]:
        prov.focus(exe, title, pid=hash(exe) % 1000)
        run(tr, clock, secs, step=5)
    tr.stop()
    yield db, st, tmp_path
    db.close()


def test_server_sync_roundtrip(populated):
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")
    db, st, tmp = populated
    port = free_port()
    env = dict(os.environ, WORKPULSE_DATABASE_URL=f"sqlite:///{tmp / 'server.db'}",
               WORKPULSE_REGISTRATION_CODE="letmein", WORKPULSE_ADMIN_TOKEN="admin123")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level",
                             "warning"], cwd=ROOT, env=env)
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/api/v1/health", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        client = SyncClient(db, st, Analytics(db, st))
        with pytest.raises(SyncError):
            client.register(url, "wrong-code", "TestPC")
        client.register(url, "letmein", "TestPC")
        st.update("server", enabled=True)
        assert client.sync_now() >= 1
        assert client.sync_now() == 0           # nothing new the second time
        req = urllib.request.Request(url + "/api/v1/devices", headers={"X-Admin-Token": "admin123"})
        devs = json.loads(urllib.request.urlopen(req).read())
        assert devs[0]["device_name"] == "TestPC" and devs[0]["sync_status"] == "ok"
        req = urllib.request.Request(url + "/api/v1/report", headers={"X-Admin-Token": "admin123"})
        rep = json.loads(urllib.request.urlopen(req).read())
        assert rep["devices"][0]["active"] > 1200
        assert any(a["app"] == "Microsoft Excel" for a in rep["apps"])
        # no titles ever leave the machine
        assert "Plan.xlsx" not in json.dumps(rep)
    finally:
        proc.terminate()
        proc.wait(5)


def test_https_required(populated):
    db, st, _ = populated
    client = SyncClient(db, st, Analytics(db, st))
    with pytest.raises(SyncError):
        client.register("http://example.com", "x", "pc")


def test_browser_bridge():
    port = free_port()
    br = BrowserBridge(port, "secret-token")
    br.start()
    try:
        body = json.dumps({"domain": "https://www.github.com/x", "browser": "chrome"}).encode()
        bad = urllib.request.Request(f"http://127.0.0.1:{port}/v1/tab", data=body, method="POST",
                                     headers={"X-WorkPulse-Token": "nope", "Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(bad)
        ok = urllib.request.Request(f"http://127.0.0.1:{port}/v1/tab", data=body, method="POST",
                                    headers={"X-WorkPulse-Token": "secret-token", "Content-Type": "application/json"})
        urllib.request.urlopen(ok)
        assert br.current_domain() == "github.com"
        assert br.connected
    finally:
        br.stop()


def test_reports_all_formats(populated):
    db, st, tmp = populated
    paths = Paths(tmp / "home").ensure()
    an = Analytics(db, st)
    gen = ReportGenerator(db, an, st, paths, person=lambda: {"username": "u", "computer": "pc", "os": "Win"})
    files = gen.generate("daily", date.today(), ["docx", "pdf", "xlsx", "csv"], tmp / "out")
    assert len(files) == 5 and all(f.stat().st_size > 100 for f in files)
    files = gen.generate("weekly", date.today(), ["pdf"], tmp / "out")
    assert files[0].exists()


def test_backup_restore_retention(populated):
    db, st, tmp = populated
    paths = Paths(tmp / "home").ensure()
    dm = DataManager(db, st, paths)
    n_before = db.scalar("SELECT COUNT(*) FROM activity_sessions")
    bk = dm.backup()
    dm.delete_all()
    assert db.scalar("SELECT COUNT(*) FROM activity_sessions") == 0
    dm.restore(bk)
    assert db.scalar("SELECT COUNT(*) FROM activity_sessions") == n_before
    out = dm.export_raw(Analytics(db, st), Period.day(date.today()), tmp / "raw.csv")
    assert out.read_text(encoding="utf-8-sig").count("\n") >= n_before
