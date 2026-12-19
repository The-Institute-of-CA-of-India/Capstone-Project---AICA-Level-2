"""Financial-year / Tax-year handling and form-name mapping.

Income-tax Act, 2025 (in force from 1 April 2026) renames certificates:
    Form 16  -> Form 130 (salary, annual)        statement 24Q -> 138
    Form 16A -> Form 131 (non-salary, quarterly) statement 26Q -> 140, 27Q -> 144
    Form 27D -> Form 133 (TCS, quarterly)        statement 27EQ -> 143
and replaces "Financial Year / Assessment Year" with "Tax Year".

Periods up to FY 2025-26 remain under the 1961 Act, so TRACES lists them as
Form 16 / 16A with Financial Year terminology. From Tax Year 2026-27 the new
names apply. The boundary is configurable (``new_act_first_tax_year``) so it
can be adjusted if the portal's behaviour differs.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

QUARTERS = ("Q1", "Q2", "Q3", "Q4")
FORMS = ("130", "131", "133")

_LABEL_RE = re.compile(r"^\s*(\d{4})\s*[-/]\s*(\d{2}|\d{4})\s*$")

OLD_STMT_TO_NEW = {"24Q": "138", "26Q": "140", "27Q": "144", "27EQ": "143"}
NEW_STMT_TO_OLD = {v: k for k, v in OLD_STMT_TO_NEW.items()}


def parse_year(label: str) -> int:
    """'2024-25' / '2024-2025' / '2024' -> 2024 (start year)."""
    label = str(label).strip()
    if label.isdigit() and len(label) == 4:
        return int(label)
    m = _LABEL_RE.match(label)
    if not m:
        raise ValueError(f"Invalid financial year '{label}'. Use format 2024-25.")
    start = int(m.group(1))
    end = m.group(2)
    end_full = int(end) if len(end) == 4 else (start // 100) * 100 + int(end)
    if end_full != start + 1 and not (len(end) == 2 and int(end) == (start + 1) % 100):
        raise ValueError(f"Invalid financial year '{label}': years must be consecutive.")
    return start


def year_label(start: int) -> str:
    return f"{start}-{(start + 1) % 100:02d}"


def normalize(label: str) -> str:
    return year_label(parse_year(label))


def current_fy_start(today: _dt.date | None = None) -> int:
    today = today or _dt.date.today()
    return today.year if today.month >= 4 else today.year - 1


def available_years(first: str, extra_future: int = 1, custom: list[str] | None = None,
                    today: _dt.date | None = None) -> list[str]:
    start = parse_year(first)
    end = current_fy_start(today) + max(0, int(extra_future))
    years = {year_label(y) for y in range(start, end + 1)}
    for c in custom or []:
        try:
            years.add(normalize(c))
        except ValueError:
            continue
    return sorted(years, key=parse_year)


def year_range(a: str, b: str) -> list[str]:
    s, e = sorted((parse_year(a), parse_year(b)))
    return [year_label(y) for y in range(s, e + 1)]


@dataclass(frozen=True)
class PortalForm:
    """How a (form, year, statement) combination is named on TRACES."""

    form: str            # "130" or "131" (application's canonical id)
    year: str            # "2025-26"
    new_act: bool        # True => Income-tax Act 2025 terminology
    portal_name: str     # "Form 16A" / "Form 131"
    year_term: str       # "Financial Year" / "Tax Year"
    statement: str       # statement type as shown on portal: "26Q" / "140"

    @property
    def folder_label(self) -> str:
        legacy = {"130": "16", "131": "16A", "133": "27D"}[self.form]
        if self.new_act:
            return f"Form {self.form}"
        return f"Form {self.form} (Form {legacy} - {self.statement})"


def portal_form(form: str, year: str, statement: str, new_act_first: str = "2026-27") -> PortalForm:
    form = str(form).replace("Form", "").strip()
    if form not in FORMS:
        raise ValueError(f"Unknown form {form}")
    new_act = parse_year(year) >= parse_year(new_act_first)
    stmt = statement.upper().strip()
    if new_act:
        stmt = OLD_STMT_TO_NEW.get(stmt, stmt)
        name = f"Form {form}"
        term = "Tax Year"
    else:
        stmt = NEW_STMT_TO_OLD.get(stmt, stmt)
        name = {"130": "Form 16", "131": "Form 16A", "133": "Form 27D"}[form]
        term = "Financial Year"
    return PortalForm(form, normalize(year), new_act, name, term, stmt)


def quarter_applicable(form: str, quarter: str) -> bool:
    """Salary certificate (Form 16 / 130) is annual - generated from the Q4 statement."""
    return not (form == "130" and quarter != "Q4")


def default_statements(form: str, form131_types: list[str] | None = None) -> list[str]:
    if form == "130":
        return ["24Q"]
    if form == "133":
        return ["27EQ"]
    out: list[str] = []
    for s in form131_types or ["26Q"]:
        s = NEW_STMT_TO_OLD.get(s.upper().strip(), s.upper().strip())
        if s in ("26Q", "27Q") and s not in out:
            out.append(s)
    return out or ["26Q"]
