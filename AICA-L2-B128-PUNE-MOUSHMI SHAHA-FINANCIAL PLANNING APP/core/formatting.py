"""Indian number formatting: ₹ 12,34,567 and 12.35 Lakh / 1.23 Crore."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

RUPEE = "₹"


def group_indian(number: float, decimals: int = 0) -> str:
    """12345678.9 -> '1,23,45,679' (Indian digit grouping)."""
    negative = number < 0
    text = f"{abs(number):.{decimals}f}"
    whole, _, frac = text.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    result = whole + ("." + frac if frac else "")
    return "-" + result if negative else result


def inr(amount: float | None, decimals: int = 0, symbol: bool = True) -> str:
    """Format as Indian rupees: 1234567 -> '₹ 12,34,567'."""
    if amount is None:
        return "-"
    text = group_indian(round(amount, decimals) + 0.0, decimals)
    return f"{RUPEE} {text}" if symbol else text


def lakh_crore(amount: float | None) -> str:
    """1234567 -> '12.35 Lakh', 12345678 -> '1.23 Crore'; small values in full."""
    if amount is None:
        return "-"
    a = abs(amount)
    sign = "-" if amount < 0 else ""
    if a >= 1e7:
        return f"{sign}{a / 1e7:,.2f} Crore"
    if a >= 1e5:
        return f"{sign}{a / 1e5:.2f} Lakh"
    return sign + group_indian(a, 0)


def inr_with_words(amount: float | None, show_lakh_crore: bool = True) -> str:
    """'₹ 12,34,567  (12.35 Lakh)' when the optional short form is switched on."""
    base = inr(amount)
    if show_lakh_crore and amount is not None and abs(amount) >= 1e5:
        return f"{base}  ({lakh_crore(amount)})"
    return base


def pct(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return "-"
    return f"{value:.{decimals}f}%"


def axis_amount(value: float, _pos: Any = None) -> str:
    """Short labels for chart axes: 50K, 12.5L, 1.2Cr."""
    a = abs(value)
    sign = "-" if value < 0 else ""
    if a >= 1e7:
        return f"{sign}{a / 1e7:.1f}Cr"
    if a >= 1e5:
        return f"{sign}{a / 1e5:.1f}L"
    if a >= 1e3:
        return f"{sign}{a / 1e3:.0f}K"
    return f"{sign}{a:.0f}"


def fmt_date(d: date | datetime | None) -> str:
    return d.strftime("%d-%m-%Y") if d else ""


def parse_date(text: str) -> date:
    """Parse DD-MM-YYYY (also accepts / or . as separator)."""
    t = text.strip().replace("/", "-").replace(".", "-")
    return datetime.strptime(t, "%d-%m-%Y").date()


def format_value(value: Any, fmt: str, show_lakh_crore: bool = False) -> str:
    """Format a value by type code: inr, inr2, pct, int, years, num, date, text."""
    if value is None or value == "":
        return ""
    if fmt == "inr":
        return inr_with_words(value, show_lakh_crore) if show_lakh_crore else inr(value)
    if fmt == "inr2":
        return inr(value, 2)
    if fmt == "pct":
        return pct(value)
    if fmt == "int":
        return str(int(value))
    if fmt == "num":
        return f"{value:,.2f}"
    if fmt == "date":
        return fmt_date(value)
    return str(value)
