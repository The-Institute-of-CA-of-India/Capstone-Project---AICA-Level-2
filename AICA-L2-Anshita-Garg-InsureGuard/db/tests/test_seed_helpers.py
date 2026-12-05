"""db/seed.py helpers: financial year, policy term, loss ratio of the generated data.

Run from the repo root with any venv that has pytest, e.g.
    services\\mcp-server\\.venv\\Scripts\\python.exe -m pytest db/tests -q
"""

from __future__ import annotations

import random
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import seed  # noqa: E402


# --- financial year (1 April to 31 March) ------------------------------------


@pytest.mark.parametrize(
    "d, start, label",
    [
        (date(2025, 3, 31), 2024, "FY2024-25"),  # last day of FY2024-25
        (date(2025, 4, 1), 2025, "FY2025-26"),  # first day of FY2025-26
        (date(2026, 3, 31), 2025, "FY2025-26"),
        (date(2026, 4, 1), 2026, "FY2026-27"),
        (date(2025, 1, 1), 2024, "FY2024-25"),  # January belongs to the FY that started the April before
        (date(2024, 12, 31), 2024, "FY2024-25"),
        (date(2099, 4, 1), 2099, "FY2099-00"),  # century wrap in the label
    ],
)
def test_fy_of_and_label_at_the_boundary(d, start, label):
    assert seed.fy_of(d) == start
    assert seed.fy_label(seed.fy_of(d)) == label


def test_fy_bounds():
    assert seed.fy_bounds(2024) == (date(2024, 4, 1), date(2025, 3, 31))
    start, end = seed.fy_bounds(2023)
    assert seed.fy_of(start) == seed.fy_of(end) == 2023 and (end - start).days == 365  # 2024 is a leap year


@pytest.mark.parametrize(
    "start, end",
    [
        (date(2025, 4, 1), date(2026, 3, 31)),
        (date(2025, 10, 1), date(2026, 9, 30)),
        (date(2026, 1, 1), date(2026, 12, 31)),
        (date(2024, 2, 29), date(2025, 2, 28)),  # leap-day start: was a crash (no 29 Feb 2025)
        (date(2023, 3, 1), date(2024, 2, 29)),  # term running into a leap February
    ],
)
def test_add_year_gives_the_term_end(start, end):
    assert seed.add_year(start) == end


# --- generated data ------------------------------------------------------------


@pytest.fixture(scope="module")
def data():
    return seed.build(random.Random(seed.SEED))


def incurred(c: dict) -> float:
    return c["paid"] + max(c["reserve"] - c["paid"], 0)


def test_claims_fall_in_the_fy_of_their_loss(data):
    for c in data["claims"]:
        loss = date.fromisoformat(c["date_of_loss"])
        assert c["claim_no"].startswith(f"CLM/{seed.fy_label(seed.fy_of(loss))[2:]}/"), c["claim_no"]
        assert date.fromisoformat(c["intimation_date"]) >= loss


def test_loss_ratio_of_the_seed_data(data):
    """incurred / premium by FY, as v_loss_ratio_by_year computes it. FY2021-22 is
    83.9% (docs/checks-reconciliation.md); FYs without premium have no ratio."""
    premium: dict[str, float] = defaultdict(float)
    for r in data["premium_history"]:
        premium[r["financial_year"]] += r["premium"]
    inc: dict[str, float] = defaultdict(float)
    for c in data["claims"]:
        inc[seed.fy_label(seed.fy_of(date.fromisoformat(c["date_of_loss"])))] += incurred(c)
    ratio = {fy: inc[fy] / premium[fy] for fy in premium}
    assert round(ratio["FY2021-22"] * 100, 1) == 83.9
    assert sorted(premium) == ["FY2021-22", "FY2022-23", "FY2023-24", "FY2024-25", "FY2025-26"]
    assert "FY2016-17" in inc and "FY2016-17" not in ratio
    assert all(r > 0 for r in ratio.values())


def test_every_policy_has_a_notification_period(data):
    assert all(p["claim_notification_days"] == seed.NOTIFICATION_DAYS[p["policy_no"].split("/")[1]] for p in data["policies"])
    assert all(1 <= d <= 365 for d in seed.NOTIFICATION_DAYS.values())


def test_build_is_repeatable():
    a = seed.build(random.Random(seed.SEED))
    b = seed.build(random.Random(seed.SEED))
    assert a == b
