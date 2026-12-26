"""Benford first digit test.

In a large set of naturally occurring accounting amounts, the leading digit is a
1 about thirty per cent of the time and a 9 less than five per cent of the time.
A pronounced departure from that shape is not proof of anything, but it tells the
auditor which digit group to pull a sample from.
"""

from __future__ import annotations

import math

import pandas as pd

EXPECTED = {d: math.log10(1 + 1 / d) for d in range(1, 10)}

# Threshold for the per-digit z statistic, two tailed at roughly 5 per cent.
Z_CRITICAL = 1.96


def first_digit(value: float) -> int | None:
    value = abs(float(value))
    if value < 1:
        return None
    return int(str(int(value))[0])


def benford_analysis(frame: pd.DataFrame, min_rows: int = 100) -> dict:
    """Return the observed and expected first digit distribution."""
    amounts = frame.loc[frame["abs_amount"] >= 1, "abs_amount"]
    digits = amounts.map(first_digit).dropna().astype(int)
    total = int(len(digits))

    if total < min_rows:
        return {
            "applicable": False,
            "reason": (
                f"Only {total} amounts available. The test needs at least "
                f"{min_rows} to be meaningful."
            ),
            "sample_size": total,
            "digits": [],
            "mad": None,
            "conformity": None,
        }

    counts = digits.value_counts().reindex(range(1, 10), fill_value=0)
    rows = []
    deviations = []
    for digit in range(1, 10):
        observed_count = int(counts[digit])
        observed_pct = observed_count / total
        expected_pct = EXPECTED[digit]
        deviations.append(abs(observed_pct - expected_pct))
        standard_error = math.sqrt(expected_pct * (1 - expected_pct) / total)
        z_stat = abs(observed_pct - expected_pct) / standard_error if standard_error else 0.0
        rows.append(
            {
                "digit": digit,
                "observed_count": observed_count,
                "observed_pct": round(observed_pct * 100, 2),
                "expected_pct": round(expected_pct * 100, 2),
                "z": round(z_stat, 2),
                "significant": bool(z_stat > Z_CRITICAL),
            }
        )

    mad = sum(deviations) / 9
    if mad <= 0.006:
        conformity = "Close conformity"
    elif mad <= 0.012:
        conformity = "Acceptable conformity"
    elif mad <= 0.015:
        conformity = "Marginal conformity"
    else:
        conformity = "Non conformity"

    return {
        "applicable": True,
        "reason": "",
        "sample_size": total,
        "digits": rows,
        "mad": round(mad, 5),
        "conformity": conformity,
        "flagged_digits": [r["digit"] for r in rows if r["significant"]],
    }
