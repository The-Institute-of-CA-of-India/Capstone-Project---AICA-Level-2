"""Build a TEST database by driving the real tracker with a scripted provider,
then generate sample Daily / Weekly / Monthly reports from it.

Usage:  python tools/generate_sample_reports.py [output_folder]

The data is clearly synthetic test-fixture data; it never touches your real
WorkPulse database.
"""
from __future__ import annotations

import random
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.fakes import FakeClock, FakeProvider  # noqa: E402
from workpulse.analytics import Analytics  # noqa: E402
from workpulse.classifier import Classifier  # noqa: E402
from workpulse.config import Paths  # noqa: E402
from workpulse.database import Database  # noqa: E402
from workpulse.gamification import Gamification  # noqa: E402
from workpulse.reports import ReportGenerator  # noqa: E402
from workpulse.settings import Settings  # noqa: E402
from workpulse.tracker import ActivityTracker, local_day  # noqa: E402

SCRIPT = [
    ("outlook.exe", "Inbox - Outlook", 12),
    ("excel.exe", "Q4 Budget.xlsx - Excel", 48),
    ("chrome.exe", "How to use XLOOKUP - Google Search - Google Chrome", 6),
    ("chrome.exe", "Pivot table help - ChatGPT - Google Chrome", 14),
    ("excel.exe", "Q4 Budget.xlsx - Excel", 35),
    ("ms-teams.exe", "Daily stand-up | Microsoft Teams", 18),
    ("winword.exe", "Board Report Draft.docx - Word", 42),
    ("chrome.exe", "lofi beats - YouTube - Google Chrome", 9),
    ("powerpnt.exe", "Quarterly Review.pptx - PowerPoint", 31),
    ("explorer.exe", "Documents", 4),
    ("code.exe", "analysis.py - reports - Visual Studio Code", 38),
    ("acrobat.exe", "Vendor Contract.pdf - Adobe Acrobat Pro", 15),
    ("chrome.exe", "Instagram - Google Chrome", 11),
    ("spotify.exe", "Spotify Premium", 5),
    ("excel.exe", "Sales Tracker.xlsx - Excel", 27),
]


def build(db_path: Path, days: int = 10) -> tuple[Database, Settings]:
    db = Database(db_path)
    st = Settings(db)
    st.set("poll_interval", 5)
    st.set("idle_threshold", 120)
    st.set("profile", {**st.get("profile"), "nickname": "Sample User", "role": "Financial Analyst"})
    clf = Classifier(db)
    rng = random.Random(42)
    today = date.today()
    for back in range(days, -1, -1):
        d = today - timedelta(days=back)
        if d.weekday() == 6:
            continue
        start = datetime(d.year, d.month, d.day, 9, rng.randint(0, 25)).timestamp()
        clock = FakeClock(start)
        prov = FakeProvider()
        tr = ActivityTracker(db, st, clf, provider=prov, clock=clock)
        order = SCRIPT[:]
        rng.shuffle(order)
        pid = 1000
        for exe, title, minutes in order + order[:5]:
            pid += 1
            prov.focus(exe, title, pid=hash(exe) % 9000)
            secs = int(minutes * 60 * rng.uniform(0.5, 1.3))
            t = 0
            while t < secs:
                clock.advance(5)
                tr.tick()
                t += 5
            ev = []
            while not tr.events.empty():
                ev.append(tr.events.get())
            for e in ev:
                if e["type"] == "idle_return":
                    db.execute("UPDATE idle_periods SET reason=? WHERE id=?",
                               (rng.choice(["Meeting", "Break", "Offline work", "Phone call"]), e["idle_id"]))
                    continue
                if e["type"] not in ("app_reminder", "break"):
                    continue
                db.execute("INSERT INTO reminder_logs(ts, day, kind, app_name, exe, elapsed, modes, message, "
                           "acknowledged) VALUES (?,?,?,?,?,?,?,?,?)",
                           (e["ts"], local_day(e["ts"]), "app" if e["type"] == "app_reminder" else "break",
                            e.get("app"), e.get("exe"), e["elapsed"], "eye,toast", "sample", int(rng.random() < .7)))
            if rng.random() < 0.25:  # coffee break / meeting away from the desk -> idle
                prov.idle = 0
                for _ in range(rng.randint(70, 160)):
                    clock.advance(5)
                    prov.idle += 5
                    tr.tick()
        tr.stop()
        for _ in range(rng.randint(1, 4)):
            fs = start + rng.randint(1, 6) * 3600
            done = rng.random() < 0.75
            actual = 1500 if done else rng.randint(300, 1200)
            db.execute("INSERT INTO focus_sessions(label, start_ts, end_ts, planned, actual, status, interruptions, "
                       "primary_app, day) VALUES (?,?,?,?,?,?,?,?,?)",
                       ("Deep work", fs, fs + actual, 1500, actual, "completed" if done else "abandoned",
                        rng.randint(0, 2), "Microsoft Excel", d.strftime("%Y-%m-%d")))
    return db, st


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "samples"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        db, st = build(Path(tmp) / "sample.db")
        an = Analytics(db, st)
        paths = Paths(Path(tmp)).ensure()
        gen = ReportGenerator(db, an, st, paths, Gamification(db, an, st),
                              person=lambda: {"full_name": "Sample User", "username": "sample.user",
                                              "computer": "TEST-PC", "os": "Windows 11 Pro", "os_version": "24H2"})
        label = "SAMPLE REPORT — generated from scripted test-fixture data, not real activity."
        anchor = date.today() if date.today().weekday() != 6 else date.today() - timedelta(days=1)
        files = gen.generate("daily", anchor, ["docx", "pdf", "xlsx", "csv"], out, sample_label=label)
        files += gen.generate("weekly", anchor, ["docx", "pdf"], out, sample_label=label)
        files += gen.generate("monthly", anchor, ["pdf"], out, sample_label=label)
        from workpulse.excel_log import ExcelLogger
        from workpulse.projects import ProjectManager
        from workpulse.analytics import Period
        paths.excel_log_dir.mkdir(parents=True, exist_ok=True)
        xl = ExcelLogger(db, an, paths, "sample.user").write_month(anchor)
        files.append(Path(__import__("shutil").copy(xl, out / "SAMPLE_Excel_Activity_Log.xlsx")))
        pm = ProjectManager(db)
        pm.add_rule("Q4 Budget", "budget", "Finance team", "title")
        pm.add_rule("Board report", "board", "Leadership", "title")
        pm.add_rule("Quarterly review", "quarterly", "Leadership", "title")
        files.append(pm.export_timesheet(Period.week_of(anchor), out / "SAMPLE_Timesheet.xlsx", "Sample User"))
        db.close()
    for f in files:
        print("wrote", f)


if __name__ == "__main__":
    main()
