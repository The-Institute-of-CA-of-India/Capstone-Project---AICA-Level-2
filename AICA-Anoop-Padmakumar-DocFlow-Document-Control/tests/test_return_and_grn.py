"""Patch 6: return to earlier processors, reject at DC verify, GRN scan + amount enforcement."""
import pytest
from conftest import make_world, reg
from docflow import demo, documents, engine
from docflow.db import DMSError
from docflow.demo import do_step


def _at_dc_verify(w, amount="750.000", grn_amount="750.000"):
    d = reg(w, division="civil", amount=amount)
    do_step(w.ctx, w.u["stores1"], d, grn_number="G1", grn_amount=grn_amount)
    assert engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"] == "dc_verify"
    return d


def _ticks(w, d):
    doc = engine.get_doc(w.ctx, d)
    return set(engine.full_checklist(w.ctx, doc, engine.current_step(w.ctx, doc)))


def test_stores_cannot_complete_without_scan_even_if_ticked(tmp_path):
    w = make_world(tmp_path / "h")
    d = reg(w, division="civil", amount="50.000")
    with pytest.raises(DMSError, match="No GRN scan"):
        engine.act(w.ctx, w.u["stores1"], d, _ticks(w, d), {"grn_number": "G1", "grn_amount": "50.000"})
    assert engine.get_doc(w.ctx, d)["state"] == "in_workflow" and engine.current_step(w.ctx, engine.get_doc(w.ctx, d))["key"] == "stores"
    documents.attach(w.ctx, w.u["stores1"], d, "grn_do", "both.pdf", demo.make_pdf("GRN+DO"))
    with pytest.raises(DMSError, match="GRN total amount"):
        engine.act(w.ctx, w.u["stores1"], d, _ticks(w, d), {"grn_number": "G1"})
    engine.act(w.ctx, w.u["stores1"], d, _ticks(w, d), {"grn_number": "G1", "grn_amount": "50"})
    assert engine.get_doc(w.ctx, d)["grn_amount"] == "50.000"


def test_amount_mismatch_blocks_dc_unless_reason_or_return(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w, "750.000", "700.000")
    assert engine.grn_variance(engine.get_doc(w.ctx, d)) == 50
    with pytest.raises(DMSError, match="differs"):
        engine.act(w.ctx, w.u["dc2"], d, _ticks(w, d), {})
    engine.act(w.ctx, w.u["dc2"], d, _ticks(w, d), {"variance_note": "Short supply, credit note to follow"})
    log = w.ctx.q1("SELECT detail FROM audit_log WHERE action='step_completed' ORDER BY id DESC LIMIT 1")["detail"]
    assert "variance_accepted_because" in log


def test_return_to_stores_then_flows_forward_again(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w, "750.000", "700.000")
    with pytest.raises(DMSError, match="reason"):
        engine.send_back(w.ctx, w.u["dc2"], d, "step:0", "x")
    targets = {t["value"] for t in engine.return_targets(w.ctx, engine.get_doc(w.ctx, d))}
    assert targets == {"step:0", "document_control"}
    engine.send_back(w.ctx, w.u["dc2"], d, "step:0", "GRN amount is 700.000 but invoice says 750.000")
    doc = engine.get_doc(w.ctx, d)
    v = engine.open_visit(w.ctx, doc)
    assert v["step_key"] == "stores" and "GRN amount" in v["return_note"]
    assert w.ctx.q1("SELECT 1 FROM notifications WHERE kind='returned' AND document_id=?", (d,))
    # stores corrects and completes again (scan already attached); document reaches DC verify again
    do_step(w.ctx, w.u["stores1"], d, grn_number="G1", grn_amount="750.000")
    assert engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"] == "dc_verify"
    engine.act(w.ctx, w.u["dc2"], d, _ticks(w, d), {})
    assert engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"] == "division"


def test_return_to_document_control_then_resubmit(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w)
    engine.send_back(w.ctx, w.u["dc2"], d, "document_control", "Invoice number was keyed wrongly")
    doc = engine.get_doc(w.ctx, d)
    assert doc["state"] == "rejected"
    with pytest.raises(Exception):
        engine.resubmit(w.ctx, w.u["stores1"], d, "no")           # only document control can
    documents.correct_fields(w.ctx, w.u["dc1"], d, {"invoice_number": "INV-FIXED"})
    engine.resubmit(w.ctx, w.u["dc1"], d, "Corrected")
    assert engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"] == "dc_verify"


def test_reject_available_at_dc_verify_and_return_from_every_later_step(tmp_path):
    w = make_world(tmp_path / "h")
    d = _at_dc_verify(w)
    engine.reject(w.ctx, w.u["dc2"], d, "Other", "Invoice is a duplicate of last month", route="document_control")
    assert engine.get_doc(w.ctx, d)["state"] == "rejected"
    engine.resubmit(w.ctx, w.u["dc1"], d, "Checked with supplier")
    engine.act(w.ctx, w.u["dc2"], d, _ticks(w, d), {})
    # division approver returns to Stores / DC; accounts returns to the division
    doc = engine.get_doc(w.ctx, d)
    assert {t["value"] for t in engine.return_targets(w.ctx, doc)} == {"step:0", "step:1", "document_control"}
    engine.send_back(w.ctx, w.u["civil_coord"], d, "step:1", "Re-verify the PO number")
    assert engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"] == "dc_verify"
    engine.act(w.ctx, w.u["dc2"], d, _ticks(w, d), {})
    do_step(w.ctx, w.u["civil_coord"], d)
    engine.send_back(w.ctx, w.u["accounts1"], d, "step:2", "Division please recheck quantities")
    assert engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"] == "division"
    # a user outside the queue cannot return it
    with pytest.raises(Exception):
        engine.send_back(w.ctx, w.u["stores1"], d, "step:0", "should not work")


def test_old_in_flight_data_upgrades_and_banner_data(tmp_path):
    w = make_world(tmp_path / "h")
    d = reg(w, division="civil", amount="10.000", grn=True)         # DC already holds the GRN: stores skipped
    assert engine.current_step(w.ctx, engine.get_doc(w.ctx, d))["key"] == "dc_verify"
    assert engine.grn_variance(engine.get_doc(w.ctx, d)) is None    # no GRN amount known: no false alarm
    engine.act(w.ctx, w.u["dc1"], d, _ticks(w, d), {})
