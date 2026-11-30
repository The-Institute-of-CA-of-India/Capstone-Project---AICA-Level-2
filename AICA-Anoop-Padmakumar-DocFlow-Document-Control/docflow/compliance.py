"""Retention, legal hold and disposal (spec section 9)."""
from __future__ import annotations

from datetime import date

from . import storage
from .auth import DISPOSAL_ROLES, HOLD_ROLES, User, require
from .db import Ctx, DMSError, audit
from .documents import supplier_key
from .engine import get_doc, root_doc

CLOSED_STATES = ("completed", "closed", "void")


def keep_until(ctx: Ctx, doc) -> date:
    """Ten financial years: kept to 31 December of (document's financial year + 10).
    Financial year = calendar year, so a 2026 document is kept to 31 Dec 2036."""
    return date(doc["retention_year"] + ctx.cfg.retention_years, 12, 31)


def retention_due(ctx: Ctx, doc) -> bool:
    return ctx.today() > keep_until(ctx, doc)


# ------------------------------------------------------------------ legal hold
def active_hold(ctx: Ctx, doc):
    root = root_doc(ctx, doc["id"])
    return ctx.q1("SELECT h.*, u.full_name FROM holds h JOIN users u ON u.id=h.placed_by WHERE h.released_at IS NULL "
                  "AND ((h.scope='document' AND h.document_id IN (?,?)) OR (h.scope='supplier' AND h.supplier_key=?)) "
                  "ORDER BY h.id LIMIT 1", (doc["id"], root["id"], doc["supplier_key"]))


def place_hold(ctx: Ctx, user: User, scope: str, reason: str, doc_id: int | None = None,
               supplier: str | None = None) -> None:
    require(user, *HOLD_ROLES)
    reason = (reason or "").strip()
    if not reason:
        raise DMSError("A legal hold needs a reason.")
    with ctx.tx():
        if scope == "document":
            doc = get_doc(ctx, doc_id)
            ctx.x("INSERT INTO holds(scope,document_id,reason,placed_by,placed_at) VALUES('document',?,?,?,?)",
                  (doc["id"], reason, user.id, ctx.now_iso()))
            audit(ctx, user, "hold_placed", doc, scope="document", reason=reason)
            affected = [doc["id"]] + [r["id"] for r in ctx.q("SELECT id FROM documents WHERE package_id=?", (doc["id"],))]
        elif scope == "supplier":
            key = supplier_key(supplier or "")
            if not key or not ctx.q1("SELECT 1 FROM documents WHERE supplier_key=?", (key,)):
                raise DMSError("No documents exist for that supplier name.")
            label = ctx.q1("SELECT supplier FROM documents WHERE supplier_key=? LIMIT 1", (key,))["supplier"]
            ctx.x("INSERT INTO holds(scope,supplier_key,supplier_label,reason,placed_by,placed_at) "
                  "VALUES('supplier',?,?,?,?,?)", (key, label, reason, user.id, ctx.now_iso()))
            audit(ctx, user, "hold_placed", scope="supplier", supplier=label, reason=reason)
            affected = [r["id"] for r in ctx.q("SELECT id FROM documents WHERE supplier_key=?", (key,))]
        else:
            raise DMSError("Choose whether the hold is on a document or on a supplier.")
        # a hold placed after a document was marked available takes it back to 'retained'
        for did in affected:
            ctx.x("UPDATE documents SET deletion_status='retained' WHERE id=? AND deletion_status IN "
                  "('available','disposal_approved')", (did,))


def release_hold(ctx: Ctx, user: User, hold_id: int, reason: str) -> None:
    require(user, *HOLD_ROLES)
    if not (reason or "").strip():
        raise DMSError("Say why the hold is being lifted.")
    with ctx.tx():
        h = ctx.q1("SELECT * FROM holds WHERE id=?", (hold_id,))
        if not h or h["released_at"]:
            raise DMSError("That hold is not active.")
        ctx.x("UPDATE holds SET released_by=?, released_at=?, release_reason=? WHERE id=?",
              (user.id, ctx.now_iso(), reason.strip(), hold_id))
        doc = get_doc(ctx, h["document_id"]) if h["document_id"] else None
        audit(ctx, user, "hold_released", doc, scope=h["scope"], supplier=h["supplier_label"], reason=reason.strip())


def list_holds(ctx: Ctx, active_only: bool = False):
    sql = ("SELECT h.*, d.serial, u.full_name placed_name, x.full_name released_name FROM holds h "
           "LEFT JOIN documents d ON d.id=h.document_id JOIN users u ON u.id=h.placed_by "
           "LEFT JOIN users x ON x.id=h.released_by")
    if active_only:
        sql += " WHERE h.released_at IS NULL"
    return ctx.q(sql + " ORDER BY h.id DESC")


# ------------------------------------------------------------------- retention
def mark_available(ctx: Ctx, user: User, doc_id: int) -> None:
    """Mark ONE document 'available for deletion'. Refused under legal hold or inside the period."""
    require(user, *(DISPOSAL_ROLES | {"admin"}))
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        _mark_one(ctx, user, doc)


def _mark_one(ctx: Ctx, user: User | None, doc) -> None:
    if doc["state"] not in CLOSED_STATES:
        raise DMSError("A document that is still in a workflow cannot be marked available for deletion.")
    if doc["deletion_status"] != "retained":
        raise DMSError("This document is already marked.")
    h = active_hold(ctx, doc)
    if h:
        raise DMSError(f"Under legal hold ({h['reason']}). It cannot be marked available for deletion "
                       "until the hold is lifted.")
    if not retention_due(ctx, doc):
        raise DMSError(f"Retention runs to {keep_until(ctx, doc).strftime('%d %b %Y')}; it is not yet due.")
    ctx.x("UPDATE documents SET deletion_status='available' WHERE id=?", (doc["id"],))
    audit(ctx, user, "marked_available_for_deletion", doc, kept_until=keep_until(ctx, doc).isoformat())


def run_retention_marking(ctx: Ctx, user: User) -> dict:
    require(user, *(DISPOSAL_ROLES | {"admin"}))
    marked = held = 0
    with ctx.tx():
        for d in ctx.q("SELECT * FROM documents WHERE deletion_status='retained' AND state IN ('completed','closed','void')"):
            if not retention_due(ctx, d):
                continue
            if active_hold(ctx, d):
                held += 1
                continue
            _mark_one(ctx, user, d)
            marked += 1
        audit(ctx, user, "retention_run", marked=marked, skipped_under_hold=held)
    return {"marked": marked, "held": held}


def approve_disposal(ctx: Ctx, user: User, doc_id: int, confirm: bool) -> None:
    """A named person approves; only then are the stored files removed. Index record and log stay."""
    require(user, *DISPOSAL_ROLES)
    if not confirm:
        raise DMSError("Confirm the disposal: the stored files will be permanently removed.")
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        if doc["deletion_status"] != "available":
            raise DMSError("Only documents marked 'available for deletion' can be disposed of.")
        h = active_hold(ctx, doc)
        if h:
            raise DMSError("Under legal hold; disposal is blocked.")
        removed = []
        for a in ctx.q("SELECT * FROM attachments WHERE document_id=?", (doc["id"],)):
            if storage.remove(ctx.cfg, a["rel_path"]):
                removed.append({"file": a["rel_path"], "sha256": a["sha256"]})
        ctx.x("UPDATE documents SET deletion_status='disposed' WHERE id=?", (doc["id"],))
        audit(ctx, user, "disposal_approved", doc, files_removed=removed)


def retention_rows(ctx: Ctx):
    rows = []
    for d in ctx.q("SELECT * FROM documents WHERE state IN ('completed','closed','void') ORDER BY retention_year, id"):
        due = retention_due(ctx, d)
        if d["deletion_status"] == "retained" and not due:
            continue
        rows.append({"doc": d, "keep_until": keep_until(ctx, d), "due": due, "hold": active_hold(ctx, d)})
    return rows
