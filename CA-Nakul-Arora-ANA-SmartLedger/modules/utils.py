"""Small formatting helpers."""
from __future__ import annotations

import math


def format_inr(value: float, decimals: int = 2, symbol: str = "") -> str:
    """Format a number using the Indian digit grouping system (e.g. 12,34,567.89)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "-"
    negative = value < 0
    value = abs(float(value))
    whole, frac = f"{value:.{decimals}f}".split(".") if decimals else (f"{value:.0f}", "")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    out = f"{whole}.{frac}" if decimals else whole
    return f"{'-' if negative else ''}{symbol}{out}"


def format_inr_short(value: float) -> str:
    """Compact Indian format for KPI cards: 12.35 L, 3.42 Cr."""
    v = abs(float(value))
    sign = "-" if value < 0 else ""
    if v >= 1e7:
        return f"{sign}{v / 1e7:,.2f} Cr"
    if v >= 1e5:
        return f"{sign}{v / 1e5:,.2f} L"
    return sign + format_inr(v, 0)
