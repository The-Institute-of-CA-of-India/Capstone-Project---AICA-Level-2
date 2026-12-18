"""User accounts: sign-up, email verification, login, lockout, password reset."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from ..core.db import now
from ..core.security import (check_password, hash_password, new_code, new_token,
                             password_problems, sha256_text, valid_email)
from . import mailer
from .context import AppContext, CurrentUser

TOKEN_HOURS = 24


class AccountError(Exception):
    pass


class UserService:
    def __init__(self, ctx: AppContext, send: Callable[[AppContext, str, str, str], None] | None = None):
        self.ctx = ctx
        self.db = ctx.db
        self._send = send or mailer.send
        self.last_sent: dict = {}  # used by tests

    # ------------------------------------------------------------ queries
    def count(self) -> int:
        with self.db.read() as c:
            return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def get(self, email: str):
        with self.db.read() as c:
            return c.execute("SELECT * FROM users WHERE email=?", (email.strip(),)).fetchone()

    def list(self):
        with self.db.read() as c:
            return c.execute("SELECT id, email, full_name, role, verified, active, "
                             "locked_until, last_login, created_on, "
                             "CASE WHEN password_hash='' THEN 0 ELSE 1 END AS signed_up "
                             "FROM users ORDER BY email").fetchall()

    # ------------------------------------------------------------ sign-up
    def invite(self, email: str, role: str = "Staff", full_name: str = "") -> None:
        """Admin adds a user's email; the user then signs up with it."""
        self.ctx.require_admin()
        email = email.strip()
        if not valid_email(email):
            raise AccountError("Enter a valid email address.")
        if role not in ("Admin", "Staff"):
            raise AccountError("Role must be Admin or Staff.")
        with self.db.write() as c:
            if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                raise AccountError("A user with this email already exists.")
            c.execute("INSERT INTO users(email, full_name, password_hash, role, verified, created_on) "
                      "VALUES(?,?,?,?,0,?)", (email, full_name, "", role, now()))
            self.ctx.audit("user invited", details=f"{email} as {role}", conn=c)

    def signup(self, email: str, password: str, full_name: str = "") -> str:
        """Create a password and send the verification email.  Returns the role."""
        email = email.strip()
        if not valid_email(email):
            raise AccountError("Enter a valid email address.")
        problems = password_problems(password)
        if problems:
            raise AccountError("Password needs " + ", ".join(problems) + ".")
        with self.db.write() as c:
            total = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if total == 0:
                role = "Admin"  # first account on a new installation
                c.execute("INSERT INTO users(email, full_name, password_hash, role, verified, created_on) "
                          "VALUES(?,?,?,?,0,?)", (email, full_name, hash_password(password), role, now()))
            elif row is None:
                raise AccountError("This email has not been added by your Admin. "
                                   "Ask the Admin to add you under Users first.")
            elif row["password_hash"]:
                raise AccountError("An account with this email already exists. Use Sign in or Forgot password.")
            else:
                role = row["role"]
                c.execute("UPDATE users SET password_hash=?, full_name=COALESCE(NULLIF(?,''), full_name) "
                          "WHERE id=?", (hash_password(password), full_name, row["id"]))
            c.execute("INSERT INTO audit_log(ts, user_email, action, details) VALUES(?,?,?,?)",
                      (now(), email, "sign-up", role))
        self.send_token(email, "verify")
        return role

    # ------------------------------------------------------------ tokens
    def send_token(self, email: str, purpose: str) -> None:
        user = self.get(email)
        if not user:
            raise AccountError("No account found for this email.")
        token, code = new_token(), new_code()
        expires = (datetime.now() + timedelta(hours=TOKEN_HOURS)).isoformat(timespec="seconds")
        with self.db.write() as c:
            c.execute("UPDATE verification_tokens SET used=1 WHERE user_id=? AND purpose=? AND used=0",
                      (user["id"], purpose))
            c.execute("INSERT INTO verification_tokens(user_id, purpose, token_hash, code_hash, expires_on) "
                      "VALUES(?,?,?,?,?)",
                      (user["id"], purpose, sha256_text(token), sha256_text(f"{user['id']}:{code}"), expires))
        subject, body = mailer.verification_body(purpose, token, code)
        self.last_sent = {"email": email, "purpose": purpose, "token": token, "code": code}
        self._send(self.ctx, email, subject, body)

    def _consume(self, purpose: str, token: str | None = None, email: str | None = None,
                 code: str | None = None):
        with self.db.write() as c:
            if token:
                row = c.execute("SELECT t.*, u.email FROM verification_tokens t JOIN users u ON u.id=t.user_id "
                                "WHERE t.token_hash=? AND t.purpose=?", (sha256_text(token), purpose)).fetchone()
            else:
                user = c.execute("SELECT id FROM users WHERE email=?", ((email or "").strip(),)).fetchone()
                if not user:
                    raise AccountError("No account found for this email.")
                row = c.execute("SELECT t.*, u.email FROM verification_tokens t JOIN users u ON u.id=t.user_id "
                                "WHERE t.user_id=? AND t.code_hash=? AND t.purpose=?",
                                (user["id"], sha256_text(f"{user['id']}:{(code or '').strip()}"), purpose)).fetchone()
            if not row:
                raise AccountError("This link or code is not valid.")
            if row["used"]:
                raise AccountError("This link or code has already been used. Ask for a new one.")
            if row["expires_on"] < now():
                raise AccountError("This link or code has expired. Ask for a new one.")
            c.execute("UPDATE verification_tokens SET used=1 WHERE id=?", (row["id"],))
            return row

    def verify(self, token: str | None = None, email: str | None = None, code: str | None = None) -> str:
        row = self._consume("verify", token, email, code)
        with self.db.write() as c:
            c.execute("UPDATE users SET verified=1 WHERE id=?", (row["user_id"],))
            c.execute("INSERT INTO audit_log(ts, user_email, action) VALUES(?,?,?)",
                      (now(), row["email"], "email verified"))
        return row["email"]

    def request_reset(self, email: str) -> None:
        user = self.get(email)
        if not user or not user["password_hash"]:
            raise AccountError("No account found for this email.")
        self.send_token(email, "reset")

    def reset_password(self, new_password: str, token: str | None = None,
                       email: str | None = None, code: str | None = None) -> str:
        problems = password_problems(new_password)
        if problems:
            raise AccountError("Password needs " + ", ".join(problems) + ".")
        row = self._consume("reset", token, email, code)
        with self.db.write() as c:
            c.execute("UPDATE users SET password_hash=?, failed_attempts=0, locked_until=NULL, verified=1 "
                      "WHERE id=?", (hash_password(new_password), row["user_id"]))
            c.execute("INSERT INTO audit_log(ts, user_email, action) VALUES(?,?,?)",
                      (now(), row["email"], "password reset"))
        return row["email"]

    # ------------------------------------------------------------ login
    def login(self, email: str, password: str) -> CurrentUser:
        email = (email or "").strip()
        attempts = int(self.db.get_setting("lockout_attempts", "5") or 5)
        minutes = int(self.db.get_setting("lockout_minutes", "15") or 15)
        error = None
        with self.db.write() as c:
            u = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not u or not u["password_hash"]:
                c.execute("INSERT INTO audit_log(ts, user_email, action) VALUES(?,?,?)",
                          (now(), email, "failed login"))
                error = "Email or password is wrong."
            elif not u["active"]:
                error = "This account has been disabled. Contact your Admin."
            elif u["locked_until"] and u["locked_until"] > now():
                error = f"Too many wrong passwords. The account is locked until {u['locked_until'][11:16]}."
            elif not check_password(password, u["password_hash"]):
                fails = u["failed_attempts"] + 1
                locked = None
                if fails >= attempts:
                    locked = (datetime.now() + timedelta(minutes=minutes)).isoformat(timespec="seconds")
                    fails = 0
                c.execute("UPDATE users SET failed_attempts=?, locked_until=? WHERE id=?",
                          (fails, locked, u["id"]))
                c.execute("INSERT INTO audit_log(ts, user_email, action, details) VALUES(?,?,?,?)",
                          (now(), email, "failed login", "account locked" if locked else ""))
                error = (f"Too many wrong passwords. The account is locked for {minutes} minutes."
                         if locked else "Email or password is wrong.")
            elif not u["verified"]:
                error = "UNVERIFIED"
            else:
                c.execute("UPDATE users SET failed_attempts=0, locked_until=NULL, last_login=? WHERE id=?",
                          (now(), u["id"]))
                c.execute("INSERT INTO audit_log(ts, user_email, action) VALUES(?,?,?)", (now(), email, "login"))
        if error:
            raise AccountError(error)
        user = CurrentUser(u["id"], u["email"], u["role"], u["full_name"] or "")
        self.ctx.user = user
        return user

    def check_password_again(self, password: str) -> bool:
        """Used to unlock the app after inactivity."""
        if not self.ctx.user:
            return False
        u = self.get(self.ctx.user.email)
        return bool(u and check_password(password, u["password_hash"]))

    def logout(self) -> None:
        if self.ctx.user:
            self.ctx.audit("logout")
        self.ctx.user = None

    # ------------------------------------------------------------ admin
    def set_active(self, email: str, active: bool) -> None:
        self.ctx.require_admin()
        if self.ctx.user and email.lower() == self.ctx.user.email.lower() and not active:
            raise AccountError("You cannot disable your own account.")
        with self.db.write() as c:
            c.execute("UPDATE users SET active=? WHERE email=?", (1 if active else 0, email))
            self.ctx.audit("user enabled" if active else "user disabled", details=email, conn=c)

    def set_role(self, email: str, role: str) -> None:
        self.ctx.require_admin()
        with self.db.write() as c:
            if role == "Staff":
                admins = c.execute("SELECT COUNT(*) FROM users WHERE role='Admin' AND active=1 AND email<>?",
                                   (email,)).fetchone()[0]
                if admins == 0:
                    raise AccountError("There must be at least one active Admin.")
            c.execute("UPDATE users SET role=? WHERE email=?", (role, email))
            self.ctx.audit("user role changed", details=f"{email} to {role}", conn=c)

    def unlock(self, email: str) -> None:
        self.ctx.require_admin()
        with self.db.write() as c:
            c.execute("UPDATE users SET failed_attempts=0, locked_until=NULL WHERE email=?", (email,))

    def locked_users(self):
        with self.db.read() as c:
            return c.execute("SELECT email, locked_until FROM users WHERE locked_until > ?", (now(),)).fetchall()
