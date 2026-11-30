"""Workflow definitions (versioned), delegation, queue membership and visibility."""
from __future__ import annotations

import json
import re
from datetime import date

from .auth import (FULL_VISIBILITY, ROLES, WORKFLOW_ADMINS, User, all_users, get_user, require)
from .constants import DOC_TYPES, STEP_KINDS
from .db import Ctx, DMSError, audit

# ------------------------------------------------------------ default workflows
DC_VERIFY_TICKS = ["Invoice number", "VAT number", "Amount", "PO number", "Date", "GRN and GRN date"]
DIVISION_TICKS = ["PO number", "Item descriptions against the GRN", "Quantities", "Total amount"]
ACCOUNTS_TICKS = ["Supplier", "PO", "DO", "VAT", "Total"]


def _step(key, name, kind, role, **kw):
    s = {"key": key, "name": name, "kind": kind, "role": role, "division": None, "checklist": [],
         "skip_if": None, "can_reject": False, "maker_checker": False, "require_attachment": None,
         "accepts_credit_notes": False, "package_ticks": False, "payment_options": [],
         "amount_from": None, "amount_to": None}
    s.update(kw)
    return s


DEFAULT_WORKFLOWS = [
    ("Supplier invoice: standard route", ["invoice"], [
        _step("stores", "Stores: link GRN to invoice", "stores", "stores", skip_if="has_grn",
              checklist=["GRN found and linked to this invoice", "Site transfer note attached (if any)"],
              accepts_credit_notes=True),
        _step("dc_verify", "Document control: verify and attach GRN", "tick", "document_controller",
              checklist=DC_VERIFY_TICKS, require_attachment="grn", accepts_credit_notes=True, can_reject=True),
        _step("division", "Division coordinator review", "tick", "division_approver", division="document",
              checklist=DIVISION_TICKS, can_reject=True, maker_checker=True,
              accepts_credit_notes=True, package_ticks=True, amount_from="500", amount_to="1000"),
        _step("division_mgr", "Division manager approval", "tick", "division_manager", division="document",
              checklist=DIVISION_TICKS, can_reject=True, maker_checker=True,
              accepts_credit_notes=True, package_ticks=True, amount_from="1000"),
        _step("accounts", "Accounts: verify and book invoice", "booking", "accounts",
              checklist=ACCOUNTS_TICKS, can_reject=True, maker_checker=True, package_ticks=True,
              payment_options=["pending_pdc", "pending_payment", "already_paid"]),
        _step("payment", "Payment", "payment", "accounts", payment_options=["pending_pdc", "pending_payment"]),
    ]),
    ("Credit note: standalone (invoice already completed)", ["credit_note"], [
        _step("dc_verify", "Document control: verify", "tick", "document_controller",
              checklist=["Credit note number", "VAT number", "Amount", "Original invoice reference"]),
        _step("division", "Division review", "tick", "division_approver", division="document",
              checklist=["Original invoice reference", "Items credited", "Total amount"],
              can_reject=True, maker_checker=True),
        _step("accounts", "Accounts: verify and book credit note", "tick", "accounts",
              checklist=["Supplier", "Original invoice", "VAT", "Total"], can_reject=True, maker_checker=True),
    ]),
    ("Internal request: direct to accounts", ["payment_request", "memo"], [
        _step("payment", "Accounts: payment", "payment", "accounts", payment_options=["pending_payment"]),
    ]),
    ("Internal request: manager and GM approval", ["payment_request", "memo"], [
        _step("manager", "Division manager approval", "tick", "division_approver", division="document",
              checklist=["Request is authorised", "Purpose and amount are correct"], can_reject=True),
        _step("gm", "GM approval", "tick", "management", checklist=["Approved for payment"], can_reject=True),
        _step("payment", "Accounts: payment", "payment", "accounts", payment_options=["pending_payment"]),
    ]),
    ("Purchase order: filing only", ["purchase_order"], []),
]


def seed_default_workflows(ctx: Ctx) -> None:
    with ctx.tx():
        for name, types, steps in DEFAULT_WORKFLOWS:
            if ctx.q1("SELECT 1 FROM workflows WHERE name=?", (name,)):
                continue
            cur = ctx.x("INSERT INTO workflows(name,doc_types,active) VALUES(?,?,1)", (name, json.dumps(types)))
            ctx.x("INSERT INTO workflow_versions(workflow_id,version_no,steps_json,created_by,created_at,note)"
                  " VALUES(?,?,?,?,?,?)", (cur.lastrowid, 1, json.dumps(steps), None, ctx.now_iso(), "Initial set-up"))


# --------------------------------------------------------------------- queries
def _wf_row(r) -> dict:
    return {"id": r["id"], "name": r["name"], "doc_types": json.loads(r["doc_types"]), "active": bool(r["active"])}


def list_workflows(ctx: Ctx) -> list[dict]:
    out = []
    for r in ctx.q("SELECT * FROM workflows ORDER BY id"):
        w = _wf_row(r)
        v = current_version(ctx, r["id"])
        w["version_no"], w["version_id"], w["steps"] = v["version_no"], v["id"], v["steps"]
        out.append(w)
    return out


def current_version(ctx: Ctx, workflow_id: int) -> dict:
    r = ctx.q1("SELECT v.*, w.name FROM workflow_versions v JOIN workflows w ON w.id=v.workflow_id "
               "WHERE v.workflow_id=? ORDER BY v.version_no DESC LIMIT 1", (workflow_id,))
    if not r:
        raise DMSError("Workflow not found.")
    return {"id": r["id"], "workflow_id": r["workflow_id"], "version_no": r["version_no"], "name": r["name"],
            "steps": json.loads(r["steps_json"]), "created_at": r["created_at"], "note": r["note"]}


def get_version(ctx: Ctx, version_id: int) -> dict:
    r = ctx.q1("SELECT v.*, w.name FROM workflow_versions v JOIN workflows w ON w.id=v.workflow_id WHERE v.id=?",
               (version_id,))
    if not r:
        raise DMSError("Workflow version not found.")
    return {"id": r["id"], "workflow_id": r["workflow_id"], "version_no": r["version_no"], "name": r["name"],
            "steps": json.loads(r["steps_json"]), "created_at": r["created_at"], "note": r["note"]}


def versions_of(ctx: Ctx, workflow_id: int) -> list[dict]:
    return [get_version(ctx, r["id"]) for r in
            ctx.q("SELECT id FROM workflow_versions WHERE workflow_id=? ORDER BY version_no DESC", (workflow_id,))]


def workflows_for(ctx: Ctx, doc_type: str) -> list[dict]:
    return [w for w in list_workflows(ctx) if w["active"] and doc_type in w["doc_types"]]


def _amt(v, what: str, i: int):
    from decimal import Decimal, InvalidOperation
    v = (str(v) if v is not None else "").strip().replace(",", "")
    if not v:
        return None
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise DMSError(f"Step {i}: {what} must be a number.")
    if d < 0:
        raise DMSError(f"Step {i}: {what} cannot be negative.")
    return f"{d.normalize():f}"


def amount_bands(steps: list[dict]) -> list[dict]:
    """For every amount band implied by the steps' limits: which steps apply (shown to the admin)."""
    from decimal import Decimal
    cuts = sorted({Decimal(s[k]) for s in steps for k in ("amount_from", "amount_to") if s.get(k)})
    if not cuts:
        return []
    bounds = [None] + cuts + [None]
    out = []
    for lo, hi in zip(bounds, bounds[1:]):
        probe = (hi if lo is None else (lo + 1 if hi is None else (lo + hi) / 2))
        if lo is None:
            label = f"up to {hi:f}"
        elif hi is None:
            label = f"more than {lo:f}"
        else:
            label = f"more than {lo:f} up to {hi:f}"
        out.append({"label": label, "steps": [s["name"] for s in steps if step_applies_amount(s, probe)]})
    return out


def step_applies_amount(step: dict, amount) -> bool:
    """Amount rule of a step: applies when amount is above `amount_from` and up to `amount_to`.
    An unknown amount takes the strictest route (steps with no upper limit)."""
    from decimal import Decimal
    lo, hi = step.get("amount_from"), step.get("amount_to")
    if not lo and not hi:
        return True
    if amount is None:
        return not hi
    amount = Decimal(str(amount))
    return (not lo or amount > Decimal(lo)) and (not hi or amount <= Decimal(hi))


def validate_steps(steps: list[dict]) -> list[dict]:
    clean, seen = [], set()
    for i, s in enumerate(steps, 1):
        name = (s.get("name") or "").strip()
        if not name:
            raise DMSError(f"Step {i}: a name is required.")
        kind = s.get("kind")
        if kind not in STEP_KINDS:
            raise DMSError(f"Step {i}: unknown kind.")
        role = s.get("role")
        if role not in ROLES:
            raise DMSError(f"Step {i}: choose a role.")
        key = re.sub(r"[^a-z0-9]+", "_", (s.get("key") or name).lower()).strip("_") or f"step{i}"
        base, n = key, 2
        while key in seen:
            key, n = f"{base}_{n}", n + 1
        seen.add(key)
        checklist = [c.strip() for c in s.get("checklist", []) if c and c.strip()]
        if kind in ("tick", "stores", "booking") and not checklist:
            raise DMSError(f"Step {i} ({name}): add at least one checklist item; the tick is the control.")
        opts = [o for o in s.get("payment_options", []) if o in ("pending_pdc", "pending_payment", "already_paid")]
        if kind == "booking" and not opts:
            opts = ["pending_pdc", "pending_payment", "already_paid"]
        if kind == "payment":
            opts = [o for o in opts if o != "already_paid"] or ["pending_payment"]
        if s.get("skip_if") not in (None, "", "has_grn"):
            raise DMSError(f"Step {i}: unknown skip rule.")
        clean.append(_step(key, name, kind, role,
                           division="document" if s.get("division") == "document" else None,
                           checklist=checklist, skip_if=s.get("skip_if") or None,
                           can_reject=bool(s.get("can_reject")) and kind in ("tick", "booking"),
                           maker_checker=bool(s.get("maker_checker")),
                           require_attachment="grn" if s.get("require_attachment") == "grn" else None,
                           accepts_credit_notes=bool(s.get("accepts_credit_notes")),
                           package_ticks=bool(s.get("package_ticks")), payment_options=opts,
                           amount_from=_amt(s.get("amount_from"), "'above' amount", i),
                           amount_to=_amt(s.get("amount_to"), "'up to' amount", i)))
        c = clean[-1]
        if c["amount_from"] and c["amount_to"]:
            from decimal import Decimal
            if Decimal(c["amount_from"]) >= Decimal(c["amount_to"]):
                raise DMSError(f"Step {i} ({name}): the 'up to' amount must be larger than the 'above' amount.")
    return clean


def save_workflow(ctx: Ctx, actor: User, workflow_id: int | None, name: str, doc_types: list[str],
                  steps: list[dict], note: str = "", active: bool = True) -> int:
    """Create a workflow, or add a NEW VERSION of an existing one. Documents already in flight
    keep the version they started with (spec section 6)."""
    require(actor, *WORKFLOW_ADMINS)
    name = name.strip()
    if not name:
        raise DMSError("Workflow name is required.")
    doc_types = [t for t in doc_types if t in DOC_TYPES]
    if not doc_types:
        raise DMSError("Choose at least one document type.")
    clean = validate_steps(steps)
    with ctx.tx():
        if workflow_id is None:
            if ctx.q1("SELECT 1 FROM workflows WHERE name=?", (name,)):
                raise DMSError("A workflow with this name already exists.")
            workflow_id = ctx.x("INSERT INTO workflows(name,doc_types,active) VALUES(?,?,?)",
                                (name, json.dumps(doc_types), int(active))).lastrowid
            vno = 1
        else:
            if ctx.q1("SELECT 1 FROM workflows WHERE name=? AND id<>?", (name, workflow_id)):
                raise DMSError("A workflow with this name already exists.")
            ctx.x("UPDATE workflows SET name=?, doc_types=?, active=? WHERE id=?",
                  (name, json.dumps(doc_types), int(active), workflow_id))
            vno = ctx.q1("SELECT MAX(version_no) m FROM workflow_versions WHERE workflow_id=?",
                         (workflow_id,))["m"] + 1
        vid = ctx.x("INSERT INTO workflow_versions(workflow_id,version_no,steps_json,created_by,created_at,note)"
                    " VALUES(?,?,?,?,?,?)", (workflow_id, vno, json.dumps(clean), actor.id, ctx.now_iso(),
                                             note.strip()[:300])).lastrowid
        audit(ctx, actor, "workflow_saved", workflow=name, version=vno, version_id=vid,
              steps=[s["name"] for s in clean], note=note.strip()[:300])
    return vid


# ------------------------------------------------------------------ delegation
def create_delegation(ctx: Ctx, user: User, delegate_id: int, start: str, end: str) -> None:
    """An approver nominates a delegate in the same division for a dated period (spec section 5)."""
    try:
        s, e = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise DMSError("Enter both dates as YYYY-MM-DD.")
    if e < s:
        raise DMSError("The return date is before the start date.")
    if e < ctx.today():
        raise DMSError("The period has already ended.")
    with ctx.tx():
        d = get_user(ctx, delegate_id)
        if not d or not d.active:
            raise DMSError("Choose an active user as delegate.")
        if d.id == user.id:
            raise DMSError("You cannot delegate to yourself.")
        if d.division != user.division:
            raise DMSError("A delegate must be in your own division or department.")
        ctx.x("INSERT INTO delegations(delegator_id,delegate_id,start_date,end_date,created_at) VALUES(?,?,?,?,?)",
              (user.id, d.id, start, end, ctx.now_iso()))
        audit(ctx, user, "delegation_created", delegate=d.username, start=start, end=end)


def revoke_delegation(ctx: Ctx, user: User, delegation_id: int) -> None:
    with ctx.tx():
        r = ctx.q1("SELECT * FROM delegations WHERE id=?", (delegation_id,))
        if not r or r["delegator_id"] != user.id or r["revoked_at"]:
            raise DMSError("Delegation not found.")
        ctx.x("UPDATE delegations SET revoked_at=? WHERE id=?", (ctx.now_iso(), delegation_id))
        audit(ctx, user, "delegation_revoked", delegate_id=r["delegate_id"], start=r["start_date"], end=r["end_date"])


def active_delegators(ctx: Ctx, delegate: User) -> list[User]:
    """Users on whose behalf `delegate` may act today. Ends automatically on the return date."""
    t = ctx.today().isoformat()
    rows = ctx.q("SELECT delegator_id FROM delegations WHERE delegate_id=? AND revoked_at IS NULL "
                 "AND start_date<=? AND end_date>=?", (delegate.id, t, t))
    out = []
    for r in rows:
        u = get_user(ctx, r["delegator_id"])
        if u and u.active:
            out.append(u)
    return out


def delegations_for(ctx: Ctx, user: User) -> dict:
    given = ctx.q("SELECT d.*, u.full_name delegate_name FROM delegations d JOIN users u ON u.id=d.delegate_id "
                  "WHERE d.delegator_id=? ORDER BY d.id DESC", (user.id,))
    got = ctx.q("SELECT d.*, u.full_name delegator_name FROM delegations d JOIN users u ON u.id=d.delegator_id "
                "WHERE d.delegate_id=? ORDER BY d.id DESC", (user.id,))
    return {"given": given, "received": got, "today": ctx.today().isoformat()}


# ---------------------------------------------------- membership and visibility
def personas(ctx: Ctx, user: User) -> list[User]:
    """The user plus anyone they are currently acting for."""
    return [user] + active_delegators(ctx, user)


def matches_queue(person: User, role: str | None, division: str | None) -> bool:
    if role is None or role not in person.roles:
        return False
    return division is None or person.division == division


def acting_info(ctx: Ctx, user: User, visit) -> tuple[bool, int | None]:
    """May `user` act on this open step? Returns (allowed, acting_for_user_id)."""
    try:
        assigned = visit["assigned_to"]
    except (IndexError, KeyError):
        assigned = None
    if matches_queue(user, visit["role"], visit["division"]) and (not assigned or assigned == user.id):
        return True, None
    for d in active_delegators(ctx, user):
        if matches_queue(d, visit["role"], visit["division"]) and (not assigned or assigned == d.id):
            return True, d.id
    return False, None


def queue_members(ctx: Ctx, role: str, division: str | None) -> list[User]:
    return [u for u in all_users(ctx, active_only=True) if matches_queue(u, role, division)]


def visibility_sql(ctx: Ctx, user: User, a: str = "r") -> tuple[str, list]:
    """SQL condition on the ROOT document alias `a` (spec section 7)."""
    ps = personas(ctx, user)
    if any(p.roles & FULL_VISIBILITY for p in ps):
        return "1=1", []
    ids = [p.id for p in ps]
    from .divisions import descendants
    divs = sorted(set().union(*(descendants(ctx, p.division) for p in ps)))
    roles = sorted({r for p in ps for r in p.roles})
    ph_i, ph_d, ph_r = (",".join("?" * len(x)) for x in (ids, divs, roles))
    conds, params = [], []
    conds.append(f"{a}.division IN ({ph_d})"); params += divs
    conds.append(f"{a}.registered_by IN ({ph_i})"); params += ids
    conds.append(f"{a}.id IN (SELECT document_id FROM step_visits WHERE claimed_by IN ({ph_i}) "
                 f"OR completed_by IN ({ph_i}) OR acting_for IN ({ph_i}))"); params += ids * 3
    conds.append(f"{a}.id IN (SELECT document_id FROM ticks WHERE user_id IN ({ph_i}))"); params += ids
    conds.append(f"{a}.id IN (SELECT document_id FROM notifications WHERE user_id IN ({ph_i}) "
                 f"AND document_id IS NOT NULL)"); params += ids
    conds.append(f"{a}.step_visit_id IN (SELECT id FROM step_visits WHERE completed_at IS NULL AND role IN ({ph_r}) "
                 f"AND (division IS NULL OR division IN ({ph_d})))"); params += roles + divs
    return "(" + " OR ".join(conds) + ")", params


def can_view(ctx: Ctx, user: User, doc_id: int) -> bool:
    cond, params = visibility_sql(ctx, user, "r")
    row = ctx.q1(f"SELECT 1 FROM documents d JOIN documents r ON r.id=COALESCE(d.package_id,d.id) "
                 f"WHERE d.id=? AND {cond}", [doc_id] + params)
    return row is not None
