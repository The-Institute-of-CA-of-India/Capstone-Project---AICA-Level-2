"""Financial-year / tax-year helpers.

Internally a year is identified by its *start year* (2026 -> April 2026 to March 2027)
and months are identified by an FY index 1..12 (1 = April ... 12 = March).
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime

MONTH_NAMES = ["April", "May", "June", "July", "August", "September", "October",
               "November", "December", "January", "February", "March"]
MONTH_ABBR = [m[:3] for m in MONTH_NAMES]


def fy_label(start_year: int) -> str:
    """2026 -> '2026-27'."""
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def year_code(start_year: int) -> str:
    """Year code used by the tax configuration files.

    Years starting on/after 1 April 2026 fall under the Income-tax Act, 2025 ('Tax Year'),
    earlier years under the Income-tax Act, 1961 ('Financial Year').
    """
    prefix = "TY" if start_year >= 2026 else "FY"
    return f"{prefix}{fy_label(start_year)}"


def parse_fy(label: str) -> int:
    """'2026-27', 'TY2026-27', 'FY 2026-27' -> 2026."""
    digits = "".join(ch if ch.isdigit() or ch == "-" else " " for ch in label).split()
    for token in digits:
        head = token.split("-")[0]
        if len(head) == 4:
            return int(head)
    raise ValueError(f"Cannot parse financial year from {label!r}")


def fy_of(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def fy_month_index(calendar_month: int) -> int:
    """Calendar month (1..12) -> FY index (April=1 ... March=12)."""
    return (calendar_month - 4) % 12 + 1


def calendar_month(fy_index: int) -> int:
    return (fy_index + 2) % 12 + 1


def calendar_year(start_year: int, fy_index: int) -> int:
    return start_year if fy_index <= 9 else start_year + 1


def month_days(start_year: int, fy_index: int) -> int:
    return calendar.monthrange(calendar_year(start_year, fy_index), calendar_month(fy_index))[1]


def month_start(start_year: int, fy_index: int) -> date:
    return date(calendar_year(start_year, fy_index), calendar_month(fy_index), 1)


def month_end(start_year: int, fy_index: int) -> date:
    return date(calendar_year(start_year, fy_index), calendar_month(fy_index), month_days(start_year, fy_index))


def month_label(start_year: int, fy_index: int) -> str:
    return f"{MONTH_NAMES[fy_index - 1]} {calendar_year(start_year, fy_index)}"


def month_index_from_name(name: str) -> int:
    key = name.strip()[:3].lower()
    for i, abbr in enumerate(MONTH_ABBR, start=1):
        if abbr.lower() == key:
            return i
    raise ValueError(f"Unknown month {name!r}")


def fy_end(start_year: int) -> date:
    return date(start_year + 1, 3, 31)


def age_on(dob: date | None, on: date) -> int | None:
    if not dob:
        return None
    years = on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
    return years


def to_date(value) -> date | None:
    """Accept date, datetime, ISO string, dd-mm-yyyy, 'March 01, 2021', Excel serial."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        if 1 < value < 80000:  # Excel serial (1900 date system)
            from datetime import timedelta
            return date(1899, 12, 30) + timedelta(days=int(value))
        return None
    text = str(value).strip()
    if not text or text in ("-", "--"):
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%B %d, %Y", "%b %d, %Y",
                "%d-%b-%Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        num = float(text)
        return to_date(num)
    except ValueError:
        pass
    raise ValueError(f"Unrecognised date {value!r}")


@dataclass(frozen=True)
class Period:
    start_year: int
    fy_index: int

    @property
    def label(self) -> str:
        return month_label(self.start_year, self.fy_index)

    @property
    def days(self) -> int:
        return month_days(self.start_year, self.fy_index)
