"""In-place upgrades. Each patch runs once per data folder and is recorded, so applying a newer
build over an older one keeps all existing data. Run automatically at start-up."""
from __future__ import annotations

from .db import Ctx, audit


def _p001_divisions(ctx: Ctx) -> None:
    """2026-11-27: SAP becomes SIP; SCM contains Procurement and Stores; HR added."""
    cols = {r["name"] for r in ctx.q("PRAGMA table_info(divisions)")}
    if "parent" not in cols:
        ctx.x("ALTER TABLE divisions ADD COLUMN parent TEXT")
    from .divisions import update_division
    if ctx.q1("SELECT 1 FROM divisions WHERE name='SAP'") and not ctx.q1("SELECT 1 FROM divisions WHERE name='SIP'"):
        row = ctx.q1("SELECT business, parent FROM divisions WHERE name='SAP'")
        update_division(ctx, None, "SAP", "SIP", bool(row["business"]), row["parent"])
    for name, biz in (("SCM", 1), ("HR", 1)):
        ctx.x("INSERT OR IGNORE INTO divisions(name,business) VALUES(?,?)", (name, biz))
    ctx.x("UPDATE divisions SET parent='SCM' WHERE name IN ('procurement','stores') AND parent IS NULL")
    # the sample coordinator login follows the rename (only if it exists and the new name is free)
    old = ctx.q1("SELECT id FROM users WHERE username='sap_coord'")
    if old and not ctx.q1("SELECT 1 FROM users WHERE username='sip_coord'"):
        ctx.x("UPDATE users SET username='sip_coord' WHERE id=?", (old["id"],))
        audit(ctx, None, "username_changed", old="sap_coord", new="sip_coord")


def _p002_return_and_grn_amount(ctx: Ctx) -> None:
    """2026-11-28: return-to-earlier-step, reject at document-control verify, GRN amount."""
    dcols = {r["name"] for r in ctx.q("PRAGMA table_info(documents)")}
    if "grn_amount" not in dcols:
        ctx.x("ALTER TABLE documents ADD COLUMN grn_amount TEXT")
    vcols = {r["name"] for r in ctx.q("PRAGMA table_info(step_visits)")}
    if "return_note" not in vcols:
        ctx.x("ALTER TABLE step_visits ADD COLUMN return_note TEXT")
    import json
    n = 0
    for v in ctx.q("SELECT id, steps_json FROM workflow_versions"):
        steps = json.loads(v["steps_json"])
        ch = False
        for s in steps:
            if s.get("key") == "dc_verify" and not s.get("can_reject"):
                s["can_reject"] = True
                ch = True
        if ch:
            ctx.x("UPDATE workflow_versions SET steps_json=? WHERE id=?", (json.dumps(steps), v["id"]))
            n += 1
    audit(ctx, None, "patch_applied", patch="return-and-grn-amount", workflow_versions_updated=n)


def _p003_assignment(ctx: Ctx) -> None:
    """2026-11-28 (Patch 7): rejected documents can be routed and assigned to a named person."""
    vcols = {r["name"] for r in ctx.q("PRAGMA table_info(step_visits)")}
    if "assigned_to" not in vcols:
        ctx.x("ALTER TABLE step_visits ADD COLUMN assigned_to INTEGER")


def _p004_amount_routing(ctx: Ctx) -> None:
    """2026-11-28 (Patch 8): approval route by invoice amount; Division manager role."""
    import json
    # managers (people others report to) who approve for a division also get the manager role
    mgr_ids = {r["manager_id"] for r in ctx.q("SELECT DISTINCT manager_id FROM users WHERE manager_id IS NOT NULL")}
    for r in ctx.q("SELECT user_id FROM user_roles WHERE role='division_approver' AND temp_until IS NULL"):
        if r["user_id"] in mgr_ids and not ctx.q1("SELECT 1 FROM user_roles WHERE user_id=? AND role='division_manager'",
                                                  (r["user_id"],)):
            ctx.x("INSERT INTO user_roles(user_id,role) VALUES(?,?)", (r["user_id"], "division_manager"))
    # standard invoice route: add a new version with the amount tiers (documents in flight keep their version)
    wf = ctx.q1("SELECT id FROM workflows WHERE name='Supplier invoice: standard route'")
    if wf:
        last = ctx.q1("SELECT * FROM workflow_versions WHERE workflow_id=? ORDER BY version_no DESC LIMIT 1", (wf["id"],))
        steps = json.loads(last["steps_json"])
        keys = [s["key"] for s in steps]
        if "division" in keys and "division_mgr" not in keys and not any(s.get("amount_from") or s.get("amount_to") for s in steps):
            out = []
            for s in steps:
                if s["key"] == "division":
                    s = dict(s, name="Division coordinator review", amount_from="500", amount_to="1000")
                    out.append(s)
                    out.append(dict(s, key="division_mgr", name="Division manager approval", role="division_manager",
                                    amount_from="1000", amount_to=None))
                else:
                    out.append(s)
            ctx.x("INSERT INTO workflow_versions(workflow_id,version_no,steps_json,created_by,created_at,note) "
                  "VALUES(?,?,?,?,?,?)", (wf["id"], last["version_no"] + 1, json.dumps(out), None, ctx.now_iso(),
                                          "Amount-based approval: up to 500 DC and Stores only; over 500 to 1000 division "
                                          "coordinator; over 1000 division manager"))
            audit(ctx, None, "patch_applied", patch="amount-routing", new_version=last["version_no"] + 1)


PATCHES = [("2026-11-27-divisions-scm-hr-sip", _p001_divisions),
           ("2026-11-28-return-grn-amount", _p002_return_and_grn_amount),
           ("2026-11-28-assignment", _p003_assignment),
           ("2026-11-28-amount-routing", _p004_amount_routing)]


def apply_patches(cfg) -> list[str]:
    ctx = Ctx(cfg)
    done = []
    try:
        ctx.x("CREATE TABLE IF NOT EXISTS applied_patches(id TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
        for pid, fn in PATCHES:
            if ctx.q1("SELECT 1 FROM applied_patches WHERE id=?", (pid,)):
                continue
            with ctx.tx():
                fn(ctx)
                ctx.x("INSERT INTO applied_patches(id,applied_at) VALUES(?,?)", (pid, ctx.now_iso()))
                audit(ctx, None, "patch_applied", patch=pid)
            done.append(pid)
    finally:
        ctx.conn.close()
    return done
