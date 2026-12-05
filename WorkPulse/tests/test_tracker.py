"""Tracker correctness: switching, idle, lock, sleep, midnight, recovery, reminders."""
from __future__ import annotations

from datetime import datetime

import pytest

from workpulse.analytics import Analytics, Period
from workpulse.classifier import Classifier
from workpulse.database import Database
from workpulse.settings import Settings
from workpulse.tracker import ActivityTracker

from .fakes import FakeClock, FakeProvider, run


@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / "t.db")
    settings = Settings(db)
    settings.set("idle_threshold", 60)
    clf = Classifier(db)
    clock = FakeClock(datetime(2026, 11, 24, 10, 0, 0).timestamp())
    prov = FakeProvider()
    tr = ActivityTracker(db, settings, clf, provider=prov, clock=clock)
    yield db, settings, tr, prov, clock
    db.close()


def no_bad_rows(db):
    assert db.scalar("SELECT COUNT(*) FROM activity_sessions WHERE duration<0 OR end_ts<start_ts", default=0) == 0
    assert db.scalar("SELECT COUNT(*) FROM activity_segments WHERE duration<0", default=0) == 0
    # sessions never overlap
    rows = db.query("SELECT start_ts, end_ts FROM activity_sessions ORDER BY start_ts")
    for a, b in zip(rows, rows[1:]):
        assert a["end_ts"] <= b["start_ts"] + 1e-6
    # segments sum to session duration
    for s in db.query("SELECT id, duration FROM activity_sessions"):
        seg = db.scalar("SELECT SUM(duration) FROM activity_segments WHERE session_id=?", (s["id"],), 0)
        assert abs(seg - s["duration"]) < 1e-6


def test_switching_only_foreground_counts(env):
    db, _s, tr, prov, clock = env
    prov.focus("excel.exe", "Budget.xlsx - Excel")
    run(tr, clock, 120)
    prov.focus("chrome.exe", "Inbox - Gmail - Google Chrome", pid=200)
    run(tr, clock, 60)
    prov.focus("excel.exe", "Budget.xlsx - Excel")
    run(tr, clock, 30)
    tr.stop()
    a = Analytics(db)
    usage = {r["exe"]: r for r in a.app_usage(Period.day(datetime.fromtimestamp(clock.now).date()))}
    assert abs(usage["excel.exe"]["total"] - 150) <= 2  # ±1 poll per session
    assert usage["excel.exe"]["sessions"] == 2
    assert abs(usage["chrome.exe"]["total"] - 60) <= 1
    s = a.summary(Period.day(datetime.fromtimestamp(clock.now).date()))
    assert s["switches"] == 2
    no_bad_rows(db)


def test_idle_is_not_usage(env):
    db, _s, tr, prov, clock = env
    prov.focus("winword.exe", "Report.docx - Word")
    run(tr, clock, 100)
    run(tr, clock, 200, provider=prov, idle_growing=True)  # user walks away
    prov.focus("winword.exe", "Report.docx - Word")
    run(tr, clock, 50)
    tr.stop()
    a = Analytics(db)
    p = Period.day(datetime.fromtimestamp(clock.now).date())
    s = a.summary(p)
    assert abs(s["active"] - 150) <= 2
    assert abs(s["idle"] - 200) <= 2
    no_bad_rows(db)


def test_lock_and_sleep(env):
    db, _s, tr, prov, clock = env
    prov.focus("code.exe", "main.py - VS Code")
    run(tr, clock, 60)
    prov.locked = True
    run(tr, clock, 30)
    prov.locked = False
    run(tr, clock, 20)
    clock.advance(3600)           # laptop slept for an hour; no ticks
    run(tr, clock, 10)
    tr.stop()
    a = Analytics(db)
    s = a.summary(Period.day(datetime.fromtimestamp(clock.now).date()))
    assert round(s["locked"]) == 30
    assert 75 <= s["active"] <= 95      # 60 + 20 + ~10, never the sleep hour
    no_bad_rows(db)


def test_midnight_split(tmp_path):
    db = Database(tmp_path / "m.db")
    st = Settings(db)
    clock = FakeClock(datetime(2026, 11, 24, 23, 59, 0).timestamp())
    prov = FakeProvider()
    tr = ActivityTracker(db, st, Classifier(db), provider=prov, clock=clock)
    prov.focus("excel.exe", "x.xlsx - Excel")
    run(tr, clock, 120)
    tr.stop()
    days = {r["day"]: r["d"] for r in db.query("SELECT day, SUM(duration) d FROM activity_sessions GROUP BY day")}
    assert round(days["2026-11-24"]) == 59
    assert round(days["2026-11-25"]) == 60
    no_bad_rows(db)


def test_recovery_after_crash(tmp_path):
    db = Database(tmp_path / "r.db")
    st = Settings(db)
    clock = FakeClock(datetime(2026, 11, 24, 12, 0).timestamp())
    prov = FakeProvider()
    tr = ActivityTracker(db, st, Classifier(db), provider=prov, clock=clock)
    prov.focus("excel.exe", "a - Excel")
    run(tr, clock, 33)
    # simulate a crash: no stop(); reopen
    db.close()
    db2 = Database(tmp_path / "r.db")
    assert ActivityTracker.recover(db2) == 1
    row = db2.query_one("SELECT * FROM activity_sessions")
    assert row["is_open"] == 0 and row["end_reason"] == "recovered"
    assert 29 <= row["duration"] <= 33
    no_bad_rows(db2)


def test_reminder_every_interval_and_reset(env):
    db, st, tr, prov, clock = env
    st.set("reminder_interval", 5)
    st.set("break_enabled", False)
    tr.invalidate_config()
    prov.focus("excel.exe", "Book1 - Excel")
    run(tr, clock, 11 * 60)
    events = []
    while not tr.events.empty():
        events.append(tr.events.get())
    assert [e["type"] for e in events] == ["app_reminder", "app_reminder"]
    assert events[0]["app"] == "Microsoft Excel"
    prov.focus("chrome.exe", "News - Google Chrome", pid=7)
    run(tr, clock, 4 * 60)
    assert tr.events.empty()     # counter reset on switch
    tr.stop()


def test_privacy_sensitive_titles(env):
    db, _s, tr, prov, clock = env
    prov.focus("chrome.exe", "Secret plan for Q4 - ChatGPT - Google Chrome", pid=5)
    run(tr, clock, 10)
    tr.stop()
    seg = db.query_one("SELECT window_title, site FROM activity_segments")
    assert seg["site"] == "chatgpt.com"
    assert "Secret" not in (seg["window_title"] or "")


def test_titles_disabled(env):
    db, st, tr, prov, clock = env
    st.set("collect_titles", False)
    tr.invalidate_config()
    prov.focus("excel.exe", "Salaries.xlsx - Excel")
    run(tr, clock, 10)
    tr.stop()
    assert db.scalar("SELECT COUNT(*) FROM activity_segments WHERE window_title IS NOT NULL", default=0) == 0


def test_pause(env):
    db, _s, tr, prov, clock = env
    prov.focus("excel.exe", "a - Excel")
    run(tr, clock, 30)
    tr.pause()
    run(tr, clock, 30)
    tr.resume()
    run(tr, clock, 30)
    tr.stop()
    a = Analytics(db)
    s = a.summary(Period.day(datetime.fromtimestamp(clock.now).date()))
    assert abs(s["active"] - 60) <= 2
    assert abs(s["paused"] - 30) <= 1
