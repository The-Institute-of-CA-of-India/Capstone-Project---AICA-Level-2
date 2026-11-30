"""Search, queues, ageing report, unpaid list, notifications."""
from __future__ import annotations

from .auth import FULL_VISIBILITY, ROLES, User, get_user, users_with_role
from .db import Ctx, audit
from .engine import notify
from .workflow import personas, queue_members, visibility_sql

LIST_SELECT = (
    "SELECT d.*, r.id root_id, r.serial root_serial, r.state root_state, r.payment_status root_payment, "
    "v.step_name, v.entered_at step_entered, v.claimed_by, cu.full_name claimed_name "
    "FROM documents d JOIN documents r ON r.id=COALESCE(d.package_id,d.id) "
    "LEFT JOIN step_visits v ON v.id=r.step_visit_id LEFT JOIN users cu ON cu.id=v.claimed_by "
)


def search(ctx: Ctx, user: User, q: str = "", supplier: str = "", number: str = "", serial: str = "",
           po: str = "", voucher: str = "", division: str = "", status: str = "", doc_type: str = "",
           limit: int = 300):
    cond, params = visibility_sql(ctx, user, "r")
    where, p = [cond], list(params)
    like = lambda s: f"%{s.strip()}%"
    if q.strip():
        fields = ["d.serial", "d.supplier", "d.invoice_number", "d.po_number", "d.voucher_number",
                  "d.booking_ref", "d.grn_number"]
        where.append("(" + " OR ".join(f"{f} LIKE ?" for f in fields) + ")")
        p += [like(q)] * len(fields)
    for col, val in (("d.supplier", supplier), ("d.invoice_number", number), ("d.serial", serial),
                     ("d.po_number", po), ("d.voucher_number", voucher)):
        if val.strip():
            where.append(f"{col} LIKE ?")
            p.append(like(val))
    if division:
        where.append("r.division=?")
        p.append(division)
    if doc_type:
        where.append("d.doc_type=?")
        p.append(doc_type)
    if status:
        if status == "open":
            where.append("r.state='in_workflow'")
        elif status in ("rejected", "completed", "closed", "void"):
            where.append("r.state=?")
            p.append(status)
        elif status == "unpaid":
            where.append("r.state IN ('in_workflow','rejected','completed') AND d.doc_type IN "
                         "('invoice','payment_request','memo') AND COALESCE(r.payment_status,'')<>'paid'")
        elif status in ("pending_pdc", "pending_payment", "paid"):
            where.append("r.payment_status=?")
            p.append(status)
    sql = LIST_SELECT + " WHERE " + " AND ".join(where) + " ORDER BY d.id DESC LIMIT ?"
    return ctx.q(sql, p + [limit])


def _sent_it_away(ctx: Ctx, doc, person: User) -> bool:
    """True when `person` is the one who rejected/returned this document and someone else in the
    same queue can pick it up (a sole holder keeps it so that it never goes unseen)."""
    last = ctx.q1("SELECT rejected_by, acting_for FROM rejections WHERE document_id=? ORDER BY id DESC LIMIT 1",
                  (doc["id"],))
    if not last or person.id not in (last["rejected_by"], last["acting_for"]):
        return False
    v = ctx.q1("SELECT role, division FROM step_visits WHERE id=?", (doc["vid"],))
    others = [u for u in queue_members(ctx, v["role"], v["division"]) if u.id != person.id]
    return bool(others)


def my_queue(ctx: Ctx, user: User) -> list[dict]:
    out, seen = [], set()
    for p in personas(ctx, user):
        for role in sorted(p.roles):
            rows = ctx.q(
                "SELECT d.*, v.id vid, v.step_key, v.step_name, v.entered_at, v.claimed_by, v.assigned_to, cu.full_name claimed_name "
                "FROM documents d JOIN step_visits v ON v.id=d.step_visit_id LEFT JOIN users cu ON cu.id=v.claimed_by "
                "WHERE v.completed_at IS NULL AND d.package_id IS NULL AND v.role=? "
                "AND (v.division IS NULL OR v.division=?) ORDER BY v.entered_at", (role, p.division))
            for r in rows:
                if r["id"] in seen:
                    continue
                if r["assigned_to"] and r["assigned_to"] != p.id:
                    continue                                     # assigned to a named colleague
                if r["step_key"] == "_rejected" and not r["assigned_to"] and _sent_it_away(ctx, r, p):
                    continue                                     # I rejected it; my part is done
                seen.add(r["id"])
                out.append({"doc": r, "acting_for": None if p.id == user.id else p})
    out.sort(key=lambda x: x["doc"]["entered_at"])
    return out


def age_days(ctx: Ctx, entered_at: str) -> int:
    return max(0, (ctx.today() - ctx.local_date(entered_at)).days)


def ageing(ctx: Ctx, user: User, threshold: int | None = None) -> dict:
    """Documents sitting at one stage for more than `threshold` calendar days, by person and by position."""
    threshold = int(ctx.setting("ageing_days")) if threshold is None else threshold
    cond, params = visibility_sql(ctx, user, "d")
    rows = ctx.q(
        "SELECT d.*, v.id vid, v.step_name, v.role vrole, v.division vdiv, v.entered_at, v.claimed_by, v.assigned_to, cu.full_name claimed_name "
        "FROM documents d JOIN step_visits v ON v.id=d.step_visit_id LEFT JOIN users cu ON cu.id=v.claimed_by "
        f"WHERE v.completed_at IS NULL AND d.package_id IS NULL AND d.state IN ('in_workflow','rejected') AND {cond}",
        params)
    by_person: dict[str, list] = {}
    by_position: dict[str, list] = {}
    total = 0
    for r in rows:
        days = age_days(ctx, r["entered_at"])
        if days <= threshold:
            continue
        total += 1
        position = r["step_name"] + (f" ({r['vdiv']})" if r["vdiv"] else "")
        if r["assigned_to"]:
            person = "Assigned to " + get_user(ctx, r["assigned_to"]).full_name
        elif r["claimed_name"]:
            person = r["claimed_name"]
        else:
            names = [u.full_name for u in queue_members(ctx, r["vrole"], r["vdiv"])]
            person = "Not yet taken: " + (", ".join(names[:4]) + ("..." if len(names) > 4 else "") if names
                                          else f"no active {ROLES.get(r['vrole'], r['vrole'])}")
        item = {"doc": r, "days": days, "position": position, "person": person}
        by_person.setdefault(person, []).append(item)
        by_position.setdefault(position, []).append(item)
    for g in (by_person, by_position):
        for k in g:
            g[k].sort(key=lambda i: -i["days"])
    return {"threshold": threshold, "total": total,
            "by_person": dict(sorted(by_person.items())), "by_position": dict(sorted(by_position.items()))}


def run_overdue_notifications(ctx: Ctx) -> int:
    """Notify the holder and their manager once per stage when a document crosses the threshold.
    Called on a timer by the web app and by the 'notify' command."""
    threshold = int(ctx.setting("ageing_days"))
    count = 0
    with ctx.tx():
        rows = ctx.q("SELECT d.*, v.id vid, v.step_name, v.role vrole, v.division vdiv, v.entered_at, v.claimed_by "
                     "FROM documents d JOIN step_visits v ON v.id=d.step_visit_id WHERE v.completed_at IS NULL AND "
                     "v.overdue_notified_at IS NULL AND d.package_id IS NULL AND d.state IN ('in_workflow','rejected')")
        for r in rows:
            days = age_days(ctx, r["entered_at"])
            if days <= threshold:
                continue
            holders = [get_user(ctx, r["claimed_by"])] if r["claimed_by"] else queue_members(ctx, r["vrole"], r["vdiv"])
            holders = [h for h in holders if h]
            managers = []
            for h in holders:
                m = get_user(ctx, h.manager_id) if h.manager_id else None
                managers += [m] if m else users_with_role(ctx, "finance_head")
            msg = f"{r['serial']} has waited {days} days at '{r['step_name']}' (limit {threshold})."
            notify(ctx, holders, "overdue", msg, r["id"])
            notify(ctx, managers, "overdue", msg + " You are copied as manager.", r["id"])
            ctx.x("UPDATE step_visits SET overdue_notified_at=? WHERE id=?", (ctx.now_iso(), r["vid"]))
            audit(ctx, None, "overdue_notified", r, step=r["step_name"], days=days,
                  holders=[h.username for h in holders], managers=sorted({m.username for m in managers}))
            count += 1
    return count


def supplier_documents(ctx: Ctx, user: User, key: str):
    cond, params = visibility_sql(ctx, user, "r")
    return ctx.q(LIST_SELECT + f" WHERE {cond} AND d.supplier_key=? ORDER BY d.id DESC", params + [key])


def can_see_totals(ctx: Ctx, user: User) -> bool:
    """A supplier's total business with Nafal is only for designated people."""
    return any(p.roles & FULL_VISIBILITY for p in personas(ctx, user))


# ---------------------------------------------------------------- notifications
def unread_count(ctx: Ctx, user: User) -> int:
    return ctx.q1("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0", (user.id,))["c"]


def list_notifications(ctx: Ctx, user: User, limit: int = 100):
    return ctx.q("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT ?", (user.id, limit))


def mark_read(ctx: Ctx, user: User, nid: int | None = None) -> None:
    with ctx.tx():
        if nid:
            ctx.x("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (nid, user.id))
        else:
            ctx.x("UPDATE notifications SET is_read=1 WHERE user_id=?", (user.id,))


def history(ctx: Ctx, user: User, days: int = 90, q: str = ""):
    """Documents this person (or someone they acted for) took part in, newest activity first."""
    since = (ctx.today() - __import__("datetime").timedelta(days=days)).isoformat()
    ids = [p.id for p in personas(ctx, user)]
    ph = ",".join("?" * len(ids))
    acts = ctx.q(f"SELECT document_id, MAX(ts) last_ts, COUNT(*) n, "
                 f"(SELECT a2.action FROM audit_log a2 WHERE a2.document_id=a.document_id AND a2.user_id IN ({ph}) "
                 f"ORDER BY a2.id DESC LIMIT 1) last_action "
                 f"FROM audit_log a WHERE a.user_id IN ({ph}) AND a.document_id IS NOT NULL AND substr(a.ts,1,10)>=? "
                 f"GROUP BY document_id ORDER BY last_ts DESC LIMIT 500", ids + ids + [since])
    out = []
    for a in acts:
        d = ctx.q1(LIST_SELECT + " WHERE d.id=?", (a["document_id"],))
        if not d:
            continue
        if q.strip() and q.strip().lower() not in " ".join(str(d[k] or "") for k in ("serial", "supplier", "invoice_number", "po_number")).lower():
            continue
        out.append({"doc": d, "last_ts": a["last_ts"], "last_action": a["last_action"], "n": a["n"]})
    return out


def board(ctx: Ctx, user: User) -> dict:
    """What and where: counts by state and every open document grouped by where it sits and with whom."""
    cond, params = visibility_sql(ctx, user, "d")
    rows = ctx.q(
        "SELECT d.*, v.step_name, v.role vrole, v.division vdiv, v.entered_at, v.claimed_by, v.assigned_to, "
        "cu.full_name claimed_name, au.full_name assigned_name FROM documents d "
        "JOIN step_visits v ON v.id=d.step_visit_id LEFT JOIN users cu ON cu.id=v.claimed_by "
        "LEFT JOIN users au ON au.id=v.assigned_to "
        f"WHERE d.package_id IS NULL AND d.state IN ('in_workflow','rejected') AND {cond}", params)
    where: dict[tuple, list] = {}
    for r in rows:
        key = (r["step_name"], ROLES.get(r["vrole"], r["vrole"]) + (f" ({r['vdiv']})" if r["vdiv"] else ""))
        where.setdefault(key, []).append({"doc": r, "days": age_days(ctx, r["entered_at"]),
                                          "who": r["assigned_name"] or r["claimed_name"]})
    groups = [{"step": k[0], "holder": k[1], "items": sorted(v, key=lambda i: -i["days"]),
               "oldest": max(i["days"] for i in v)} for k, v in where.items()]
    groups.sort(key=lambda g: (-len(g["items"]), g["step"]))
    c = lambda sql: ctx.q1(sql.replace("{c}", cond), params)["n"]
    stats = {
        "open": c("SELECT COUNT(*) n FROM documents d WHERE d.package_id IS NULL AND d.state='in_workflow' AND {c}"),
        "rejected": c("SELECT COUNT(*) n FROM documents d WHERE d.package_id IS NULL AND d.state='rejected' AND {c}"),
        "unpaid": len(search(ctx, user, status="unpaid", limit=5000)),
        "completed": c("SELECT COUNT(*) n FROM documents d WHERE d.package_id IS NULL AND d.state='completed' AND {c}"),
    }
    return {"groups": groups, "stats": stats}
