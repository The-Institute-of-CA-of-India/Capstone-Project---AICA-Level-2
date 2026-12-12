# -*- coding: utf-8 -*-
"""
Sticky Tasks
============
Colourful sticky notes that stay on your Windows desktop, with tick-to-strike task
lists that sync to your own Google Tasks account. Works fully offline.

Features
  * Any number of notes; drag the header to move, drag any edge or corner to resize
  * 6 pastel colour themes per note (Lavender, Mint, Peach, Sky, Rose, Lemon)
  * Task dialog like Google Tasks: title, description, due date, time, all-day,
    repeat (daily / weekly / monthly / yearly / custom) and the list it belongs to
  * Offline first (SQLite). Two-way sync with Google Tasks when online and signed in
  * Windows reminders at the due time, tray icon, optional start with Windows

Run:    python sticky_tasks.py       (first run installs the libraries once)
Build:  see README.md (PyInstaller; the .exe skips the install step)

Sync note: the Google Tasks API stores only title, description, due DATE, done and
list. Due TIME and REPEAT rules are kept in this app only.
"""

import os
import sys
import json
import time
import shutil
import sqlite3
import calendar
import importlib
import importlib.util
import subprocess
from datetime import date, datetime, timedelta

APP_NAME = "Sticky Tasks"
APP_VERSION = "1.0"

# import-name -> pip package
REQUIRED = {
    "PyQt5": "PyQt5",
    "googleapiclient": "google-api-python-client",
    "google_auth_oauthlib": "google-auth-oauthlib",
    "keyring": "keyring",
}


# --------------------------------------------------------------------------
# One-time dependency installer (skipped inside a built .exe)
# --------------------------------------------------------------------------
def _fatal(message):
    print(message)
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror(APP_NAME, message)
        root.destroy()
    except Exception:
        pass
    sys.exit(1)


def ensure_dependencies():
    if getattr(sys, "frozen", False):
        return
    missing = [pkg for mod, pkg in REQUIRED.items() if importlib.util.find_spec(mod) is None]
    if not missing:
        return
    print("%s: first run - installing required libraries: %s" % (APP_NAME, ", ".join(missing)))
    print("Please wait, this happens only once...")
    base = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    try:
        subprocess.check_call(base + missing)
    except Exception:
        try:
            subprocess.check_call(base + ["--user"] + missing)
        except Exception:
            _fatal("Could not install the required libraries automatically.\n\n"
                   "Connect to the internet and run this once:\n"
                   "    python -m pip install %s" % " ".join(missing))
    importlib.invalidate_caches()


ensure_dependencies()

import keyring  # noqa: E402
from google.oauth2.credentials import Credentials  # noqa: E402
from google.auth.transport.requests import Request  # noqa: E402
from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: E402
from googleapiclient.discovery import build  # noqa: E402
from googleapiclient.errors import HttpError  # noqa: E402
from PyQt5.QtCore import (Qt, QThread, QTimer, QObject, QRectF, QPointF, QDate, QTime,  # noqa: E402
                          QLockFile, pyqtSignal)
from PyQt5.QtGui import (QPainter, QColor, QPen, QPixmap, QIcon, QFont, QPolygonF,  # noqa: E402
                         QCursor, QFontMetrics)
from PyQt5.QtWidgets import (  # noqa: E402
    QApplication, QWidget, QFrame, QLabel, QPushButton, QToolButton, QVBoxLayout,
    QHBoxLayout, QGridLayout, QScrollArea, QDialog, QLineEdit, QPlainTextEdit, QDateEdit,
    QTimeEdit, QCheckBox, QComboBox, QSpinBox, QRadioButton, QMenu, QAction, QActionGroup,
    QMessageBox, QInputDialog, QFileDialog, QSystemTrayIcon, QGraphicsDropShadowEffect,
    QSizePolicy)

SCOPES = ["https://www.googleapis.com/auth/tasks"]
TOKEN_SERVICE = "StickyTasks"
TOKEN_USER = "google-oauth-token"

# --------------------------------------------------------------------------
# Colour themes
# --------------------------------------------------------------------------
THEMES = {
    "Lavender": dict(bg="#F3EEFF", accent="#7B5CF0", soft="#D9CEFF", title="#3B2A8C", text="#2B2350", sub="#5A4BA8"),
    "Mint":     dict(bg="#E6F7EF", accent="#158A5E", soft="#BFE8D4", title="#0F5C3E", text="#123D2C", sub="#2F7A5A"),
    "Peach":    dict(bg="#FFF0E6", accent="#C2571A", soft="#FFD6BC", title="#8A3B0C", text="#4A2410", sub="#9A5528"),
    "Sky":      dict(bg="#E8F3FF", accent="#1F6FD1", soft="#C4DFFA", title="#124C94", text="#0F2A4A", sub="#2C5F9A"),
    "Rose":     dict(bg="#FFEAF1", accent="#D6336C", soft="#FFC4D8", title="#8C1B47", text="#4D1228", sub="#A03A62"),
    "Lemon":    dict(bg="#FFF9DB", accent="#8F6B00", soft="#F5E6A0", title="#6B5200", text="#3B2F00", sub="#7A6400"),
}
DEFAULT_THEME = "Lavender"
OVERDUE = "#C62828"
FONT_FAMILY = "Segoe UI"


# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
def data_dir():
    base = os.environ.get("STICKY_TASKS_HOME")
    if not base:
        root = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
        base = os.path.join(root, "StickyTasks")
    os.makedirs(base, exist_ok=True)
    return base


def db_path():
    return os.path.join(data_dir(), "notes.db")


def credentials_path():
    return os.path.join(data_dir(), "credentials.json")


# --------------------------------------------------------------------------
# Repeat rules   {"unit": day|week|month|year, "every": N, "days": [0-6],
#                 "end": never|on|after, "until": "YYYY-MM-DD", "count": N}
# --------------------------------------------------------------------------
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def add_months(d, n):
    y = d.year + (d.month - 1 + n) // 12
    m = (d.month - 1 + n) % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _monday(d):
    return d - timedelta(days=d.weekday())


def step_date(d, rule):
    unit = rule.get("unit", "day")
    n = max(1, int(rule.get("every", 1)))
    if unit == "day":
        return d + timedelta(days=n)
    if unit == "week":
        days = set(rule.get("days") or [d.weekday()])
        for k in range(1, 7 * n + 8):
            c = d + timedelta(days=k)
            if ((_monday(c) - _monday(d)).days // 7) % n == 0 and c.weekday() in days:
                return c
        return d + timedelta(days=7 * n)
    if unit == "month":
        return add_months(d, n)
    return add_months(d, 12 * n)


def next_occurrence(due, rule, today=None):
    """Next due date after `due` (never in the past). Returns (date, new_rule) or None."""
    today = today or date.today()
    rule = dict(rule)
    left = int(rule.get("count", 1)) if rule.get("end") == "after" else None
    cur = due
    for _ in range(5000):
        if left is not None:
            left -= 1
            if left <= 0:
                return None
        cur = step_date(cur, rule)
        if rule.get("end") == "on" and rule.get("until"):
            if cur > date.fromisoformat(rule["until"]):
                return None
        if cur >= today:
            break
    if left is not None:
        rule["count"] = left
    return cur, rule


def describe_rule(rule):
    n = int(rule.get("every", 1))
    unit = rule.get("unit", "day")
    names = {"day": "day", "week": "week", "month": "month", "year": "year"}
    s = "Every " + (names[unit] if n == 1 else "%d %ss" % (n, names[unit]))
    if unit == "week" and rule.get("days"):
        s += " on " + ", ".join(WEEKDAYS[i] for i in sorted(rule["days"]))
    if rule.get("end") == "on" and rule.get("until"):
        s += ", until " + rule["until"]
    elif rule.get("end") == "after":
        s += ", %s time(s)" % rule.get("count", 1)
    return s


def preset_rule(index, d):
    if index == 1:
        return {"unit": "day", "every": 1}
    if index == 2:
        return {"unit": "week", "every": 1, "days": [d.weekday()]}
    if index == 3:
        return {"unit": "month", "every": 1}
    if index == 4:
        return {"unit": "year", "every": 1}
    return None


def preset_index(rule, d):
    if not rule:
        return 0
    for i in (1, 2, 3, 4):
        if preset_rule(i, d) == {k: v for k, v in rule.items() if k in ("unit", "every", "days")} \
                and rule.get("end", "never") == "never":
            return i
    return 5


# --------------------------------------------------------------------------
# Local database
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS notes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, color TEXT NOT NULL DEFAULT 'Lavender',
  x INTEGER, y INTEGER, w INTEGER DEFAULT 340, h INTEGER DEFAULT 440, visible INTEGER DEFAULT 1,
  gl_id TEXT, dirty INTEGER DEFAULT 0, updated REAL DEFAULT 0, collapsed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, note_id INTEGER NOT NULL, title TEXT NOT NULL,
  description TEXT DEFAULT '', due_date TEXT, due_time TEXT, all_day INTEGER DEFAULT 1,
  repeat TEXT DEFAULT '', done INTEGER DEFAULT 0, position REAL DEFAULT 0,
  gt_id TEXT, gt_updated TEXT, dirty INTEGER DEFAULT 1, updated REAL DEFAULT 0, notified INTEGER DEFAULT 0, unseen INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS pending(id INTEGER PRIMARY KEY AUTOINCREMENT, gl_id TEXT NOT NULL, gt_id TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


class Store:
    """SQLite wrapper. Each thread must create its own Store."""

    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=15, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        self.db.executescript(SCHEMA)
        for table, col in (("notes", "collapsed"), ("tasks", "unseen")):      # upgrade older databases
            cols = [r[1] for r in self.db.execute("PRAGMA table_info(%s)" % table)]
            if col not in cols:
                self.db.execute("ALTER TABLE %s ADD COLUMN %s INTEGER DEFAULT 0" % (table, col))
        self.db.commit()

    # -- generic
    def _q(self, sql, args=()):
        return self.db.execute(sql, args).fetchall()

    def _set(self, table, rid, fields):
        cols = ", ".join("%s=?" % k for k in fields)
        self.db.execute("UPDATE %s SET %s WHERE id=?" % (table, cols), list(fields.values()) + [rid])
        self.db.commit()

    def meta(self, key, default=None):
        r = self._q("SELECT v FROM meta WHERE k=?", (key,))
        return r[0]["v"] if r else default

    def set_meta(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)", (key, str(value)))
        self.db.commit()

    # -- notes
    def notes(self):
        return self._q("SELECT * FROM notes ORDER BY id")

    def note(self, nid):
        r = self._q("SELECT * FROM notes WHERE id=?", (nid,))
        return r[0] if r else None

    def add_note(self, title, color=DEFAULT_THEME, x=None, y=None, w=340, h=440, gl_id=None):
        cur = self.db.execute(
            "INSERT INTO notes(title,color,x,y,w,h,gl_id,dirty,updated) VALUES(?,?,?,?,?,?,?,?,?)",
            (title, color, x, y, w, h, gl_id, 0 if gl_id else 1, time.time()))
        self.db.commit()
        return cur.lastrowid

    def update_note(self, nid, touch=True, **f):
        if touch:
            f["updated"] = time.time()
            if "title" in f:
                f["dirty"] = 1
        self._set("notes", nid, f)

    def delete_note(self, nid):
        n = self.note(nid)
        if n is None:
            return
        if n["gl_id"]:
            self.db.execute("INSERT INTO pending(gl_id, gt_id) VALUES(?, NULL)", (n["gl_id"],))
        self.db.execute("DELETE FROM tasks WHERE note_id=?", (nid,))
        self.db.execute("DELETE FROM notes WHERE id=?", (nid,))
        self.db.commit()

    def purge_note(self, nid):          # used by sync: no pending record
        self.db.execute("DELETE FROM tasks WHERE note_id=?", (nid,))
        self.db.execute("DELETE FROM notes WHERE id=?", (nid,))
        self.db.commit()

    # -- tasks
    def tasks(self, nid):
        return self._q("SELECT * FROM tasks WHERE note_id=? ORDER BY done, position, id", (nid,))

    def task(self, tid):
        r = self._q("SELECT * FROM tasks WHERE id=?", (tid,))
        return r[0] if r else None

    def add_task(self, nid, title, description="", due_date=None, due_time=None, all_day=1,
                 repeat="", gt_id=None, gt_updated=None, done=0, dirty=1, updated=None, unseen=0):
        pos = self._q("SELECT COALESCE(MAX(position),0)+1 AS p FROM tasks WHERE note_id=?", (nid,))[0]["p"]
        cur = self.db.execute(
            "INSERT INTO tasks(note_id,title,description,due_date,due_time,all_day,repeat,done,position,"
            "gt_id,gt_updated,dirty,updated,unseen) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (nid, title, description, due_date, due_time, all_day, repeat, done, pos,
             gt_id, gt_updated, dirty, updated if updated is not None else time.time(), unseen))
        self.db.commit()
        return cur.lastrowid

    def update_task(self, tid, **f):
        f["updated"] = time.time()
        f["dirty"] = 1
        f["unseen"] = 0
        if any(k in f for k in ("due_date", "due_time", "all_day")):
            f["notified"] = 0
        self._set("tasks", tid, f)

    def toggle_done(self, tid):
        """Tick / untick. Ticking a repeating task creates the next occurrence."""
        t = self.task(tid)
        done = 0 if t["done"] else 1
        self.update_task(tid, done=done)
        if done and t["repeat"] and t["due_date"]:
            try:
                res = next_occurrence(date.fromisoformat(t["due_date"]), json.loads(t["repeat"]))
            except (ValueError, TypeError):
                res = None
            if res:
                nd, nr = res
                return self.add_task(t["note_id"], t["title"], t["description"], nd.isoformat(),
                                     t["due_time"], t["all_day"], json.dumps(nr))
        return None

    def delete_task(self, tid):
        t = self.task(tid)
        if t is None:
            return
        if t["gt_id"]:
            n = self.note(t["note_id"])
            if n and n["gl_id"]:
                self.db.execute("INSERT INTO pending(gl_id, gt_id) VALUES(?,?)", (n["gl_id"], t["gt_id"]))
        self.db.execute("DELETE FROM tasks WHERE id=?", (tid,))
        self.db.commit()

    def purge_task(self, tid):
        self.db.execute("DELETE FROM tasks WHERE id=?", (tid,))
        self.db.commit()

    def move_task(self, tid, new_note_id):
        t = self.task(tid)
        if t is None or t["note_id"] == new_note_id:
            return
        if t["gt_id"]:
            n = self.note(t["note_id"])
            if n and n["gl_id"]:
                self.db.execute("INSERT INTO pending(gl_id, gt_id) VALUES(?,?)", (n["gl_id"], t["gt_id"]))
        pos = self._q("SELECT COALESCE(MAX(position),0)+1 AS p FROM tasks WHERE note_id=?", (new_note_id,))[0]["p"]
        self._set("tasks", tid, dict(note_id=new_note_id, gt_id=None, gt_updated=None, dirty=1,
                                     position=pos, updated=time.time()))

    def shift_task(self, tid, delta):
        t = self.task(tid)
        rows = [r for r in self.tasks(t["note_id"]) if r["done"] == t["done"]]
        ids = [r["id"] for r in rows]
        i = ids.index(tid)
        j = i + delta
        if not 0 <= j < len(rows):
            return
        a, b = rows[i], rows[j]
        pa, pb = a["position"], b["position"]
        if pa == pb:
            pb = pa + (0.5 if delta > 0 else -0.5)
        self._set("tasks", a["id"], dict(position=pb))
        self._set("tasks", b["id"], dict(position=pa))

    def clear_completed(self, nid):
        for t in self._q("SELECT id FROM tasks WHERE note_id=? AND done=1", (nid,)):
            self.delete_task(t["id"])

    def due_unnotified(self):
        return self._q("SELECT * FROM tasks WHERE done=0 AND notified=0 AND due_date IS NOT NULL")

    def unseen_count(self, nid):
        return self._q("SELECT COUNT(*) c FROM tasks WHERE note_id=? AND unseen=1", (nid,))[0]["c"]

    def total_unseen(self):
        return self._q("SELECT COUNT(*) c FROM tasks WHERE unseen=1")[0]["c"]

    def mark_seen(self, tid):
        self.db.execute("UPDATE tasks SET unseen=0 WHERE id=?", (tid,))
        self.db.commit()

    def clear_unseen(self, nid):
        self.db.execute("UPDATE tasks SET unseen=0 WHERE note_id=?", (nid,))
        self.db.commit()

    def unlink_all(self):
        self.db.execute("DELETE FROM pending")
        self.db.execute("UPDATE notes SET gl_id=NULL, dirty=1")
        self.db.execute("UPDATE tasks SET gt_id=NULL, gt_updated=NULL, dirty=1")
        self.db.commit()

    def has_dirty(self):
        a = self._q("SELECT COUNT(*) c FROM tasks WHERE dirty=1")[0]["c"]
        b = self._q("SELECT COUNT(*) c FROM notes WHERE dirty=1")[0]["c"]
        c = self._q("SELECT COUNT(*) c FROM pending")[0]["c"]
        return (a + b + c) > 0


# --------------------------------------------------------------------------
# Google Tasks API wrapper + sync engine
# --------------------------------------------------------------------------
def http_status(exc):
    return getattr(getattr(exc, "resp", None), "status", None)


class GoogleApi:
    def __init__(self, creds):
        self.svc = build("tasks", "v1", credentials=creds, cache_discovery=False)

    @staticmethod
    def _x(req):
        return req.execute(num_retries=3)

    def list_tasklists(self):
        out, tok = [], None
        while True:
            r = self._x(self.svc.tasklists().list(maxResults=100, pageToken=tok))
            out += r.get("items", [])
            tok = r.get("nextPageToken")
            if not tok:
                return out

    def insert_list(self, title):
        return self._x(self.svc.tasklists().insert(body={"title": title}))

    def patch_list(self, gl, title):
        return self._x(self.svc.tasklists().patch(tasklist=gl, body={"title": title}))

    def delete_list(self, gl):
        self._x(self.svc.tasklists().delete(tasklist=gl))

    def list_tasks(self, gl):
        out, tok = [], None
        while True:
            r = self._x(self.svc.tasks().list(tasklist=gl, showCompleted=True, showHidden=True,
                                              maxResults=100, pageToken=tok))
            out += r.get("items", [])
            tok = r.get("nextPageToken")
            if not tok:
                return out

    def insert_task(self, gl, body):
        body = {k: v for k, v in body.items() if v is not None}
        return self._x(self.svc.tasks().insert(tasklist=gl, body=body))

    def patch_task(self, gl, gt, body):
        return self._x(self.svc.tasks().patch(tasklist=gl, task=gt, body=body))

    def delete_task(self, gl, gt):
        self._x(self.svc.tasks().delete(tasklist=gl, task=gt))


def _parse_rfc(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def task_body(t):
    body = {
        "title": t["title"] or "(no title)",
        "notes": t["description"] or "",
        "status": "completed" if t["done"] else "needsAction",
        "due": ("%sT00:00:00.000Z" % t["due_date"]) if t["due_date"] else None,
    }
    if not t["done"]:
        body["completed"] = None        # clears the completed time when un-ticking
    return body


class Syncer:
    """Two-way sync between the local Store and Google Tasks (via `api`)."""

    def __init__(self, store, api):
        self.s = store
        self.api = api
        self.stats = {"pushed": 0, "pulled": 0, "deleted": 0}
        self.fresh = set()      # notes linked / imported in this run: their first download is not "new"

    def run(self):
        self.push_pending()
        self.sync_lists()
        for n in self.s.notes():
            if n["gl_id"]:
                self.sync_tasks(n)
        return self.stats

    # -- deletions queued while offline
    def push_pending(self):
        for p in self.s._q("SELECT * FROM pending ORDER BY id"):
            try:
                if p["gt_id"]:
                    self.api.delete_task(p["gl_id"], p["gt_id"])
                else:
                    self.api.delete_list(p["gl_id"])
                self.stats["deleted"] += 1
            except Exception as exc:
                if http_status(exc) not in (400, 403, 404, 410):
                    raise
            self.s.db.execute("DELETE FROM pending WHERE id=?", (p["id"],))
            self.s.db.commit()

    # -- lists = notes
    def sync_lists(self):
        remote = {r["id"]: r for r in self.api.list_tasklists()}
        claimed = {n["gl_id"] for n in self.s.notes() if n["gl_id"]}
        for n in self.s.notes():
            gl = n["gl_id"]
            if not gl:
                match = next((r for rid, r in remote.items() if rid not in claimed
                              and r.get("title", "").strip().lower() == n["title"].strip().lower()), None)
                if match:
                    gl = match["id"]
                    claimed.add(gl)
                else:
                    gl = self.api.insert_list(n["title"])["id"]
                    claimed.add(gl)
                    self.stats["pushed"] += 1
                self.s._set("notes", n["id"], dict(gl_id=gl, dirty=0))
                self.fresh.add(n["id"])
            elif gl not in remote:
                self.s.purge_note(n["id"])               # list deleted on Google
                self.stats["deleted"] += 1
            elif n["dirty"]:
                self.api.patch_list(gl, n["title"])
                self.s._set("notes", n["id"], dict(dirty=0))
                self.stats["pushed"] += 1
            elif remote[gl].get("title") and remote[gl]["title"] != n["title"]:
                self.s._set("notes", n["id"], dict(title=remote[gl]["title"]))
                self.stats["pulled"] += 1
        known = {n["gl_id"] for n in self.s.notes() if n["gl_id"]}
        count = len(self.s.notes())
        for rid, r in remote.items():
            if rid not in known:
                colors = list(THEMES.keys())
                self.fresh.add(self.s.add_note(r.get("title") or "Tasks", colors[count % len(colors)], gl_id=rid))
                count += 1
                self.stats["pulled"] += 1

    # -- tasks
    def sync_tasks(self, note):
        gl = note["gl_id"]
        remote_list = self.api.list_tasks(gl)
        rmap = {r["id"]: r for r in remote_list}
        local = self.s._q("SELECT * FROM tasks WHERE note_id=? ORDER BY position, id", (note["id"],))
        local_ids = set()
        for t in local:
            gt = t["gt_id"]
            if gt and gt not in rmap:                       # deleted on Google
                if not t["dirty"]:
                    self.s.purge_task(t["id"])
                    self.stats["deleted"] += 1
                    continue
                self.s._set("tasks", t["id"], dict(gt_id=None, gt_updated=None))
                gt = None
            if gt:
                local_ids.add(gt)
                r = rmap[gt]
                remote_changed = r.get("updated") != t["gt_updated"]
                if t["dirty"]:
                    if remote_changed and _parse_rfc(r.get("updated", "")) > t["updated"]:
                        self.pull(t, r)
                    else:
                        res = self.api.patch_task(gl, gt, task_body(t))
                        self.mark_clean(t, res)
                        self.stats["pushed"] += 1
                elif remote_changed:
                    self.pull(t, r)
            else:
                res = self.api.insert_task(gl, task_body(t))
                self.s._set("tasks", t["id"], dict(gt_id=res["id"]))
                self.mark_clean(t, res)
                self.stats["pushed"] += 1
        for r in remote_list:
            if r["id"] not in local_ids:
                self.s.add_task(note["id"], r.get("title") or "(no title)", r.get("notes", "") or "",
                                (r.get("due") or "")[:10] or None, None, 1, "", r["id"], r.get("updated"),
                                1 if r.get("status") == "completed" else 0, 0, _parse_rfc(r.get("updated", "")),
                                unseen=0 if note["id"] in self.fresh else 1)
                self.stats["pulled"] += 1

    def mark_clean(self, t, res):
        self.s.db.execute("UPDATE tasks SET dirty=0, gt_updated=? WHERE id=? AND updated=?",
                          (res.get("updated"), t["id"], t["updated"]))
        self.s.db.execute("UPDATE tasks SET gt_updated=? WHERE id=?", (res.get("updated"), t["id"]))
        self.s.db.commit()

    def pull(self, t, r):
        due = (r.get("due") or "")[:10] or None
        f = dict(title=r.get("title") or "(no title)", description=r.get("notes", "") or "",
                 done=1 if r.get("status") == "completed" else 0, due_date=due,
                 gt_updated=r.get("updated"), dirty=0, updated=_parse_rfc(r.get("updated", "")))
        if t["note_id"] not in self.fresh:
            f["unseen"] = 1
        if not due:
            f.update(due_time=None, all_day=1, repeat="")
        if due != t["due_date"]:
            f["notified"] = 0
        self.s._set("tasks", t["id"], f)
        self.stats["pulled"] += 1


# --------------------------------------------------------------------------
# Google sign-in (token kept in Windows Credential Manager)
# --------------------------------------------------------------------------
def has_token():
    try:
        return bool(keyring.get_password(TOKEN_SERVICE, TOKEN_USER))
    except Exception:
        return False


def load_creds():
    raw = keyring.get_password(TOKEN_SERVICE, TOKEN_USER)
    if not raw:
        return None
    return Credentials.from_authorized_user_info(json.loads(raw), SCOPES)


def save_creds(creds):
    keyring.set_password(TOKEN_SERVICE, TOKEN_USER, creds.to_json())


def delete_creds():
    try:
        keyring.delete_password(TOKEN_SERVICE, TOKEN_USER)
    except Exception:
        pass


def valid_creds():
    creds = load_creds()
    if creds is None:
        return None
    if not creds.valid:
        if creds.refresh_token:
            creds.refresh(Request())
            save_creds(creds)
        else:
            return None
    return creds


def google_login():
    path = credentials_path()
    flow = InstalledAppFlow.from_client_secrets_file(path, SCOPES)
    creds = flow.run_local_server(
        port=0, timeout_seconds=240,
        authorization_prompt_message="",
        success_message="Sign-in complete. You can close this tab and return to Sticky Tasks.")
    save_creds(creds)


def classify_error(exc):
    name = exc.__class__.__name__
    text = str(exc).lower()
    if isinstance(exc, HttpError):
        st = http_status(exc)
        if st in (401,):
            return "auth", "Please sign in again."
        if st == 403 and ("not been used" in text or "disabled" in text):
            return "error", "The Google Tasks API is not enabled for your Google Cloud project."
        return "error", "Google returned an error (%s)." % st
    if name == "RefreshError":
        return "auth", "Please sign in again."
    if (isinstance(exc, (OSError, ConnectionError, TimeoutError)) or "ServerNotFound" in name
            or "TransportError" in name or "timeout" in text or "connection" in text):
        return "offline", "Offline"
    return "error", "Sync problem: %s" % (str(exc) or name)


class SyncWorker(QThread):
    done = pyqtSignal(str, str)

    def run(self):
        store = None
        try:
            creds = valid_creds()
            if creds is None:
                self.done.emit("auth", "Please sign in to Google.")
                return
            store = Store(db_path())
            Syncer(store, GoogleApi(creds)).run()
            self.done.emit("ok", "")
        except Exception as exc:
            code, msg = classify_error(exc)
            self.done.emit(code, msg)
        finally:
            if store:
                store.db.close()


class AuthWorker(QThread):
    done = pyqtSignal(bool, str)

    def run(self):
        try:
            google_login()
            self.done.emit(True, "")
        except Exception as exc:
            self.done.emit(False, str(exc) or exc.__class__.__name__)


# --------------------------------------------------------------------------
# Display helpers
# --------------------------------------------------------------------------
def due_text(t):
    if not t["due_date"]:
        return ""
    d = date.fromisoformat(t["due_date"])
    td = date.today()
    if d == td:
        s = "Today"
    elif d == td + timedelta(days=1):
        s = "Tomorrow"
    elif d == td - timedelta(days=1):
        s = "Yesterday"
    else:
        s = d.strftime("%a, %d %b") + (" %d" % d.year if d.year != td.year else "")
    if not t["all_day"] and t["due_time"]:
        s += "  ·  " + t["due_time"]
    if t["repeat"]:
        s += "  ↻"
    return s


def due_datetime(t):
    d = date.fromisoformat(t["due_date"])
    hh, mm = (9, 0)
    if not t["all_day"] and t["due_time"]:
        hh, mm = [int(x) for x in t["due_time"].split(":")]
    return datetime(d.year, d.month, d.day, hh, mm)


def is_overdue(t):
    if t["done"] or not t["due_date"]:
        return False
    if t["all_day"] or not t["due_time"]:
        return date.fromisoformat(t["due_date"]) < date.today()
    return due_datetime(t) < datetime.now()


def color_icon(hexcolor, size=14):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(hexcolor))
    p.setPen(Qt.NoPen)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


def app_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(THEMES[DEFAULT_THEME]["accent"]))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 16, 16)
    pen = QPen(QColor("white"), 6)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(19, 34), QPointF(28, 43), QPointF(46, 22)]))
    p.end()
    return QIcon(pm)


DIALOG_QSS = """
QDialog { background: #FFFFFF; }
QLabel { color: #2B2350; }
QLineEdit, QPlainTextEdit, QDateEdit, QTimeEdit, QComboBox, QSpinBox {
  background: #F6F3FF; border: 1.5px solid #D9CEFF; border-radius: 8px; padding: 6px 8px; color: #2B2350; }
QLineEdit:focus, QPlainTextEdit:focus, QDateEdit:focus, QTimeEdit:focus, QComboBox:focus { border: 1.5px solid #7B5CF0; }
QPushButton { background: #7B5CF0; color: white; border: none; border-radius: 16px; padding: 8px 20px; font-weight: 600; }
QPushButton:hover { background: #6648D8; }
QPushButton#ghost { background: #F3EEFF; color: #3B2A8C; }
QPushButton#danger { background: #FFFFFF; color: #C62828; border: 1.5px solid #C62828; }
"""


# --------------------------------------------------------------------------
# Dialogs
# --------------------------------------------------------------------------
class CustomRepeatDialog(QDialog):
    def __init__(self, parent, rule=None, start=None):
        super().__init__(parent)
        self.setWindowTitle("Custom repeat")
        self.setStyleSheet(DIALOG_QSS)
        rule = rule or {"unit": "week", "every": 1, "days": [(start or date.today()).weekday()]}
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Repeat every"))
        self.every = QSpinBox()
        self.every.setRange(1, 99)
        self.every.setValue(int(rule.get("every", 1)))
        self.unit = QComboBox()
        for u in ("day", "week", "month", "year"):
            self.unit.addItem(u + "(s)", u)
        self.unit.setCurrentIndex(["day", "week", "month", "year"].index(rule.get("unit", "week")))
        row.addWidget(self.every)
        row.addWidget(self.unit)
        row.addStretch(1)
        lay.addLayout(row)
        self.days_box = QWidget()
        dl = QHBoxLayout(self.days_box)
        dl.setContentsMargins(0, 0, 0, 0)
        self.day_checks = []
        for i, name in enumerate(WEEKDAYS):
            c = QCheckBox(name)
            c.setChecked(i in (rule.get("days") or []))
            self.day_checks.append(c)
            dl.addWidget(c)
        lay.addWidget(self.days_box)
        lay.addWidget(QLabel("Ends"))
        self.r_never = QRadioButton("Never")
        self.r_on = QRadioButton("On")
        self.r_after = QRadioButton("After")
        self.until = QDateEdit(QDate.currentDate().addMonths(3))
        self.until.setCalendarPopup(True)
        self.until.setDisplayFormat("d MMMM yyyy")
        self.count = QSpinBox()
        self.count.setRange(1, 999)
        self.count.setValue(int(rule.get("count", 10)))
        lay.addWidget(self.r_never)
        r2 = QHBoxLayout()
        r2.addWidget(self.r_on)
        r2.addWidget(self.until)
        r2.addStretch(1)
        lay.addLayout(r2)
        r3 = QHBoxLayout()
        r3.addWidget(self.r_after)
        r3.addWidget(self.count)
        r3.addWidget(QLabel("occurrences"))
        r3.addStretch(1)
        lay.addLayout(r3)
        end = rule.get("end", "never")
        {"never": self.r_never, "on": self.r_on, "after": self.r_after}[end].setChecked(True)
        if rule.get("until"):
            self.until.setDate(QDate.fromString(rule["until"], "yyyy-MM-dd"))
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Done")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)
        self.unit.currentIndexChanged.connect(self._toggle_days)
        self._toggle_days()

    def _toggle_days(self):
        self.days_box.setVisible(self.unit.currentData() == "week")

    def rule(self):
        r = {"unit": self.unit.currentData(), "every": self.every.value()}
        if r["unit"] == "week":
            days = [i for i, c in enumerate(self.day_checks) if c.isChecked()]
            if days:
                r["days"] = days
        if self.r_on.isChecked():
            r["end"] = "on"
            r["until"] = self.until.date().toString("yyyy-MM-dd")
        elif self.r_after.isChecked():
            r["end"] = "after"
            r["count"] = self.count.value()
        else:
            r["end"] = "never"
        return r


class TaskDialog(QDialog):
    def __init__(self, parent, notes, note_id, task=None):
        super().__init__(parent)
        self.setWindowTitle("Edit task" if task else "New task")
        self.setStyleSheet(DIALOG_QSS)
        self.setMinimumWidth(440)
        self.deleted = False
        self._custom = None
        self._prev = 0
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Add title")
        self.title.setStyleSheet("font-size: 16px; font-weight: 600;")
        lay.addWidget(self.title)

        self.has_date = QCheckBox("Due date")
        lay.addWidget(self.has_date)
        row = QHBoxLayout()
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("d MMMM yyyy")
        self.time = QTimeEdit(QTime(9, 0))
        self.time.setDisplayFormat("HH:mm")
        self.allday = QCheckBox("All day")
        self.allday.setChecked(True)
        row.addWidget(self.date, 2)
        row.addWidget(self.time, 1)
        row.addWidget(self.allday)
        lay.addLayout(row)
        self.repeat = QComboBox()
        for _ in range(6):
            self.repeat.addItem("")
        lay.addWidget(self.repeat)

        self.desc = QPlainTextEdit()
        self.desc.setPlaceholderText("Add description")
        self.desc.setFixedHeight(90)
        lay.addWidget(self.desc)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("List"))
        self.list = QComboBox()
        for n in notes:
            self.list.addItem(n["title"], n["id"])
        idx = max(0, self.list.findData(note_id))
        self.list.setCurrentIndex(idx)
        row2.addWidget(self.list, 1)
        lay.addLayout(row2)

        btns = QHBoxLayout()
        if task:
            d = QPushButton("Delete")
            d.setObjectName("danger")
            d.clicked.connect(self._delete)
            btns.addWidget(d)
        btns.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        self.save = QPushButton("Save")
        self.save.setDefault(True)
        self.save.clicked.connect(self._accept)
        btns.addWidget(cancel)
        btns.addWidget(self.save)
        lay.addLayout(btns)

        if task:
            self.title.setText(task["title"])
            self.desc.setPlainText(task["description"] or "")
            if task["due_date"]:
                self.has_date.setChecked(True)
                self.date.setDate(QDate.fromString(task["due_date"], "yyyy-MM-dd"))
                self.allday.setChecked(bool(task["all_day"]) or not task["due_time"])
                if task["due_time"]:
                    self.time.setTime(QTime.fromString(task["due_time"], "HH:mm"))
        self._relabel()
        if task and task["repeat"]:
            try:
                rule = json.loads(task["repeat"])
                idx = preset_index(rule, self.date.date().toPyDate())
                if idx == 5:
                    self._custom = rule
                self.repeat.setCurrentIndex(idx)
                self._relabel()
            except ValueError:
                pass
        self._prev = self.repeat.currentIndex()
        self.has_date.toggled.connect(self._enable)
        self.allday.toggled.connect(self._enable)
        self.date.dateChanged.connect(self._relabel)
        self.repeat.activated.connect(self._repeat_chosen)
        self._enable()

    def _enable(self):
        on = self.has_date.isChecked()
        self.date.setEnabled(on)
        self.allday.setEnabled(on)
        self.time.setEnabled(on and not self.allday.isChecked())
        self.repeat.setEnabled(on)

    def _relabel(self, *args):
        d = self.date.date().toPyDate()
        labels = ["Does not repeat", "Daily", "Weekly on " + d.strftime("%A"),
                  "Monthly on day %d" % d.day, "Annually on %s %d" % (d.strftime("%B"), d.day),
                  ("Custom: " + describe_rule(self._custom)) if self._custom else "Custom..."]
        for i, s in enumerate(labels):
            self.repeat.setItemText(i, s)

    def _repeat_chosen(self, idx):
        if idx == 5:
            dlg = CustomRepeatDialog(self, self._custom, self.date.date().toPyDate())
            if dlg.exec_() == QDialog.Accepted:
                self._custom = dlg.rule()
                self._relabel()
                self._prev = 5
            else:
                self.repeat.setCurrentIndex(self._prev)
        else:
            self._prev = idx

    def _delete(self):
        if QMessageBox.question(self, "Delete task", "Delete this task?") == QMessageBox.Yes:
            self.deleted = True
            self.accept()

    def _accept(self):
        if not self.title.text().strip():
            QMessageBox.warning(self, "Title needed", "Please enter a title for the task.")
            return
        self.accept()

    def values(self):
        dated = self.has_date.isChecked()
        d = self.date.date().toPyDate()
        idx = self.repeat.currentIndex()
        rule = None
        if dated:
            rule = self._custom if idx == 5 else preset_rule(idx, d)
        return dict(
            title=self.title.text().strip(), description=self.desc.toPlainText().strip(),
            due_date=d.isoformat() if dated else None,
            due_time=(self.time.time().toString("HH:mm") if dated and not self.allday.isChecked() else None),
            all_day=0 if dated and not self.allday.isChecked() else 1,
            repeat=json.dumps(rule) if rule else "", note_id=self.list.currentData())


# --------------------------------------------------------------------------
# Note window widgets
# --------------------------------------------------------------------------
class Check(QWidget):
    toggled = pyqtSignal()

    def __init__(self, th, done):
        super().__init__()
        self.th, self.done = th, done
        self.setFixedSize(24, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Complete task")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        acc = QColor(self.th["accent"])
        p.setPen(QPen(acc, 2))
        p.setBrush(acc if self.done else Qt.NoBrush)
        p.drawRoundedRect(QRectF(3, 3, 18, 18), 6, 6)
        if self.done:
            pen = QPen(QColor("white"), 2.4)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawPolyline(QPolygonF([QPointF(7.5, 12.5), QPointF(10.5, 15.5), QPointF(16.5, 8.5)]))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(acc, 1, Qt.DotLine))
            p.drawRoundedRect(QRectF(0.5, 0.5, 23, 23), 8, 8)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.toggled.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return):
            self.toggled.emit()
        else:
            super().keyPressEvent(e)


class SegBar(QWidget):
    def __init__(self, th):
        super().__init__()
        self.th, self.done, self.total = th, 0, 0
        self.setFixedHeight(8)

    def set_state(self, done, total):
        self.done, self.total = done, total
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w, h = self.width(), self.height()
        soft, acc = QColor(self.th["soft"]), QColor(self.th["accent"])
        n = self.total
        if n == 0:
            p.setBrush(soft)
            p.drawRoundedRect(QRectF(0, 0, w, h), 4, 4)
        elif n <= 12:
            gap = 6
            sw = (w - gap * (n - 1)) / n
            for i in range(n):
                p.setBrush(acc if i < self.done else soft)
                p.drawRoundedRect(QRectF(i * (sw + gap), 0, sw, h), 4, 4)
        else:
            p.setBrush(soft)
            p.drawRoundedRect(QRectF(0, 0, w, h), 4, 4)
            p.setBrush(acc)
            p.drawRoundedRect(QRectF(0, 0, w * self.done / n, h), 4, 4)


class TaskRow(QFrame):
    def __init__(self, ctl, th, t):
        super().__init__()
        self.ctl, self.t = ctl, t
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 5, 2, 5)
        lay.setSpacing(10)
        self.check = Check(th, bool(t["done"]))
        self.check.toggled.connect(lambda: ctl.toggle_task(t["id"]))
        lay.addWidget(self.check, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        trow = QHBoxLayout()
        trow.setSpacing(6)
        title = QLabel(t["title"])
        title.setWordWrap(True)
        f = QFont(FONT_FAMILY, 10)
        f.setStrikeOut(bool(t["done"]))
        title.setFont(f)
        title.setStyleSheet("color:%s;" % (th["sub"] if t["done"] else th["text"]))
        trow.addWidget(title, 1)
        if t["unseen"]:
            pill = QLabel("NEW")
            pill.setStyleSheet("background:%s; color:white; border-radius:7px; padding:1px 7px; "
                               "font-size:8pt; font-weight:700;" % th["accent"])
            pill.setToolTip("Added or changed from Google Tasks")
            trow.addWidget(pill, 0, Qt.AlignTop)
        col.addLayout(trow)
        txt = due_text(t)
        if txt:
            badge = QLabel(txt)
            red = is_overdue(t)
            badge.setStyleSheet("color:%s; font-size:11px; font-weight:%s;"
                                % (OVERDUE if red else th["sub"], "700" if red else "500"))
            col.addWidget(badge)
        lay.addLayout(col, 1)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.ctl.edit_task(self.t["id"])

    def contextMenuEvent(self, e):
        m = QMenu(self)
        a_edit = m.addAction("Edit...")
        a_up = m.addAction("Move up")
        a_dn = m.addAction("Move down")
        m.addSeparator()
        a_del = m.addAction("Delete")
        r = m.exec_(e.globalPos())
        if r == a_edit:
            self.ctl.edit_task(self.t["id"])
        elif r == a_up:
            self.ctl.shift_task(self.t["id"], -1)
        elif r == a_dn:
            self.ctl.shift_task(self.t["id"], 1)
        elif r == a_del:
            self.ctl.remove_task(self.t["id"])


class DragHeader(QFrame):
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()
        else:
            super().mousePressEvent(e)


MARGIN = 10


class Chevron(QToolButton):
    """Collapse / expand button with a painted chevron."""

    def __init__(self):
        super().__init__()
        self.collapsed = False
        self.color = "#3B2A8C"
        self.hover = "#D9CEFF"
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Collapse or expand note")

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.hover))
            p.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 12, 12)
        pen = QPen(QColor(self.color), 2.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self.collapsed:      # click to expand: chevron points down
            pts = [QPointF(cx - 5, cy - 2.5), QPointF(cx, cy + 2.5), QPointF(cx + 5, cy - 2.5)]
        else:                   # click to collapse: chevron points up
            pts = [QPointF(cx - 5, cy + 2.5), QPointF(cx, cy - 2.5), QPointF(cx + 5, cy + 2.5)]
        p.drawPolyline(QPolygonF(pts))


class NoteWindow(QWidget):
    def __init__(self, ctl, note_id):
        super().__init__()
        self.ctl, self.note_id = ctl, note_id
        self._collapsed = False
        self._exp_h = 440
        self._title_full = ""
        self.th = THEMES[DEFAULT_THEME]
        self.setMouseTracking(True)
        self.setMinimumSize(270, 250)
        self._save = QTimer(self)
        self._save.setSingleShot(True)
        self._save.timeout.connect(self._save_geometry)
        self._build()
        self.apply_flags()
        n = ctl.store.note(note_id)
        x, y, w, h = self._initial_geometry(n)
        self.setGeometry(x, y, w, h)
        self._exp_h = h
        if n["collapsed"]:
            self.set_collapsed(True)
        self.refresh()

    # -- layout
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.card = QFrame()
        self.card.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(40, 30, 90, 70))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(16, 10, 16, 12)
        lay.setSpacing(8)

        self.header = DragHeader()
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(0, 2, 0, 2)
        hl.setSpacing(2)
        self.collapse_btn = Chevron()
        self.collapse_btn.clicked.connect(self.toggle_collapse)
        hl.addWidget(self.collapse_btn)
        self.title_btn = QToolButton()
        self.title_btn.setObjectName("titleBtn")
        self.title_btn.setPopupMode(QToolButton.InstantPopup)
        self.title_btn.setCursor(Qt.PointingHandCursor)
        self.title_btn.setAccessibleName("Choose list")
        self.title_menu = QMenu(self)
        self.title_menu.aboutToShow.connect(self._fill_title_menu)
        self.title_btn.setMenu(self.title_menu)
        hl.addWidget(self.title_btn)
        self.badge = QPushButton()
        self.badge.setObjectName("badge")
        self.badge.setCursor(Qt.PointingHandCursor)
        self.badge.setFixedHeight(20)
        self.badge.setMinimumWidth(20)
        self.badge.setToolTip("Added or changed from Google Tasks. Click to mark as seen.")
        self.badge.clicked.connect(lambda: self.ctl.mark_all_seen(self.note_id))
        self.badge.hide()
        hl.addWidget(self.badge)
        hl.addStretch(1)
        self.color_btn = QToolButton()
        self.color_btn.setObjectName("hbtn")
        self.color_btn.setToolTip("Change colour")
        self.color_btn.setPopupMode(QToolButton.InstantPopup)
        self.color_btn.setAccessibleName("Change colour")
        cm = QMenu(self)
        for name, th in THEMES.items():
            a = cm.addAction(color_icon(th["accent"]), name)
            a.triggered.connect(lambda _=False, nm=name: self.ctl.set_color(self.note_id, nm))
        self.color_btn.setMenu(cm)
        hl.addWidget(self.color_btn)
        self.menu_btn = QToolButton()
        self.menu_btn.setObjectName("hbtn")
        self.menu_btn.setText("⋯")
        self.menu_btn.setAccessibleName("Note menu")
        self.menu_btn.setPopupMode(QToolButton.InstantPopup)
        mm = QMenu(self)
        mm.addAction("New list", self.ctl.new_note)
        mm.addAction("Rename list...", lambda: self.ctl.rename_note(self.note_id))
        mm.addAction("Sync now", lambda: self.ctl.sync_now(manual=True))
        mm.addAction("Clear completed tasks", lambda: self.ctl.clear_completed(self.note_id))
        mm.addAction("Mark all as seen", lambda: self.ctl.mark_all_seen(self.note_id))
        mm.addSeparator()
        mm.addAction("Delete list...", lambda: self.ctl.delete_note(self.note_id))
        self.menu_btn.setMenu(mm)
        hl.addWidget(self.menu_btn)
        self.close_btn = self._hbtn("×", "Hide note", lambda: self.ctl.hide_note(self.note_id))
        hl.addWidget(self.close_btn)
        lay.addWidget(self.header)

        self.bar = SegBar(THEMES[DEFAULT_THEME])
        lay.addWidget(self.bar)
        self.count = QLabel()
        self.count.setObjectName("count")
        lay.addWidget(self.count)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 0, 4, 0)
        self.body_lay.setSpacing(0)
        self.scroll.setWidget(self.body)
        lay.addWidget(self.scroll, 1)

        self.foot = QWidget()
        foot = QHBoxLayout(self.foot)
        foot.setContentsMargins(0, 0, 0, 0)
        self.add_btn = QPushButton("+ Add task")
        self.add_btn.setObjectName("addBtn")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.clicked.connect(lambda: self.ctl.add_task(self.note_id))
        foot.addWidget(self.add_btn)
        foot.addStretch(1)
        self.status = QLabel()
        self.status.setObjectName("status")
        foot.addWidget(self.status)
        lay.addWidget(self.foot)
        self._body_widgets = (self.bar, self.count, self.scroll, self.foot)

    def _hbtn(self, text, tip, fn):
        b = QToolButton()
        b.setObjectName("hbtn")
        b.setText(text)
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(fn)
        return b

    def _initial_geometry(self, n):
        if n["x"] is None:
            idx = max(0, len(self.ctl.store.notes()) - 1)
            return 90 + 36 * (idx % 8), 90 + 36 * (idx % 8), n["w"] or 340, n["h"] or 440
        return n["x"], n["y"], n["w"], n["h"]

    # -- list dropdown
    def _fill_title_menu(self):
        m = self.title_menu
        m.clear()
        for n in self.ctl.store.notes():
            k = self.ctl.store.unseen_count(n["id"])
            label = n["title"] + ("      ● %d new" % k if k else "")
            th = THEMES.get(n["color"], THEMES[DEFAULT_THEME])
            a = m.addAction(color_icon(th["accent"]), label)
            a.setCheckable(True)
            a.setChecked(n["id"] == self.note_id)
            a.triggered.connect(lambda _=False, nid=n["id"]: QTimer.singleShot(0, lambda: self.ctl.switch_note(self, nid)))
        m.addSeparator()
        m.addAction("+ New list", self.ctl.new_note)

    def _update_title(self):
        fm = QFontMetrics(QFont(FONT_FAMILY, 13, QFont.Bold))
        others = sum(b.sizeHint().width() for b in
                     (self.collapse_btn, self.color_btn, self.menu_btn, self.close_btn))
        if not self.badge.isHidden():
            others += self.badge.sizeHint().width()
        avail = max(60, self.width() - 2 * MARGIN - 32 - others - 36)
        self.title_btn.setText(fm.elidedText(self._title_full, Qt.ElideRight, avail) + "  ▾")
        self.title_btn.setToolTip(self._title_full + "  (click to choose another list)")

    # -- content
    def refresh(self):
        n = self.ctl.store.note(self.note_id)
        if n is None:
            return
        name = n["color"] if n["color"] in THEMES else DEFAULT_THEME
        th = THEMES[name]
        self.th = th
        self.card.setStyleSheet(self._qss(th))
        self._title_full = n["title"]
        self.color_btn.setIcon(color_icon(th["accent"], 16))
        self.collapse_btn.color, self.collapse_btn.hover = th["title"], th["soft"]
        self.collapse_btn.collapsed = self._collapsed
        self.collapse_btn.setToolTip("Expand" if self._collapsed else "Collapse")
        self.collapse_btn.update()
        tasks = self.ctl.store.tasks(self.note_id)
        done = sum(1 for t in tasks if t["done"])
        unseen = self.ctl.store.unseen_count(self.note_id)
        self.badge.setText(str(unseen) if unseen < 100 else "99+")
        self.badge.setToolTip("%d task(s) added or changed from Google Tasks. Click to mark as seen." % unseen)
        self.badge.setVisible(unseen > 0)
        self._update_title()
        self.bar.th = th
        self.bar.set_state(done, len(tasks))
        self.count.setText("%d of %d done" % (done, len(tasks)) if tasks else "No tasks yet")
        while self.body_lay.count():
            it = self.body_lay.takeAt(0)
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        for t in tasks:
            self.body_lay.addWidget(TaskRow(self.ctl, th, t))
        self.body_lay.addStretch(1)
        self.status.setText(self.ctl.status)

    def bind(self, note_id):
        """Switch this window to another list."""
        self.note_id = note_id
        n = self.ctl.store.note(note_id)
        self.set_collapsed(bool(n["collapsed"]))
        self._save_geometry()
        self.refresh()

    @staticmethod
    def _qss(th):
        return """
        QFrame#card { background:%(bg)s; border-radius:24px; }
        QLabel { color:%(text)s; }
        QLabel#count, QLabel#status { color:%(sub)s; font-size:9pt; }
        QToolButton#titleBtn { background:transparent; color:%(title)s; border:none; border-radius:12px;
                               font-size:13pt; font-weight:700; padding:2px 6px; }
        QToolButton#titleBtn:hover { background:%(soft)s; }
        QToolButton#titleBtn::menu-indicator { image:none; }
        QPushButton#badge { background:%(accent)s; color:white; border:none; border-radius:10px;
                            padding:0px 6px; font-size:8pt; font-weight:700; margin-left:2px; margin-right:4px; }
        QToolButton#hbtn { background:transparent; color:%(title)s; border:none; border-radius:12px;
                           font-size:12pt; font-weight:600; padding:0px 5px; }
        QToolButton#hbtn:hover { background:%(soft)s; }
        QToolButton#hbtn::menu-indicator { image:none; }
        QPushButton#addBtn { background:%(accent)s; color:white; border:none; border-radius:16px;
                             padding:8px 16px; font-weight:600; }
        QPushButton#addBtn:hover { background:%(title)s; }
        QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; border:none; }
        QScrollBar:vertical { background:transparent; width:8px; margin:0; }
        QScrollBar::handle:vertical { background:%(soft)s; border-radius:4px; min-height:24px; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
        """ % th

    # -- collapse / expand
    def _collapsed_height(self):
        m = self.card.layout().contentsMargins()
        return 2 * MARGIN + m.top() + m.bottom() + max(self.header.sizeHint().height(), 34)

    def set_collapsed(self, on):
        if on == self._collapsed:
            return
        if on:
            self._exp_h = max(self.height(), 250)
            self._collapsed = True
            for w in self._body_widgets:
                w.hide()
            ch = self._collapsed_height()
            self.setMinimumHeight(ch)
            self.setMaximumHeight(ch)
            self.resize(self.width(), ch)
        else:
            target = self._exp_h
            self._collapsed = False
            for w in self._body_widgets:
                w.show()
            self.setMaximumHeight(16777215)
            self.setMinimumHeight(250)
            self.resize(self.width(), target)
            self._exp_h = target
        self.collapse_btn.collapsed = on
        self.collapse_btn.setToolTip("Expand" if on else "Collapse")
        self.collapse_btn.update()
        self._update_title()

    def toggle_collapse(self):
        self.set_collapsed(not self._collapsed)
        self.ctl.store.update_note(self.note_id, touch=False, collapsed=int(self._collapsed))
        self._save_geometry()

    # -- window behaviour
    def apply_flags(self):
        f = Qt.FramelessWindowHint | Qt.Tool
        if self.ctl.stack == "top":
            f |= Qt.WindowStaysOnTopHint
        elif self.ctl.stack == "bottom":
            f |= Qt.WindowStaysOnBottomHint
        was = self.isVisible()
        self.setWindowFlags(f)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        if was:
            self.show()

    def _edges(self, pos):
        e = Qt.Edges()
        if pos.x() < MARGIN:
            e |= Qt.LeftEdge
        if pos.x() > self.width() - MARGIN:
            e |= Qt.RightEdge
        if not self._collapsed:             # a collapsed note can only be resized sideways
            if pos.y() < MARGIN:
                e |= Qt.TopEdge
            if pos.y() > self.height() - MARGIN:
                e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, e):
        ed = self._edges(e.pos())
        L, R, T, B = Qt.LeftEdge, Qt.RightEdge, Qt.TopEdge, Qt.BottomEdge
        if ed in (L | T, R | B):
            self.setCursor(Qt.SizeFDiagCursor)
        elif ed in (R | T, L | B):
            self.setCursor(Qt.SizeBDiagCursor)
        elif ed in (L, R):
            self.setCursor(Qt.SizeHorCursor)
        elif ed in (T, B):
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, e):
        ed = self._edges(e.pos())
        if e.button() == Qt.LeftButton and ed and self.windowHandle():
            self.windowHandle().startSystemResize(ed)

    def moveEvent(self, e):
        self._save.start(500)

    def resizeEvent(self, e):
        if not self._collapsed:
            self._exp_h = self.height()
        self._update_title()
        self._save.start(500)

    def _save_geometry(self):
        g = self.geometry()
        h = self._exp_h if self._collapsed else g.height()
        self.ctl.store.update_note(self.note_id, touch=False, x=g.x(), y=g.y(), w=g.width(), h=h)

    def closeEvent(self, e):
        e.ignore()
        self.ctl.hide_note(self.note_id)


# --------------------------------------------------------------------------
# Controller: ties the store, windows, tray, sync and reminders together
# --------------------------------------------------------------------------
class Controller(QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.store = Store(db_path())
        self.windows = {}
        self.stack = self.store.meta("stack", "normal")
        self.signed_in = has_token()
        self.status = "Not signed in" if not self.signed_in else "Sync pending"
        self.syncing = False
        self.resync = False
        self._unseen_before = 0
        self.worker = None
        self.auth_worker = None
        if not self.store.notes():
            self.store.add_note("My Tasks")
        self._build_tray()
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(3000)
        self.debounce.timeout.connect(self.sync_now)
        self.sync_timer = QTimer(self)
        self.sync_timer.setInterval(5 * 60 * 1000)
        self.sync_timer.timeout.connect(self.sync_now)
        self.sync_timer.start()
        self.remind_timer = QTimer(self)
        self.remind_timer.setInterval(30 * 1000)
        self.remind_timer.timeout.connect(self.check_reminders)
        self.remind_timer.start()
        self.refresh_all(show=True)
        QTimer.singleShot(1500, self.check_reminders)
        if self.signed_in:
            QTimer.singleShot(800, self.sync_now)

    # -- tray
    def _build_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        m = QMenu()
        m.addAction("Show all notes", self.show_all)
        m.addAction("Hide all notes", self.hide_all)
        m.addAction("New note", self.new_note)
        m.addSeparator()
        m.addAction("Sync now", lambda: self.sync_now(manual=True))
        self.act_google = m.addAction("Sign in to Google", self.toggle_google)
        m.addSeparator()
        sub = m.addMenu("Keep notes")
        grp = QActionGroup(self)
        for key, label in (("normal", "Normal windows"), ("top", "Always on top"),
                           ("bottom", "On the desktop (below other windows)")):
            a = sub.addAction(label)
            a.setCheckable(True)
            a.setChecked(self.stack == key)
            grp.addAction(a)
            a.triggered.connect(lambda _=False, k=key: self.set_stack(k))
        self.act_auto = m.addAction("Start with Windows")
        self.act_auto.setCheckable(True)
        self.act_auto.setChecked(self.autostart_enabled())
        self.act_auto.triggered.connect(self.set_autostart)
        m.addSeparator()
        m.addAction("About", self.about)
        m.addAction("Quit", self.quit)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.show_all() if r in (
            QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self._update_google_action()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _update_google_action(self):
        self.act_google.setText("Sign out of Google" if self.signed_in else "Sign in to Google")

    def about(self):
        QMessageBox.about(None, "About " + APP_NAME,
                          "<b>%s</b> %s<br>Pastel sticky notes with Google Tasks sync.<br><br>"
                          "Notes are stored on this PC in:<br>%s<br><br>"
                          "Google Tasks keeps title, description, due date, done and list. "
                          "Due time and repeat are kept in this app." % (APP_NAME, APP_VERSION, data_dir()))

    def quit(self):
        self.store.db.commit()
        self.tray.hide()
        self.app.quit()

    # -- windows
    def refresh_all(self, show=False):
        notes = self.store.notes()
        ids = {n["id"] for n in notes}
        for nid in list(self.windows):
            if nid not in ids:
                w = self.windows.pop(nid)
                w.deleteLater()
        for n in notes:
            if n["id"] not in self.windows:
                self.windows[n["id"]] = NoteWindow(self, n["id"])
                if show and n["visible"]:
                    self.windows[n["id"]].show()
            else:
                self.windows[n["id"]].refresh()

    def refresh_note(self, nid):
        w = self.windows.get(nid)
        if w:
            w.refresh()

    def show_all(self):
        for n in self.store.notes():
            self.store.update_note(n["id"], touch=False, visible=1)
        self.refresh_all()
        for w in self.windows.values():
            w.show()
            w.raise_()

    def hide_all(self):
        for n in self.store.notes():
            self.store.update_note(n["id"], touch=False, visible=0)
        for w in self.windows.values():
            w.hide()

    def hide_note(self, nid):
        self.store.update_note(nid, touch=False, visible=0)
        w = self.windows.get(nid)
        if w:
            w.hide()
        if not any(x["visible"] for x in self.store.notes()) and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(APP_NAME, "Notes are hidden. Use the tray icon to show them again.",
                                  QSystemTrayIcon.Information, 3000)
        elif not QSystemTrayIcon.isSystemTrayAvailable():
            w and w.show()

    def new_note(self):
        nid = self.store.add_note("New note", color=list(THEMES)[len(self.store.notes()) % len(THEMES)])
        self.refresh_all()
        self.windows[nid].show()
        self.windows[nid].raise_()
        self.schedule_sync()

    def switch_note(self, win, new_id):
        """Show another list in this window (the two windows swap lists, so each list keeps one window)."""
        old = win.note_id
        if new_id == old:
            return
        other = self.windows.get(new_id)
        vis_other = self.store.note(new_id)["visible"]
        self.windows[new_id] = win
        if other is not None:
            self.windows[old] = other
        else:
            self.windows.pop(old, None)
        self.store.update_note(new_id, touch=False, visible=1)
        self.store.update_note(old, touch=False, visible=vis_other)
        win.bind(new_id)
        if other is not None:
            other.bind(old)

    def mark_all_seen(self, nid):
        self.store.clear_unseen(nid)
        self.refresh_note(nid)

    def rename_note(self, nid):
        n = self.store.note(nid)
        text, ok = QInputDialog.getText(self.windows.get(nid), "Rename note", "Note (list) name:", text=n["title"])
        if ok and text.strip():
            self.store.update_note(nid, title=text.strip())
            self.refresh_note(nid)
            self.schedule_sync()

    def delete_note(self, nid):
        n = self.store.note(nid)
        extra = "\nIts Google Tasks list will be deleted too." if n["gl_id"] else ""
        r = QMessageBox.question(self.windows.get(nid), "Delete note",
                                 "Delete '%s' and all its tasks?%s" % (n["title"], extra))
        if r != QMessageBox.Yes:
            return
        if len(self.store.notes()) == 1:
            self.store.add_note("My Tasks")
        self.store.delete_note(nid)
        self.refresh_all()
        self.schedule_sync()

    def set_color(self, nid, name):
        self.store.update_note(nid, touch=False, color=name)
        self.refresh_note(nid)

    def set_stack(self, key):
        self.stack = key
        self.store.set_meta("stack", key)
        for w in self.windows.values():
            w.apply_flags()

    # -- tasks
    def changed(self, *note_ids):
        for nid in set(note_ids):
            self.refresh_note(nid)
        self.schedule_sync()

    def add_task(self, nid):
        self._dialog(nid, None)

    def edit_task(self, tid):
        t = self.store.task(tid)
        if t:
            if t["unseen"]:
                self.store.mark_seen(tid)
                self.refresh_note(t["note_id"])
            self._dialog(t["note_id"], t)

    def _dialog(self, nid, task):
        dlg = TaskDialog(self.windows.get(nid), self.store.notes(), nid, task)
        if dlg.exec_() != QDialog.Accepted:
            return
        if task and dlg.deleted:
            self.store.delete_task(task["id"])
            return self.changed(nid)
        v = dlg.values()
        new_note = v.pop("note_id")
        if task:
            self.store.update_task(task["id"], **v)
            if new_note != task["note_id"]:
                self.store.move_task(task["id"], new_note)
            self.changed(task["note_id"], new_note)
        else:
            self.store.add_task(new_note, **v)
            self.changed(new_note)

    def toggle_task(self, tid):
        t = self.store.task(tid)
        self.store.toggle_done(tid)
        self.changed(t["note_id"])

    def shift_task(self, tid, delta):
        t = self.store.task(tid)
        self.store.shift_task(tid, delta)
        self.changed(t["note_id"])

    def remove_task(self, tid):
        t = self.store.task(tid)
        if QMessageBox.question(self.windows.get(t["note_id"]), "Delete task", "Delete this task?") == QMessageBox.Yes:
            self.store.delete_task(tid)
            self.changed(t["note_id"])

    def clear_completed(self, nid):
        self.store.clear_completed(nid)
        self.changed(nid)

    # -- reminders
    def check_reminders(self):
        now = datetime.now()
        fired = []
        for t in self.store.due_unnotified():
            try:
                dt = due_datetime(t)
            except ValueError:
                continue
            if dt <= now:
                if now - dt < timedelta(hours=24):
                    fired.append(t)
                self.store._set("tasks", t["id"], dict(notified=1))
        for t in fired[:3]:
            n = self.store.note(t["note_id"])
            self.tray.showMessage("Task due: " + t["title"], "%s  (%s)" % (due_text(t), n["title"] if n else ""),
                                  QSystemTrayIcon.Information, 10000)
        if len(fired) > 3:
            self.tray.showMessage(APP_NAME, "%d more tasks are due." % (len(fired) - 3),
                                  QSystemTrayIcon.Information, 8000)
        if fired:
            self.refresh_all()

    # -- google
    def toggle_google(self):
        if self.signed_in:
            r = QMessageBox.question(
                None, "Sign out",
                "Sign out of Google?\n\nYour notes stay on this PC. They will be uploaded again "
                "if you sign in later (to this or another account).")
            if r == QMessageBox.Yes:
                delete_creds()
                self.store.unlink_all()
                self.signed_in = False
                self.set_status("Not signed in")
                self._update_google_action()
        else:
            self.sign_in()

    def sign_in(self):
        if not os.path.isfile(credentials_path()):
            QMessageBox.information(
                None, "Google setup needed",
                "Select the Google OAuth client file (credentials.json) for this app.\n"
                "See README.md, 'Google setup'.")
            path, _ = QFileDialog.getOpenFileName(None, "Select credentials.json", "", "JSON files (*.json)")
            if not path:
                return
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if "installed" not in data:
                    raise ValueError("The file must be an OAuth client of type 'Desktop app'.")
                shutil.copyfile(path, credentials_path())
            except Exception as exc:
                QMessageBox.warning(None, "Invalid file", str(exc))
                return
        self.set_status("Waiting for Google sign-in...")
        self.auth_worker = AuthWorker()
        self.auth_worker.done.connect(self._signed_in)
        self.auth_worker.start()
        QMessageBox.information(None, "Sign in", "Your browser will open to sign in to Google.\n"
                                "Come back here when you have finished.")

    def _signed_in(self, ok, msg):
        if ok:
            self.signed_in = True
            self._update_google_action()
            self.set_status("Signed in")
            self.sync_now()
        else:
            self.set_status("Not signed in")
            QMessageBox.warning(None, "Sign-in failed", msg or "Sign-in was not completed.")

    def schedule_sync(self):
        if self.signed_in:
            self.debounce.start()

    def sync_now(self, manual=False):
        if not self.signed_in:
            if manual:
                self.sign_in()
            return
        if self.syncing:
            self.resync = True
            return
        self.syncing = True
        self._unseen_before = self.store.total_unseen()
        self.set_status("Syncing...")
        self.worker = SyncWorker()
        self.worker.done.connect(self._sync_done)
        self.worker.start()

    def _sync_done(self, code, msg):
        self.syncing = False
        if code == "ok":
            self.set_status("Synced " + datetime.now().strftime("%H:%M"))
        elif code == "offline":
            self.set_status("Offline - will sync later")
        elif code == "auth":
            self.signed_in = False
            self._update_google_action()
            self.set_status("Please sign in again")
            self.tray.showMessage(APP_NAME, msg, QSystemTrayIcon.Warning, 6000)
        else:
            self.set_status("Sync problem")
            self.tray.showMessage(APP_NAME, msg, QSystemTrayIcon.Warning, 8000)
        self.refresh_all()
        if code == "ok":
            gained = self.store.total_unseen() - self._unseen_before
            if gained > 0:
                self.tray.showMessage(APP_NAME, "%d task(s) added or changed from Google Tasks." % gained,
                                      QSystemTrayIcon.Information, 6000)
        if self.resync:
            self.resync = False
            QTimer.singleShot(500, self.sync_now)

    def set_status(self, text):
        self.status = text
        for w in self.windows.values():
            w.status.setText(text)

    # -- start with Windows
    def _run_command(self):
        if getattr(sys, "frozen", False):
            return '"%s"' % sys.executable
        exe = sys.executable
        if exe.lower().endswith("python.exe"):
            exe = exe[:-10] + "pythonw.exe"
        return '"%s" "%s"' % (exe, os.path.abspath(__file__))

    def autostart_enabled(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                winreg.QueryValueEx(k, APP_NAME)
                return True
        except Exception:
            return False

    def set_autostart(self, on):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                                0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, self._run_command())
                else:
                    try:
                        winreg.DeleteValue(k, APP_NAME)
                    except FileNotFoundError:
                        pass
        except Exception:
            QMessageBox.information(None, APP_NAME, "Start with Windows is only available on Windows.")
            self.act_auto.setChecked(False)


def main():
    if hasattr(Qt, "AA_EnableHighDpiScaling"):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont(FONT_FAMILY, 10))
    lock = QLockFile(os.path.join(data_dir(), "app.lock"))
    lock.setStaleLockTime(30000)
    if not lock.tryLock(200):
        QMessageBox.information(None, APP_NAME, "Sticky Tasks is already running (check the system tray).")
        return
    ctl = Controller(app)  # noqa: F841  (kept alive by this reference)
    code = app.exec_()
    lock.unlock()
    sys.exit(code)


if __name__ == "__main__":
    main()
