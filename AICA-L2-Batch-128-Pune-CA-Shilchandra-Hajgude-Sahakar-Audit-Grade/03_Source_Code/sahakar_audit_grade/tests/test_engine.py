"""Engine tests. Run: python -m pytest tests -q"""
import json, os, sys, copy
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine.scoring import (load_framework, parameter_index, propose_computed, merge_proposals, component_scores, set_decision, pick_band,
                            accept_proposal, RationaleRequired, iter_parameters)
from engine.ratios import compute_metrics, Metric
from engine.composite import composite_rating
from engine.checks import run_checks
from engine.inputs import validate, empty_inputs, zero_confirmations
from engine.regulatory import applicable_mrl, suggest_tier, pca_indicators
from engine.session_store import new_session, log_event, verify_chain, approve, is_locked, reopen, record_approval
from engine.readiness import readiness
from engine import ai_assist, stress

FW = load_framework(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json"))
PIDX = parameter_index(FW)
MET = {"mrl_pct": Metric("mrl_pct", "MRL", 9.0)}

def demo_inputs():
    with open(os.path.join(ROOT, "demo", "demo_bank_inputs.json"), encoding="utf-8") as f:
        return json.load(f)["inputs"]

# ------------------------------------------------------------------ framework
def test_framework_integrity():
    assert abs(sum(c["weight"] for c in FW["components"]) - 1.0) < 1e-9
    for c in FW["components"]:
        assert abs(sum(p["max"] for g in c["groups"] for p in g["parameters"]) - 100) < 1e-9, c["name"]
    ids = [p["id"] for c in FW["components"] for g in c["groups"] for p in g["parameters"]]
    assert len(ids) == len(set(ids)) == 136
    for p in PIDX.values():
        assert p["tier"] in ("computed", "evidence", "judgement")
        if p["kind"] == "choice":
            assert max(o["marks"] for o in p["options"]) == p["max"]
        if p["kind"] == "band":
            assert max(max(b["marks"]) for b in p["bands"]) == p["max"], p["id"]
            for b in p["bands"]:
                assert "min_incl" in b and "max_incl" in b, p["id"]

def test_bands_cover_the_line_without_gaps_or_overlaps():
    """For every computed parameter, every candidate value falls in exactly one band."""
    import itertools
    for p in PIDX.values():
        if p["kind"] != "band":
            continue
        edges = []
        for b in p["bands"]:
            for e in (b.get("min"), b.get("max")):
                if isinstance(e, (int, float)):
                    edges.append(float(e))
        probes = set()
        for e in edges:
            probes.update([e - 1e-6, e, e + 1e-6])
        probes.update([-5.0, 0.0, 0.5, 1.0, 7.0, 50.0, 99.0, 100.0, 250.0])
        for v in probes:
            hits = 0
            from engine.scoring import _in_band, _resolve_bound
            for b in p["bands"]:
                lo, hi = _resolve_bound(b.get("min"), MET), _resolve_bound(b.get("max"), MET)
                if _in_band(v, lo, hi, b.get("min_incl", False), b.get("max_incl", True)):
                    hits += 1
            assert hits == 1, f"{p['id']} value {v} matched {hits} bands"

# ------------------------------------------------------------------ boundaries (reviewer's cases)
@pytest.mark.parametrize("pid,value,expected", [
    ("A1", 3.9999, 25.0), ("A1", 4.0, 25.0), ("A1", 4.0001, 24.0), ("A1", 10.0, 1.0), ("A1", 10.0001, 0.0), ("A1", 0.0, 40.0),
    ("C1", 12.0, 59.0), ("C1", 12.0001, 60.0), ("C1", 9.0, 41.0), ("C1", 8.9999, 40.0), ("C1", 4.4999, 10.0), ("C1", -1.0, 0.0),
    ("L1D", 1.0, 2.0), ("L1D", 0.9999, 4.0), ("L1E", 100.0, 2.0), ("L1E", 99.99, 1.0), ("L1G", 20.0, 3.0), ("L1G", 19.99, 5.0),
    ("O1B", 100.0, 6.0), ("O1B", 99.9, 4.0), ("O1B", 50.0, 4.0), ("O1B", 49.9, 2.0), ("O1B", 0.0, 0.0),
    ("O1D", 0, 4.0), ("O1D", 1, 3.0), ("O1D", 2, 3.0), ("O1D", 3, 2.0), ("O1D", 4, 0.0),
    ("C4B", 0.0, 10.0), ("C4B", 25.0, 0.0), ("A5B", 100.0, 5.0), ("A5B", 99.9, 4.0), ("E7", 50.0, 15.0), ("E7", 50.01, 12.0), ("E7", 75.0, 4.0), ("E7", 75.01, 2.0),
])
def test_band_boundaries(pid, value, expected):
    _, marks, _ = pick_band(PIDX[pid], value, MET)
    assert marks == pytest.approx(expected, abs=0.01)

# ------------------------------------------------------------------ regulatory
def test_tier_mrl_schedule():
    assert applicable_mrl(1, "31-03-2026")["mrl_pct"] == 9.0
    assert applicable_mrl(2, "31-03-2026")["mrl_pct"] == 12.0
    assert applicable_mrl(2, "31-03-2025")["mrl_pct"] == 11.0
    assert applicable_mrl(3, "31-03-2024")["mrl_pct"] == 10.0
    assert applicable_mrl(4, "31-03-2023")["mrl_pct"] == 9.0
    assert suggest_tier(191.2) == 2 and suggest_tier(80) == 1 and suggest_tier(1500) == 3 and suggest_tier(20000) == 4

def test_reviewer_recalculation_with_tier2_mrl():
    """Reviewer's case: CRAR 12.86 vs MRL 12 -> C1 = 46.16; capital component 68.05."""
    inp = demo_inputs(); m = compute_metrics(inp, "31-03-2026")
    assert m["mrl_pct"].value == 12.0
    props = propose_computed(FW, m)
    assert props["C1"]["proposed"] == pytest.approx(46.16, abs=0.01)
    dec = merge_proposals({}, props)
    rows = component_scores(FW, dec, m)
    assert next(r for r in rows if r["code"] == "C")["total"] == pytest.approx(66.55, abs=0.01)   # 68.05 in the review included the 1.5 evidence marks of C3A

def test_pca_indicators_flag_only():
    inp = demo_inputs(); inp["crar_pct"]["CY"] = 10.0; inp["net_profit"]["CY"] = -5e6; inp["net_profit"]["PY"] = -3e6
    m = compute_metrics(inp, "31-03-2026")
    out = pca_indicators(m, inp, 2, "31-03-2026")
    by = {r["indicator"]: r["threshold_breached"] for r in out["rows"]}
    assert by["CRAR"] == 1 and by["Profitability"] == 1 and by["Net NPA"] is None and out["applicable"]

# ------------------------------------------------------------------ missing data never scores
def test_missing_data_leaves_parameters_pending():
    inp = demo_inputs()
    inp["npa_provision_required"]["CY"] = None; inp["tier2_capital"]["CY"] = None; inp["now_erosion"]["CY"] = None; inp["ucb_tier"]["CY"] = None; inp["interest_suspense_oir"]["CY"] = None
    m = compute_metrics(inp, "31-03-2026"); props = propose_computed(FW, m)
    for pid in ("A5B", "C2A", "C4B", "C1", "A1"):
        assert props[pid]["proposed"] is None, pid
    assert "Missing" in " ".join(validate(inp))

def test_zero_is_verified_nil_not_missing():
    inp = demo_inputs(); inp["tier2_capital"]["CY"] = 0
    m = compute_metrics(inp, "31-03-2026")
    assert m["tier1_to_tier2"].value == float("inf")
    assert "Tier II capital" in zero_confirmations(inp)

def test_net_npa_rbi_deductions():
    inp = demo_inputs(); inp["interest_suspense_oir"]["CY"] = 50e5
    m = compute_metrics(inp, "31-03-2026")
    g, prov = inp["gross_npa"]["CY"], inp["npa_provision_held"]["CY"]
    ded = prov + 50e5
    expected = 100 * (g - ded) / (inp["gross_advances"]["CY"] - ded)
    assert m["net_npa_pct"].value == pytest.approx(expected, abs=1e-3)

def test_training_deduction_counts_directors_and_staff():
    inp = demo_inputs(); m = compute_metrics(inp, "31-03-2026")
    assert m["staff_training_shortfall"].value == 1.0      # 50 of 111 trained -> 55% untrained
    inp["staff_trained"]["CY"] = 80; inp["directors_trained"]["CY"] = 15
    assert compute_metrics(inp, "31-03-2026")["staff_training_shortfall"].value == 0.0

# ------------------------------------------------------------------ decisions and controls
def test_judgement_requires_rationale_at_engine_level():
    from engine.scoring import InvalidMark
    d = {}
    with pytest.raises(RationaleRequired):
        set_decision(d, PIDX["M1A1"], 4.0, "")
    with pytest.raises(InvalidMark):
        set_decision(d, PIDX["M1A1"], 9.0, "ok")          # out of range is rejected, never clamped
    set_decision(d, PIDX["M1A1"], 5.0, "ok")
    assert d["M1A1"]["final"] == 5.0 and d["M1A1"]["status"] == "entered"

def test_override_requires_reason_and_proposals_need_acknowledgement():
    inp = demo_inputs(); m = compute_metrics(inp, "31-03-2026"); dec = merge_proposals({}, propose_computed(FW, m))
    assert dec["C1"]["status"] == "proposed"
    with pytest.raises(RationaleRequired):
        set_decision(dec, PIDX["C1"], 55.0, "")
    accept_proposal(dec, PIDX["C1"]); assert dec["C1"]["status"] == "accepted"
    set_decision(dec, PIDX["C1"], 55.0, "RBI has allowed a glide path; see letter dated ..."); assert dec["C1"]["status"] == "overridden"
    rows = component_scores(FW, dec, m); assert "C1" not in next(r for r in rows if r["code"] == "C")["proposed"]

def test_grade_boundaries():
    rows = [{"code": c["code"], "name": c["name"], "weight": c["weight"], "max": 100, "raw_total": 0, "deduction": 0, "deduction_notes": [], "total": 75, "parameters": 1, "pending": [], "proposed": [], "complete": True}
            for c in FW["components"]]
    assert composite_rating(FW, rows)["grade"] == "A"
    for r in rows: r["total"] = 74.4
    assert composite_rating(FW, rows)["grade"] == "B"
    for r in rows: r["total"] = 60.4
    assert composite_rating(FW, rows)["grade"] == "C"
    for r in rows: r["total"] = 50.4
    assert composite_rating(FW, rows)["grade"] == "D"

def test_checks_fire_on_inconsistency():
    inp = demo_inputs(); inp["gross_npa"]["CY"] = 1400 * 1e5; inp["npa_provision_held"]["CY"] = 300 * 1e5
    m = compute_metrics(inp, "31-03-2026"); dec = merge_proposals({}, propose_computed(FW, m))
    for pid in ("A3B1", "A3B2", "A3B5"):
        set_decision(dec, PIDX[pid], 2.0, "r")
        dec[pid]["rationale"] = ""   # simulate legacy data without rationale
    flags = run_checks(FW, dec, m, PIDX)
    titles = " | ".join(f["title"] for f in flags)
    assert "High net NPA" in titles and "without a written rationale" in titles and "not yet acknowledged" in titles

def test_readiness_blocks_until_everything_green_and_approval_locks():
    s = new_session(FW["framework_id"]); s["inputs"] = demo_inputs(); s["bank"]["as_on"] = "31-03-2026"
    m = compute_metrics(s["inputs"], "31-03-2026"); merge_proposals(s["decisions"], propose_computed(FW, m))
    rows = component_scores(FW, s["decisions"], m); comp = composite_rating(FW, rows); flags = run_checks(FW, s["decisions"], m, PIDX)
    rd = readiness(FW, s, rows, comp, flags, PIDX, 0)
    assert not rd["ready"]
    log_event(s, "x", "one"); log_event(s, "y", "two")
    assert verify_chain(s)["ok"]
    s["log"][0]["detail"] = "tampered"
    assert not verify_chain(s)["ok"]
    with pytest.raises(ApprovalBlocked):
        record_approval(s, "CA X", "Partner M.No. 123456", {}, "fw", "reg")      # broken chain blocks even the low-level record
    s["log"] = []; log_event(s, "x", "fresh")
    with pytest.raises(ApprovalBlocked):
        approve(s, "CA X", "Partner M.No. 123456", FW, "fw", "reg")               # readiness not green (recomputed by the engine)

# ------------------------------------------------------------------ AI verification
def _cit(doc_id, lt, loc, quote, period="2025-26"):
    return {"document_id": doc_id, "locator_type": lt, "locator": loc, "quote": quote, "evidence_period": period}

def _sug(pid, proposed, oi, cit):
    return {"id": pid, "proposed": proposed, "option_index": oi, "confidence": "high", "reasoning": "", "citation": cit, "missing_evidence": "", "schema_errors": []}

def test_citation_verification_rejects_paraphrase_and_range_errors():
    raw = open(os.path.join(ROOT, "demo", "sample_board_minutes_extract.txt"), "rb").read()
    reg = [ai_assist.register_document(raw, "minutes.txt", "D1")]
    # paragraph numbers in the demo extract: find the ones that hold the quotes
    segs = reg[0]["segments"]
    p_agm = next(i for i, t in enumerate(segs, 1) if "38th Annual General Meeting" in t)
    p_board = next(i for i, t in enumerate(segs, 1) if "Board of 15 directors" in t)
    p_mem = next(i for i, t in enumerate(segs, 1) if "Share certificates" in t)
    sugs = [_sug("O3A", 3, 0, _cit("D1", "para", p_agm, "The 38th Annual General Meeting for FY 2024-25 was held on 27-09-2025")),
            _sug("O2B", 2, 0, _cit("D1", "para", p_mem, "Share certificates have been issued to all members")),           # paraphrase/fabrication
            _sug("O1A", 9, 0, _cit("D1", "para", p_board, "The Board of 15 directors was elected on 14-08-2023")),           # O1A max is lower
            _sug("O4A", 2, 1, _cit("D1", "para", p_mem, "Share certificates have been issued to 9,620 of 10,114 regular members")),   # option 1 marks != 2
            _sug("O1K", 3, 0, _cit("minutes.txt", "para", p_agm, "The 38th Annual General Meeting for FY 2024-25 was held on 27-09-2025"))]
    res = ai_assist.verify_suggestions(sugs, reg, PIDX, "2025-26", {"O3A", "O2B", "O1A", "O4A", "O1K"})
    out = {sg["id"]: sg["status"] for sg in res}
    # O3A: the AGM passage states "FY 2024-25" and a date in September 2025 - calendar overlap is NOT enough: the auditor must confirm
    assert out == {"O3A": "needs_period_confirmation", "O2B": "unverified", "O1A": "out_of_range", "O4A": "inconsistent", "O1K": "unverified"}   # O1K: file name is not a document id
    ai_assist.confirm_period(res[0], "CA X"); assert res[0]["status"] == "confirmed" and res[0]["period_confirmed_by"] == "CA X"

def test_redaction():
    t, c = ai_assist.redact("PAN ABCDE1234F phone 9822012345 acct 1234567890123")
    assert "ABCDE1234F" not in t and "9822012345" not in t and sum(c.values()) >= 3

# ------------------------------------------------------------------ stress
def test_stress_scenario_moves_only_computed_marks():
    s = new_session(FW["framework_id"]); s["inputs"] = demo_inputs()
    m = compute_metrics(s["inputs"], "31-03-2026"); merge_proposals(s["decisions"], propose_computed(FW, m))
    set_decision(s["decisions"], PIDX["M1A1"], 4.0, "r")
    out = stress.run_stress(FW, s, {"additional_provisioning": 300e5, "npa_slippage": 500e5}, "31-03-2026")
    assert out["stress"]["weighted_average"] < out["base"]["weighted_average"]
    assert all(r["id"] in PIDX and PIDX[r["id"]]["tier"] == "computed" for r in out["changed_params"])

# ================================================================== v0.3 controls
from engine.validation import validate_relationships
from engine.session_store import approval_valid, from_json, to_json, ApprovalBlocked, snapshot_hash as _snap
from engine.regulatory import parse_date

def _full_demo_session():
    """A session that passes the whole readiness checklist (mirrors the UI flow)."""
    s = new_session(FW["framework_id"]); s["inputs"] = demo_inputs(); s["bank"].update({"name": "Demo Bank", "fy": "2025-26", "as_on": "31-03-2026"})
    m = compute_metrics(s["inputs"], "31-03-2026"); merge_proposals(s["decisions"], propose_computed(FW, m))
    dd = json.load(open(os.path.join(ROOT, "demo", "demo_decisions.json")))
    for pid, v in dd.items():
        set_decision(s["decisions"], PIDX[pid], v["final"], v.get("rationale", ""), v.get("evidence_ref", ""), choice_index=v.get("choice_index"))
    for pid in list(s["decisions"]):
        if (s["decisions"][pid].get("status") == "proposed"):
            accept_proposal(s["decisions"], PIDX[pid])
    rows = component_scores(FW, s["decisions"], m); comp = composite_rating(FW, rows); flags = run_checks(FW, s["decisions"], m, PIDX)
    from engine.inputs import zero_confirmations
    from engine.readiness import _zeros_sig, current_sig
    s["settings"]["zeros_confirmed_sig"] = _zeros_sig(zero_confirmations(s["inputs"]))
    for f in flags:
        if f["severity"] in ("high", "medium"):
            s["flag_resolutions"][f["key"]] = {"status": "explained", "note": "Explained with reference to working paper M-1; structural NIM compression.", "fingerprint": f["fingerprint"]}
    s["narrative"] = {"text": "Basis text", "source": "template", "confirmed_sig": current_sig(s, comp), "user_edited": True}
    log_event(s, "test", "setup")
    return s, m, rows, comp, flags

def test_pca_thresholds_match_rbi_annex():
    inp = demo_inputs()
    ded = inp["npa_provision_held"]["CY"]; adv = inp["gross_advances"]["CY"]
    for v, exp in ((5.99, None), (6.0, 1), (8.99, 1), (9.0, 2), (11.99, 2), (12.0, 3)):
        t = copy.deepcopy(inp); t["gross_npa"]["CY"] = ded + v / 100 * (adv - ded)
        r = pca_indicators(compute_metrics(t, "31-03-2026"), t, 2, "31-03-2026")["rows"][1]
        assert r["threshold_breached"] == exp, (v, r)
    for bps, exp in ((0, None), (250, 1), (251, 2), (400, 2), (401, 3)):
        t = copy.deepcopy(inp); t["crar_pct"]["CY"] = 12 - bps / 100
        r = pca_indicators(compute_metrics(t, "31-03-2026"), t, 2, "31-03-2026")["rows"][0]
        assert r["threshold_breached"] == exp, (bps, r)
    out = pca_indicators(compute_metrics(inp, "31-03-2026"), inp, 2, "31-03-2025")
    assert not out["applicable"] and "effective date" in out["applicability_notes"][0]
    assert not pca_indicators(compute_metrics(inp, "31-03-2026"), inp, 2, "31-03-2026", under_aid=True)["applicable"]
    assert not pca_indicators(compute_metrics(inp, "31-03-2026"), inp, 1, "31-03-2026")["applicable"]

def test_pca_uses_statutory_minimum_even_when_scoring_benchmark_overridden():
    inp = demo_inputs(); inp["crar_pct"]["CY"] = 10.0
    inp["mrl_override_pct"]["CY"] = 9.0; inp["mrl_override_reason"]["CY"] = "glide path"; inp["mrl_override_reference"]["CY"] = "RBI letter 12-05-2025"
    m = compute_metrics(inp, "31-03-2026")
    assert m["mrl_pct"].value == 9.0 and m["statutory_mrl_pct"].value == 12.0
    assert pca_indicators(m, inp, 2, "31-03-2026")["rows"][0]["threshold_breached"] == 1   # 200 bps below 12%

def test_override_without_reason_blocks_c1():
    inp = demo_inputs(); inp["mrl_override_pct"]["CY"] = 9.0
    assert propose_computed(FW, compute_metrics(inp, "31-03-2026"))["C1"]["proposed"] is None
    assert any("override" in p.lower() for p in validate(inp))

def test_invalid_date_and_fractional_tier_are_rejected():
    inp = demo_inputs()
    assert parse_date("31/13/2026") is None and parse_date("") is None
    assert compute_metrics(inp, "bad")["statutory_mrl_pct"].value is None
    inp["ucb_tier"]["CY"] = 2.5
    assert any("tier" in p.lower() for p in validate(inp)) and compute_metrics(inp, "31-03-2026")["statutory_mrl_pct"].value is None

def test_no_silent_zero_defaults_remain():
    inp = demo_inputs()
    cases = {"tier2_capital": "capital_growth_minus_rwa_growth_pp", "statutory_reserve_transfer": "plough_back_pct", "dividend_proposed": "retained_earnings_pct",
             "borrowings": "volatile_liab_pct", "non_primary_deposits": "primary_deposit_pct", "money_market_liabilities": "market_liab_pct", "depreciation": "cost_income_pct"}
    for k, met in cases.items():
        t = copy.deepcopy(inp); t[k]["CY"] = None
        assert compute_metrics(t, "31-03-2026")[met].value is None, k
    t = copy.deepcopy(inp); t["total_assets"]["PY"] = None
    assert compute_metrics(t, "31-03-2026")["roa_pct"].value is None

def test_relationship_validation_blocks_negative_net_npa_and_impossible_counts():
    inp = demo_inputs(); inp["npa_provision_held"]["CY"] = inp["gross_npa"]["CY"] + 10e5
    f = validate_relationships(inp); assert any("exceed gross NPA" in e["message"] for e in f["errors"])
    m = compute_metrics(inp, "31-03-2026"); assert m["net_npa_pct"].value is None and propose_computed(FW, m)["A1"]["proposed"] is None
    inp = demo_inputs(); inp["directors_trained"]["CY"] = 20; inp["branches_computerised"]["CY"] = 12; inp["gross_npa"]["CY"] = inp["gross_advances"]["CY"] * 2
    msgs = " | ".join(e["message"] for e in validate_relationships(inp)["errors"])
    assert "Directors trained exceed" in msgs and "Computerised branches exceed" in msgs and "Gross NPA exceeds" in msgs
    inp = demo_inputs(); inp["crar_pct"]["CY"] = 25.0
    assert any("differs from" in w["message"] for w in validate_relationships(inp)["warnings"])

def test_fabricated_citation_is_rejected_and_year_matters():
    D1 = {"id": "D1", "name": "actual.pdf", "sha256": "x", "kind": "page", "n_segments": 2,
          "segments": ["The board met regularly during the year 2018.", "Board meetings in FY 2025-26 were held monthly."]}
    req = {"O1D", "O2B", "O3A"}
    out = ai_assist.verify_suggestions([_sug("O1D", 4, None, _cit("nonexistent.pdf", "page", 99, "The board met regularly during the year"))], [D1], PIDX, "2025-26", req)
    assert out[0]["status"] == "unverified"            # wrong document id - no fallback, no substring matching
    out = ai_assist.verify_suggestions([_sug("O1D", 4, None, _cit("not_actual.pdf", "page", 1, "The board met regularly during the year"))], [D1], PIDX, "2025-26", req)
    assert out[0]["status"] == "unverified"            # a name that CONTAINS a valid name is still not a registered id
    out = ai_assist.verify_suggestions([_sug("O1D", 4, None, _cit("D1", "page", 1, "The board met regularly during the year 2018"))], [D1], PIDX, "2025-26", req)
    assert out[0]["status"] == "period_mismatch"       # page 1 is 2018 evidence although page 2 mentions FY 2025-26
    out = ai_assist.verify_suggestions([_sug("O2B", 0, 2, _cit("D1", "page", 2, "Board meetings in FY 2025-26 were held monthly"))], [D1], PIDX, "2025-26", req)
    assert out[0]["status"] == "verified" and out[0]["verification"]["option_consistent"] is True   # valid zero mark passes
    T = ai_assist.register_document(b"The board met regularly during the year.\n\nSecond paragraph.", "notes.txt", "D2")
    out = ai_assist.verify_suggestions([_sug("O1D", 4, None, _cit("D2", "page", 99, "The board met regularly during the year"))], [T], PIDX, "2025-26", req)
    assert out[0]["status"] == "unsupported_locator"   # text document cited as page 99
    out = ai_assist.verify_suggestions([_sug("O1D", 4, None, _cit("D2", "para", 1, "The board met regularly during the year"))], [T], PIDX, "2025-26", req)
    assert out[0]["status"] == "needs_period_confirmation"   # no year anywhere in the cited paragraph -> auditor must confirm
    ai_assist.confirm_period(out[0]); assert out[0]["status"] == "confirmed"
    out = ai_assist.verify_suggestions([_sug("O1D", 4, None, _cit("D1", "page", 2, "Board meetings in FY 2025-26 were held monthly at HO"))], [D1], PIDX, "2025-26", req)
    assert out[0]["status"] == "unverified"            # paraphrase / altered quote is not verbatim
    out = ai_assist.verify_suggestions([_sug("M1A1", 4, None, _cit("D1", "page", 2, "Board meetings in FY 2025-26 were held monthly"))], [D1], PIDX, "2025-26", req)
    assert out[0]["status"] == "not_requested"

def test_ai_override_requires_rationale():
    d = {"O3A": {**__import__("engine.scoring", fromlist=["new_decision"]).new_decision(), "proposed": 3.0, "proposed_by": "ai"}}
    with pytest.raises(RationaleRequired):
        set_decision(d, PIDX["O3A"], 2.0, "", choice_index=1)
    set_decision(d, PIDX["O3A"], 2.0, "Extension order not produced", choice_index=1)

def test_engine_enforces_approval_and_snapshot():
    s, m, rows, comp, flags = _full_demo_session()
    from engine.approval import assess, approve_engagement
    A = assess(FW, s, "fw", "reg")
    assert A["ready"], [i for i in A["items"] if not i["ok"]]
    with pytest.raises(ApprovalBlocked):
        approve_engagement(FW, s, "CA X", "Partner", "fw", "reg")                 # no membership number
    with pytest.raises(ApprovalBlocked):
        approve(s, "CA X", "Partner M.No. 123456", {"ready": True, "items": []}, "fw", "reg")   # fabricated readiness is not a framework
    approve_engagement(FW, s, "CA X", "Partner M.No. 123456", "fw", "reg")
    assert approval_valid(s, "fw", "reg")["valid"]
    s["bank"]["name"] = "Renamed Bank"
    assert not approval_valid(s, "fw", "reg")["valid"]
    s["bank"]["name"] = "Demo Bank"; assert approval_valid(s, "fw", "reg")["valid"]
    s["flag_resolutions"] = {}; assert not approval_valid(s, "fw", "reg")["valid"]
    with pytest.raises(ApprovalBlocked):
        reopen(s, "CA X", "")

def test_imported_approved_session_is_revalidated():
    from engine.approval import approve_engagement
    s, m, rows, comp, flags = _full_demo_session()
    approve_engagement(FW, s, "CA X", "Partner M.No. 123456", "fw", "reg")
    tampered = json.loads(to_json(s)); tampered["decisions"]["M1A1"]["final"] = 5.0
    assert from_json(json.dumps(tampered), "fw", "reg")["stage"] == "review"
    assert from_json(to_json(s), "fw", "reg")["stage"] == "approved"

def test_flag_explanation_reopens_when_facts_change():
    s, m, rows, comp, flags = _full_demo_session()
    rd = readiness(FW, s, rows, comp, flags, PIDX, 0, validate_relationships(s["inputs"])); assert rd["ready"]
    set_decision(s["decisions"], PIDX["M1B2"], 10.0, "changed")     # management rises -> flag fingerprint changes
    rows = component_scores(FW, s["decisions"], m); comp = composite_rating(FW, rows); flags = run_checks(FW, s["decisions"], m, PIDX)
    rd = readiness(FW, s, rows, comp, flags, PIDX, 0, validate_relationships(s["inputs"]))
    assert not next(i for i in rd["items"] if i["key"] == "flags")["ok"]

def test_stress_reports_liquidity_shortfall():
    s = new_session(FW["framework_id"]); s["inputs"] = demo_inputs()
    m = compute_metrics(s["inputs"], "31-03-2026"); merge_proposals(s["decisions"], propose_computed(FW, m))
    out = stress.run_stress(FW, s, {"deposit_withdrawal_pct": 60.0}, "31-03-2026")
    assert out["liquidity_shortfall"] > 0 and "Indicative" in out["label"]
    out2 = stress.run_stress(FW, s, {"deposit_withdrawal_pct": 2.0}, "31-03-2026")
    assert out2["liquidity_shortfall"] == 0

def test_privacy_gateway_pseudonymises_and_redacts():
    obj, counts, prev = ai_assist.prepare_payload("x", {"bank": {"name": "Shree Sahyadri Urban Co-operative Bank Ltd., Pune"}, "t": "Shree Sahyadri Urban Co-operative Bank Ltd., Pune PAN AAACS1234F"},
                                                  "Shree Sahyadri Urban Co-operative Bank Ltd., Pune")
    assert "Sahyadri" not in prev and "AAACS1234F" not in prev and counts.get("[PAN]") == 1


# ================================================================== v1.0 regression tests
from engine.approval import assess, approve_engagement, approved_assessment, validate_session_structure, file_sha256
from engine.validation import normalise_inputs
from engine import modes
from engine.scoring import InvalidMark

FW_HASH = file_sha256(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json"))
REG_HASH = file_sha256(os.path.join(ROOT, "config", "regulatory_tables.json"))

def test_blank_engagement_with_fabricated_green_checklist_is_refused():
    blank = new_session(FW["framework_id"])
    with pytest.raises(ApprovalBlocked):
        approve(blank, "CA Test", "M.No. 123456", {"ready": True, "items": []})
    with pytest.raises(ApprovalBlocked):
        approve(blank, "CA Test", "M.No. 123456", FW, FW_HASH, REG_HASH)
    with pytest.raises(ApprovalBlocked):
        approve_engagement(FW, blank, "CA Test", "M.No. 123456", FW_HASH, REG_HASH)
    assert blank["stage"] == "draft" and blank.get("approval") is None

def test_approval_requires_framework_and_hashes_and_recomputes():
    s, *_ = _full_demo_session()
    with pytest.raises(ApprovalBlocked):
        approve_engagement(FW, s, "CA X", "Partner M.No. 123456", "", "")
    # break a computed mark behind the engine's back: accepted mark no longer equals a fresh proposal
    s["decisions"]["C1"]["final"] = 60.0; s["decisions"]["C1"]["status"] = "accepted"
    with pytest.raises(ApprovalBlocked):
        approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)

def test_changed_framework_or_regulatory_configuration_invalidates_approval():
    s, *_ = _full_demo_session()
    approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)
    assert approval_valid(s, FW_HASH, REG_HASH)["valid"]
    assert not approval_valid(s, "other-framework-hash", REG_HASH)["valid"]
    assert not approval_valid(s, FW_HASH, "other-reg-hash")["valid"]
    AA = approved_assessment(FW, s, "other-framework-hash", REG_HASH)
    assert not AA["approved"] and "framework" in AA["approval_reason"]
    AA = approved_assessment(FW, s, FW_HASH, REG_HASH)
    assert AA["approved"]

def test_imported_out_of_range_marks_and_bad_structure_are_rejected():
    s, *_ = _full_demo_session()
    bad = json.loads(to_json(s)); bad["decisions"]["M1A1"]["final"] = 7.5            # max 5
    with pytest.raises(ValueError) as e:
        from_json(json.dumps(bad), FW_HASH, REG_HASH, FW)
    assert "M1A1" in str(e.value)
    bad = json.loads(to_json(s)); bad["decisions"]["ZZ9"] = {"final": 1.0, "status": "entered"}
    with pytest.raises(ValueError):
        from_json(json.dumps(bad), FW_HASH, REG_HASH, FW)
    bad = json.loads(to_json(s)); bad["decisions"]["O3A"]["choice_index"] = 2         # 2 marks, final 3
    errs = validate_session_structure(FW, bad); assert any("O3A" in x for x in errs)
    with pytest.raises(ValueError):
        from_json("not json", FW_HASH, REG_HASH, FW)

def test_negative_fractional_and_malformed_inputs_are_rejected_not_crashing():
    inp = demo_inputs()
    inp["staff_trained"]["CY"] = -1; inp["gross_advances"]["CY"] = "bad"; inp["ucb_tier"]["CY"] = float("inf"); inp["directors_total"]["CY"] = 14.5; inp["board_attendance_pct"]["CY"] = float("nan")
    probs = validate(inp)
    assert any("Employees and officers trained" in p for p in probs) and any("'bad'" in p for p in probs) and any("non-finite" in p for p in probs) and any("whole number" in p for p in probs)
    m = compute_metrics(inp, "31-03-2026")           # no exception
    props = propose_computed(FW, m)
    for pid in ("A1", "C1", "O1B", "O1G", "L1B"):
        assert props[pid]["proposed"] is None, pid
    clean, errs = normalise_inputs(inp)
    assert clean["gross_advances"]["CY"] is None and clean["ucb_tier"]["CY"] is None and len(errs) >= 4

def test_invalid_marks_are_not_clamped():
    d = {}
    with pytest.raises(InvalidMark):
        set_decision(d, PIDX["M1A1"], -1.0, "r")
    with pytest.raises(InvalidMark):
        set_decision(d, PIDX["M1A1"], float("nan"), "r")
    with pytest.raises(InvalidMark):
        set_decision(d, PIDX["O3A"], 3.0, "r", choice_index=None)       # choice without option
    with pytest.raises(InvalidMark):
        set_decision(d, PIDX["O3A"], 3.0, "r", choice_index=1)          # option 1 = 2 marks
    assert "M1A1" not in d or d["M1A1"].get("final") is None

def test_privacy_preview_without_transmission_and_no_secrets_in_export():
    obj = {"bank": {"name": "Shree Sahyadri Urban Co-operative Bank Ltd., Pune"}, "api_key": "sk-ant-secret", "note": "PAN AAACS1234F"}
    payload, counts, preview = ai_assist.prepare_payload("review", obj, "Shree Sahyadri Urban Co-operative Bank Ltd., Pune")
    assert "Sahyadri" not in preview and "AAACS1234F" not in preview
    # preparing a payload is a pure function: no network, no side effects on the session
    s = new_session(FW["framework_id"]); s["settings"]["api_key"] = "sk-ant-should-not-persist"; s["bank"]["anthropic_api_key"] = "x"
    exported = to_json(s)
    assert "sk-ant" not in exported and "anthropic_api_key" not in exported
    # the evidence request is deterministic and contains no key
    T = ai_assist.register_document(b"para one FY 2025-26\n\npara two", "n.txt", "D1")
    msg = ai_assist.build_evidence_request([PIDX["O3A"]], [T], "the Bank", "2025-26")
    assert "D1" in msg and "sha256" in msg and "sk-ant" not in msg

def test_ai_schema_rejection_and_requested_scope():
    raw = '[{"id":"O3A","proposed":3,"citation":"free text"}, {"id":"O3A","proposed":3,"option_index":0,"confidence":"high","reasoning":"","citation":{"document_id":"D1","locator_type":"page","locator":"1","quote":"x","evidence_period":"2025-26"},"missing_evidence":""}]'
    items = ai_assist._parse_json_array(raw)
    assert items[0]["schema_errors"] and items[1]["schema_errors"]      # free-text citation; string locator
    T = ai_assist.register_document(b"The 38th Annual General Meeting for FY 2025-26 was held.", "m.txt", "D1")
    out = ai_assist.verify_suggestions(items, [T], PIDX, "2025-26", {"O3A"})
    assert all(o["status"] == "invalid_schema" for o in out)

def test_demonstration_mode_is_default_and_professional_is_gated():
    st = modes.load_validation_status()
    allowed, reason = modes.professional_allowed(st)
    assert not allowed and "sign-off" in reason
    s = new_session(FW["framework_id"]); s["settings"]["mode"] = modes.PRO
    assert modes.effective_mode(s, st) == modes.DEMO
    ok = {"parameters_in_master": 140, "parameters_verified": 140, "validated_by": "CA X", "membership_no": "123456", "validation_date": "2027-01-01"}
    assert modes.professional_allowed(ok)[0] and modes.effective_mode(s, ok) == modes.PRO

def test_reports_carry_demonstration_banner_and_draft_without_valid_approval(monkeypatch):
    """Exports derive approval and mode themselves; no argument can make a report 'approved' or 'professional'."""
    from engine.report_docx import build_report
    from engine.export_excel import build_workbook
    from engine import modes
    import docx as _docx, openpyxl as _ox
    s, m, rows, comp, flags = _full_demo_session()
    s["narrative"]["text"] = "basis"
    AA = approved_assessment(FW, s, FW_HASH, REG_HASH)
    assert not AA["approved"]
    text = "\n".join(p.text for p in _docx.Document(io.BytesIO(build_report(s))).paragraphs)
    assert "DEMONSTRATION ONLY" in text and "DRAFT - NOT FOR SIGNING" in text and "Auditor's statement" not in text
    approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)
    assert approved_assessment(FW, s, FW_HASH, REG_HASH)["approved"]
    text = "\n".join(p.text for p in _docx.Document(io.BytesIO(build_report(s))).paragraphs)
    assert "DEMONSTRATION ONLY" in text and "Simulated approval" in text
    wb = _ox.load_workbook(io.BytesIO(build_workbook(s)))
    assert "DEMONSTRATION ONLY" in str(wb["Composite Rating"]["A4"].value)
    # a session that merely ASKS for professional mode stays in demonstration without the firm sign-off record
    s["settings"]["mode"] = modes.PRO
    text = "\n".join(p.text for p in _docx.Document(io.BytesIO(build_report(s))).paragraphs)
    assert "DEMONSTRATION ONLY" in text and "Auditor's statement" not in text
    assert not approved_assessment(FW, s, FW_HASH, REG_HASH)["approved"]        # settings are in the snapshot -> approval invalid
    s["settings"]["mode"] = modes.DEMO
    # professional wording appears only when the validation status ON DISK allows it (simulated here by patching the loader)
    s["settings"]["mode"] = modes.PRO
    reopen(s, "CA X", "re-approve under professional mode for the test"); approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)
    monkeypatch.setattr(modes, "load_validation_status", lambda path=None: {"parameters_in_master": 140, "parameters_verified": 140, "validated_by": "CA X", "membership_no": "123456", "validation_date": "2027-01-01"})
    text = "\n".join(p.text for p in _docx.Document(io.BytesIO(build_report(s))).paragraphs)
    assert "DEMONSTRATION ONLY" not in text and "Auditor's statement" in text

import io


# ================================================================== v1.0.1 regression tests
from engine.approval import ai_decision_problems, validate_identity, normalise_fy, fresh_assessment

def _ai_backed(s, pid="O3A", fy="2025-26"):
    """Attach a genuinely verified AI suggestion for pid and mark the decision as AI-based (mirrors the UI save path)."""
    raw = open(os.path.join(ROOT, "demo", "sample_board_minutes_extract.txt"), "rb").read()
    reg = [ai_assist.register_document(raw, "minutes.txt", "D1")]
    p_meet = next(i for i, t in enumerate(reg[0]["segments"], 1) if "Board meetings held during the year" in t)
    sug = _sug(pid, 3, 0, _cit("D1", "para", p_meet, "Board meetings held during the year: 15-04-2025"))
    sug = ai_assist.verify_suggestions([sug], reg, PIDX, fy, {pid})[0]
    if sug["status"] == "needs_period_confirmation":
        ai_assist.confirm_period(sug, "CA X")
    s["documents"] = [ai_assist.registry_record(d) for d in reg]
    s.setdefault("ai_suggestions", {})[pid] = sug
    d = s["decisions"][pid]; d["proposed"] = 3.0; d["proposed_by"] = "ai"; d["final"] = 3.0; d["choice_index"] = 0; d["status"] = "accepted"; d["adequacy_confirmed"] = True
    from engine.readiness import current_sig
    A = assess(FW, s, FW_HASH, REG_HASH); s["narrative"]["confirmed_sig"] = current_sig(s, A["composite"])   # auditor re-confirms the narrative
    return sug

def test_issue1_imported_deduction_flag_cannot_bypass_mandatory_deduction():
    s, m, rows, comp, flags = _full_demo_session()
    base = comp["weighted_average"]; assert abs(base - 68.96) < 0.01
    s["decisions"]["O_DED_TRAINING"] = {"final": False}
    rows2 = component_scores(FW, s["decisions"], m); comp2 = composite_rating(FW, rows2)
    assert abs(comp2["weighted_average"] - base) < 1e-9                     # scoring ignores the entry
    A = assess(FW, s, FW_HASH, REG_HASH)
    assert abs(A["composite"]["weighted_average"] - 68.96) < 0.01 and A["composite"]["grade"] == "B"
    assert any("O_DED_TRAINING" in e for e in A["structure_errors"]) and not A["ready"]
    # narrative re-confirmation does not help: the structure item stays red and approval is refused
    from engine.readiness import current_sig
    s["narrative"]["confirmed_sig"] = current_sig(s, A["composite"])
    with pytest.raises(ApprovalBlocked):
        approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)
    with pytest.raises(ValueError):
        from_json(to_json(s), FW_HASH, REG_HASH, FW)                        # and such a file is rejected on import

def test_issue2_ai_based_decision_requires_live_verified_suggestion():
    s, *_ = _full_demo_session()
    sug = _ai_backed(s)
    assert ai_decision_problems(FW, s) == []
    A = assess(FW, s, FW_HASH, REG_HASH); assert A["ready"], [i for i in A["items"] if not i["ok"]]
    # (a) missing suggestion
    saved = s["ai_suggestions"].pop("O3A")
    assert any("without a corresponding AI suggestion" in x for x in ai_decision_problems(FW, s))
    with pytest.raises(ApprovalBlocked):
        approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)
    s["ai_suggestions"]["O3A"] = saved
    # (b) stale document hash (document replaced after verification)
    s["documents"][0]["sha256"] = "0" * 64
    assert any("SHA-256 mismatch" in x for x in ai_decision_problems(FW, s))
    s["documents"][0]["sha256"] = sug["verification"]["doc_sha256"]
    # (c) evidence period / verified-for year differs from the engagement year
    s["ai_suggestions"]["O3A"]["verified_for_fy"] = "2024-25"
    assert any("does not match the engagement year" in x for x in ai_decision_problems(FW, s))
    s["ai_suggestions"]["O3A"]["verified_for_fy"] = "2025-26"
    # (d) proposed mark tampered / non-numeric / not matching the decision
    s["ai_suggestions"]["O3A"]["proposed"] = "three"
    assert any("not a valid number" in x for x in ai_decision_problems(FW, s))
    s["ai_suggestions"]["O3A"]["proposed"] = 2.0
    assert any("does not match a valid option" in x for x in ai_decision_problems(FW, s))     # option 0 carries 3 marks
    s["ai_suggestions"]["O3A"]["proposed"] = 3.0
    s["decisions"]["O3A"]["proposed"] = 2.0
    assert any("suggestion proposes 3.0" in x for x in ai_decision_problems(FW, s))           # decision and suggestion disagree
    s["decisions"]["O3A"]["proposed"] = 3.0
    # (e) status downgraded
    s["ai_suggestions"]["O3A"]["status"] = "unverified"
    assert any("not verified / confirmed" in x for x in ai_decision_problems(FW, s))
    s["ai_suggestions"]["O3A"]["status"] = "confirmed"; s["ai_suggestions"]["O3A"].pop("period_confirmed_by", None)
    assert any("without the confirming auditor" in x for x in ai_decision_problems(FW, s))
    s["ai_suggestions"]["O3A"]["status"] = "verified"
    assert ai_decision_problems(FW, s) == []
    approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)

def test_issue3_calendar_overlap_is_not_period_evidence():
    pe = ai_assist.period_evidence
    assert pe("The 38th Annual General Meeting for FY 2024-25 was held on 27-09-2025.", "2025-26")["status"] == "ambiguous"
    assert pe("The 37th Annual General Meeting for FY 2023-24 was held on 28-09-2024.", "2025-26")["status"] == "mismatch"
    assert pe("Board meetings in FY 2025-26 were held monthly.", "2025-26")["status"] == "matches"
    assert pe("Board meetings held on 15-04-2025, 20-05-2025 and 18-06-2025.", "2025-26")["status"] == "matches"
    assert pe("Accounts for the year ended 31st March 2025 were adopted.", "2025-26")["status"] == "mismatch"
    assert pe("Training was conducted during 2025.", "2025-26")["status"] == "ambiguous"          # bare calendar year
    assert pe("Four clerks were appointed in January 2026.", "2025-26")["status"] == "ambiguous"  # month-year only
    assert pe("Position as on 31-03-2026 compared with 31-03-2025.", "2025-26")["status"] == "ambiguous"
    assert pe("The board met regularly during the year.", "2025-26")["status"] == "none"
    D = {"id": "D1", "name": "agm.pdf", "sha256": "x", "kind": "page", "n_segments": 1,
         "segments": ["The 38th Annual General Meeting for FY 2024-25 was held on 27-09-2025 with 412 members present."]}
    out = ai_assist.verify_suggestions([_sug("O3A", 3, 0, _cit("D1", "page", 1, "Annual General Meeting for FY 2024-25 was held on 27-09-2025"))], [D], PIDX, "2025-26", {"O3A"})
    assert out[0]["status"] == "needs_period_confirmation" and out[0]["verified_for_fy"] == "2025-26"
    out = ai_assist.verify_suggestions([_sug("O3A", 3, 0, _cit("D1", "page", 1, "Annual General Meeting for FY 2024-25 was held on 27-09-2025", period="2024-25"))], [D], PIDX, "2025-26", {"O3A"})
    assert out[0]["status"] == "period_mismatch"                                                   # the model itself says 2024-25
    # a passage whose only dates lie outside the engagement year (no year words, no FY token) is a mismatch, not "needs confirmation"
    D3 = {"id": "D1", "name": "m.txt", "sha256": "x", "kind": "para", "n_segments": 1, "segments": ["The Board of 15 directors was elected on 14-08-2023 under the supervision of the State Co-operative Election Authority."]}
    out = ai_assist.verify_suggestions([_sug("O1A", 5, 0, _cit("D1", "para", 1, "The Board of 15 directors was elected on 14-08-2023"))], [D3], PIDX, "2025-26", {"O1A"})
    assert out[0]["status"] == "period_mismatch" and out[0]["verification"]["period_mismatch"] is True

def test_issue4_exports_verify_independently_and_ignore_caller_claims():
    from engine.report_docx import build_report, _render_report
    from engine.export_excel import build_workbook
    import docx as _docx, openpyxl as _ox, inspect
    s, *_ = _full_demo_session(); s["narrative"]["text"] = "basis"
    # the public builders accept no approval / mode arguments at all
    assert "approval_info" not in inspect.signature(build_report).parameters and "mode" not in inspect.signature(build_report).parameters
    assert "approval_info" not in inspect.signature(build_workbook).parameters and "mode" not in inspect.signature(build_workbook).parameters
    # a forged approval record (never produced by approve_engagement) is detected on export: DRAFT, with the reason printed
    s["stage"] = "approved"; s["approval"] = {"by": "CA Forger", "designation": "M.No. 123456", "at": "2026-12-12T00:00:00", "snapshot_hash": "abc", "framework_hash": FW_HASH, "regulatory_hash": REG_HASH, "mode": "professional", "result": {"grade": "A", "weighted_average": 99}}
    text = "\n".join(p.text for p in _docx.Document(io.BytesIO(build_report(s))).paragraphs)
    assert "DRAFT - NOT FOR SIGNING" in text and "not valid on re-verification" in text and "Auditor's statement" not in text and "DEMONSTRATION ONLY" in text
    wb = _ox.load_workbook(io.BytesIO(build_workbook(s)))
    assert "DRAFT" in str(wb["Composite Rating"]["A4"].value) and "DEMONSTRATION ONLY" in str(wb["Composite Rating"]["A4"].value)
    # and the figures printed are the recomputed ones, not the forged result
    assert any("68.96" in str(c.value) for row in wb["Composite Rating"].iter_rows() for c in row if c.value is not None)
    A = fresh_assessment(s)
    assert not A["approved"] and A["mode"] == "demonstration" and A["composite"]["grade"] == "B"

def test_issue5_financial_year_format_and_date_consistency_and_graceful_structure():
    assert normalise_fy("2025-26") == "2025-26" and normalise_fy("FY 2025-2026") == "2025-26" and normalise_fy("2025/26") == "2025-26"
    assert normalise_fy("2025-27") is None and normalise_fy("2025") is None and normalise_fy("25-26") is None and normalise_fy("") is None
    assert validate_identity({"name": "B", "fy": "2025-26", "as_on": "31-03-2026"}) == []
    assert any("not in the form" in e for e in validate_identity({"name": "B", "fy": "2025-27", "as_on": "31-03-2026"}))
    assert any("does not fall within" in e for e in validate_identity({"name": "B", "fy": "2025-26", "as_on": "31-03-2025"}))
    assert any("does not fall within" in e for e in validate_identity({"name": "B", "fy": "2024-25", "as_on": "31-03-2026"}))
    s, *_ = _full_demo_session()
    s["bank"]["fy"] = "2024-25"                                              # inconsistent with as_on 31-03-2026
    A = assess(FW, s, FW_HASH, REG_HASH); assert not A["ready"] and any("does not fall within" in e for e in A["structure_errors"])
    with pytest.raises(ApprovalBlocked):
        approve_engagement(FW, s, "CA X", "Partner M.No. 123456", FW_HASH, REG_HASH)
    s["bank"]["fy"] = "2025-26"
    # malformed decision structures and non-numeric marks: assessed gracefully, reported, never crash, never score
    s["decisions"]["M1A1"]["final"] = "five"; s["decisions"]["M1A2"] = ["not", "a", "dict"]; s["decisions"]["O3A"]["proposed"] = "three"
    s["decisions"]["O2B"]["final"] = float("inf"); s["ai_suggestions"] = "junk"
    A = assess(FW, s, FW_HASH, REG_HASH)
    assert not A["ready"]
    errs = " | ".join(A["structure_errors"])
    assert "M1A1: final mark is not a finite number" in errs and "M1A2: decision must be an object" in errs and "O3A: proposed mark is not a finite number" in errs and "O2B" in errs and "ai_suggestions must be an object" in errs
    assert "M1A1" in [pid for r in A["rows"] for pid in r["pending"]]       # treated as unscored, not as 0 or as text
    with pytest.raises(ValueError):
        from_json(to_json(s), FW_HASH, REG_HASH, FW)
    # non-numeric proposed mark in an AI response is an invalid schema, not a crash
    T = ai_assist.register_document(b"Board meetings in FY 2025-26 were held monthly.", "n.txt", "D1")
    out = ai_assist.verify_suggestions([_sug("O1D", "four", None, _cit("D1", "para", 1, "Board meetings in FY 2025-26 were held monthly"))], [T], PIDX, "2025-26", {"O1D"})
    assert out[0]["status"] == "invalid_schema"

def test_issue6_transmission_gate_rechecks_consent_and_discards_stale_or_edited_payloads():
    calls = []
    def fake_call(*a, **k):
        calls.append(a); return "sent"
    msg = "payload text"; h = hashlib.sha256(msg.encode()).hexdigest()
    pend = {"kind": "x", "payload": msg, "preview": msg, "hash": h, "sig": "bank|2025-26|31-03-2026|True|True|m|True"}
    ok, why = ai_assist.transmission_check(pend, pend["sig"], True, "key"); assert ok
    assert ai_assist.transmit(fake_call, pend, pend["sig"], True, "key", 1) == "sent" and len(calls) == 1
    for bad in [dict(pend, sig="other-bank|2025-26|31-03-2026|True|True|m|True"),       # engagement changed
                dict(pend, sig="bank|2025-26|31-03-2026|False|True|m|True"),            # pseudonymisation switched off after preparation
                dict(pend, preview=msg + " edited"),                                     # payload edited after the hash was shown
                None, {}]:
        with pytest.raises(ai_assist.ConsentRequired):
            ai_assist.transmit(fake_call, bad, pend["sig"], True, "key")
    with pytest.raises(ai_assist.ConsentRequired):
        ai_assist.transmit(fake_call, pend, pend["sig"], False, "key")                  # consent withdrawn right before the call
    with pytest.raises(ai_assist.ConsentRequired):
        ai_assist.transmit(fake_call, pend, pend["sig"], True, "")                      # no key
    assert len(calls) == 1                                                               # none of the refusals reached the function

import hashlib
