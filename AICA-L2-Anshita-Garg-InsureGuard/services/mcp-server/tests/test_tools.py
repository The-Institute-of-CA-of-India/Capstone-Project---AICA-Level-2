"""The five tools on the seed data, checked against independent calculations."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from conftest import AS_OF

from insureguard_mcp import tools
from insureguard_mcp.store import MemoryStore
from insureguard_mcp.tools import InputError

CRORE = 10_000_000


def fy_start(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def incurred(c: dict) -> float:
    return float(c["paid"]) + max(float(c["reserve"]) - float(c["paid"]), 0)


# --- get_expiring_policies ---------------------------------------------------


def test_expiring_policies_matches_day_arithmetic(store, tables):
    for days in (1, 30, 91, 180, 365, 730):
        out = tools.get_expiring_policies(store, days, AS_OF)
        want = [p for p in tables["policies"] if p["status"] == "active" and AS_OF <= date.fromisoformat(p["period_end"]) <= AS_OF + timedelta(days=days)]
        assert out["count"] == len(want), days
        assert [r["period_end"] for r in out["policies"]] == sorted(r["period_end"] for r in out["policies"])


def test_expiring_policy_row_content(store):
    out = tools.get_expiring_policies(store, 30, AS_OF)
    assert out["count"] == 8 and out["as_of"] == "2026-03-31"
    r = out["policies"][0]
    assert r["days_left"] == 0 and r["rag"] == "red" and r["period_end"] == "2026-03-31"
    assert r["lead_insurer"] and r["latest_premium_cr"] > 0 and r["premium_fy"] == "FY2025-26"
    assert r["renewal_checklist_done"].endswith("/6")
    assert out["total_premium_cr"] == round(sum(x["latest_premium_cr"] for x in out["policies"]), 2)
    later = tools.get_expiring_policies(store, 120, AS_OF)
    mh = next(x for x in later["policies"] if x["policy_no"].startswith("IG/MH/"))
    assert mh["days_left"] == 91 and mh["rag"] == "green"


def test_expiring_none_and_lapsed_note(store):
    out = tools.get_expiring_policies(store, 5, date(2026, 4, 2))
    assert out["count"] == 0 and "No active policy" in out["message"]
    assert "already passed the end date" in out["note"]


@pytest.mark.parametrize("bad", [0, -5, 731, True, 3.5, "30"])
def test_expiring_rejects_bad_days(store, bad):
    with pytest.raises(InputError):
        tools.get_expiring_policies(store, bad, AS_OF)


# --- get_claim_status ----------------------------------------------------------


def test_claim_status_figures(store, tables):
    c = max(tables["claims"], key=incurred)
    out = tools.get_claim_status(store, c["claim_no"], AS_OF)
    assert out["found"] and out["claim_no"] == c["claim_no"] and out["status"] == c["status"]
    assert out["incurred_cr"] == round(incurred(c) / CRORE, 2)
    assert out["paid_cr"] == round(float(c["paid"]) / CRORE, 2)
    loss, intimated = date.fromisoformat(c["date_of_loss"]), date.fromisoformat(c["intimation_date"])
    assert out["days_to_intimate"] == (intimated - loss).days and out["delayed_intimation"] == ((intimated - loss).days > 7)
    assert out["fy_of_loss"].startswith("FY") and out["class"] and out["policy_no"]
    pays = [p for p in tables["claim_payments"] if p["claim_id"] == c["id"]]
    assert out["payments"] == len(pays)


def test_claim_status_ignores_case_and_spaces(store, tables):
    no = tables["claims"][0]["claim_no"]
    assert tools.get_claim_status(store, " " + no.lower().replace("/", " / ") + " ", AS_OF)["claim_no"] == no


def test_open_claim_has_days_open(store, tables):
    c = next(c for c in tables["claims"] if c["status"] in ("intimated", "under_survey", "open"))
    out = tools.get_claim_status(store, c["claim_no"], AS_OF)
    assert out["days_open"] == (AS_OF - date.fromisoformat(c["date_of_loss"])).days


def test_claim_not_found_is_clean_with_suggestions(store, tables):
    real = tables["claims"][0]["claim_no"]
    out = tools.get_claim_status(store, real[:-1] + "9", AS_OF)
    assert out["found"] is False and "No claim has the number" in out["message"]
    assert real in out["similar_claim_numbers"] or out["similar_claim_numbers"]
    assert tools.get_claim_status(store, "ZZZ", AS_OF)["similar_claim_numbers"] == []


@pytest.mark.parametrize("bad", ["", "   ", "<script>", "a" * 61, None])
def test_claim_status_rejects_bad_input(store, bad):
    with pytest.raises(InputError):
        tools.get_claim_status(store, bad, AS_OF)


def test_draft_claim_status(tables):
    pol = tables["policies"][0]
    tables["claims"].append({
        "id": "d1", "claim_no": "DRAFT/OFF/20260310/91ef9383", "policy_id": pol["id"], "date_of_loss": "2026-03-10",
        "intimation_date": None, "cause_of_loss": "Fire", "location": "Pump house", "reserve": 0, "paid": 0, "status": "draft",
        "estimated_loss": 65_000_000, "notification_deadline": "2026-04-09", "notification_basis": "policy register",
    })
    out = tools.get_claim_status(MemoryStore(tables), "draft/off/20260310/91ef9383", AS_OF)
    assert out["status"] == "draft" and out["estimated_loss_cr"] == 6.5 and out["days_to_deadline"] == 9
    assert "send the intimation to the insurer yourself" in out["next_step"] and "incurred_cr" not in out


# --- premium_trend -------------------------------------------------------------


def test_premium_trend_values(store, tables):
    cls = {c["id"]: c["name"] for c in tables["policy_classes"]}
    ids = {p["id"] for p in tables["policies"] if cls[p["class_id"]] == "Marine Cargo"}
    by_fy: dict[str, float] = {}
    for r in tables["premium_history"]:
        if r["policy_id"] in ids:
            by_fy[r["financial_year"]] = by_fy.get(r["financial_year"], 0) + float(r["premium"])
    out = tools.premium_trend(store, "Marine Cargo", 3)
    want = sorted(by_fy)[-3:]
    assert out["found"] and out["class"] == "Marine Cargo" and [r["fy"] for r in out["years"]] == want
    assert [r["premium_cr"] for r in out["years"]] == [round(by_fy[f] / CRORE, 2) for f in want]
    assert out["years"][0]["change_vs_prior_pct"] is None
    assert out["years"][1]["change_vs_prior_pct"] == round((by_fy[want[1]] - by_fy[want[0]]) / by_fy[want[0]] * 100, 1)
    assert out["summary"]["from"] == want[0] and out["summary"]["to"] == want[-1]


def test_premium_trend_class_matching(store):
    assert tools.premium_trend(store, "mc", 2)["class"] == "Marine Cargo"
    assert tools.premium_trend(store, "marine cargo", 2)["class"] == "Marine Cargo"
    assert tools.premium_trend(store, "Cyber", 2)["class"] == "Cyber"
    amb = tools.premium_trend(store, "marine", 2)
    assert amb["found"] is False and set(amb["classes"]) == {"Marine Cargo", "Marine Hull"} and "several" in amb["message"]
    none = tools.premium_trend(store, "Aviation", 2)
    assert none["found"] is False and len(none["classes"]) == 12 and "No policy class" in none["message"]


def test_premium_trend_more_years_than_history(store):
    out = tools.premium_trend(store, "Motor", 10)
    assert out["years_shown"] == 5 and "Only 5 financial years" in out["note"]
    assert out["summary"]["cagr_pct"] is not None


@pytest.mark.parametrize("cls,years", [("", 3), ("Motor", 0), ("Motor", 11), ("x" * 61, 3)])
def test_premium_trend_rejects_bad_input(store, cls, years):
    with pytest.raises(InputError):
        tools.premium_trend(store, cls, years)


# --- claims_summary ------------------------------------------------------------


def test_claims_summary_totals_match_independent_sums(store, tables):
    out = tools.claims_summary(store, "FY2016-17", "FY2025-26", AS_OF)
    claims = [c for c in tables["claims"] if date.fromisoformat(c["date_of_loss"]) <= AS_OF and 2016 <= fy_start(date.fromisoformat(c["date_of_loss"])) <= 2025]
    t = out["totals"]
    assert t["count"] == len(claims) == 120
    assert t["incurred_cr"] == round(sum(incurred(c) for c in claims) / CRORE, 2)
    assert t["open"] == sum(c["status"] in ("intimated", "under_survey", "open") for c in claims)
    assert sum(r["count"] for r in out["by_fy"]) == 120 and sum(r["count"] for r in out["by_class"]) == 120
    assert sum(out["by_status"].values()) == 120
    assert t["largest_loss"]["incurred_cr"] == round(max(incurred(c) for c in claims) / CRORE, 2)


def test_claims_summary_loss_ratio_matches_reconciliation(store):
    # docs/checks-reconciliation.md: FY2021-22 loss ratio 83.9% (checks.sql q3).
    out = tools.claims_summary(store, "2021-22", "FY2021-22", AS_OF)
    assert out["by_fy"][0]["loss_ratio_pct"] == 83.9 and out["totals"]["loss_ratio_pct"] == 83.9
    early = tools.claims_summary(store, "FY2016-17", "FY2017-18", AS_OF)
    assert all(r["loss_ratio_pct"] is None for r in early["by_fy"]) and early["totals"]["loss_ratio_pct"] is None


def test_claims_summary_leaves_out_drafts(tables):
    tables["claims"].append({"id": "d1", "claim_no": "DRAFT/X", "policy_id": tables["policies"][0]["id"], "date_of_loss": "2026-03-10",
                             "intimation_date": None, "reserve": 0, "paid": 0, "status": "draft", "estimated_loss": 65_000_000})
    out = tools.claims_summary(MemoryStore(tables), "FY2025-26", "FY2025-26", AS_OF)
    assert "draft" not in out["by_status"] and out["drafts_not_counted"] == {"count": 1, "estimated_loss_cr": 6.5, "note": out["drafts_not_counted"]["note"]}


def test_claims_summary_empty_range(store):
    out = tools.claims_summary(store, "FY2030-31", "FY2031-32", AS_OF)
    assert out["totals"]["count"] == 0 and "No claims" in out["message"]


@pytest.mark.parametrize("a,b", [("FY2024-26", "FY2025-26"), ("2024", "FY2025-26"), ("FY2025-26", "FY2024-25"), ("FY2000-01", "FY2025-26"), ("", "")])
def test_claims_summary_rejects_bad_fys(store, a, b):
    with pytest.raises(InputError):
        tools.claims_summary(store, a, b, AS_OF)


# --- analyse_policy_gap --------------------------------------------------------


def test_gap_on_seeded_sub_limit_analysis(store, tables):
    off = next(p for p in tables["policies"] if p["policy_no"].startswith("IG/OFF/"))
    out = tools.analyse_policy_gap(store, off["policy_no"], AS_OF)
    assert out["found"] and out["policy"]["policy_id"] == off["id"]
    assert out["analysis"]["analyses_on_file"] == 2  # sub-limit schedule + endorsement
    assert out["sub_limits"] and all(s["source_clause"] and s["page"] for s in out["sub_limits"])
    areas = {g["area"] for g in out["gaps"]}
    assert "claim_notification_period" in areas and "sum_insured" in areas
    assert tools.analyse_policy_gap(store, off["id"], AS_OF)["policy"]["policy_no"] == off["policy_no"]


def test_gap_flags_register_mismatches_with_sources(tables):
    pol = next(p for p in tables["policies"] if p["policy_no"].startswith("IG/MOT/"))
    prem = max((r for r in tables["premium_history"] if r["policy_id"] == pol["id"]), key=lambda r: r["financial_year"])
    src = lambda text, page=1, check="verified": {"source_clause": text, "page": page, "provenance_check": check}  # noqa: E731
    tables["policy_analyses"].append({
        "id": "a1", "policy_id": pol["id"], "created_at": "2026-12-01T10:00:00", "verified": False, "verified_by": None,
        "source_clause": "x", "page": 1,
        "extracted": {
            "sum_insured": {"value": float(prem["sum_insured"]) * 2, **src("Total sum insured INR ...")},
            "deductible": {"value": float(prem["deductible"] or 1) * 3, **src("Deductible INR ...")},
            "period": {"value": "1 Apr 2025 to 31 Mar 2026", "start_date": "2025-04-01", "end_date": "2026-03-30", **src("Period ...")},
            "claim_notification_period": {"value": 14, **src("14 days from the occurrence of the loss.", 2)},
            "exclusion_terrorism": {"value": "Terrorism is not covered.", "title": "Terrorism", **src("Terrorism ...", 3)},
            "sub_limit_flood": {"value": 5_000_000, **src("Flood INR 50 lakh", 2, "not_found")},
        },
    })
    out = tools.analyse_policy_gap(MemoryStore(tables), pol["policy_no"], AS_OF)
    g = out["gaps"]
    assert [x["severity"] for x in g] == sorted((x["severity"] for x in g), key={"High": 0, "Medium": 1, "Low": 2}.get)
    high = {x["area"] for x in g if x["severity"] == "High"}
    assert {"sum_insured", "deductible", "period", "sub_limit_flood"} <= high
    notif = [x for x in g if x["area"] == "claim_notification_period"]
    assert any("register has 7 days" in x["finding"] for x in notif) and any("Only 14 days" in x["finding"] for x in notif)
    assert all(x["source_clause"] and x["page"] for x in notif)
    assert any(x["area"] == "Review" for x in g)
    assert out["exclusions"] == [{"title": "Terrorism", "summary": "Terrorism is not covered.", "page": 3}]
    assert out["analysis"]["id"] == "a1" and out["gap_count"]["high"] >= 4


def test_gap_policy_without_analysis(store, tables):
    mot = next(p for p in tables["policies"] if p["policy_no"].startswith("IG/MOT/"))
    out = tools.analyse_policy_gap(store, mot["policy_no"], AS_OF)
    assert out["found"] and out["analysis"] is None and "/analyser" in out["message"]


def test_gap_unknown_policy(store):
    out = tools.analyse_policy_gap(store, "IG/OFF/2025-26/0099", AS_OF)
    assert out["found"] is False and "IG/OFF/2025-26/0001" in out["similar_policy_numbers"]
    assert tools.analyse_policy_gap(store, "00000000-0000-4000-8000-000000000000", AS_OF)["found"] is False


@pytest.mark.parametrize("bad", ["", "  ", "x" * 61])
def test_gap_rejects_bad_input(store, bad):
    with pytest.raises(InputError):
        tools.analyse_policy_gap(store, bad, AS_OF)


def test_money_text_for_findings():
    assert tools.money_text(118_000_000_000) == "INR 11,800 Cr"
    assert tools.money_text(65_000_000) == "INR 6.50 Cr"
    assert tools.money_text(200_000) == "INR 2.00 lakh"
    assert tools.money_text(10_000) == "INR 10,000"
    assert tools.money_text(1_234_567_890_000) == "INR 1,23,457 Cr"
    assert tools.indian_group(12345678.5, 2) == "1,23,45,678.50"


def test_by_status_lists_only_statuses_present(store):
    out = tools.claims_summary(store, "FY2016-17", "FY2016-17", AS_OF)
    assert all(v > 0 for v in out["by_status"].values())



# --- list_claims ---------------------------------------------------------------


def test_largest_open_claims(store, tables):
    real = [c for c in tables["claims"] if date.fromisoformat(c["date_of_loss"]) <= AS_OF]
    open_ = sorted((c for c in real if c["status"] in ("intimated", "under_survey", "open")), key=incurred, reverse=True)
    out = tools.list_claims(store, AS_OF, status="open", sort_by="incurred", limit=5)
    assert out["matching"] == len(open_) == 10 and [c["claim_no"] for c in out["claims"]] == [c["claim_no"] for c in open_[:5]]
    assert out["total_incurred_cr"] == round(sum(incurred(c) for c in open_) / CRORE, 2)
    assert all(c["days_open"] >= 0 for c in out["claims"])


def test_claims_intimated_late(store, tables):
    late = [c for c in tables["claims"] if (date.fromisoformat(c["intimation_date"]) - date.fromisoformat(c["date_of_loss"])).days > 7]
    out = tools.list_claims(store, AS_OF, delayed_only=True, sort_by="days_to_intimate", limit=25)
    assert out["matching"] == len(late) == 21
    days = [c["days_to_intimate"] for c in out["claims"]]
    assert days == sorted(days, reverse=True) and all(d > 7 for d in days)
    assert out["matching"] == tools.claims_summary(store, "FY2016-17", "FY2025-26", AS_OF)["totals"]["delayed_intimations"]


def test_list_claims_filters_and_bad_input(store):
    out = tools.list_claims(store, AS_OF, status="closed", policy_class="MC", from_fy="FY2023-24", to_fy="FY2025-26", limit=3)
    assert all(c["class"] == "Marine Cargo" and c["status"] not in ("intimated", "under_survey", "open") and c["fy_of_loss"] >= "FY2023-24" for c in out["claims"])
    assert tools.list_claims(store, AS_OF, policy_class="marine")["found"] is False
    newest = tools.list_claims(store, AS_OF, sort_by="date_of_loss", limit=25)["claims"]
    assert [c["date_of_loss"] for c in newest] == sorted((c["date_of_loss"] for c in newest), reverse=True)
    for kwargs in ({"status": "pending"}, {"sort_by": "size"}, {"limit": 0}, {"limit": 26}, {"from_fy": "FY2025-26", "to_fy": "FY2024-25"}, {"from_fy": "2025"}):
        with pytest.raises(InputError):
            tools.list_claims(store, AS_OF, **kwargs)


def test_list_claims_leaves_out_drafts(tables):
    tables["claims"].append({"id": "d1", "claim_no": "DRAFT/X", "policy_id": tables["policies"][0]["id"], "date_of_loss": "2026-03-10",
                             "intimation_date": None, "reserve": 0, "paid": 0, "status": "draft", "estimated_loss": 65_000_000})
    assert all(c["claim_no"] != "DRAFT/X" for c in tools.list_claims(MemoryStore(tables), AS_OF, limit=25, sort_by="date_of_loss")["claims"])


# --- compare_premium_rates -----------------------------------------------------


def test_compare_premium_rates_agrees_with_premium_trend(store):
    out = tools.compare_premium_rates(store, 3)
    assert len(out["classes"]) == 12 and out["classes"][0]["class"] == "Group Health" and out["classes"][0]["rate_change_pct"] == 9.1
    changes = [c["rate_change_pct"] for c in out["classes"] if c["rate_change_pct"] is not None]
    assert changes == sorted(changes, reverse=True)
    for c in out["classes"]:
        trend = tools.premium_trend(store, c["class"], 4)["years"]
        assert (c["from"], c["to"]) == (trend[0]["fy"], trend[-1]["fy"]) == ("FY2022-23", "FY2025-26")
        assert c["premium_from_cr"] == trend[0]["premium_cr"] and c["premium_to_cr"] == trend[-1]["premium_cr"]
    with pytest.raises(InputError):
        tools.compare_premium_rates(store, 0)
