"""Indian currency formatting, date helpers, and age calculation utilities."""

from __future__ import annotations

from datetime import date
import math


def format_inr(amount: float | int | None, decimals: int = 0, show_sign: bool = False) -> str:
    """Format a number in Indian numbering system with ₹ symbol (e.g., ₹12,34,567)."""
    if amount is None or (isinstance(amount, float) and math.isnan(amount)):
        return "₹0"

    value = float(amount)
    negative = value < 0
    abs_val = abs(value)

    if decimals > 0:
        formatted = f"{abs_val:.{decimals}f}"
        integer_part, decimal_part = formatted.split(".")
    else:
        integer_part = f"{round(abs_val):.0f}"
        decimal_part = ""

    if len(integer_part) > 3:
        last_three = integer_part[-3:]
        rest = integer_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        indian_int = ",".join(groups) + "," + last_three
    else:
        indian_int = integer_part

    result = f"₹{indian_int}"
    if decimals > 0:
        result += f".{decimal_part}"

    if negative:
        return f"-{result}"
    if show_sign and value > 0:
        return f"+{result}"
    return result


def format_inr_compact(amount: float | int | None) -> str:
    """Format INR compactly for chart labels (e.g., ₹12.50 L, ₹1.20 Cr)."""
    if amount is None:
        return "₹0"
    val = float(amount)
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    if abs_val >= 1_00_00_000:
        return f"{sign}₹{abs_val / 1_00_00_000:.2f} Cr"
    if abs_val >= 1_00_000:
        return f"{sign}₹{abs_val / 1_00_000:.2f} L"
    if abs_val >= 1_000:
        return f"{sign}₹{abs_val / 1_000:.1f} K"
    return format_inr(val)


def round_to_10(amount: float) -> float:
    """Round income or tax to nearest ₹10 (Section 288A / 288B of IT Act, 1961)."""
    if amount <= 0:
        return 0.0
    return float(math.floor(amount / 10.0 + 0.5) * 10)


def round_down_100(amount: float) -> float:
    """Round shortfall down to multiple of ₹100 for interest (Rule 119A)."""
    if amount <= 0:
        return 0.0
    return float(math.floor(amount / 100.0) * 100)


def calculate_age_on_date(dob: date, as_on: date) -> int:
    """Calculate completed age in years as on a specific date.

    Note: Under Indian Income-tax law, a person born on 1st April is deemed
    to attain the next age on the last day of the preceding financial year.
    """
    age = as_on.year - dob.year - ((as_on.month, as_on.day) < (dob.month, dob.day))
    # CBDT Circular No. 28/2016: person born on 1 April turns 60/80 on 31 March
    if dob.month == 4 and dob.day == 1 and as_on.month == 3 and as_on.day == 31:
        age += 1
    return max(0, age)


def get_financial_year_for_date(d: date) -> str:
    """Return Indian FY label like '2024-25' for a given date."""
    if d.month >= 4:
        return f"{d.year}-{str(d.year + 1)[-2:]}"
    return f"{d.year - 1}-{str(d.year)[-2:]}"


def months_between_part_as_full(start_after: date, end_date: date) -> int:
    """Count months or part of a month strictly after `start_after` up to `end_date`.

    Example: due date 31 Jul 2026, filed 15 Sep 2026 -> Aug + part Sep = 2 months.
    Example: 31 Mar 2027 to 15 Apr 2027 -> part Apr = 1 month.
    """
    if end_date <= start_after:
        return 0
    # Start counting from the day immediately following start_after
    cur_year = start_after.year
    cur_month = start_after.month
    cur_day = start_after.day + 1
    # Normalize day overflow
    from datetime import timedelta
    first_delay_day = start_after + timedelta(days=1)
    months = (end_date.year - first_delay_day.year) * 12 + (end_date.month - first_delay_day.month)
    # Any days in the final month count as a full month
    if end_date.day >= first_delay_day.day:
        months += 1
    elif months == 0:
        months = 1
    else:
        # e.g., Apr 1 to May 1 -> 1 month + part May (2)? No, calendar month from Apr 1 to Apr 30 is 1 mo, May 1 is 2 mo.
        # In IT Act Rule 119A, "month" means English calendar month; April 1 to May 10 = 2 months.
        # Actually if first_delay_day is Apr 1 and end_date is May 10:
        # (2026-2026)*12 + (5-4) = 1; end_date.day (10) >= first_delay_day.day (1) -> +1 = 2!
        # If first_delay_day is Aug 1 and end_date is Aug 1 -> (0)+(1) = 1!
        # If first_delay_day is Aug 15 and end_date is Sep 1 -> months=1, day 1 < 15 -> 1 full calendar-ish month?
        # Wait: exact IT Rule 119A uses calendar months when starting on 1st of month.
        months += 1
    # Simplify for the common case where first_delay_day.day == 1 (1st Apr, 1st Aug, 1st Nov)
    if first_delay_day.day == 1:
        return (end_date.year - first_delay_day.year) * 12 + (end_date.month - first_delay_day.month) + 1
    return max(1, months)


def validate_pan(pan: str) -> bool:
    """Validate Indian PAN format (AAAAA9999A)."""
    import re
    if not pan:
        return False
    return bool(re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]$", pan.strip().upper()))
