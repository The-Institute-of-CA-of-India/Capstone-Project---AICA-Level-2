"""Users, roles, passwords."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from werkzeug.security import check_password_hash, generate_password_hash

from .db import Ctx, DMSError, PermissionDenied, audit

ROLES = {
    "admin": "Administrator",
    "document_controller": "Document controller",
    "stores": "Stores",
    "division_approver": "Division coordinator",
    "division_manager": "Division manager",
    "accounts": "Accounts",
    "finance_head": "Finance head (super user)",
    "management": "Management (GM / MD)",
    "procurement": "Procurement",
}
# Spec section 7 (amended 28 Nov 2026): document control, accounts, procurement (supplier follow-up),
# finance head and management see every document (read only; this grants no right to act).
FULL_VISIBILITY = {"document_controller", "accounts", "procurement", "finance_head", "management"}
WORKFLOW_ADMINS = {"admin", "finance_head"}
HOLD_ROLES = {"finance_head"}
DISPOSAL_ROLES = {"finance_head", "management"}
REPORT_ALL = FULL_VISIBILITY


@dataclass
class User:
    id: int
    username: str
    full_name: str
    division: str
    manager_id: int | None
    active: bool
    must_change: bool
    stamp_code: str
    roles: set = field(default_factory=set)

    def has(self, *roles: str) -> bool:
        return bool(self.roles & set(roles))

    @property
    def label(self) -> str:
        return f"{self.full_name} ({self.stamp_code})"


def require(user: User | None, *roles: str) -> None:
    if user is None or not user.has(*roles):
        raise PermissionDenied("You do not have permission for this action.")


def _load(ctx: Ctx, row) -> User:
    today = ctx.today().isoformat()
    roles = {r["role"] for r in ctx.q("SELECT role,temp_until FROM user_roles WHERE user_id=?", (row["id"],))
             if r["temp_until"] is None or r["temp_until"] >= today}
    return User(row["id"], row["username"], row["full_name"], row["division"], row["manager_id"],
                bool(row["active"]), bool(row["must_change"]), row["stamp_code"], roles)


def get_user(ctx: Ctx, uid: int | None) -> User | None:
    if uid is None:
        return None
    r = ctx.q1("SELECT * FROM users WHERE id=?", (uid,))
    return _load(ctx, r) if r else None


def get_user_by_name(ctx: Ctx, username: str) -> User | None:
    r = ctx.q1("SELECT * FROM users WHERE username=?", (username.strip(),))
    return _load(ctx, r) if r else None


def all_users(ctx: Ctx, active_only: bool = False) -> list[User]:
    sql = "SELECT * FROM users" + (" WHERE active=1" if active_only else "") + " ORDER BY full_name"
    return [_load(ctx, r) for r in ctx.q(sql)]


def users_with_role(ctx: Ctx, role: str, division: str | None = None) -> list[User]:
    out = []
    for u in all_users(ctx, active_only=True):
        if role in u.roles and (division is None or u.division == division):
            out.append(u)
    return out


def validate_password(ctx: Ctx, pw: str, username: str = "") -> None:
    n = ctx.cfg.min_password_length
    problems = []
    if len(pw) < n:
        problems.append(f"at least {n} characters")
    if not re.search(r"[a-z]", pw):
        problems.append("a lower-case letter")
    if not re.search(r"[A-Z]", pw):
        problems.append("an upper-case letter")
    if not re.search(r"\d", pw):
        problems.append("a digit")
    if not re.search(r"[^A-Za-z0-9]", pw):
        problems.append("a symbol")
    if username and username.lower() in pw.lower():
        problems.append("must not contain the username")
    if problems:
        raise DMSError("Password needs: " + ", ".join(problems) + ".")


def _stamp_code(ctx: Ctx, full_name: str) -> str:
    parts = [p for p in re.split(r"\W+", full_name) if p]
    ini = "".join(p[0] for p in parts[:3]).upper() or "XX"
    for n in range(1, 1000):
        code = f"{ini}-{n:02d}"
        if not ctx.q1("SELECT 1 FROM users WHERE stamp_code=?", (code,)):
            return code
    raise DMSError("Could not generate a unique stamp code.")


def _check_division(ctx: Ctx, division: str) -> None:
    if not ctx.q1("SELECT 1 FROM divisions WHERE name=?", (division,)):
        raise DMSError(f"Unknown division '{division}'.")


def create_user(ctx: Ctx, actor: User | None, username: str, full_name: str, division: str,
                roles: list[str], password: str, manager_id: int | None = None,
                must_change: bool = True) -> int:
    """actor=None is allowed only for the first-run set-up."""
    if actor is not None:
        require(actor, "admin")
    username = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,40}", username):
        raise DMSError("Username: 3-40 letters, digits, dot, dash or underscore.")
    if not full_name.strip():
        raise DMSError("Full name is required.")
    _check_division(ctx, division)
    bad = [r for r in roles if r not in ROLES]
    if bad:
        raise DMSError(f"Unknown role {bad[0]}.")
    validate_password(ctx, password, username)
    with ctx.tx():
        if ctx.q1("SELECT 1 FROM users WHERE username=?", (username,)):
            raise DMSError(f"Username '{username}' already exists.")
        cur = ctx.x(
            "INSERT INTO users(username,full_name,password_hash,must_change,division,manager_id,active,stamp_code,created_at)"
            " VALUES(?,?,?,?,?,?,1,?,?)",
            (username, full_name.strip(), generate_password_hash(password), int(must_change), division,
             manager_id, _stamp_code(ctx, full_name), ctx.now_iso()))
        uid = cur.lastrowid
        for r in roles:
            ctx.x("INSERT INTO user_roles(user_id,role) VALUES(?,?)", (uid, r))
        audit(ctx, actor, "user_created", username=username, division=division, roles=sorted(roles))
    return uid


def update_user(ctx: Ctx, actor: User, uid: int, full_name: str, division: str, roles: list[str],
                manager_id: int | None) -> None:
    require(actor, "admin")
    _check_division(ctx, division)
    bad = [r for r in roles if r not in ROLES]
    if bad:
        raise DMSError(f"Unknown role {bad[0]}.")
    with ctx.tx():
        old = get_user(ctx, uid)
        if not old:
            raise DMSError("User not found.")
        if manager_id == uid:
            manager_id = None
        ctx.x("UPDATE users SET full_name=?, division=?, manager_id=? WHERE id=?",
              (full_name.strip(), division, manager_id, uid))
        keep_temp = {r["role"]: r["temp_until"] for r in ctx.q(
            "SELECT role,temp_until FROM user_roles WHERE user_id=? AND temp_until IS NOT NULL", (uid,))}
        ctx.x("DELETE FROM user_roles WHERE user_id=?", (uid,))
        for r in roles:
            ctx.x("INSERT INTO user_roles(user_id,role,temp_until) VALUES(?,?,?)", (uid, r, keep_temp.get(r)))
        audit(ctx, actor, "user_updated", username=old.username,
              old={"full_name": old.full_name, "division": old.division, "roles": sorted(old.roles),
                   "manager_id": old.manager_id},
              new={"full_name": full_name.strip(), "division": division, "roles": sorted(roles),
                   "manager_id": manager_id})


def grant_temp_role(ctx: Ctx, actor: User, uid: int, role: str, until: str) -> None:
    """Administrator temporarily gives someone a role (e.g. all document controllers absent)."""
    require(actor, "admin")
    if role not in ROLES:
        raise DMSError("Unknown role.")
    try:
        date.fromisoformat(until)
    except ValueError:
        raise DMSError("Enter the end date as YYYY-MM-DD.")
    if until < ctx.today().isoformat():
        raise DMSError("The end date is in the past.")
    with ctx.tx():
        u = get_user(ctx, uid)
        if not u:
            raise DMSError("User not found.")
        ctx.x("INSERT INTO user_roles(user_id,role,temp_until) VALUES(?,?,?) "
              "ON CONFLICT(user_id,role) DO UPDATE SET temp_until=excluded.temp_until "
              "WHERE temp_until IS NOT NULL", (uid, role, until))
        audit(ctx, actor, "temporary_role_granted", username=u.username, role=role, until=until)


def set_active(ctx: Ctx, actor: User, uid: int, active: bool) -> None:
    require(actor, "admin")
    with ctx.tx():
        u = get_user(ctx, uid)
        if not u:
            raise DMSError("User not found.")
        if uid == actor.id and not active:
            raise DMSError("You cannot disable your own account.")
        ctx.x("UPDATE users SET active=? WHERE id=?", (int(active), uid))
        audit(ctx, actor, "user_enabled" if active else "user_disabled", username=u.username)


def reset_password(ctx: Ctx, actor: User, uid: int, new_password: str) -> None:
    require(actor, "admin")
    with ctx.tx():
        u = get_user(ctx, uid)
        if not u:
            raise DMSError("User not found.")
        validate_password(ctx, new_password, u.username)
        ctx.x("UPDATE users SET password_hash=?, must_change=1 WHERE id=?",
              (generate_password_hash(new_password), uid))
        audit(ctx, actor, "password_reset", username=u.username)


def change_password(ctx: Ctx, user: User, current: str, new: str) -> None:
    with ctx.tx():
        r = ctx.q1("SELECT password_hash FROM users WHERE id=?", (user.id,))
        if not check_password_hash(r["password_hash"], current):
            raise DMSError("Current password is wrong.")
        if current == new:
            raise DMSError("Choose a password different from the current one.")
        validate_password(ctx, new, user.username)
        ctx.x("UPDATE users SET password_hash=?, must_change=0 WHERE id=?",
              (generate_password_hash(new), user.id))
        audit(ctx, user, "password_changed")


def authenticate(ctx: Ctx, username: str, password: str) -> User | None:
    with ctx.tx():
        r = ctx.q1("SELECT * FROM users WHERE username=?", (username.strip(),))
        if r and r["active"] and check_password_hash(r["password_hash"], password):
            u = _load(ctx, r)
            audit(ctx, u, "login")
            return u
        audit(ctx, None, "login_failed", username=username.strip()[:60],
              reason="disabled" if r and not r["active"] else "bad credentials")
        return None
