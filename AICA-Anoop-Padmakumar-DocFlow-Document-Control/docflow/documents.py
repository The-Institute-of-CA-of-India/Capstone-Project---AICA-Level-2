"""Registration at the document-control desk, attachments, corrections, voiding."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from . import storage
from .auth import User, require
from .constants import ARRIVAL_CHECKS, ATTACH_KINDS, DOC_TYPES
from .db import Ctx, DMSError, audit
from .engine import get_doc, has_grn, root_doc, start_workflow, _sync_package
from .pdfs import inspect_pdf
from .workflow import current_version, get_version, workflows_for

EDITABLE = ["supplier", "po_number", "invoice_number", "doc_date", "division", "amount",
            "grn_number", "grn_date", "notes"]
SERIAL_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{2,39}$")


def supplier_key(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip()).lower()


def _clean(v) -> str | None:
    v = (v or "").strip()
    return v or None


def _date(v: str | None, what: str) -> str | None:
    if not v:
        return None
    try:
        return date.fromisoformat(v).isoformat()
    except ValueError:
        raise DMSError(f"{what}: enter a date as YYYY-MM-DD.")


def _amount(v: str | None) -> str | None:
    if not v:
        return None
    try:
        d = Decimal(v.replace(",", "").strip())
    except InvalidOperation:
        raise DMSError("Amount must be a number, e.g. 1250.500.")
    if d < 0:
        raise DMSError("Amount cannot be negative.")
    return f"{d:.3f}"


def validate_serial_format(fmt: str) -> None:
    try:
        out = fmt.format(year=2026, seq=1)
    except Exception:
        raise DMSError("Serial format is invalid. Example: DOC-{year}-{seq:06d}")
    if "{seq" not in fmt:
        raise DMSError("The serial format must contain {seq}, e.g. DOC-{year}-{seq:06d}.")
    if not SERIAL_OK.match(out):
        raise DMSError("The serial format produces unusable numbers (use letters, digits, - . _ /).")


def next_serial(ctx: Ctx, year: int) -> str:
    fmt = ctx.setting("serial_format")
    name = f"serial:{year}" if "{year" in fmt else "serial:all"
    while True:
        ctx.x("INSERT OR IGNORE INTO sequences(name,value) VALUES(?,0)", (name,))
        ctx.x("UPDATE sequences SET value=value+1 WHERE name=?", (name,))
        n = ctx.q1("SELECT value FROM sequences WHERE name=?", (name,))["value"]
        s = fmt.format(year=year, seq=n)
        if not ctx.q1("SELECT 1 FROM documents WHERE serial=?", (s,)):
            return s  # numbers are never reused, even for void entries (they stay in the table)


def _child_serial(ctx: Ctx, parent) -> str:
    n = ctx.q1("SELECT COUNT(*) c FROM documents WHERE parent_id=?", (parent["id"],))["c"] + 1
    while ctx.q1("SELECT 1 FROM documents WHERE serial=?", (f"{parent['serial']}-C{n}",)):
        n += 1
    return f"{parent['serial']}-C{n}"


def find_by_serial(ctx: Ctx, serial: str):
    return ctx.q1("SELECT * FROM documents WHERE serial=? COLLATE NOCASE", (serial.strip(),))


def log_refusal(ctx: Ctx, user: User, doc_type: str, supplier: str, reason: str) -> None:
    """The desk did not accept a document: record it (no serial number is consumed)."""
    require(user, "document_controller")
    if doc_type not in DOC_TYPES:
        raise DMSError("Choose the document type.")
    if not reason.strip():
        raise DMSError("Say why the document was refused.")
    with ctx.tx():
        ctx.x("INSERT INTO desk_refusals(ts,user_id,doc_type,supplier,reason) VALUES(?,?,?,?,?)",
              (ctx.now_iso(), user.id, doc_type, supplier.strip() or None, reason.strip()))
        audit(ctx, user, "desk_refused", doc_type=doc_type, supplier=supplier.strip(), reason=reason.strip())


def _store_attachment(ctx: Ctx, user: User, doc, kind: str, filename: str, data: bytes) -> int:
    pages = inspect_pdf(data, ctx.cfg.max_upload_mb)
    n = ctx.q1("SELECT COUNT(*) c FROM attachments WHERE document_id=?", (doc["id"],))["c"] + 1
    base = storage.safe_name(doc["serial"].replace("/", "-"))
    if kind == "master":
        rel = f"master/{doc['registered_at'][:4]}/{base}.pdf"
    else:
        rel = f"attach/{base}/{n:02d}-{kind}-{storage.safe_name(filename)}"
        if not rel.lower().endswith(".pdf"):
            rel += ".pdf"
    sha = storage.save(ctx.cfg, rel, data, readonly=True)
    return ctx.x("INSERT INTO attachments(document_id,kind,filename,rel_path,sha256,pages,added_by,added_at)"
                 " VALUES(?,?,?,?,?,?,?,?)",
                 (doc["id"], kind, filename or "scan.pdf", rel, sha, pages, user.id, ctx.now_iso())).lastrowid


def register(ctx: Ctx, user: User, *, doc_type: str, supplier: str, file_name: str, file_bytes: bytes,
             checks_ok: list[str], division: str | None = None, po_number: str | None = None,
             invoice_number: str | None = None, doc_date: str | None = None, amount: str | None = None,
             notes: str | None = None, workflow_id: int | None = None, manual_serial: str | None = None,
             parent_serial: str | None = None, related_serial: str | None = None,
             extra_files: list[tuple[str, str, bytes]] | None = None, confirm_duplicate: bool = False) -> int:
    """Accept a document at the desk: arrival checks, serial number, master copy, workflow start."""
    require(user, "document_controller")
    if doc_type not in DOC_TYPES:
        raise DMSError("Choose the document type.")
    required = ARRIVAL_CHECKS[doc_type]
    missing = [c for c in required if c not in set(checks_ok)]
    if missing:
        raise DMSError("Not accepted at the desk. Still to confirm: " + "; ".join(missing) +
                       ". If the document does not meet these, record a refusal instead.")
    supplier = (supplier or "").strip()
    if not supplier:
        raise DMSError("Supplier / payee is required.")
    po_number, invoice_number = _clean(po_number), _clean(invoice_number)
    division, notes = _clean(division), _clean(notes)
    doc_date, amount = _date(_clean(doc_date), "Document date"), _amount(_clean(amount))
    if doc_type in ("invoice", "credit_note") and not invoice_number:
        raise DMSError("Enter the invoice / credit note number.")
    if doc_type == "invoice" and not po_number:
        raise DMSError("Enter the PO number: an invoice without a PO reference cannot be accepted.")
    pdf_pages = inspect_pdf(file_bytes, ctx.cfg.max_upload_mb)
    for kind, fname, data in extra_files or []:
        if kind not in ATTACH_KINDS:
            raise DMSError("Unknown attachment type.")
        inspect_pdf(data, ctx.cfg.max_upload_mb)

    with ctx.tx():
        parent = related = None
        if doc_type == "credit_note":
            parent = find_by_serial(ctx, parent_serial or "")
            if not parent or parent["doc_type"] != "invoice":
                raise DMSError("Enter the serial number of the original invoice this credit note refers to.")
            division = parent["division"]
            supplier = supplier or parent["supplier"]
        if related_serial:
            related = find_by_serial(ctx, related_serial)
            if not related:
                raise DMSError("The related (original) document serial was not found.")
        if doc_type in ("invoice", "payment_request", "memo") and not division:
            raise DMSError("Choose the division that will review this document.")
        if division and not ctx.q1("SELECT 1 FROM divisions WHERE name=?", (division,)):
            raise DMSError("Unknown division.")
        if doc_type == "invoice" and not confirm_duplicate:
            dup = ctx.q1("SELECT serial FROM documents WHERE doc_type='invoice' AND state<>'void' AND supplier_key=? "
                         "AND invoice_number=? COLLATE NOCASE", (supplier_key(supplier), invoice_number))
            if dup:
                raise DMSError(f"Possible duplicate: {dup['serial']} has the same supplier and invoice number. "
                               "Tick 'register anyway' only if this is a genuinely different document.")

        year_local = ctx.today().year
        if parent is not None:
            serial = _child_serial(ctx, parent)
        elif manual_serial and manual_serial.strip():
            serial = manual_serial.strip()
            if not SERIAL_OK.match(serial):
                raise DMSError("Serial number: 3-40 letters, digits or - . _ /")
            if find_by_serial(ctx, serial):
                raise DMSError(f"Serial number {serial} is already used.")
        else:
            serial = next_serial(ctx, year_local)
        retention_year = int(doc_date[:4]) if doc_date else year_local

        # A credit note rides with its invoice while that invoice can still take it (spec sections 3-5).
        package_root = None
        if parent is not None:
            r = root_doc(ctx, parent["id"])
            if r["state"] == "rejected":
                package_root = r
            elif r["state"] == "in_workflow":
                steps = get_version(ctx, r["workflow_version_id"])["steps"]
                st = steps[r["step_index"]] if r["step_index"] is not None and r["step_index"] < len(steps) else {}
                if st.get("accepts_credit_notes"):
                    package_root = r

        wf = None
        if package_root is None:
            options = {w["id"]: w for w in workflows_for(ctx, doc_type)}
            if workflow_id is not None:
                wf = options.get(int(workflow_id))
                if not wf:
                    raise DMSError("That workflow is not available for this document type.")
            elif options:
                wf = next(iter(options.values()))
            else:
                raise DMSError("No active workflow exists for this document type. Ask the administrator.")

        now = ctx.now_iso()
        doc_id = ctx.x(
            "INSERT INTO documents(serial,doc_type,package_id,parent_id,related_id,supplier,supplier_key,po_number,"
            "invoice_number,doc_date,division,amount,notes,registered_by,registered_at,state,retention_year)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (serial, doc_type, package_root["id"] if package_root else None, parent["id"] if parent else None,
             related["id"] if related else None, supplier, supplier_key(supplier),
             po_number or (parent["po_number"] if parent else None), invoice_number, doc_date, division, amount,
             notes, user.id, now, "in_package" if package_root else "in_workflow", retention_year)).lastrowid
        doc = get_doc(ctx, doc_id)
        _store_attachment(ctx, user, doc, "master", file_name, file_bytes)
        for kind, fname, data in extra_files or []:
            _store_attachment(ctx, user, doc, kind, fname, data)
        audit(ctx, user, "registered", doc, doc_type=doc_type, supplier=supplier, po_number=po_number,
              invoice_number=invoice_number, doc_date=doc_date, division=division, amount=amount,
              arrival_checks=required, pages=pdf_pages, source_file=file_name,
              parent=parent["serial"] if parent else None, related=related["serial"] if related else None,
              serial_source="manual" if (manual_serial and not parent) else "system")
        if package_root is not None:
            audit(ctx, user, "joined_package", doc, package=package_root["serial"],
                  note="credit note will be approved together with its invoice")
            _sync_package(ctx, package_root["id"])
        else:
            start_workflow(ctx, user, doc_id, wf["version_id"])
    return doc_id


def _may_attach_at_stores(ctx: Ctx, user: User, doc) -> bool:
    """Stores scans the GRN / site transfer note itself while the invoice is at its Stores step."""
    from . import engine, workflow
    root = engine.root_doc(ctx, doc["id"])
    if root["state"] != "in_workflow":
        return False
    visit, step = engine.open_visit(ctx, root), engine.current_step(ctx, root)
    return bool(visit and step and step["kind"] == "stores" and workflow.acting_info(ctx, user, visit)[0])


def attach(ctx: Ctx, user: User, doc_id: int, kind: str, filename: str, data: bytes) -> None:
    """Document control scans and attaches the GRN / DO / site transfer note under the same serial."""
    if kind not in ATTACH_KINDS:
        raise DMSError("Choose what kind of document this is.")
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        if "document_controller" not in user.roles and not _may_attach_at_stores(ctx, user, doc):
            from .db import PermissionDenied
            raise PermissionDenied("Only document control can attach files, except the Stores person while the "
                                   "document is waiting at the Stores step.")
        if doc["state"] not in ("in_workflow", "in_package", "rejected"):
            raise DMSError("This document is no longer open; attachments cannot be added.")
        import hashlib
        same = ctx.q1("SELECT kind, filename FROM attachments WHERE document_id=? AND sha256=?",
                      (doc_id, hashlib.sha256(data).hexdigest()))
        if same:
            raise DMSError(f"This exact file is already attached to this document ({ATTACH_KINDS.get(same['kind'], same['kind'])}: "
                           f"{same['filename']}). If one scan holds both the GRN and the DO, attach it once as "
                           f"'{ATTACH_KINDS['grn_do']}'.")
        aid = _store_attachment(ctx, user, doc, kind, filename, data)
        audit(ctx, user, "attachment_added", doc, kind=kind, filename=filename, attachment_id=aid)


def correct_fields(ctx: Ctx, user: User, doc_id: int, new: dict) -> None:
    """Document control may correct index fields after registration; old values are kept in the log."""
    require(user, "document_controller")
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        if doc["deletion_status"] == "disposed":
            raise DMSError("This document has been disposed of.")
        vals = {}
        for f in EDITABLE:
            if f not in new:
                continue
            v = _clean(new[f])
            if f == "supplier" and not v:
                raise DMSError("Supplier / payee cannot be blank.")
            if f in ("doc_date", "grn_date"):
                v = _date(v, f.replace("_", " "))
            if f == "amount":
                v = _amount(v)
            if f == "division" and v and not ctx.q1("SELECT 1 FROM divisions WHERE name=?", (v,)):
                raise DMSError("Unknown division.")
            if v != doc[f]:
                vals[f] = v
        if not vals:
            raise DMSError("Nothing was changed.")
        if doc["doc_type"] == "invoice" and "po_number" in vals and not vals["po_number"]:
            raise DMSError("An invoice must keep its PO number.")
        sets = ", ".join(f"{k}=?" for k in vals)
        extra = ""
        params = list(vals.values())
        if "supplier" in vals:
            sets += ", supplier_key=?"
            params.append(supplier_key(vals["supplier"]))
        if "doc_date" in vals and vals["doc_date"]:
            sets += ", retention_year=?"
            params.append(int(vals["doc_date"][:4]))
        ctx.x(f"UPDATE documents SET {sets} WHERE id=?", params + [doc_id])
        if "division" in vals:
            # the whole package follows the invoice's division
            ctx.x("UPDATE documents SET division=? WHERE package_id=?", (vals["division"], doc_id))
        audit(ctx, user, "fields_corrected", doc,
              old={k: doc[k] for k in vals}, new=vals)


def void(ctx: Ctx, user: User, doc_id: int, reason: str) -> None:
    """Entered in error. The serial number stays used; the record is kept (never deleted)."""
    require(user, "document_controller")
    reason = (reason or "").strip()
    if not reason:
        raise DMSError("Say why this entry is being voided.")
    with ctx.tx():
        doc = get_doc(ctx, doc_id)
        if doc["state"] not in ("in_workflow", "in_package"):
            raise DMSError("Only a document still at its first stage can be voided.")
        done = ctx.q1("SELECT COUNT(*) c FROM step_visits WHERE document_id=? AND completed_at IS NOT NULL",
                      (doc_id,))["c"]
        if done:
            raise DMSError("This document has already been through a step; it cannot be voided. "
                           "On the document page, open 'Reject this document' (or 'Return to an earlier person') in the "
                           "action box of the current step. After a rejection, document control can 'Close without "
                           "resubmitting'.")
        if ctx.q1("SELECT 1 FROM documents WHERE package_id=? AND state<>'void'", (doc_id,)):
            raise DMSError("Void the credit notes riding with this invoice first.")
        ctx.x("UPDATE documents SET state='void', close_reason=?, step_visit_id=NULL, completed_at=? WHERE id=?",
              (reason, ctx.now_iso(), doc_id))
        ctx.x("UPDATE step_visits SET completed_at=?, completed_by=?, outcome='void' "
              "WHERE document_id=? AND completed_at IS NULL", (ctx.now_iso(), user.id, doc_id))
        audit(ctx, user, "voided", doc, reason=reason)


def list_attachments(ctx: Ctx, doc_id: int):
    return ctx.q("SELECT a.*, u.full_name FROM attachments a JOIN users u ON u.id=a.added_by "
                 "WHERE a.document_id=? ORDER BY a.id", (doc_id,))
