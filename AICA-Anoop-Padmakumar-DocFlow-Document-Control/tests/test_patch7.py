"""Patch 7: routing and assignment of rejected documents, My work/History, Procurement visibility."""
import pytest
from conftest import make_world, reg
from docflow import engine, reports, workflow
from docflow.db import DMSError, PermissionDenied
from docflow.demo import do_step


def _at_dc_verify(w, amount="100.000"):
    d = reg(w, division="civil", amount=amount)
    do_step(w.ctx, w.u["stores1"], d, grn_number="G1", grn_amount=amount)
    return d


def _mine(w, who):
    return {q["doc"]["id"] for q in reports.my_queue(w.ctx, w.u[who])}


def test_dc_rejects_to_procurement_and_it_leaves_dc_work(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w)
    assert d in _mine(w, "dc2")
    engine.reject(w.ctx, w.u["dc2"], d, "Other", "Quantity not as per PO", route="procurement")
    assert d not in _mine(w, "dc2") and d not in _mine(w, "dc1")        # DC is not responsible: it left DC
    assert d in _mine(w, "procure1")
    v = engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))
    assert v["role"] == "procurement" and "Procurement" in v["step_name"]
    with pytest.raises(PermissionDenied):
        engine.resubmit(w.ctx, w.u["dc1"], d, "x")                       # not DC's to resolve any more
    engine.report_dispute(w.ctx, w.u["procure1"], d, "Supplier emailed")
    engine.resubmit(w.ctx, w.u["procure1"], d, "Supplier agreed")
    assert engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"] == "dc_verify"


def test_assignment_to_named_person_and_dc_override(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w)
    engine.reject(w.ctx, w.u["dc2"], d, "Other", "Check the rates", route="document_control", assignee=w.u["dc1"].id)
    assert d in _mine(w, "dc1") and d not in _mine(w, "dc2")
    with pytest.raises(DMSError):
        engine.reject(w.ctx, w.u["dc1"], d, "Other", "again", route="procurement")   # not at a step any more
    engine.reassign_rejected(w.ctx, w.u["dc1"], d, "accounts", None, "Please check the ledger")
    assert d in _mine(w, "accounts1") and d not in _mine(w, "dc1")
    with pytest.raises(DMSError, match="not in"):
        engine.reassign_rejected(w.ctx, w.u["dc1"], d, "procurement", w.u["stores1"].id)


def test_rejecter_who_is_sole_holder_still_sees_it(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w)
    engine.reject(w.ctx, w.u["dc2"], d, "Other", "Mine to fix", route="document_control")
    assert d not in _mine(w, "dc2") and d in _mine(w, "dc1")             # colleague holds it
    # deactivate dc1: dc2 is now the only controller and must not lose sight of it
    w.ctx.x("UPDATE users SET active=0 WHERE id=?", (w.u["dc1"].id,))
    assert d in _mine(w, "dc2")


def test_history_lists_what_i_did_and_procurement_sees_all(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w)
    engine.act(w.ctx, w.u["dc2"], d, set(engine.full_checklist(w.ctx, engine.get_doc(w.ctx, d), engine.current_step(w.ctx, engine.get_doc(w.ctx, d)))), {})
    ids = {h["doc"]["id"] for h in reports.history(w.ctx, w.u["dc2"], 30)}
    assert d in ids and d not in _mine(w, "dc2")
    assert d not in {h["doc"]["id"] for h in reports.history(w.ctx, w.u["procure1"], 30)}
    # Procurement now sees all unpaid / search results, stores and civil do not
    allp = len(reports.search(w.ctx, w.u["procure1"], status="unpaid"))
    assert allp == len(reports.search(w.ctx, w.u["accounts1"], status="unpaid")) >= 1
    assert len(reports.search(w.ctx, w.u["stores1"], status="unpaid")) <= allp
    reg(w, division="admin", amount="5.000")
    assert len(reports.search(w.ctx, w.u["procure1"], status="unpaid")) == allp + 1
    assert all(h for h in [reports.board(w.ctx, w.u["procure1"])])


def test_procurement_has_no_new_action_rights(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w)
    with pytest.raises(PermissionDenied):
        engine.act(w.ctx, w.u["procure1"], d, set(), {})
    with pytest.raises(PermissionDenied):
        engine.reject(w.ctx, w.u["procure1"], d, "Other", "no right here")
