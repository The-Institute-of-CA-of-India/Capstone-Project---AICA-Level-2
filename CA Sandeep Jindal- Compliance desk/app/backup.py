"""Google Drive backup and restore (CLAUDE.md section 9). Admin only.

- The LIVE database always stays in data/. Backups are COPIES written into the
  "Google Drive for desktop" folder (e.g. G:\\My Drive\\Compliance Desk Backups), which Google
  Drive then uploads by itself.
- Copies are made with SQLite's backup API, which is safe even while people are using the app.
  Each copy is written under a temporary name, checked (integrity check), then renamed, so Drive
  never uploads a half-written file.
- The newest 30 daily copies are kept; older ones are deleted.
- Restore has a confirmation step (type RESTORE) and first saves a safety copy of the current data.
"""
import os
import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import SCHEMA_VERSION, get_db, get_setting, init_db
from .setup_wizard import DEFAULT_BACKUP_TIME, _set_setting

bp = Blueprint("backup", __name__, url_prefix="/settings/backup")

KEEP = 30
DAILY_NAME = re.compile(r"^compliance-\d{4}-\d{2}-\d{2}_\d{4}\.db$")
SAFETY_NAME = re.compile(r"^compliance-before-restore-\d{4}-\d{2}-\d{2}_\d{6}\.db$")
_backup_lock = threading.Lock()


class BackupError(Exception):
    """A backup/restore problem explained in plain words."""


# ============================================================================
# Settings and the folder
# ============================================================================

def backup_settings():
    """(on?, folder text, 'HH:MM')."""
    return (get_setting("backup_enabled", "1") == "1", get_setting("backup_folder", ""),
            get_setting("backup_time", DEFAULT_BACKUP_TIME) or DEFAULT_BACKUP_TIME)


def folder_problem(folder_text):
    """Why this folder cannot be used, or None if it is fine."""
    if not folder_text:
        return "No backup folder is set."
    folder = Path(folder_text)
    if not folder.is_dir():
        return (f"The folder {folder_text} does not exist. Install Google Drive for desktop "
                "and create the folder, or choose another folder.")
    data_dir = Path(current_app.config["DATABASE"]).resolve().parent
    if folder.resolve() == data_dir or data_dir in folder.resolve().parents:
        return "The backup folder must not be inside the app's data folder - choose the Google Drive folder."
    return None


# ============================================================================
# Making, checking, pruning and listing backups
# ============================================================================

def copy_database(source_path, target_path):
    """Copy one SQLite database file to another with the backup API, then check the copy."""
    temp = Path(str(target_path) + ".tmp")
    temp.unlink(missing_ok=True)
    source = sqlite3.connect(source_path)
    target = sqlite3.connect(temp)
    try:
        source.backup(target)
        healthy = target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        target.close()
        source.close()
    if not healthy:
        temp.unlink(missing_ok=True)
        raise BackupError("The copy failed its integrity check, so it was not kept.")
    os.replace(temp, target_path)       # rename in one step: Drive never sees a half-written file
    return Path(target_path)


def prune(folder):
    """Keep the newest 30 daily backups (safety copies made before a restore are not counted)."""
    daily = sorted((p for p in Path(folder).iterdir() if DAILY_NAME.match(p.name)), key=lambda p: p.name, reverse=True)
    for old in daily[KEEP:]:
        old.unlink(missing_ok=True)
    return len(daily[KEEP:])


def list_backups(folder_text):
    """Backups in the folder, newest first: [{name, kind, size_kb, made}]."""
    if folder_problem(folder_text):
        return []
    result = []
    for p in Path(folder_text).iterdir():
        if DAILY_NAME.match(p.name) or SAFETY_NAME.match(p.name):
            result.append({"name": p.name, "kind": "Daily" if DAILY_NAME.match(p.name) else "Before a restore",
                           "size_kb": max(1, p.stat().st_size // 1024),
                           "made": datetime.fromtimestamp(p.stat().st_mtime)})
    return sorted(result, key=lambda b: b["made"], reverse=True)


def run_backup(force=False):
    """Make today's backup. force=True is the 'Back up now' button. Returns a short result."""
    with _backup_lock:
        on, folder, _time = backup_settings()
        today = dd.today().isoformat()
        if not force and not on:
            return "Daily backup is switched off."
        if not force and get_setting("last_backup_date") == today:
            return "Already backed up today."
        problem = folder_problem(folder)
        if problem:
            return _finish(f"Not backed up: {problem}", success=False)
        now = datetime.now()
        name = f"compliance-{now:%Y-%m-%d_%H%M}.db"
        try:
            path = copy_database(current_app.config["DATABASE"], Path(folder) / name)
        except (BackupError, sqlite3.Error, OSError) as exc:
            return _finish(f"Not backed up: {exc}", success=False)
        removed = prune(folder)
        result = f"Backed up to {path.name} ({max(1, path.stat().st_size // 1024)} KB)"
        if removed:
            result += f"; {removed} old backup{'' if removed == 1 else 's'} removed (keeping {KEEP})"
        return _finish(result, success=True)


def _finish(result, success):
    db = get_db()
    now = datetime.now()
    _set_setting(db, "last_backup_result", f"{now:%Y-%m-%d %H:%M} - {result}")
    if success:
        _set_setting(db, "last_backup_date", dd.today().isoformat())
        _set_setting(db, "last_backup_at", now.strftime("%Y-%m-%d %H:%M"))
    audit("backup", None, None, result)
    db.commit()
    return result


# ============================================================================
# Restore
# ============================================================================

def backup_path(name):
    """The backup file for a name from the list - only plain names of real backups are accepted,
    so a name can never point outside the backup folder."""
    _on, folder, _time = backup_settings()
    if not (DAILY_NAME.match(name) or SAFETY_NAME.match(name)) or folder_problem(folder):
        abort(404)
    path = Path(folder) / name
    if not path.is_file():
        abort(404)
    return path


def summary(path):
    """Counts and version of a database file, opened read-only."""
    conn = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]   # fixed table names, not user input
                  for t in ("clients", "tasks", "users", "notices")}
        counts["version"] = conn.execute("PRAGMA user_version").fetchone()[0]
        counts["healthy"] = conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    finally:
        conn.close()
    return counts


def restore(path):
    """Replace the live data with a backup, after saving a safety copy. Returns the safety copy's name."""
    info = summary(path)
    if not info["healthy"]:
        raise BackupError("This backup failed its integrity check and cannot be restored.")
    if info["version"] > SCHEMA_VERSION:
        raise BackupError("This backup was made by a newer version of Compliance Desk and cannot be restored here.")
    live = current_app.config["DATABASE"]
    safety = Path(path).parent / f"compliance-before-restore-{datetime.now():%Y-%m-%d_%H%M%S}.db"
    copy_database(live, safety)
    get_db().commit()                       # make sure this request holds no open transaction
    source = sqlite3.connect(path)
    target = sqlite3.connect(live)
    try:
        source.backup(target)               # SQLite copies every page, safely, into the live file
    finally:
        target.close()
        source.close()
    init_db(live)                           # an older backup is upgraded to the current structure
    return safety.name


# ============================================================================
# Settings -> Backup pages
# ============================================================================

@bp.get("")
@roles_required("admin")
def page():
    on, folder, time_text = backup_settings()
    return render_template("admin/backup.html", on=on, folder=folder, time_text=time_text,
                           problem=folder_problem(folder), backups=list_backups(folder), keep=KEEP,
                           last=get_setting("last_backup_result", ""), errors=[])


@bp.post("")
@roles_required("admin")
def save():
    on = request.form.get("enabled") == "1"
    folder = v.clean(request.form.get("folder"))
    time_text = v.clean(request.form.get("time"))
    errors = []
    if not v.is_valid_time(time_text):
        errors.append("Enter the time as HH:MM, e.g. 20:00.")
    if not folder:
        errors.append("Enter the backup folder.")
    elif folder_problem(folder) and "data folder" in folder_problem(folder):
        errors.append(folder_problem(folder))
    if errors:
        return render_template("admin/backup.html", on=on, folder=folder, time_text=time_text,
                               problem=folder_problem(folder) if folder else None, backups=[], keep=KEEP,
                               last=get_setting("last_backup_result", ""), errors=errors)
    db = get_db()
    _set_setting(db, "backup_enabled", "1" if on else "0")
    _set_setting(db, "backup_folder", folder)
    _set_setting(db, "backup_time", time_text)
    audit("update", "settings", None, f"Backup {'on' if on else 'off'} at {time_text} to {folder}")
    db.commit()
    from .scheduler import DAILY_BACKUP, reschedule    # imported here: the scheduler imports this module
    reschedule(time_text, DAILY_BACKUP)
    flash("Backup settings saved." + (f" Note: {folder_problem(folder)}" if folder_problem(folder) else ""),
          "success" if not folder_problem(folder) else "warning")
    return redirect(url_for(".page"))


@bp.post("/now")
@roles_required("admin")
def backup_now():
    result = run_backup(force=True)
    flash(result, "error" if result.startswith("Not backed up") else "success")
    return redirect(url_for(".page"))


@bp.route("/restore/<name>", methods=["GET", "POST"])
@roles_required("admin")
def restore_page(name):
    path = backup_path(name)
    error = None
    if request.method == "POST":
        if request.form.get("confirm", "").strip() != "RESTORE":
            error = "Type RESTORE (in capital letters) to confirm."
        else:
            admin_id, admin_name = g.user["id"], g.user["name"]
            try:
                safety = restore(path)
            except (BackupError, sqlite3.Error, OSError) as exc:
                error = str(exc)
            else:
                # Written into the RESTORED data, so the history shows the restore happened. The admin
                # may not exist in that older data, so they are linked only if their account is there.
                db = get_db()
                still_there = db.execute("SELECT 1 FROM users WHERE id = ?", (admin_id,)).fetchone()
                db.execute("INSERT INTO audit_log (user_id, action, details) VALUES (?, 'restore', ?)",
                           (admin_id if still_there else None,
                            f"{admin_name} restored the backup {name}; the data before the restore "
                            f"was saved as {safety}"))
                db.commit()
                flash(f"Restored {name}. The data from just before the restore was saved as {safety}. "
                      "If your account is not in the restored data, you will be asked to log in again.", "success")
                return redirect(url_for(".page"))
    current = summary(current_app.config["DATABASE"])
    return render_template("admin/backup_restore.html", name=name, backup=summary(path), current=current,
                           error=error)
