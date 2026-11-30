"""Divisions and departments: rename, parent (e.g. SCM contains Procurement and Stores)."""
from __future__ import annotations

from .auth import User, require
from .db import Ctx, DMSError, audit


def descendants(ctx: Ctx, name: str) -> set[str]:
    """The division itself plus everything below it."""
    out, todo = {name}, [name]
    while todo:
        cur = todo.pop()
        for r in ctx.q("SELECT name FROM divisions WHERE parent=?", (cur,)):
            if r["name"] not in out:
                out.add(r["name"])
                todo.append(r["name"])
    return out


def list_divisions(ctx: Ctx) -> list[dict]:
    rows = []
    for r in ctx.q("SELECT * FROM divisions ORDER BY name COLLATE NOCASE"):
        rows.append({"name": r["name"], "business": bool(r["business"]), "parent": r["parent"],
                     "users": ctx.q1("SELECT COUNT(*) c FROM users WHERE division=?", (r["name"],))["c"],
                     "documents": ctx.q1("SELECT COUNT(*) c FROM documents WHERE division=?", (r["name"],))["c"]})
    return rows


def _clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name or len(name) > 40:
        raise DMSError("Enter a division name of up to 40 characters.")
    return name


def add_division(ctx: Ctx, actor: User, name: str, business: bool, parent: str | None = None) -> None:
    require(actor, "admin")
    name = _clean_name(name)
    with ctx.tx():
        if ctx.q1("SELECT 1 FROM divisions WHERE lower(name)=lower(?)", (name,)):
            raise DMSError(f"'{name}' already exists.")
        if parent and not ctx.q1("SELECT 1 FROM divisions WHERE name=?", (parent,)):
            raise DMSError("Unknown parent division.")
        ctx.x("INSERT INTO divisions(name,business,parent) VALUES(?,?,?)", (name, int(business), parent or None))
        audit(ctx, actor, "division_added", name=name, business=business, parent=parent)


def update_division(ctx: Ctx, actor: User | None, old: str, new: str, business: bool, parent: str | None) -> None:
    """Rename and/or re-parent. A rename carries over users, documents, open steps and sub-divisions."""
    if actor is not None:
        require(actor, "admin")
    new = _clean_name(new)
    parent = parent or None
    with ctx.tx():
        cur = ctx.q1("SELECT * FROM divisions WHERE name=?", (old,))
        if not cur:
            raise DMSError("Division not found.")
        if new != old and ctx.q1("SELECT 1 FROM divisions WHERE lower(name)=lower(?) AND name<>?", (new, old)):
            raise DMSError(f"'{new}' already exists.")
        if parent:
            if not ctx.q1("SELECT 1 FROM divisions WHERE name=?", (parent,)):
                raise DMSError("Unknown parent division.")
            if parent in descendants(ctx, old):
                raise DMSError("A division cannot sit under itself or one of its own sub-divisions.")
        if new != old:
            ctx.x("UPDATE divisions SET name=? WHERE name=?", (new, old))
            ctx.x("UPDATE divisions SET parent=? WHERE parent=?", (new, old))
            ctx.x("UPDATE users SET division=? WHERE division=?", (new, old))
            ctx.x("UPDATE documents SET division=? WHERE division=?", (new, old))
            ctx.x("UPDATE step_visits SET division=? WHERE division=?", (new, old))
            if parent == old:
                parent = new
        ctx.x("UPDATE divisions SET business=?, parent=? WHERE name=?", (int(business), parent, new))
        audit(ctx, actor, "division_updated", old_name=old, new_name=new, business=business, parent=parent)
