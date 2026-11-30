import pytest
from conftest import make_world, reg
from docflow import engine
from docflow.db import DMSError


def test_site_transfer_note_tick_is_optional_at_stores(tmp_path):
    w = make_world(tmp_path / "h")
    d = reg(w, division="civil")
    doc = engine.get_doc(w.ctx, d)
    step = engine.current_step(w.ctx, doc)
    items = engine.full_checklist(w.ctx, doc, step)
    grn_only = {i for i in items if not engine.is_optional(i)}
    assert len(grn_only) == 1 and len(items) == 2
    from docflow import demo, documents
    documents.attach(w.ctx, w.u["stores1"], d, "grn", "g.pdf", demo.make_pdf("GRN"))
    fm = {"grn_number": "G1", "grn_amount": "1.000"}
    with pytest.raises(DMSError):                                   # the required tick still cannot be skipped
        engine.act(w.ctx, w.u["stores1"], d, set(), fm)
    engine.act(w.ctx, w.u["stores1"], d, grn_only, fm)
    labels = [r["label"] for r in w.ctx.q("SELECT label FROM ticks WHERE document_id=?", (d,))]
    assert labels == ["GRN found and linked to this invoice"]       # only what was really ticked is stamped
    log = w.ctx.q1("SELECT detail FROM audit_log WHERE action='step_completed' ORDER BY id DESC LIMIT 1")["detail"]
    assert "Site transfer note attached (if any)" in log and "optional_not_ticked" in log
    assert engine.get_doc(w.ctx, d)["state"] == "in_workflow"


def test_optional_markers():
    assert engine.is_optional("?Anything") and engine.is_optional("Note (optional)") and engine.is_optional("X (if any)")
    assert not engine.is_optional("GRN found") and engine.clean_label("?Anything") == "Anything"
