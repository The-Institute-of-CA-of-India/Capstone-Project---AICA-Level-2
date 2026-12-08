"""Users, password hashing, server-side sessions and login throttling."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from collections import defaultdict, deque

from .db import Database

MIN_PASSWORD = 10
MAX_PASSWORD = 200
USERNAME = re.compile(r"^[A-Za-z0-9._@-]{3,64}$")
_N, _R, _P = 2 ** 14, 8, 1


class AuthError(Exception):
    pass


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return "scrypt$" + "$".join(base64.b64encode(x).decode() for x in (salt, digest))


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=_N, r=_R, p=_P)
        return hmac.compare_digest(actual, base64.b64decode(digest))
    except ValueError:
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(16))


def check_credentials_format(username: str, password: str) -> None:
    if not USERNAME.match(username):
        raise AuthError("Username must be 3-64 letters, digits or . _ @ -")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AuthError(f"Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Auth:
    def __init__(self, database: Database, session_hours: int = 12):
        self.db = database
        self.session_seconds = session_hours * 3600

    def has_users(self) -> bool:
        with self.db.read() as con:
            return con.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None

    def usernames(self) -> list[str]:
        with self.db.read() as con:
            return [r[0] for r in con.execute("SELECT username FROM users ORDER BY username")]

    def create_user(self, username: str, password: str, *, only_if_first: bool = False) -> None:
        check_credentials_format(username, password)
        hashed = hash_password(password)
        with self.db.write() as con:
            if only_if_first and con.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise AuthError("Setup is already complete")
            try:
                con.execute("INSERT INTO users (username, password, created) VALUES (?,?,?)",
                            (username, hashed, int(time.time())))
            except sqlite3.IntegrityError:
                raise AuthError("That username already exists") from None

    def set_password(self, username: str, password: str) -> None:
        check_credentials_format(username, password)
        with self.db.write() as con:
            row = con.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if not row:
                raise AuthError("No such user")
            con.execute("UPDATE users SET password = ? WHERE id = ?",
                        (hash_password(password), row["id"]))
            con.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))

    def delete_user(self, username: str) -> None:
        with self.db.write() as con:
            if not con.execute("DELETE FROM users WHERE username = ?", (username,)).rowcount:
                raise AuthError("No such user")

    def login(self, username: str, password: str) -> str | None:
        """Return a new session token, or None if the credentials are wrong."""
        with self.db.read() as con:
            row = con.execute("SELECT id, password FROM users WHERE username = ?",
                              (username,)).fetchone()
        # Always hash something, so unknown usernames take the same time.
        valid = verify_password(password[:MAX_PASSWORD], row["password"] if row else _DUMMY_HASH)
        if not row or not valid:
            return None
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.db.write() as con:
            con.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
            con.execute("INSERT INTO sessions VALUES (?,?,?)",
                        (_digest(token), row["id"], now + self.session_seconds))
        return token

    def user_for(self, token: str | None) -> str | None:
        if not token:
            return None
        with self.db.read() as con:
            row = con.execute(
                "SELECT u.username FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.token = ? AND s.expires > ?", (_digest(token), int(time.time()))).fetchone()
        return row["username"] if row else None

    def logout(self, token: str | None) -> None:
        if token:
            with self.db.write() as con:
                con.execute("DELETE FROM sessions WHERE token = ?", (_digest(token),))


class Throttle:
    """In-memory failed-login limiter (one server process)."""

    def __init__(self, limit: int = 5, window: int = 900, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._failures: dict[str, deque] = defaultdict(deque)

    def blocked(self, key: str) -> bool:
        queue = self._failures.get(key)
        if not queue:
            return False
        while queue and self.clock() - queue[0] > self.window:
            queue.popleft()
        if not queue:
            del self._failures[key]
            return False
        return len(queue) >= self.limit

    def fail(self, key: str) -> None:
        if len(self._failures) > 10_000:
            self._failures.clear()
        self._failures[key].append(self.clock())

    def clear(self, key: str) -> None:
        self._failures.pop(key, None)
