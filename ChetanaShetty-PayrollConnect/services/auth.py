"""Users, roles, login and the per-session data key."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from core.security import (FieldCipher, KeyPair, SecurityError, derive_kek, hash_password, new_salt,
                           password_problems, unwrap_key, verify_password, wrap_key)
from database import audit
from database.connection import Database, now_iso
from database.repository import Repository

MAX_FAILED = 5
LOCK_MINUTES = 15


class AuthError(Exception):
    pass


@dataclass
class Session:
    db: Database
    user: dict
    cipher: FieldCipher
    permissions: list = field(default_factory=list)

    @property
    def username(self) -> str:
        return self.user["username"]

    @property
    def repo(self) -> Repository:
        return Repository(self.db, self.cipher, self.username)

    def can(self, perm: str) -> bool:
        return "*" in self.permissions or perm in self.permissions

    def require(self, perm: str) -> None:
        if not self.can(perm):
            raise AuthError(f"Your role ({self.user['role']}) does not permit this action ({perm}).")


class AuthService:
    def __init__(self, db: Database):
        self.db = db

    def needs_setup(self) -> bool:
        return (self.db.scalar("SELECT COUNT(*) FROM app_users") or 0) == 0

    def _insert_user(self, username: str, full_name: str, role: str, password: str, dek: bytes) -> int:
        problems = password_problems(password)
        if problems:
            raise AuthError("Password must contain " + " and ".join(problems) + ".")
        if self.db.one("SELECT id FROM app_users WHERE username=?", (username,)):
            raise AuthError("Username already exists")
        salt = new_salt()
        cur = self.db.execute(
            "INSERT INTO app_users(username, full_name, role, password_hash, kek_salt, wrapped_dek, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (username.strip(), full_name, role, hash_password(password), salt,
             wrap_key(derive_kek(password, salt), dek), now_iso()))
        return cur.lastrowid

    def create_admin(self, username: str, full_name: str, password: str) -> Session:
        if not self.needs_setup():
            raise AuthError("Administrator already configured")
        dek = FieldCipher.generate_dek()
        self._insert_user(username, full_name, "admin", password, dek)
        audit.log(self.db, username, "user", "create_admin", new={"username": username})
        session = self.login(username, password)
        ensure_keypair(session)
        return session

    def login(self, username: str, password: str) -> Session:
        user = self.db.one("SELECT * FROM app_users WHERE username=?", (username.strip(),))
        if not user or not user["active"]:
            audit.log(self.db, username, "login", "failed", reason="unknown or inactive user")
            raise AuthError("Invalid username or password")
        if user["locked_until"] and user["locked_until"] > now_iso():
            raise AuthError(f"Account locked after repeated failed attempts until {user['locked_until']}")
        if not verify_password(password, user["password_hash"]):
            failed = user["failed_logins"] + 1
            locked = None
            if failed >= MAX_FAILED:
                locked = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).replace(microsecond=0).isoformat(sep=" ")
                failed = 0
            self.db.execute("UPDATE app_users SET failed_logins=?, locked_until=? WHERE id=?", (failed, locked, user["id"]))
            audit.log(self.db, username, "login", "failed", reason="wrong password")
            raise AuthError("Invalid username or password")
        try:
            dek = unwrap_key(derive_kek(password, user["kek_salt"]), user["wrapped_dek"])
        except SecurityError as exc:
            raise AuthError("Unable to unlock the data key for this user") from exc
        self.db.execute("UPDATE app_users SET failed_logins=0, locked_until=NULL, last_login_at=? WHERE id=?",
                        (now_iso(), user["id"]))
        role = self.db.one("SELECT permissions FROM user_roles WHERE role=?", (user["role"],))
        perms = json.loads(role["permissions"]) if role else []
        audit.log(self.db, username, "login", "success")
        return Session(self.db, user, FieldCipher(dek), perms)

    def verify(self, session: Session, password: str) -> bool:
        """Re-authentication for the session lock screen."""
        user = self.db.one("SELECT password_hash FROM app_users WHERE id=?", (session.user["id"],))
        return bool(user) and verify_password(password, user["password_hash"])

    def create_user(self, session: Session, username: str, full_name: str, role: str, password: str) -> int:
        session.require("*")
        uid = self._insert_user(username, full_name, role, password, session.cipher.dek)
        audit.log(self.db, session.username, "user", "create", new={"username": username, "role": role})
        return uid

    def set_password(self, session: Session, user_id: int, new_password: str) -> None:
        if session.user["id"] != user_id:
            session.require("*")
        problems = password_problems(new_password)
        if problems:
            raise AuthError("Password must contain " + " and ".join(problems) + ".")
        salt = new_salt()
        self.db.execute("UPDATE app_users SET password_hash=?, kek_salt=?, wrapped_dek=?, failed_logins=0,"
                        " locked_until=NULL WHERE id=?",
                        (hash_password(new_password), salt, wrap_key(derive_kek(new_password, salt), session.cipher.dek),
                         user_id))
        audit.log(self.db, session.username, "user", "password_change", new={"user_id": user_id})

    def set_active(self, session: Session, user_id: int, active: bool) -> None:
        session.require("*")
        if user_id == session.user["id"] and not active:
            raise AuthError("You cannot deactivate your own account")
        self.db.execute("UPDATE app_users SET active=? WHERE id=?", (1 if active else 0, user_id))
        audit.log(self.db, session.username, "user", "activate" if active else "deactivate", new={"user_id": user_id})

    def list_users(self) -> list[dict]:
        return self.db.query("SELECT id, username, full_name, role, active, last_login_at, created_at FROM app_users"
                             " ORDER BY username")


def ensure_keypair(session: Session) -> KeyPair:
    repo = session.repo
    token = repo.get_setting("keypair")
    if token:
        return KeyPair.from_private_json(session.cipher.decrypt(token))
    kp = KeyPair.generate()
    repo.set_setting("keypair", session.cipher.encrypt(kp.to_private_json()))
    repo.set_setting("keypair_fingerprint", kp.fingerprint)
    audit.log(session.db, session.username, "keys", "generate", new={"fingerprint": kp.fingerprint})
    return kp
