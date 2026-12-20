"""Monetary helpers: every amount in Payroll Connect is a ``Decimal``.

Statutory rounding (income-tax) and payroll display rounding are kept apart:
- ``round_rupee``      -> payroll rounding (nearest rupee, half-up)
- ``round_to_multiple`` -> statutory rounding (e.g. s.288A/288B style "nearest ten")
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING, ROUND_FLOOR, InvalidOperation

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")


def D(value) -> Decimal:
    """Convert anything sensible (int, float, str, None, Decimal) to Decimal safely."""
    if value is None or value == "":
        return ZERO
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        # go through repr to avoid binary noise (0.1 -> 0.1, not 0.1000000000000000055)
        return Decimal(repr(value))
    text = str(value).strip().replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    if text in ("", "-", "--", "#N/A", "nan", "None"):
        return ZERO
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Not a valid amount: {value!r}") from exc


_MODES = {
    "nearest": ROUND_HALF_UP,
    "up": ROUND_CEILING,
    "down": ROUND_FLOOR,
}


def round_rupee(value, mode: str = "nearest") -> Decimal:
    """Round to whole rupees. mode: nearest | up | down | none."""
    value = D(value)
    if mode == "none":
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return value.quantize(ONE, rounding=_MODES[mode])


def round_to_multiple(value, multiple: int = 10) -> Decimal:
    """Round half-up to the nearest multiple (statutory 'nearest ten rupees')."""
    value = D(value)
    if multiple <= 1:
        return round_rupee(value)
    m = Decimal(multiple)
    return ((value / m).quantize(ONE, rounding=ROUND_HALF_UP)) * m


def pct(amount, rate) -> Decimal:
    """amount x rate% (rate given as a percentage number, e.g. 4 for 4 %)."""
    return D(amount) * D(rate) / HUNDRED


def clamp_min(value, minimum=ZERO) -> Decimal:
    value = D(value)
    return value if value > minimum else D(minimum)


def inr(value, decimals: int = 0, symbol: bool = False) -> str:
    """Indian digit grouping: 12,34,567. Negative shown with a minus sign."""
    value = D(value)
    q = Decimal(1).scaleb(-decimals) if decimals else ONE
    value = value.quantize(q, rounding=ROUND_HALF_UP)
    neg = value < 0
    value = -value if neg else value
    text = f"{value:.{decimals}f}"
    if "." in text:
        whole, frac = text.split(".")
    else:
        whole, frac = text, ""
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    out = whole + (("." + frac) if frac else "")
    if symbol:
        out = "₹" + out
    return ("-" + out) if neg else out


def to_float(value) -> float:
    return float(D(value))
