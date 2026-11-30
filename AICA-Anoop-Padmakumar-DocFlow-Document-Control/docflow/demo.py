"""Sample users, sample PDFs and sample documents, so the software can be tested without real data."""
from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from . import auth, documents, engine
from .db import Ctx, init_db, utcnow
from .workflow import seed_default_workflows

DEMO_PASSWORD = "Welcome#2026x"

# username, full name, division, roles, manager username
DEMO_USERS = [
    ("admin", "System Administrator", "IT", ["admin"], None),
    ("fin_head", "Finance Head", "finance", ["finance_head"], None),
    ("gm_office", "General Manager", "management", ["management"], None),
    ("dc1", "Document Controller 1", "finance", ["document_controller"], "fin_head"),
    ("dc2", "Document Controller 2", "finance", ["document_controller"], "fin_head"),
    ("civil_mgr", "Civil Manager", "civil", ["division_manager", "division_approver"], None),
    ("elec_mgr", "Electrical Manager", "electrical", ["division_manager", "division_approver"], None),
    ("mech_mgr", "Mechanical Manager", "mechanical", ["division_manager", "division_approver"], None),
    ("admin_mgr", "Admin Manager", "admin", ["division_manager", "division_approver"], None),
    ("hr_mgr", "HR Manager", "HR", ["division_manager", "division_approver"], None),
    ("scm_mgr", "SCM Manager", "SCM", ["division_manager", "division_approver"], None),
    ("sip_mgr", "SIP Manager", "SIP", ["division_manager", "division_approver"], None),
    ("stores1", "Stores Officer", "stores", ["stores"], "scm_mgr"),
    ("procure1", "Procurement Officer", "procurement", ["procurement"], "scm_mgr"),
    ("civil_coord", "Civil Coordinator", "civil", ["division_approver"], "civil_mgr"),
    ("elec_coord", "Electrical Coordinator", "electrical", ["division_approver"], "elec_mgr"),
    ("mech_coord", "Mechanical Coordinator", "mechanical", ["division_approver"], "mech_mgr"),
    ("sip_coord", "SIP Coordinator", "SIP", ["division_approver"], "sip_mgr"),
    ("admin_coord", "Admin Coordinator", "admin", ["division_approver"], "admin_mgr"),
    ("accounts1", "Accountant 1", "finance", ["accounts"], "fin_head"),
    ("accounts2", "Accountant 2", "finance", ["accounts"], "fin_head"),
]


def make_pdf(title: str, lines: list[str] | None = None, pages: int = 1, total: str | None = None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for p in range(pages):
        c.setFont("Helvetica-Bold", 20)
        c.drawString(60, 770, title)
        c.setFont("Helvetica", 11)
        y = 735
        for ln in lines or ["Sample document for testing only"]:
            c.drawString(60, y, ln)
            y -= 18
        c.rect(60, 400, 475, 160)
        c.drawString(70, 540, "Item                         Qty        Rate        Amount")
        if total:
            c.drawString(70, 515, f"Goods and services as per PO          1        {total}       {total}")
            c.setFont("Helvetica-Bold", 11)
            c.drawString(70, 420, f"TOTAL (OMR)  {total}")
            c.setFont("Helvetica", 11)
        else:
            c.drawString(70, 515, "Sample line item 1            10        1.250       12.500")
            c.drawString(70, 490, "Sample line item 2             4        7.000       28.000")
            c.drawString(70, 420, "TOTAL (OMR)  40.500")
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(60, 60, f"SAMPLE - page {p + 1} of {pages}")
        c.showPage()
    c.save()
    return buf.getvalue()


class Clock:
    def __init__(self, start: datetime):
        self.t = start

    def __call__(self) -> datetime:
        return self.t

    def advance(self, **kw) -> None:
        self.t += timedelta(**kw)


def seed_world(ctx: Ctx, password: str = DEMO_PASSWORD, must_change: bool = False) -> dict[str, auth.User]:
    """Divisions, default workflows and the demo users."""
    seed_default_workflows(ctx)
    ids: dict[str, int] = {}
    for uname, full, div, roles, mgr in DEMO_USERS:
        if auth.get_user_by_name(ctx, uname):
            ids[uname] = auth.get_user_by_name(ctx, uname).id
            continue
        ids[uname] = auth.create_user(ctx, None, uname, full, div, roles, password,
                                      manager_id=ids.get(mgr) if mgr else None, must_change=must_change)
    return {u: auth.get_user(ctx, i) for u, i in ids.items()}


def do_step(ctx: Ctx, user: auth.User, doc_id: int, **form) -> None:
    """Tick every item of the current step and complete it (what a user does on screen)."""
    doc = engine.get_doc(ctx, doc_id)
    step = engine.current_step(ctx, doc)
    if step["kind"] == "stores":                      # what Stores does on screen: attach the scan, key the amount
        if not engine.has_grn(ctx, doc_id):
            documents.attach(ctx, user, doc_id, "grn", "grn.pdf", make_pdf("GOODS RECEIPT NOTE", ["GRN"], total=doc["amount"]))
        form.setdefault("grn_amount", doc["amount"] or "0.000")
    engine.act(ctx, user, doc_id, set(engine.full_checklist(ctx, doc, step)), form)


def _reg(ctx, dc, **kw):
    kw.setdefault("file_name", "scan.pdf")
    kw.setdefault("file_bytes", make_pdf(f"{kw.get('doc_type', 'invoice').upper()} {kw.get('invoice_number', '')}",
                                         [f"Supplier: {kw['supplier']}", f"PO: {kw.get('po_number', '')}"],
                                         total=kw.get("amount")))
    kw.setdefault("checks_ok", __import__("docflow.constants", fromlist=["x"]).ARRIVAL_CHECKS[kw["doc_type"]])
    return documents.register(ctx, dc, **kw)


def build_demo_documents(cfg, users: dict[str, auth.User]) -> None:
    """Documents at many different stages. Time is moved forward from 14 days ago to now so that
    the ageing report and notifications have something real to show."""
    clock = Clock(utcnow() - timedelta(days=14))
    ctx = Ctx(cfg, now_fn=clock)
    u = users
    grn = [("grn", "grn.pdf", make_pdf("GOODS RECEIPT NOTE", ["GRN 7781"]))]

    # 1. Fully paid invoice (GRN already held, so stores are skipped)
    d1 = _reg(ctx, u["dc1"], doc_type="invoice", supplier="Gulf Cement LLC", invoice_number="GC-1001",
              po_number="PO-4501", division="civil", doc_date=(clock().date() - timedelta(days=2)).isoformat(),
              amount="1250.500", extra_files=grn)
    clock.advance(hours=3); do_step(ctx, u["dc1"], d1)
    clock.advance(hours=20); do_step(ctx, u["civil_mgr"], d1)          # over 1000: division manager
    clock.advance(hours=20); do_step(ctx, u["accounts1"], d1, payment_route="pending_payment", booking_ref="AP-90112")
    clock.advance(days=2); engine.mark_paid(ctx, u["accounts2"], d1, "PV-20331", clock().date().isoformat())

    # 2. Invoice rejected by the division (amount dispute), supplier credit note arrives and rides with it
    clock.advance(hours=2)
    d2 = _reg(ctx, u["dc1"], doc_type="invoice", supplier="Oman Pipes Trading", invoice_number="OP-552",
              po_number="PO-4522", division="civil", doc_date=clock().date().isoformat(), amount="3400.000",
              extra_files=grn)
    clock.advance(hours=3); do_step(ctx, u["dc1"], d2)
    clock.advance(hours=24); engine.reject(ctx, u["civil_mgr"], d2, "Amount dispute",
                                           "Quantity delivered is 80 m but invoice bills 100 m of pipe.")
    clock.advance(hours=4); engine.report_dispute(ctx, u["dc1"], d2, "Emailed supplier on dispute of 20 m of pipe; "
                                                  "asked for credit note.")
    clock.advance(days=3)
    _reg(ctx, u["dc2"], doc_type="credit_note", supplier="Oman Pipes Trading", invoice_number="OP-CN-31",
         parent_serial=engine.get_doc(ctx, d2)["serial"], amount="680.000")
    clock.advance(hours=3); engine.resubmit(ctx, u["dc1"], d2, "Credit note OP-CN-31 received for 20 m")

    # 3. Invoice waiting at stores for 5+ days (overdue)
    d3 = _reg(ctx, u["dc2"], doc_type="invoice", supplier="Al Noor Electrical Supplies", invoice_number="ANE-7710",
              po_number="PO-4533", division="electrical", doc_date=clock().date().isoformat(), amount="860.250")

    # 4. Invoice at division queue (mechanical)
    clock.advance(days=2)
    d4 = _reg(ctx, u["dc1"], doc_type="invoice", supplier="Sohar Aluminium", invoice_number="SA-2210",
              po_number="PO-4540", division="mechanical", doc_date=clock().date().isoformat(), amount="5120.000",
              extra_files=grn)
    clock.advance(hours=2); do_step(ctx, u["dc1"], d4)

    # 5. Invoice booked, pending PDC
    d5 = _reg(ctx, u["dc2"], doc_type="invoice", supplier="Muscat Steel Co", invoice_number="MS-88",
              po_number="PO-4544", division="SIP", doc_date=clock().date().isoformat(), amount="9800.000",
              extra_files=grn)
    clock.advance(hours=2); do_step(ctx, u["dc2"], d5)
    clock.advance(hours=3); do_step(ctx, u["sip_mgr"], d5)
    clock.advance(hours=3); do_step(ctx, u["accounts1"], d5, payment_route="pending_pdc", booking_ref="AP-90140")

    # 6. Internal payment request, direct route, awaiting payment (recent items from here on)
    clock.advance(days=4, hours=5)
    _reg(ctx, u["dc1"], doc_type="payment_request", supplier="Admin Office: staff transport advance",
         invoice_number="REQ-2026-114", division="admin", doc_date=clock().date().isoformat(), amount="450.000")

    # 6b. Small invoice (up to 500): certified by DC and Stores only, goes straight to Accounts
    d6 = _reg(ctx, u["dc2"], doc_type="invoice", supplier="Ruwi Stationery", invoice_number="RS-415",
              po_number="PO-4551", division="civil", doc_date=clock().date().isoformat(), amount="320.000",
              extra_files=grn)
    clock.advance(hours=2); do_step(ctx, u["dc2"], d6)

    # 7. Purchase order filed
    _reg(ctx, u["dc1"], doc_type="purchase_order", supplier="Muscat Steel Co", po_number="PO-4544",
         invoice_number="PO-4544", doc_date=clock().date().isoformat())

    # 8. Memo with manager and GM approval, at the division manager
    wf = [w for w in __import__("docflow.workflow", fromlist=["x"]).list_workflows(ctx)
          if w["name"].startswith("Internal request: manager")][0]
    _reg(ctx, u["dc2"], doc_type="memo", supplier="Civil division: site cabin rental", invoice_number="MEMO-77",
         division="civil", doc_date=clock().date().isoformat(), workflow_id=wf["id"])

    # an old, completed document (2014) so the retention screen has something to show
    clock.t = datetime(2014, 3, 3, 9, 0, tzinfo=timezone.utc)
    old = _reg(ctx, u["dc1"], doc_type="payment_request", supplier="Legacy Supplier LLC", invoice_number="OLD-1",
               division="admin", doc_date="2014-03-01")
    clock.advance(hours=2); engine.mark_paid(ctx, u["accounts1"], old, "PV-0001", "2014-03-05")
    clock.t = datetime.now(timezone.utc).replace(microsecond=0)
    # a few sample scans waiting in the scan folder
    for i, (name, sup) in enumerate([("scan_0001.pdf", "Falcon Tools LLC"), ("scan_0002.pdf", "Gulf Cement LLC"),
                                     ("scan_0003.pdf", "Hamdan Hardware")], 1):
        p = cfg.scan_folder / name
        if not p.exists():
            p.write_bytes(make_pdf(f"INVOICE {sup}", [f"Supplier: {sup}", f"Scan {i}"]))
    # overdue notifications for what has waited too long
    from .reports import run_overdue_notifications
    run_overdue_notifications(Ctx(cfg))


def create_demo(cfg) -> dict[str, auth.User]:
    init_db(cfg)
    ctx = Ctx(cfg)
    users = seed_world(ctx)
    build_demo_documents(cfg, users)
    return users


def is_demo_database(ctx: Ctx) -> bool:
    return bool(ctx.q1("SELECT 1 FROM users WHERE username='civil_coord'"))


def topup_demo_users(ctx: Ctx) -> int:
    """Add any sample user that is missing (used after an upgrade); existing users are never touched."""
    n = 0
    for uname, full, div, roles, mgr in DEMO_USERS:
        if auth.get_user_by_name(ctx, uname):
            continue
        m = auth.get_user_by_name(ctx, mgr) if mgr else None
        auth.create_user(ctx, None, uname, full, div, roles, DEMO_PASSWORD,
                         manager_id=m.id if m else None, must_change=False)
        n += 1
    return n
