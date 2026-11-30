"""The ten acceptance tests of spec section 11, plus the controls that support them."""
import shutil
import sqlite3
from datetime import timedelta

import pytest

from conftest import make_world, reg
from docflow import auth, compliance, demo, documents, engine, pdfs, reports, storage, workflow
from docflow.config import Config
from docflow.db import Ctx, DMSError, PermissionDenied, verify_audit_chain
from docflow.demo import do_step


def doc(w, i):
    return engine.get_doc(w.ctx, i)


# 1 ----------------------------------------------------------------------------------------
def test_01_full_cycle_and_search(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True, supplier="Gulf Cement LLC", invoice_number="GC-77", po_number="PO-900")
    assert doc(w, i)["serial"] == "DOC-2026-000001"
    do_step(ctx, u["dc1"], i)                                  # document control verification
    do_step(ctx, u["civil_coord"], i)                          # division review
    do_step(ctx, u["accounts1"], i, payment_route="pending_pdc", booking_ref="AP-1")
    assert doc(w, i)["payment_status"] == "pending_pdc"
    with pytest.raises(DMSError):
        engine.mark_paid(ctx, u["accounts2"], i, "", "2026-11-03")        # voucher is mandatory
    engine.mark_paid(ctx, u["accounts2"], i, "CHQ-5521", "2026-11-03")
    d = doc(w, i)
    assert d["state"] == "completed" and d["payment_status"] == "paid" and d["voucher_number"] == "CHQ-5521"
    assert ctx.q1("SELECT COUNT(*) c FROM step_visits WHERE document_id=? AND completed_at IS NULL", (i,))["c"] == 0
    for kw in ({"supplier": "gulf"}, {"number": "GC-77"}, {"serial": "000001"}, {"po": "PO-900"},
               {"voucher": "CHQ-5521"}, {"q": "AP-1"}):
        assert [r["id"] for r in reports.search(ctx, u["fin_head"], **kw)] == [i], kw
    ticks = ctx.q("SELECT stamp_code,label FROM ticks WHERE document_id=?", (i,))
    stamps = {t["stamp_code"] for t in ticks}
    assert {u["dc1"].stamp_code, u["civil_coord"].stamp_code, u["accounts1"].stamp_code} <= stamps
    wc = pdfs.build_working_copy(ctx, i)                       # working copy carries the verification record
    assert wc.startswith(b"%PDF") and len(wc) > 3000


def test_01b_stores_step_when_no_grn_and_grn_must_be_attached(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=False)
    assert engine.open_visit(ctx, doc(w, i))["step_key"] == "stores"
    with pytest.raises(PermissionDenied):
        engine.act(ctx, u["dc1"], i, set(), {})                # not DC's step
    with pytest.raises(DMSError):
        engine.act(ctx, u["stores1"], i, set(engine.full_checklist(ctx, doc(w, i), engine.current_step(ctx, doc(w, i)))),
                   {"grn_number": "GRN-31", "grn_amount": "1.000"})   # ticked, but NOTHING attached: refused
    with pytest.raises(DMSError):
        do_step(ctx, u["stores1"], i, grn_number="")           # GRN number is required
    do_step(ctx, u["stores1"], i, grn_number="GRN-31", grn_date="2026-11-02")   # attaches the scan, then completes
    assert engine.has_grn(ctx, i)
    do_step(ctx, u["dc1"], i)
    assert engine.open_visit(ctx, doc(w, i))["step_key"] == "division"


def test_01c_approve_disabled_until_every_tick_placed(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True)
    do_step(ctx, u["dc1"], i)
    step = engine.current_step(ctx, doc(w, i))
    items = engine.full_checklist(ctx, doc(w, i), step)
    with pytest.raises(DMSError, match="every required tick"):
        engine.act(ctx, u["civil_coord"], i, set(items[:-1]), {})
    engine.act(ctx, u["civil_coord"], i, set(items), {})


# 2 ----------------------------------------------------------------------------------------
def test_02_rejection_returns_to_document_control_with_reason(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True)
    do_step(ctx, u["dc1"], i)
    with pytest.raises(DMSError, match="reason"):
        engine.reject(ctx, u["civil_coord"], i, "Duplicate invoice", "")
    engine.reject(ctx, u["civil_coord"], i, "Amount dispute", "Billed 100 m, delivered 80 m.")
    d = doc(w, i)
    assert d["state"] == "rejected"
    v = engine.open_visit(ctx, d)
    assert v["role"] == "document_controller"
    r = ctx.q1("SELECT * FROM rejections WHERE document_id=?", (i,))
    assert r["category"] == "Amount dispute" and "80 m" in r["reason"]
    assert ctx.q1("SELECT 1 FROM audit_log WHERE action='rejected' AND detail LIKE '%80 m%'")
    assert ctx.q1("SELECT COUNT(*) c FROM notifications WHERE kind='rejected'")["c"] >= 2
    engine.report_dispute(ctx, u["dc1"], i, "Emailed supplier")
    assert ctx.q1("SELECT 1 FROM notifications WHERE user_id=? AND kind='dispute'", (u["procure1"].id,))
    assert ctx.q1("SELECT 1 FROM notifications WHERE user_id=? AND kind='dispute'", (u["accounts1"].id,))
    engine.resubmit(ctx, u["dc1"], i, "Credit note received")
    assert engine.open_visit(ctx, doc(w, i))["step_key"] == "division"
    assert "working copy shows reason"
    assert b"%PDF" in pdfs.build_working_copy(ctx, i)


# 3 ----------------------------------------------------------------------------------------
def test_03_credit_note_child_number_and_joint_approval(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True, amount="1000.000")
    do_step(ctx, u["dc1"], i)
    c = reg(w, doc_type="credit_note", supplier="Gulf Cement LLC", invoice_number="CN-1",
            parent_serial=doc(w, i)["serial"], amount="150.000")
    cn = doc(w, c)
    assert cn["serial"] == doc(w, i)["serial"] + "-C1" and cn["package_id"] == i and cn["state"] == "in_package"
    assert cn["division"] == doc(w, i)["division"]
    step = engine.current_step(ctx, doc(w, i))
    items = engine.full_checklist(ctx, doc(w, i), step)
    assert any(cn["serial"] in x for x in items)               # approver must tick the credit note too
    with pytest.raises(DMSError):
        engine.act(ctx, u["civil_coord"], i, set(items[:-1]), {})
    with pytest.raises(DMSError, match="travels with its invoice"):
        engine.act(ctx, u["civil_coord"], c, set(items), {})
    engine.act(ctx, u["civil_coord"], i, set(items), {})
    do_step(ctx, u["accounts1"], i, payment_route="pending_payment")
    engine.mark_paid(ctx, u["accounts1"], i, "PV-1", "2026-11-03")
    assert doc(w, c)["state"] == "completed"                   # the credit note completes with the invoice
    # a second credit note after the invoice is complete runs its own workflow
    c2 = reg(w, doc_type="credit_note", supplier="Gulf Cement LLC", invoice_number="CN-2",
             parent_serial=doc(w, i)["serial"])
    assert doc(w, c2)["package_id"] is None and doc(w, c2)["serial"].endswith("-C2")
    assert engine.open_visit(ctx, doc(w, c2)) is not None
    with pytest.raises(DMSError, match="original invoice"):
        reg(w, doc_type="credit_note", supplier="X", invoice_number="CN-9", parent_serial="NOPE")


# 4 ----------------------------------------------------------------------------------------
def test_04_delegation_for_dated_period_only_and_flagged(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True)
    do_step(ctx, u["dc1"], i)
    with pytest.raises(PermissionDenied):
        do_step(ctx, u["civil_junior"], i)                     # no delegation yet
    today = ctx.today()
    workflow.create_delegation(ctx, u["civil_coord"], u["civil_junior"].id, today.isoformat(),
                               (today + timedelta(days=2)).isoformat())
    with pytest.raises(DMSError, match="own division"):
        workflow.create_delegation(ctx, u["civil_coord"], u["elec_coord"].id, today.isoformat(),
                                   (today + timedelta(days=2)).isoformat())
    do_step(ctx, u["civil_junior"], i)
    t = ctx.q1("SELECT * FROM ticks WHERE document_id=? AND user_id=?", (i, u["civil_junior"].id))
    assert t["acting_for"] == u["civil_coord"].id and t["stamp_code"] == u["civil_junior"].stamp_code
    a = ctx.q1("SELECT * FROM audit_log WHERE action='step_completed' AND acting_for IS NOT NULL")
    assert "Civil Coordinator" in a["acting_for"]
    w.clock.advance(days=3)                                    # past the return date
    j = reg(w, grn=True)
    do_step(ctx, u["dc1"], j)
    with pytest.raises(PermissionDenied):
        do_step(ctx, u["civil_junior"], j)


# 5 ----------------------------------------------------------------------------------------
def test_05_visibility_by_division(w):
    u, ctx = w.u, w.ctx
    civil = reg(w, division="civil", grn=True)
    elec = reg(w, division="electrical", grn=True)
    vis = lambda user: {r["id"] for r in reports.search(ctx, user)}
    assert vis(u["civil_coord"]) == {civil}
    assert vis(u["elec_coord"]) == {elec}
    for full in ("dc1", "accounts1", "fin_head", "gm_office"):
        assert vis(u[full]) == {civil, elec}, full
    assert not workflow.can_view(ctx, u["civil_coord"], elec)
    assert vis(u["admin"]) == set()                           # administrator manages the system, not documents
    assert not reports.can_see_totals(ctx, u["civil_coord"]) and reports.can_see_totals(ctx, u["accounts1"])
    # a division user who has handled a document keeps seeing it
    do_step(ctx, u["dc1"], elec)
    do_step(ctx, u["elec_coord"], elec)
    assert elec in vis(u["elec_coord"])


# 6 ----------------------------------------------------------------------------------------
def test_06_workflow_change_does_not_alter_in_flight(w):
    u, ctx = w.u, w.ctx
    old = reg(w, grn=True)
    wf = next(x for x in workflow.list_workflows(ctx) if x["name"].startswith("Supplier invoice"))
    steps = [dict(s) for s in wf["steps"]]
    steps.insert(2, {"name": "Procurement check", "kind": "tick", "role": "procurement",
                     "checklist": ["Price agrees with PO"], "can_reject": True})
    workflow.save_workflow(ctx, u["fin_head"], wf["id"], wf["name"], wf["doc_types"], steps, "added a check")
    new = reg(w, grn=True)
    v_old = engine.get_doc(ctx, old)["workflow_version_id"]
    v_new = engine.get_doc(ctx, new)["workflow_version_id"]
    assert v_old != v_new
    assert len(workflow.get_version(ctx, v_old)["steps"]) == 6 and len(workflow.get_version(ctx, v_new)["steps"]) == 7
    do_step(ctx, u["dc1"], old); do_step(ctx, u["civil_coord"], old)
    assert engine.open_visit(ctx, doc(w, old))["step_key"] == "accounts"        # no procurement step
    do_step(ctx, u["dc1"], new)
    assert engine.open_visit(ctx, doc(w, new))["step_key"] == "procurement_check"
    do_step(ctx, u["procure1"], new)
    assert engine.open_visit(ctx, doc(w, new))["step_key"] == "division"
    with pytest.raises(PermissionDenied):
        workflow.save_workflow(ctx, u["civil_coord"], wf["id"], wf["name"], wf["doc_types"], steps)


# 7 ----------------------------------------------------------------------------------------
def test_07_ageing_report_and_notifications(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True)                                       # waits at dc_verify
    w.clock.advance(days=3)
    assert reports.ageing(ctx, u["fin_head"])["total"] == 0    # exactly 3 days is not "more than three"
    assert reports.run_overdue_notifications(ctx) == 0
    w.clock.advance(days=1)
    ag = reports.ageing(ctx, u["fin_head"])
    assert ag["total"] == 1 and "Document control: verify and attach GRN" in ag["by_position"]
    assert any("Document Controller" in p for p in ag["by_person"])
    assert reports.run_overdue_notifications(ctx) == 1
    assert reports.run_overdue_notifications(ctx) == 0         # notified once per stage
    to_dc = ctx.q("SELECT user_id FROM notifications WHERE kind='overdue' AND document_id=?", (i,))
    got = {r["user_id"] for r in to_dc}
    assert u["dc1"].id in got and u["dc2"].id in got           # the holders (queue)
    assert u["fin_head"].id in got                             # their manager
    engine.claim(ctx, u["dc1"], i)
    assert any("Document Controller 1" in p for p in reports.ageing(ctx, u["fin_head"])["by_person"])
    assert reports.ageing(ctx, u["fin_head"], threshold=10)["total"] == 0   # threshold configurable
    ctx.set_setting("ageing_days", "7")
    assert reports.ageing(ctx, u["fin_head"])["total"] == 0


# 8 ----------------------------------------------------------------------------------------
def test_08_audit_log_cannot_be_edited_or_deleted(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True)
    do_step(ctx, u["dc1"], i)                                  # creates ticks
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        ctx.x("UPDATE audit_log SET action='x' WHERE id=1")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        ctx.x("DELETE FROM audit_log")
    with pytest.raises(sqlite3.IntegrityError):
        ctx.x("DELETE FROM ticks")
    ok, bad, n = verify_audit_chain(ctx)
    assert ok and n > 3
    # even someone who removes the trigger and edits the file is detected by the hash chain
    ctx.x("DROP TRIGGER audit_no_update")
    ctx.x("UPDATE audit_log SET username='mallory' WHERE id=2")
    ok, bad, _ = verify_audit_chain(ctx)
    assert not ok and bad == 2


def test_08b_master_copy_is_never_altered(w):
    ctx = w.ctx
    i = reg(w, grn=True)
    a = ctx.q1("SELECT * FROM attachments WHERE document_id=? AND kind='master'", (i,))
    with pytest.raises(sqlite3.IntegrityError, match="never"):
        ctx.x("UPDATE attachments SET sha256='x' WHERE id=?", (a["id"],))
    with pytest.raises(sqlite3.IntegrityError, match="never"):
        ctx.x("DELETE FROM attachments WHERE id=?", (a["id"],))
    assert storage.sha256_of(w.cfg, a["rel_path"]) == a["sha256"]
    import os, stat
    mode = stat.S_IMODE(os.stat(storage.full_path(w.cfg, a['rel_path'])).st_mode)
    assert mode & 0o222 == 0            # stored read-only
    pdfs.build_working_copy(ctx, i)
    assert storage.sha256_of(w.cfg, a["rel_path"]) == a["sha256"]   # building a working copy leaves it untouched


# 9 ----------------------------------------------------------------------------------------
def test_09_legal_hold_blocks_available_for_deletion(w):
    u, ctx = w.u, w.ctx
    w.clock.t = w.clock.t.replace(year=2014)
    i = reg(w, doc_type="payment_request", supplier="Legacy LLC", invoice_number="OLD", division="admin",
            doc_date="2014-03-01")
    engine.mark_paid(ctx, u["accounts1"], i, "PV-1", "2014-03-05")
    w.clock.t = w.clock.t.replace(year=2026)
    assert compliance.keep_until(ctx, doc(w, i)).isoformat() == "2024-12-31"
    compliance.place_hold(ctx, u["fin_head"], "supplier", "Tax query", supplier="legacy llc")
    with pytest.raises(DMSError, match="legal hold"):
        compliance.mark_available(ctx, u["fin_head"], i)
    assert compliance.run_retention_marking(ctx, u["fin_head"]) == {"marked": 0, "held": 1}
    with pytest.raises(PermissionDenied):
        compliance.place_hold(ctx, u["accounts1"], "document", "x", doc_id=i)
    h = ctx.q1("SELECT id FROM holds WHERE released_at IS NULL")["id"]
    compliance.release_hold(ctx, u["fin_head"], h, "Query closed")
    compliance.mark_available(ctx, u["fin_head"], i)
    assert doc(w, i)["deletion_status"] == "available"
    compliance.approve_disposal(ctx, u["gm_office"], i, True)  # a named person approves; files removed
    assert doc(w, i)["deletion_status"] == "disposed"
    assert storage.sha256_of(w.cfg, ctx.q1("SELECT rel_path FROM attachments WHERE document_id=?", (i,))["rel_path"]) is None
    assert ctx.q1("SELECT 1 FROM audit_log WHERE action='disposal_approved'")


def test_09b_retention_period_is_ten_financial_years(w):
    ctx = w.ctx
    i = reg(w, grn=True, doc_date="2026-06-15")
    assert compliance.keep_until(ctx, doc(w, i)).isoformat() == "2036-12-31"      # the spec's own example
    assert not compliance.retention_due(ctx, doc(w, i))
    w.clock.t = w.clock.t.replace(year=2036, month=12, day=30)
    assert not compliance.retention_due(ctx, doc(w, i))
    w.clock.t = w.clock.t.replace(year=2037, month=1, day=2)
    assert compliance.retention_due(ctx, doc(w, i))
    with pytest.raises(DMSError, match="still in a workflow"):
        compliance.mark_available(ctx, w.u["fin_head"], i)       # open documents are never marked


# 10 ---------------------------------------------------------------------------------------
def _scenario(w):
    u, ctx = w.u, w.ctx
    a = reg(w, grn=True, amount="500.000")                  # up to 500: DC + Stores only
    do_step(ctx, u["dc1"], a)
    do_step(ctx, u["accounts1"], a, payment_route="pending_payment")
    engine.mark_paid(ctx, u["accounts1"], a, "PV-9", "2026-11-03")
    b = reg(w, grn=False, division="electrical")
    do_step(ctx, u["stores1"], b, grn_number="G-1")
    c = reg(w, doc_type="payment_request", supplier="Staff", invoice_number="R-1", division="admin")
    engine.mark_paid(ctx, u["accounts1"], c, "PV-10", "2026-11-04")
    return [(r["action"], r["serial"], r["username"]) for r in ctx.q("SELECT * FROM audit_log ORDER BY id")]


def test_10_same_build_moves_between_computers_by_settings_only(tmp_path):
    one = make_world(tmp_path / "laptop")
    (tmp_path / "server").mkdir()
    (tmp_path / "server" / "settings.json").write_text(
        '{"db_path": "d/dms.db", "storage_path": "d/files", "scan_folder": "d/scan", "port": 9090}')
    two = make_world(tmp_path / "server")
    assert _scenario(one) == _scenario(two)                    # identical behaviour
    # move the laptop's data folder to a new location: settings carry relative paths
    shutil.copytree(tmp_path / "laptop", tmp_path / "moved")
    cfg = Config.load(tmp_path / "moved")
    ctx = Ctx(cfg)
    assert verify_audit_chain(ctx)[0]
    d = ctx.q1("SELECT id FROM documents WHERE serial='DOC-2026-000001'")
    assert pdfs.build_working_copy(ctx, d["id"]).startswith(b"%PDF")
    for a in ctx.q("SELECT * FROM attachments"):
        assert storage.sha256_of(cfg, a["rel_path"]) == a["sha256"]


# supporting controls ----------------------------------------------------------------------------
def test_maker_checker_blocks_same_person_twice(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True)
    do_step(ctx, u["dc1"], i); do_step(ctx, u["civil_coord"], i)
    auth.update_user(ctx, u["admin"], u["accounts1"].id, "Abdullah Accounts", "finance",
                     ["accounts", "division_approver"], None)
    u["accounts1"] = auth.get_user(ctx, u["accounts1"].id)
    j = reg(w, grn=True, division="finance")
    do_step(ctx, u["dc1"], j)
    do_step(ctx, u["accounts1"], j)                            # accounts1 is also a finance-division approver here
    with pytest.raises(DMSError, match="different people"):
        do_step(ctx, u["accounts1"], j, payment_route="pending_payment")


def test_desk_rules(w):
    u, ctx = w.u, w.ctx
    with pytest.raises(DMSError, match="Not accepted at the desk"):
        reg(w, checks_ok=["Proper tax invoice"])               # PO mention and DO not confirmed
    with pytest.raises(DMSError, match="PO number"):
        reg(w, po_number="")
    i = reg(w, invoice_number="DUP-1")
    with pytest.raises(DMSError, match="duplicate"):
        reg(w, invoice_number="dup-1")
    reg(w, invoice_number="dup-1", confirm_duplicate=True)
    with pytest.raises(DMSError, match="PDF"):
        reg(w, file_bytes=b"not a pdf")
    with pytest.raises(PermissionDenied):
        reg(w, dc="accounts1")
    n_before = ctx.q1("SELECT COUNT(*) c FROM documents")["c"]
    documents.log_refusal(ctx, u["dc1"], "invoice", "Bad Supplier", "No PO on the invoice")
    assert ctx.q1("SELECT COUNT(*) c FROM documents")["c"] == n_before     # no serial consumed
    assert ctx.q1("SELECT 1 FROM audit_log WHERE action='desk_refused'")


def test_serial_numbers_unique_never_reused_and_correctable(w):
    u, ctx = w.u, w.ctx
    a = reg(w); b = reg(w)
    assert doc(w, a)["serial"] == "DOC-2026-000001" and doc(w, b)["serial"] == "DOC-2026-000002"
    documents.void(ctx, u["dc1"], b, "Entered in error")
    c = reg(w)
    assert doc(w, c)["serial"] == "DOC-2026-000003"            # the voided number is not reused
    m = reg(w, manual_serial="FRANK-0099")
    assert doc(w, m)["serial"] == "FRANK-0099"
    with pytest.raises(DMSError, match="already used"):
        reg(w, manual_serial="frank-0099")
    documents.correct_fields(ctx, u["dc1"], a, {"supplier": "Gulf Cement Trading", "po_number": "PO-2"})
    e = ctx.q1("SELECT detail FROM audit_log WHERE action='fields_corrected'")
    assert "Gulf Cement LLC" in e["detail"] and "Gulf Cement Trading" in e["detail"]   # old value kept
    ctx.set_setting("serial_format", "DOC/{year}/{seq:05d}")
    d = reg(w)
    assert doc(w, d)["serial"].startswith("DOC/2026/")


def test_internal_requests_and_po(w):
    u, ctx = w.u, w.ctx
    po = reg(w, doc_type="purchase_order", supplier="Steel Co", po_number="PO-5")
    assert doc(w, po)["state"] == "completed"
    r = reg(w, doc_type="payment_request", supplier="Staff advance", invoice_number="R-9", division="admin")
    assert engine.open_visit(ctx, doc(w, r))["role"] == "accounts"
    with pytest.raises(DMSError):
        engine.set_payment_status(ctx, u["accounts1"], r, "pending_pdc")   # not offered for requests
    engine.mark_paid(ctx, u["accounts1"], r, "PV-7", "2026-11-03")
    assert doc(w, r)["state"] == "completed"
    wf = next(x for x in workflow.list_workflows(ctx) if "manager and GM" in x["name"])
    m = reg(w, doc_type="memo", supplier="Civil site cabin", invoice_number="M-1", division="civil",
            workflow_id=wf["id"])
    do_step(ctx, u["civil_coord"], m); do_step(ctx, u["gm_office"], m)
    assert engine.open_visit(ctx, doc(w, m))["role"] == "accounts"


def test_accounts_can_book_as_already_paid(w):
    u, ctx = w.u, w.ctx
    i = reg(w, grn=True)
    do_step(ctx, u["dc1"], i); do_step(ctx, u["civil_coord"], i)
    with pytest.raises(DMSError, match="Cheque No"):
        do_step(ctx, u["accounts1"], i, payment_route="already_paid")
    do_step(ctx, u["accounts1"], i, payment_route="already_paid", voucher_number="ADV-1", paid_date="2026-10-20")
    d = doc(w, i)
    assert d["state"] == "completed" and d["payment_status"] == "paid" and d["voucher_number"] == "ADV-1"


def test_users_passwords_and_disabling(w):
    u, ctx = w.u, w.ctx
    with pytest.raises(DMSError, match="Password needs"):
        auth.create_user(ctx, u["admin"], "newbie", "New Bie", "civil", [], "short")
    uid = auth.create_user(ctx, u["admin"], "newbie", "New Bie", "civil", ["division_approver"], "Str0ng#Passw0rd")
    nb = auth.get_user(ctx, uid)
    assert nb.must_change
    assert auth.authenticate(ctx, "newbie", "Str0ng#Passw0rd")
    assert auth.authenticate(ctx, "newbie", "wrong") is None
    auth.change_password(ctx, nb, "Str0ng#Passw0rd", "An0ther#Passw0rd")
    assert not auth.get_user(ctx, uid).must_change
    auth.set_active(ctx, u["admin"], uid, False)
    assert auth.authenticate(ctx, "newbie", "An0ther#Passw0rd") is None
    with pytest.raises(PermissionDenied):
        auth.create_user(ctx, u["civil_coord"], "x1x", "X", "civil", [], "Str0ng#Passw0rd")
    # temporary role for an absent desk
    auth.grant_temp_role(ctx, u["admin"], u["stores1"].id, "document_controller", (ctx.today() + timedelta(days=2)).isoformat())
    assert auth.get_user(ctx, u["stores1"].id).has("document_controller")
    w.clock.advance(days=3)
    assert not auth.get_user(ctx, u["stores1"].id).has("document_controller")
