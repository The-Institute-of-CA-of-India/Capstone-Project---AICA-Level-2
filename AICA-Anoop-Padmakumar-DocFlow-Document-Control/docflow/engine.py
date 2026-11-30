"""The workflow engine: moves a document (and any credit notes riding with it) step by step.
The software routes and evidences; people verify. It never reads or compares amounts."""
from __future__ import annotations

from datetime import date

from .auth import User, get_user, require, users_with_role
from .db import Ctx, DMSError, PermissionDenied, audit
from .workflow import acting_info, get_version, matches_queue, queue_members

REJECTED_KEY = "_rejected"


# ----------------------------------------------------------------- basic reads
def get_doc(ctx: Ctx, doc_id: int):
    d = ctx.q1("SELECT * FROM documents WHERE id=?", (doc_id,))
    if not d:
        raise DMSError("Document not found.")
    return d


def root_doc(ctx: Ctx, doc_id: int):
    d = get_doc(ctx, doc_id)
    return get_doc(ctx, d["package_id"]) if d["package_id"] else d


def package_members(ctx: Ctx, root_id: int):
    return ctx.q("SELECT * FROM documents WHERE package_id=? AND state<>'void' ORDER BY id", (root_id,))


def steps_of(ctx: Ctx, doc) -> list[dict]:
    return get_version(ctx, doc["workflow_version_id"])["steps"] if doc["workflow_version_id"] else []


def open_visit(ctx: Ctx, doc):
    return ctx.q1("SELECT * FROM step_visits WHERE id=?", (doc["step_visit_id"],)) if doc["step_visit_id"] else None


def current_step(ctx: Ctx, doc) -> dict | None:
    if doc["state"] != "in_workflow" or doc["step_index"] is None:
        return None
    steps = steps_of(ctx, doc)
    return steps[doc["step_index"]] if doc["step_index"] < len(steps) else None


def has_grn(ctx: Ctx, doc_id: int) -> bool:
    return ctx.q1("SELECT 1 FROM attachments WHERE document_id=? AND kind IN ('grn','grn_do')", (doc_id,)) is not None


def doc_amount(ctx: Ctx, doc):
    """The amount that decides the approval route: the registered amount of the invoice."""
    root = root_doc(ctx, doc["id"])
    return _dec(root["amount"])


def step_applies(ctx: Ctx, doc, step: dict) -> bool:
    from .workflow import step_applies_amount
    return step_applies_amount(step, doc_amount(ctx, doc))


def _dec(x):
    from decimal import Decimal, InvalidOperation
    try:
        return Decimal(str(x).strip()) if x not in (None, "") else None
    except InvalidOperation:
        return None


def grn_variance(doc):
    """Invoice amount minus GRN amount, or None when either is unknown."""
    a, g = _dec(doc["amount"]), _dec(doc["grn_amount"])
    return None if a is None or g is None else a - g


def is_optional(item: str) -> bool:
    """A tick that need not be placed: the line starts with '?' or says '(if any)' / '(optional)'."""
    t = item.strip().lower()
    return t.startswith("?") or "(if any)" in t or "(optional)" in t


def clean_label(item: str) -> str:
    return item.strip().lstrip("?").strip()


def full_checklist(ctx: Ctx, doc, step: dict) -> list[str]:
    """Step checklist plus, for package steps, one tick per credit note riding with the invoice,
    so an invoice and its credit note are approved together."""
    items = list(step.get("checklist", []))
    if step.get("package_ticks"):
        for m in package_members(ctx, doc["id"]):
            items.append(f"Credit note {m['serial']} reviewed together with the invoice")
    return items


def notify(ctx: Ctx, users, kind: str, message: str, doc_id: int | None = None) -> None:
    seen = set()
    for u in users:
        if u.id in seen:
            continue
        seen.add(u.id)
        ctx.x("INSERT INTO notifications(user_id,ts,kind,message,document_id) VALUES(?,?,?,?,?)",
              (u.id, ctx.now_iso(), kind, message, doc_id))


def _sync_package(ctx: Ctx, root_id: int) -> None:
    r = get_doc(ctx, root_id)
    st = "in_package" if r["state"] in ("in_workflow", "rejected") else r["state"]
    ctx.x("UPDATE documents SET state=?, completed_at=?, close_reason=? WHERE package_id=? AND state<>'void'",
          (st, r["completed_at"], r["close_reason"], root_id))


# --------------------------------------------------------------- state changes
def start_workflow(ctx: Ctx, actor: User, doc_id: int, version_id: int) -> None:
    with ctx.tx():
        ctx.x("UPDATE documents SET workflow_version_id=?, state='in_workflow' WHERE id=?", (version_id, doc_id))
        _enter(ctx, actor, doc_id, 0)


def _enter(ctx: Ctx, actor: User | None, doc_id: int, idx: int, force: bool = False) -> None:
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        steps = steps_of(ctx, doc)
        while idx < len(steps):
            st = steps[idx]
            if not force and not step_applies(ctx, doc, st):
                audit(ctx, actor, "step_skipped", doc, step=st["name"],
                      reason=f"amount {doc['amount'] or 'unknown'} is outside this step's limits "
                             f"(above {st.get('amount_from') or '0'}, up to {st.get('amount_to') or 'no limit'})")
                idx += 1
                continue
            if not force and st.get("skip_if") == "has_grn" and has_grn(ctx, doc_id):
                audit(ctx, actor, "step_skipped", doc, step=st["name"], reason="GRN already held by document control")
                idx += 1
                continue
            break
        if idx >= len(steps):
            _complete(ctx, actor, doc_id)
            return
        st = steps[idx]
        division = doc["division"] if st.get("division") == "document" else None
        vid = ctx.x("INSERT INTO step_visits(document_id,step_index,step_key,step_name,role,division,entered_at)"
                    " VALUES(?,?,?,?,?,?,?)",
                    (doc_id, idx, st["key"], st["name"], st["role"], division, ctx.now_iso())).lastrowid
        ctx.x("UPDATE documents SET step_index=?, step_visit_id=?, state='in_workflow' WHERE id=?", (idx, vid, doc_id))
        if st["kind"] == "payment" and not doc["payment_status"]:
            ctx.x("UPDATE documents SET payment_status=? WHERE id=?",
                  ((st.get("payment_options") or ["pending_payment"])[0], doc_id))
        audit(ctx, actor, "step_entered", doc, step=st["name"], role=st["role"], division=division)
        _sync_package(ctx, doc_id)


def _complete(ctx: Ctx, actor: User | None, doc_id: int) -> None:
    with ctx.tx():
        ctx.x("UPDATE documents SET state='completed', completed_at=?, step_visit_id=NULL WHERE id=?",
              (ctx.now_iso(), doc_id))
        doc = get_doc(ctx, doc_id)
        audit(ctx, actor, "workflow_completed", doc, payment_status=doc["payment_status"])
        _sync_package(ctx, doc_id)


def _close_visit(ctx: Ctx, visit_id: int, user: User, acting_for: int | None, outcome: str) -> None:
    ctx.x("UPDATE step_visits SET completed_at=?, completed_by=?, acting_for=?, outcome=? WHERE id=?",
          (ctx.now_iso(), user.id, acting_for, outcome, visit_id))


def _acting_label(ctx: Ctx, acting_for: int | None) -> str | None:
    u = get_user(ctx, acting_for) if acting_for else None
    return f"{u.full_name} ({u.username})" if u else None


def _check_actor(ctx: Ctx, user: User, doc, need_state: str = "in_workflow"):
    if doc["package_id"]:
        raise DMSError("This credit note travels with its invoice; act on the invoice.")
    if doc["state"] != need_state:
        raise DMSError("This document is not at a stage where this action is possible.")
    visit = open_visit(ctx, doc)
    if not visit:
        raise DMSError("This document has no open step.")
    ok, acting_for = acting_info(ctx, user, visit)
    if not ok:
        raise PermissionDenied("This document is not in your queue.")
    return visit, acting_for


def _prior_actors(ctx: Ctx, doc, step_key: str) -> set[int]:
    ids = {doc["registered_by"]}
    for v in ctx.q("SELECT completed_by,acting_for FROM step_visits WHERE document_id=? AND step_key<>? "
                   "AND outcome IN ('completed','approved','linked','booked')", (doc["id"], step_key)):
        ids.add(v["completed_by"])
        if v["acting_for"]:
            ids.add(v["acting_for"])
    return ids


def claim(ctx: Ctx, user: User, doc_id: int) -> None:
    with ctx.tx():
        doc = root_doc(ctx, doc_id)
        if doc["state"] not in ("in_workflow", "rejected"):
            raise DMSError("Nothing to take: this document has no open step.")
        visit = open_visit(ctx, doc)
        ok, _ = acting_info(ctx, user, visit)
        if not ok:
            raise PermissionDenied("This document is not in your queue.")
        if visit["claimed_by"] and visit["claimed_by"] != user.id:
            c = get_user(ctx, visit["claimed_by"])
            raise DMSError(f"Already taken by {c.full_name}.")
        ctx.x("UPDATE step_visits SET claimed_by=? WHERE id=?", (user.id, visit["id"]))
        audit(ctx, user, "claimed", doc, step=visit["step_name"])


def act(ctx: Ctx, user: User, doc_id: int, ticked: set[str], form: dict) -> None:
    """Approve / complete the current step. Every checklist item must be ticked."""
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        visit, acting_for = _check_actor(ctx, user, doc)
        step = current_step(ctx, doc)
        if step is None or step["kind"] == "payment":
            raise DMSError("This step is completed with the payment actions.")
        checklist = full_checklist(ctx, doc, step)
        missing = [clean_label(c) for c in checklist if not is_optional(c) and c not in ticked]
        if missing:
            raise DMSError("Place every required tick first. Missing: " + "; ".join(missing))
        if step.get("maker_checker"):
            prior = _prior_actors(ctx, doc, step["key"])
            if user.id in prior or (acting_for and acting_for in prior):
                raise DMSError("Maker and checker must be different people: you (or the person you are acting "
                               "for) took part in an earlier step of this document.")
        if step.get("require_attachment") == "grn" and not has_grn(ctx, doc["id"]):
            raise DMSError("Scan and attach the original GRN before completing this step.")
        if step["kind"] == "stores" and not has_grn(ctx, doc["id"]):
            raise DMSError("No GRN scan is attached to this document. Attach the GRN (or 'GRN and DO together') "
                           "first; ticking the box is not enough.")
        variance_note = (form.get("variance_note") or "").strip()
        if step.get("require_attachment") == "grn":
            var = grn_variance(doc)
            if var is not None and abs(var) > 0 and len(variance_note) < 5:
                raise DMSError(f"The invoice amount differs from the GRN amount by {var:.3f}. Either return the "
                               "document (to Stores or document control) or record why the difference is accepted.")

        outcome, extra = "approved", {}
        if step["kind"] == "stores":
            grn_no = (form.get("grn_number") or "").strip()
            if not grn_no:
                raise DMSError("Enter the GRN number.")
            grn_date = (form.get("grn_date") or "").strip()
            if grn_date:
                _check_date(grn_date, "GRN date")
            grn_amt = (form.get("grn_amount") or "").strip()
            if not grn_amt or _dec(grn_amt) is None or _dec(grn_amt) < 0:
                raise DMSError("Enter the GRN total amount (a number, e.g. 40.500).")
            grn_amt = f"{_dec(grn_amt):.3f}"
            ctx.x("UPDATE documents SET grn_number=?, grn_date=?, grn_amount=? WHERE id=?",
                  (grn_no, grn_date or None, grn_amt, doc["id"]))
            outcome, extra = "linked", {"grn_number": grn_no, "grn_date": grn_date, "grn_amount": grn_amt}
        elif step["kind"] == "booking":
            route = form.get("payment_route") or "pending_payment"
            if route not in step.get("payment_options", []):
                raise DMSError("Choose how the invoice will be paid.")
            outcome = "booked"
            ref = (form.get("booking_ref") or "").strip()
            if ref:
                ctx.x("UPDATE documents SET booking_ref=? WHERE id=?", (ref, doc["id"]))
            extra = {"payment_route": route, "booking_ref": ref}
        elif step["kind"] == "tick":
            outcome = "completed" if step["role"] == "document_controller" else "approved"
            if step.get("require_attachment") == "grn" and variance_note and grn_variance(doc):
                extra = {"amount_variance": f"{grn_variance(doc):.3f}", "variance_accepted_because": variance_note}

        if step["kind"] == "booking" and extra["payment_route"] == "already_paid":
            voucher, paid_date = _payment_details(form)
        placed = [c for c in checklist if c in ticked or not is_optional(c)]
        skipped = [clean_label(c) for c in checklist if c not in placed]
        for label in placed:
            ctx.x("INSERT INTO ticks(document_id,step_visit_id,label,user_id,acting_for,stamp_code,ts)"
                  " VALUES(?,?,?,?,?,?,?)", (doc["id"], visit["id"], clean_label(label), user.id, acting_for,
                                             user.stamp_code, ctx.now_iso()))
        _close_visit(ctx, visit["id"], user, acting_for, outcome)
        audit(ctx, user, "step_completed", doc, acting_for=_acting_label(ctx, acting_for), step=step["name"],
              outcome=outcome, ticks=[clean_label(c) for c in placed], optional_not_ticked=skipped, **extra)

        if step["kind"] == "booking":
            if extra["payment_route"] == "already_paid":
                ctx.x("UPDATE documents SET payment_status='paid', voucher_number=?, paid_date=? WHERE id=?",
                      (voucher, paid_date, doc["id"]))
                audit(ctx, user, "marked_paid", doc, voucher=voucher, paid_date=paid_date, via="advance / already paid")
                _complete(ctx, user, doc["id"])
                return
            ctx.x("UPDATE documents SET payment_status=? WHERE id=?", (extra["payment_route"], doc["id"]))
        _enter(ctx, user, doc["id"], doc["step_index"] + 1)


def _check_date(s: str, what: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise DMSError(f"{what}: enter a date as YYYY-MM-DD.")


def _payment_details(form: dict) -> tuple[str, str]:
    voucher = (form.get("voucher_number") or "").strip()
    paid = (form.get("paid_date") or "").strip()
    if not voucher:
        raise DMSError("Enter the Cheque No / Bank Trf Reference.")
    if not paid:
        raise DMSError("Enter the payment date.")
    _check_date(paid, "Payment date")
    return voucher, paid


# ------------------------------------------------------------------- rejection
ROUTES = {"procurement": ("procurement", "Procurement"), "accounts": ("accounts", "Accounts"),
          "division": ("division_approver", "Division"), "document_control": ("document_controller", "Document control")}


def _open_rejected(ctx: Ctx, doc, route: str, assignee: int | None) -> str:
    """Open the 'rejected' holding visit with the chosen department (and person). Returns its label."""
    if route not in ROUTES:
        raise DMSError("Choose who should resolve this: Procurement, Accounts, Division or Document control.")
    role, label = ROUTES[route]
    division = doc["division"] if role == "division_approver" else None
    if role == "division_approver" and not division:
        raise DMSError("This document has no division; choose another destination.")
    if assignee:
        who = get_user(ctx, int(assignee))
        if not who or not who.active or not matches_queue(who, role, division):
            raise DMSError(f"The chosen person is not in {label}.")
        label += f" ({who.full_name})"
    vid = ctx.x("INSERT INTO step_visits(document_id,step_index,step_key,step_name,role,division,entered_at,assigned_to)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (doc["id"], doc["step_index"], REJECTED_KEY, f"Rejected: with {label}", role, division,
                 ctx.now_iso(), int(assignee) if assignee else None)).lastrowid
    ctx.x("UPDATE documents SET state='rejected', step_visit_id=? WHERE id=?", (vid, doc["id"]))
    holders = [get_user(ctx, int(assignee))] if assignee else queue_members(ctx, role, division)
    return label, holders


def reject(ctx: Ctx, user: User, doc_id: int, category: str, reason: str, route: str | None = None,
           assignee: int | None = None) -> None:
    """A reviewer rejects with a mandatory reason; the document returns to document control."""
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise DMSError("A rejection needs a reason (at least a few words).")
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        visit, acting_for = _check_actor(ctx, user, doc)
        step = current_step(ctx, doc)
        if not step or not (step.get("can_reject") or step.get("key") == "dc_verify"):
            raise DMSError("This step cannot reject a document.")
        route = route or ("procurement" if user.has("document_controller") else "document_control")
        _close_visit(ctx, visit["id"], user, acting_for, "rejected")
        ctx.x("INSERT INTO rejections(document_id,step_visit_id,category,reason,rejected_by,acting_for,ts)"
              " VALUES(?,?,?,?,?,?,?)", (doc["id"], visit["id"], category, reason, user.id, acting_for, ctx.now_iso()))
        label, holders = _open_rejected(ctx, doc, route, assignee)
        audit(ctx, user, "rejected", doc, acting_for=_acting_label(ctx, acting_for), step=step["name"],
              category=category, reason=reason, sent_to=label)
        _sync_package(ctx, doc["id"])
        notify(ctx, holders, "rejected", f"{doc['serial']} was rejected at '{step['name']}': {category}. "
               f"It is with {label}.", doc["id"])


DC_TARGET = "document_control"


def return_targets(ctx: Ctx, doc) -> list[dict]:
    """Where the current step may send the document back to: each earlier step that actually ran
    (e.g. Stores) and document control (the maker who registered it)."""
    if doc["state"] != "in_workflow" or doc["step_index"] is None:
        return []
    steps = steps_of(ctx, doc)
    out, seen = [], set()
    for v in ctx.q("SELECT DISTINCT step_index,step_key,step_name,role FROM step_visits WHERE document_id=? "
                   "AND step_index<? AND step_key<>? ORDER BY step_index", (doc["id"], doc["step_index"], REJECTED_KEY)):
        if v["step_key"] in seen or v["step_index"] >= len(steps) or steps[v["step_index"]]["kind"] == "payment":
            continue
        seen.add(v["step_key"])
        out.append({"value": f"step:{v['step_index']}", "label": f"{v['step_name']}"})
    cur = steps[doc["step_index"]] if doc["step_index"] < len(steps) else None
    if not (cur and cur["role"] == "document_controller" and doc["step_index"] == 0):
        out.append({"value": DC_TARGET, "label": "Document control (the maker): correct the index fields or attach scans"})
    return out


def send_back(ctx: Ctx, user: User, doc_id: int, target: str, reason: str, route: str | None = None,
              assignee: int | None = None) -> None:
    """The checker at any step returns the document to an earlier processor with a mandatory
    reason. Nothing is lost: ticks of the earlier visit stay in the record and the document later
    flows forward again through the same steps."""
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise DMSError("A return needs a reason (at least a few words) so the other person knows what to fix.")
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        visit, acting_for = _check_actor(ctx, user, doc)
        step = current_step(ctx, doc)
        if step is None or step["kind"] == "payment":
            raise DMSError("A document cannot be returned from this step.")
        allowed = {t["value"]: t["label"] for t in return_targets(ctx, doc)}
        if target not in allowed:
            raise DMSError("Choose where to return the document to.")
        _close_visit(ctx, visit["id"], user, acting_for, "returned")
        if target == DC_TARGET:
            ctx.x("INSERT INTO rejections(document_id,step_visit_id,category,reason,rejected_by,acting_for,ts)"
                  " VALUES(?,?,?,?,?,?,?)", (doc["id"], visit["id"], "Returned for correction", reason, user.id,
                                             acting_for, ctx.now_iso()))
            label, holders = _open_rejected(ctx, doc, route or "document_control", assignee)
            audit(ctx, user, "returned", doc, acting_for=_acting_label(ctx, acting_for), step=step["name"],
                  to=label, reason=reason)
            _sync_package(ctx, doc["id"])
            notify(ctx, holders, "returned", f"{doc['serial']} was returned by '{step['name']}': {reason}", doc["id"])
            return
        idx = int(target.split(":")[1])
        steps = steps_of(ctx, doc)
        audit(ctx, user, "returned", doc, acting_for=_acting_label(ctx, acting_for), step=step["name"],
              to=allowed[target], reason=reason)
        _enter(ctx, user, doc["id"], idx, force=True)
        back = get_doc(ctx, doc["id"])
        ctx.x("UPDATE step_visits SET return_note=? WHERE id=?", (f"{user.full_name}: {reason}", back["step_visit_id"]))
        notify(ctx, queue_members(ctx, steps[idx]["role"], back["division"] if steps[idx].get("division") else None),
               "returned", f"{doc['serial']} was returned to you from '{step['name']}': {reason}", doc["id"])


def _rejected_state(ctx: Ctx, user: User, doc_id: int, dc_override: bool = False):
    """The holder of a rejected document (the department or person it was routed to) may act on it."""
    doc = get_doc(ctx, doc_id)
    if doc["package_id"] or doc["state"] != "rejected":
        raise DMSError("This document is not waiting after a rejection.")
    visit = open_visit(ctx, doc)
    ok, acting_for = acting_info(ctx, user, visit)
    if not ok and not (dc_override and user.has("document_controller")):
        raise PermissionDenied("This rejected document is assigned to someone else.")
    return doc, visit


def reassign_rejected(ctx: Ctx, user: User, doc_id: int, route: str, assignee: int | None, note: str = "") -> None:
    """The holder passes a rejected document to the department / person who must resolve it
    (Procurement, Accounts, Division, or Document control). The assignment is recorded."""
    with ctx.tx():
        doc, visit = _rejected_state(ctx, user, doc_id, dc_override=True)
        _close_visit(ctx, visit["id"], user, None, "reassigned")
        label, holders = _open_rejected(ctx, doc, route, assignee)
        audit(ctx, user, "reassigned", doc, to=label, note=(note or "").strip())
        _sync_package(ctx, doc["id"])
        notify(ctx, holders, "assigned", f"{doc['serial']} ({doc['supplier']}) was assigned to you: rejected "
               f"document to resolve. {(note or '').strip()}", doc["id"])


def report_dispute(ctx: Ctx, user: User, doc_id: int, message: str) -> None:
    """Document control has emailed the supplier. Record it and inform procurement (to handle)
    and accounts (for information), inside the software."""
    message = (message or "").strip()
    if not message:
        raise DMSError("Record what was sent to the supplier.")
    with ctx.tx():
        doc, _ = _rejected_state(ctx, user, doc_id)
        ctx.x("UPDATE rejections SET supplier_note=? WHERE id=(SELECT MAX(id) FROM rejections WHERE document_id=?)",
              (message, doc["id"]))
        audit(ctx, user, "dispute_reported", doc, supplier_note=message)
        notify(ctx, users_with_role(ctx, "procurement"), "dispute",
               f"Supplier dispute on {doc['serial']} ({doc['supplier']}): please handle.", doc["id"])
        notify(ctx, users_with_role(ctx, "accounts"), "dispute",
               f"For information: dispute on {doc['serial']} ({doc['supplier']}) reported to procurement.", doc["id"])


def resubmit(ctx: Ctx, user: User, doc_id: int, note: str) -> None:
    note = (note or "").strip()
    if not note:
        raise DMSError("Record how the rejection was resolved (e.g. credit note received).")
    with ctx.tx():
        doc, visit = _rejected_state(ctx, user, doc_id)
        _close_visit(ctx, visit["id"], user, None, "resubmitted")
        ctx.x("UPDATE rejections SET resolved_at=?, resolution=? WHERE id=(SELECT MAX(id) FROM rejections "
              "WHERE document_id=? AND resolved_at IS NULL)", (ctx.now_iso(), note, doc["id"]))
        audit(ctx, user, "resubmitted", doc, note=note)
        _enter(ctx, user, doc["id"], doc["step_index"])


def close_rejected(ctx: Ctx, user: User, doc_id: int, reason: str) -> None:
    """The invoice is not proceeding (e.g. supplier will issue a credit note and a fresh invoice).
    It is closed, never deleted or struck off."""
    reason = (reason or "").strip()
    if not reason:
        raise DMSError("Record why the document is being closed.")
    with ctx.tx():
        doc, visit = _rejected_state(ctx, user, doc_id)
        _close_visit(ctx, visit["id"], user, None, "closed")
        ctx.x("UPDATE rejections SET resolved_at=?, resolution=? WHERE document_id=? AND resolved_at IS NULL",
              (ctx.now_iso(), "Closed: " + reason, doc["id"]))
        ctx.x("UPDATE documents SET state='closed', close_reason=?, completed_at=?, step_visit_id=NULL WHERE id=?",
              (reason, ctx.now_iso(), doc["id"]))
        audit(ctx, user, "closed", doc, reason=reason)
        _sync_package(ctx, doc["id"])


# --------------------------------------------------------------------- payment
def _payment_step(ctx: Ctx, user: User, doc_id: int):
    doc = get_doc(ctx, doc_id)
    visit, acting_for = _check_actor(ctx, user, doc)
    step = current_step(ctx, doc)
    if not step or step["kind"] != "payment":
        raise DMSError("This document is not at the payment stage.")
    return doc, visit, acting_for, step


def set_payment_status(ctx: Ctx, user: User, doc_id: int, status: str) -> None:
    with ctx.tx():
        doc, visit, acting_for, step = _payment_step(ctx, user, doc_id)
        if status not in step.get("payment_options", []):
            raise DMSError("That payment status is not available for this document.")
        old = doc["payment_status"]
        ctx.x("UPDATE documents SET payment_status=? WHERE id=?", (status, doc["id"]))
        audit(ctx, user, "payment_status_changed", doc, acting_for=_acting_label(ctx, acting_for),
              old=old, new=status)


def mark_paid(ctx: Ctx, user: User, doc_id: int, voucher: str, paid_date: str) -> None:
    """Accounts marks the document paid, recording the voucher or cheque number and the date."""
    with ctx.tx():
        doc, visit, acting_for, step = _payment_step(ctx, user, doc_id)
        voucher, paid_date = _payment_details({"voucher_number": voucher, "paid_date": paid_date})
        _close_visit(ctx, visit["id"], user, acting_for, "paid")
        ctx.x("UPDATE documents SET payment_status='paid', voucher_number=?, paid_date=? WHERE id=?",
              (voucher, paid_date, doc["id"]))
        audit(ctx, user, "marked_paid", doc, acting_for=_acting_label(ctx, acting_for), voucher=voucher,
              paid_date=paid_date)
        _enter(ctx, user, doc["id"], doc["step_index"] + 1)
