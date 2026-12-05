"""v2.1 features: authentication, per-user data, meeting awareness, idle reasons,
projects/timesheets, Excel log, auto-categorisation, focus guard."""
from __future__ import annotations

from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from workpulse.analytics import Analytics, Period
from workpulse.auth import AuthError, AuthStore
from workpulse.classifier import Classifier
from workpulse.config import Paths
from workpulse.database import Database
from workpulse.excel_log import ExcelLogger, export_all_users
from workpulse.projects import ProjectManager
from workpulse.settings import Settings
from workpulse.tracker import ActivityTracker

from .fakes import FakeClock, FakeProvider, run


# authentication
def test_auth_create_verify_lockout(tmp_path):
    a = AuthStore(tmp_path / "auth.db")
    assert not a.has_users()
    with pytest.raises(AuthError):
        a.create_user("ab", "secret12")                  # username too short
    with pytest.raises(AuthError):
        a.create_user("alice", "123456")                 # weak password
    a.create_user("alice", "secret12", "Alice", "admin")
    a.create_user("bob", "hunter22", "Bob")
    assert a.verify("ALICE", "secret12")["role"] == "admin"    # case-insensitive username
    raw = a._q("SELECT pw_hash FROM users WHERE username='bob'")[0]["pw_hash"]
    assert "hunter22" not in raw and len(raw) == 64            # hashed, not stored in plain text
    for _ in range(4):
        with pytest.raises(AuthError):
            a.verify("bob", "wrong")
    with pytest.raises(AuthError, match="locked"):
        a.verify("bob", "wrong")
    with pytest.raises(AuthError, match="Try again"):
        a.verify("bob", "hunter22")                      # locked even with the right password
    events = [e["event"] for e in a.events("bob")]
    assert "account_locked" in events and events.count("login_failed") == 5


def test_last_admin_protected(tmp_path):
    a = AuthStore(tmp_path / "auth.db")
    a.create_user("root", "secret12", role="admin")
    with pytest.raises(AuthError):
        a.update_user("root", role="user")
    with pytest.raises(AuthError):
        a.delete_user("root")
    a.create_user("user1", "secret12")
    a.update_user("user1", active=False)
    with pytest.raises(AuthError, match="disabled"):
        a.verify("user1", "secret12")


def test_per_user_databases_and_legacy_migration(tmp_path):
    p = Paths(tmp_path).ensure()
    legacy = p.database_dir / "workpulse.db"
    db = Database(legacy)
    db.execute("INSERT INTO audit_logs(ts, event) VALUES (1, 'old-data')")
    db.close()
    p.bind_user("alice")
    assert p.db_path.name == "alice.db" and not legacy.exists()
    db = Database(p.db_path)
    assert db.scalar("SELECT COUNT(*) FROM audit_logs WHERE event='old-data'") == 1
    db.close()
    p2 = Paths(tmp_path).ensure().bind_user("bob")
    assert p2.db_path.name == "bob.db" and p2.db_path != p.db_path


# tracker features
@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / "t.db")
    st = Settings(db)
    st.set("idle_threshold", 60)
    st.set("idle_prompt_minutes", 2)
    st.set("break_enabled", False)
    st.set("reminder_enabled", False)
    clock = FakeClock(datetime(2026, 11, 25, 10, 0).timestamp())
    prov = FakeProvider()
    tr = ActivityTracker(db, st, Classifier(db), provider=prov, clock=clock)
    yield db, st, tr, prov, clock
    db.close()


def drain(tr):
    out = []
    while not tr.events.empty():
        out.append(tr.events.get())
    return out


def test_meeting_awareness_keeps_call_active(env):
    db, _st, tr, prov, clock = env
    prov.focus("ms-teams.exe", "Weekly sync | Microsoft Teams")
    prov.mic_in_use = lambda: "ms-teams"
    run(tr, clock, 600, provider=prov, idle_growing=True)       # 10 min of listening, no typing
    tr.stop()
    s = Analytics(db).summary(Period.day(date(2026, 11, 25)))
    assert s["active"] >= 590 and s["idle"] == 0


def test_idle_return_prompt_event(env):
    db, _st, tr, prov, clock = env
    prov.focus("excel.exe", "a - Excel")
    run(tr, clock, 30)
    run(tr, clock, 300, provider=prov, idle_growing=True)        # away 5 minutes
    prov.focus("excel.exe", "a - Excel")
    run(tr, clock, 5)
    ev = [e for e in drain(tr) if e["type"] == "idle_return"]
    assert len(ev) == 1 and ev[0]["duration"] >= 290
    db.execute("UPDATE idle_periods SET reason='Meeting' WHERE id=?", (ev[0]["idle_id"],))
    tr.stop()
    reasons = Analytics(db).idle_reasons(Period.day(date(2026, 11, 25)))
    assert reasons[0]["reason"] == "Meeting"


def test_unlock_event(env):
    _db, _st, tr, prov, clock = env
    prov.focus("excel.exe", "a - Excel")
    run(tr, clock, 5)
    prov.locked = True
    run(tr, clock, 20)
    prov.locked = False
    run(tr, clock, 3)
    assert any(e["type"] == "unlocked" for e in drain(tr))
    tr.stop()


def test_auto_category_for_unknown_app(env):
    db, _st, tr, prov, clock = env
    prov.focus("steamwebhelper.exe", "Steam")
    run(tr, clock, 5)
    tr.stop()
    assert db.scalar("SELECT category FROM applications WHERE exe='steamwebhelper.exe'") == "Entertainment"


# projects / timesheets / excel
def _day_of_work(env):
    db, st, tr, prov, clock = env
    for exe, title, secs in [("excel.exe", "Acme Budget.xlsx - Excel", 600),
                             ("winword.exe", "Globex proposal.docx - Word", 300),
                             ("chrome.exe", "Cats - YouTube - Google Chrome", 120)]:
        prov.focus(exe, title, pid=hash(exe) % 999)
        run(tr, clock, secs, step=5)
    tr.stop()
    return db, st


def test_projects_and_timesheet(env, tmp_path):
    db, _st = _day_of_work(env)
    pm = ProjectManager(db)
    pm.add_rule("Acme audit", "acme", "Acme Ltd", "title")
    pm.add_rule("Globex bid", "globex", "Globex")
    p = Period.day(date(2026, 11, 25))
    usage = {r["project"]: r for r in pm.project_usage(p)}
    assert abs(usage["Acme audit"]["seconds"] - 600) <= 10
    assert abs(usage["Globex bid"]["seconds"] - 300) <= 10
    assert "Unassigned" in usage
    out = pm.export_timesheet(Period.week_of(date(2026, 11, 25)), tmp_path / "ts.xlsx", "Alice",
                              meetings=[{"subject": "Standup", "start": datetime(2026, 11, 25, 9),
                                         "end": datetime(2026, 11, 25, 9, 15), "hours": 0.25}])
    wb = load_workbook(out)
    assert {"Timesheet", "Outlook meetings", "Detail"} <= set(wb.sheetnames)
    projects = [r[0].value for r in wb["Timesheet"].iter_rows(min_row=5)]
    assert "Acme audit" in projects and "Total" in projects


def test_excel_log(env, tmp_path):
    db, _st = _day_of_work(env)
    paths = Paths(tmp_path / "home").ensure()
    auth = AuthStore(paths.auth_db_path)
    auth.create_user("alice", "secret12", role="admin")
    auth.verify("alice", "secret12")
    xl = ExcelLogger(db, Analytics(db), paths, "alice", auth)
    out = xl.write_month(date(2026, 11, 1))
    wb = load_workbook(out)
    assert wb.sheetnames == ["Daily summary", "Sessions", "Websites", "Idle & away", "Reminders & alerts",
                             "Focus", "Logins"]
    assert wb["Sessions"].max_row >= 4
    assert any(c.value == "login" for c in wb["Logins"]["C"])
    # admin export across users
    paths.bind_user("alice")
    import shutil
    db.close()
    shutil.copy(env[0].path, paths.user_db_path("alice"))
    allp = export_all_users(paths, auth, date(2026, 11, 1), tmp_path / "all.xlsx")
    assert load_workbook(allp)["Sessions"].max_row >= 4


def test_narrative(env):
    db, _st = _day_of_work(env)
    lines = Analytics(db).narrative(Period.day(date(2026, 11, 25)))
    assert any("Microsoft Excel" in line for line in lines)
