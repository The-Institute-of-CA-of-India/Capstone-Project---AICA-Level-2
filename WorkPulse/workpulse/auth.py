"""Local user accounts, authentication and login history.

Passwords are stored as PBKDF2-HMAC-SHA256 hashes (200,000 iterations, random
salt). Each account's activity lives in its own database file, so users never
see each other's data; administrators can view any account.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

from .logger import get_logger

log = get_logger("auth")

ITERATIONS = 200_000
MAX_FAILURES = 5
LOCKOUT_SECONDS = 300
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,32}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name   TEXT NOT NULL,
    pw_hash        TEXT NOT NULL,
    salt           TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('admin','user')),
    active         INTEGER NOT NULL DEFAULT 1,
    require_photo  INTEGER NOT NULL DEFAULT 0,
    created_ts     REAL NOT NULL,
    last_login_ts  REAL,
    failed_count   INTEGER NOT NULL DEFAULT 0,
    locked_until   REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS login_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    username    TEXT NOT NULL,
    event       TEXT NOT NULL,
    detail      TEXT,
    photo_path  TEXT
);
CREATE INDEX IF NOT EXISTS ix_login_events_ts ON login_events(ts);
CREATE TABLE IF NOT EXISTS meta (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""


class AuthError(Exception):
    pass


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS)
    return dk.hex(), salt


def check_password_strength(password: str) -> Optional[str]:
    if len(password) < 6:
        return "Password must be at least 6 characters."
    if password.isdigit() or password.isalpha():
        return "Use a mix of letters and numbers."
    return None


class AuthStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def _q(self, sql: str, params=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def _x(self, sql: str, params=()) -> sqlite3.Cursor:
        with self._lock:
            return self.conn.execute(sql, params)

    # meta (machine-wide security options)
    def get_meta(self, key: str, default=None):
        rows = self._q("SELECT value FROM meta WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_meta(self, key: str, value) -> None:
        self._x("INSERT INTO meta(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))

    # users
    def has_users(self) -> bool:
        return bool(self._q("SELECT 1 FROM users LIMIT 1"))

    def list_users(self) -> list[dict]:
        return self._q("SELECT id, username, display_name, role, active, require_photo, created_ts, last_login_ts, "
                       "failed_count, locked_until FROM users ORDER BY role, username")

    def get_user(self, username: str) -> Optional[dict]:
        rows = self._q("SELECT id, username, display_name, role, active, require_photo, created_ts, last_login_ts "
                       "FROM users WHERE username=?", (username,))
        return rows[0] if rows else None

    def create_user(self, username: str, password: str, display_name: str = "", role: str = "user",
                    require_photo: bool = False, by: str = "") -> dict:
        username = username.strip()
        if not USERNAME_RE.match(username):
            raise AuthError("Username must be 3-32 characters: letters, numbers, dot, dash or underscore.")
        weak = check_password_strength(password)
        if weak:
            raise AuthError(weak)
        if self.get_user(username):
            raise AuthError(f"User '{username}' already exists.")
        if role not in ("admin", "user"):
            raise AuthError("Role must be admin or user.")
        h, salt = hash_password(password)
        self._x("INSERT INTO users(username, display_name, pw_hash, salt, role, require_photo, created_ts) "
                "VALUES (?,?,?,?,?,?,?)", (username, display_name.strip() or username, h, salt, role,
                                           1 if require_photo else 0, time.time()))
        self.log_event(username, "user_created", f"role={role} by={by or 'setup'}")
        return self.get_user(username)

    def verify(self, username: str, password: str) -> dict:
        """Returns the user on success; raises AuthError with a friendly message otherwise."""
        rows = self._q("SELECT * FROM users WHERE username=?", (username.strip(),))
        if not rows:
            self.log_event(username.strip() or "?", "login_failed", "unknown user")
            raise AuthError("Wrong username or password.")
        u = rows[0]
        now = time.time()
        if not u["active"]:
            self.log_event(u["username"], "login_failed", "account disabled")
            raise AuthError("This account is disabled. Ask an administrator.")
        if u["locked_until"] > now:
            wait = int(u["locked_until"] - now) // 60 + 1
            raise AuthError(f"Too many attempts. Try again in {wait} minute(s).")
        h, _ = hash_password(password, u["salt"])
        if not hmac.compare_digest(h, u["pw_hash"]):
            fails = u["failed_count"] + 1
            locked = now + LOCKOUT_SECONDS if fails >= MAX_FAILURES else 0
            self._x("UPDATE users SET failed_count=?, locked_until=? WHERE id=?",
                    (0 if locked else fails, locked, u["id"]))
            self.log_event(u["username"], "login_failed", f"bad password ({fails})")
            if locked:
                self.log_event(u["username"], "account_locked", f"{LOCKOUT_SECONDS // 60} min")
                raise AuthError(f"Too many attempts. Account locked for {LOCKOUT_SECONDS // 60} minutes.")
            raise AuthError(f"Wrong username or password. {MAX_FAILURES - fails} attempt(s) left.")
        self._x("UPDATE users SET failed_count=0, locked_until=0, last_login_ts=? WHERE id=?", (now, u["id"]))
        self.log_event(u["username"], "login", "")
        return self.get_user(u["username"])

    def change_password(self, username: str, new_password: str, by: str = "") -> None:
        weak = check_password_strength(new_password)
        if weak:
            raise AuthError(weak)
        h, salt = hash_password(new_password)
        self._x("UPDATE users SET pw_hash=?, salt=?, failed_count=0, locked_until=0 WHERE username=?",
                (h, salt, username))
        self.log_event(username, "password_changed", f"by={by or username}")

    def update_user(self, username: str, by: str = "", **fields) -> None:
        allowed = {"display_name", "role", "active", "require_photo"}
        sets = {k: v for k, v in fields.items() if k in allowed}
        if not sets:
            return
        if sets.get("role") == "user" or sets.get("active") in (0, False):
            target = self.get_user(username)
            admins = [u for u in self.list_users() if u["role"] == "admin" and u["active"]]
            if target and target["role"] == "admin" and len(admins) <= 1:
                raise AuthError("At least one active administrator is required.")
        cols = ", ".join(f"{k}=?" for k in sets)
        self._x(f"UPDATE users SET {cols} WHERE username=?", (*[int(v) if isinstance(v, bool) else v
                                                                   for v in sets.values()], username))
        self.log_event(username, "user_updated", f"{sets} by={by}")

    def delete_user(self, username: str, by: str = "") -> None:
        target = self.get_user(username)
        if not target:
            return
        admins = [u for u in self.list_users() if u["role"] == "admin" and u["active"]]
        if target["role"] == "admin" and len(admins) <= 1:
            raise AuthError("You cannot delete the last administrator.")
        self._x("DELETE FROM users WHERE username=?", (username,))
        self.log_event(username, "user_deleted", f"by={by}")

    # history
    def log_event(self, username: str, event: str, detail: str = "", photo_path: str = "") -> None:
        try:
            self._x("INSERT INTO login_events(ts, username, event, detail, photo_path) VALUES (?,?,?,?,?)",
                    (time.time(), username, event, detail[:300], photo_path or None))
        except sqlite3.Error as exc:
            log.warning("could not log auth event: %s", exc)

    def events(self, username: Optional[str] = None, limit: int = 200, since: float = 0) -> list[dict]:
        if username:
            return self._q("SELECT * FROM login_events WHERE username=? AND ts>=? ORDER BY ts DESC LIMIT ?",
                           (username, since, limit))
        return self._q("SELECT * FROM login_events WHERE ts>=? ORDER BY ts DESC LIMIT ?", (since, limit))

    def purge_photos(self, keep_days: int) -> int:
        """Delete check-in photos older than keep_days (the event row is kept, the photo path cleared)."""
        if keep_days <= 0:
            return 0
        cutoff = time.time() - keep_days * 86400
        rows = self._q("SELECT id, photo_path FROM login_events WHERE photo_path IS NOT NULL AND ts<?", (cutoff,))
        for r in rows:
            try:
                Path(r["photo_path"]).unlink(missing_ok=True)
            except OSError:
                pass
            self._x("UPDATE login_events SET photo_path=NULL, detail=COALESCE(detail,'')||' [photo purged]' "
                    "WHERE id=?", (r["id"],))
        return len(rows)
