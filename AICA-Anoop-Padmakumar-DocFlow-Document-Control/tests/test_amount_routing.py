"""Patch 8: amount-based approval tiers (configurable per workflow step)."""
import pytest
from conftest import make_world, reg
from docflow import engine, workflow
from docflow.db import DMSError, PermissionDenied
from docflow.demo import do_step


def _key(w, d):
    return engine.open_visit(w.ctx, engine.get_doc(w.ctx, d))["step_key"]


def _run_to_after_dc(w, amount):
    d = reg(w, division="civil", amount=amount, grn=True)
    do_step(w.ctx, w.u["dc1"], d)
    return d


@pytest.mark.parametrize("amount,expected", [
    ("320.000", "accounts"), ("500.000", "accounts"),            # up to 500 inclusive: DC + Stores only
    ("500.001", "division"), ("750.000", "division"), ("1000.000", "division"),
    ("1000.001", "division_mgr"), ("9800.000", "division_mgr"),
])
def test_tier_routing(tmp_path, amount, expected):
    w = make_world(tmp_path / "h")
    d = _run_to_after_dc(w, amount)
    assert _key(w, d) == expected


def test_coordinator_cannot_act_on_manager_tier_(tmp_path):
    w = make_world(tmp_path / "h")
    big = _run_to_after_dc(w, "2500.000")
    with pytest.raises(PermissionDenied):
        do_step(w.ctx, w.u["civil_coord"], big)
    do_step(w.ctx, w.u["civil_mgr"], big)
    assert _key(w, big) == "accounts"
    mid = _run_to_after_dc(w, "800.000")
    do_step(w.ctx, w.u["civil_coord"], mid)
    assert _key(w, mid) == "accounts"


def test_unknown_amount_takes_strictest_route():
    wf = workflow.DEFAULT_WORKFLOWS
    steps = next(x for x in wf if x[0].startswith("Supplier invoice"))[2]
    by = {s["key"]: s for s in steps}
    assert not workflow.step_applies_amount(by["division"], None)
    assert workflow.step_applies_amount(by["division_mgr"], None)


def test_limits_are_configurable_and_in_flight_docs_keep_version(tmp_path):
    w = make_world(tmp_path / "h")
    wfs = next(x for x in workflow.list_workflows(w.ctx) if x["name"].startswith("Supplier invoice"))
    old = reg(w, division="civil", amount="700.000", grn=True)
    steps = [dict(s) for s in wfs["steps"]]
    for s in steps:
        if s["key"] == "division":
            s["amount_from"], s["amount_to"] = "1000", "5000"       # coordinator band moved up
        if s["key"] == "division_mgr":
            s["amount_from"], s["amount_to"] = "5000", ""
    workflow.save_workflow(w.ctx, w.u["fin_head"], wfs["id"], wfs["name"], wfs["doc_types"], steps, "raised limits")
    new = reg(w, division="civil", amount="700.000", grn=True)
    do_step(w.ctx, w.u["dc1"], old); do_step(w.ctx, w.u["dc1"], new)
    assert _key(w, old) == "division"           # old version: 500-1000 band
    assert _key(w, new) == "accounts"            # new version: 700 is below the new coordinator band


def test_invalid_limits_are_refused(tmp_path):
    w = make_world(tmp_path / "h")
    wfs = next(x for x in workflow.list_workflows(w.ctx) if x["name"].startswith("Supplier invoice"))
    steps = [dict(s) for s in wfs["steps"]]
    for s in steps:
        if s["key"] == "division":
            s["amount_from"], s["amount_to"] = "1000", "500"
    with pytest.raises(DMSError):
        workflow.save_workflow(w.ctx, w.u["fin_head"], wfs["id"], wfs["name"], wfs["doc_types"], steps, "bad")


def test_amount_bands_preview():
    steps = next(x for x in workflow.DEFAULT_WORKFLOWS if x[0].startswith("Supplier invoice"))[2]
    bands = workflow.amount_bands(steps)
    assert len(bands) == 3
