"""Heavy jobs run in their own process; window-thread reads never wait on a busy writer."""
from __future__ import annotations

import threading
import time

from workpulse.auth import AuthStore
from workpulse.config import Paths
from workpulse.database import Database
from workpulse import jobs


def test_reader_not_blocked_by_long_write(tmp_path):
    db = Database(tmp_path / "t.db")
    db.set_setting("k", 1)
    started, release = threading.Event(), threading.Event()

    def writer():
        with db.transaction() as c:           # holds the shared write lock
            c.execute("INSERT INTO audit_logs(ts,event) VALUES(1,'x')")
            started.set()
            release.wait(5)

    t = threading.Thread(target=writer)
    t.start()
    started.wait(2)
    t0 = time.time()
    assert db.get_setting("k") == 1            # read from another thread: must not wait
    assert time.time() - t0 < 0.5
    release.set()
    t.join()
    assert db.scalar("SELECT COUNT(*) FROM audit_logs") == 1   # committed write is visible to readers
    db.close()


def test_jobs_run_in_child_process(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKPULSE_HOME", str(tmp_path))
    paths = Paths().ensure()
    auth = AuthStore(paths.auth_db_path)
    auth.create_user("alice", "secret12", "Alice", "admin")
    auth.close()
    res = jobs.run_in_process("maintenance", "alice", timeout=120)
    assert res["ok"] and isinstance(res["new"], list), res
    res = jobs.run_in_process("excel", "alice", timeout=120)
    assert res["ok"] and res["path"].endswith(".xlsx"), res
