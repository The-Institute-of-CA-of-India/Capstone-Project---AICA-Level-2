"""Small helpers: financial year at 31 March / 1 April, renewal RAG thresholds, loss ratio."""

from __future__ import annotations

from datetime import date

import pytest

from insureguard_mcp import tools
from insureguard_mcp.store import MemoryStore


@pytest.mark.parametrize(
    "d, label",
    [(date(2025, 3, 31), "FY2024-25"), (date(2025, 4, 1), "FY2025-26"), (date(2026, 3, 31), "FY2025-26"), (date(2026, 4, 1), "FY2026-27"), (date(2026, 1, 15), "FY2025-26")],
)
def test_fy_of_at_the_boundary(d, label):
    assert tools.fy_of(d) == label


@pytest.mark.parametrize("text, start", [("FY2024-25", 2024), ("2024-25", 2024), ("fy2024-25", 2024), ("FY 2024 - 25", 2024), ("FY2099-00", 2099)])
def test_parse_fy_accepts(text, start):
    assert tools.parse_fy(text, "x") == start


@pytest.mark.parametrize("text", ["FY2024-26", "2024", "FY24-25", "", "FY2024/25"])
def test_parse_fy_refuses(text):
    with pytest.raises(tools.InputError):
        tools.parse_fy(text, "x")


@pytest.mark.parametrize(
    "days, colour",
    [(-1, "lapsed"), (0, "red"), (30, "red"), (31, "amber"), (60, "amber"), (61, "yellow"), (90, "yellow"), (91, "green"), (365, "green")],
)
def test_renewal_rag_thresholds(days, colour):
    """red <= 30 days, amber <= 60, yellow <= 90, green beyond; a passed end date is lapsed."""
    assert tools.rag(days) == colour


def _store(claims, premiums):
    return MemoryStore({
        "policy_classes": [{"id": "c1", "name": "Property"}],
        "policies": [{"id": "p1", "policy_no": "IG/PAR/2025-26/0001", "class_id": "c1", "broker_id": None, "insured_entity": "X",
                      "period_start": "2025-04-01", "period_end": "2026-03-31", "status": "active"}],
        "brokers": [], "insurers": [],
        "premium_history": [{"policy_id": "p1", "financial_year": fy, "premium": prem, "sum_insured": None, "deductible": None} for fy, prem in premiums],
        "claims": claims,
    })


def _claim(no, loss, paid, reserve, status="settled"):
    return {"id": no, "claim_no": no, "policy_id": "p1", "date_of_loss": loss, "intimation_date": loss, "paid": paid, "reserve": reserve, "status": status}


def test_loss_ratio_is_incurred_over_premium_by_fy_of_loss():
    claims = [
        _claim("A", "2025-03-31", 30_000_000, 30_000_000),  # FY2024-25: incurred 3 Cr
        _claim("B", "2025-04-01", 20_000_000, 50_000_000, "open"),  # FY2025-26: paid 2 + outstanding 3 = 5 Cr
        _claim("C", "2026-03-31", 40_000_000, 10_000_000),  # FY2025-26: reserve below paid -> outstanding 0, incurred 4 Cr
    ]
    out = tools.claims_summary(_store(claims, [("FY2024-25", 100_000_000), ("FY2025-26", 200_000_000)]), "FY2024-25", "FY2025-26", date(2026, 3, 31))
    by = {r["fy"]: r for r in out["by_fy"]}
    assert by["FY2024-25"]["incurred_cr"] == 3.0 and by["FY2024-25"]["loss_ratio_pct"] == 30.0
    assert by["FY2025-26"]["incurred_cr"] == 9.0 and by["FY2025-26"]["loss_ratio_pct"] == 45.0
    assert out["totals"]["loss_ratio_pct"] == 40.0  # (3 + 9) / (10 + 20)


def test_no_premium_means_no_loss_ratio():
    out = tools.claims_summary(_store([_claim("A", "2020-06-01", 10_000_000, 10_000_000)], [("FY2025-26", 100_000_000)]), "FY2020-21", "FY2020-21", date(2026, 3, 31))
    assert out["by_fy"][0]["loss_ratio_pct"] is None and out["totals"]["loss_ratio_pct"] is None
