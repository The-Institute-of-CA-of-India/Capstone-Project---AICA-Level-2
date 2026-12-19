"""Download selection: common FY x quarter matrix + per-client overrides.

Stored JSON shape (both for 'common' and 'client:<id>' scopes)::

    {"matrix": {"2024-25": ["Q1", "Q2"], "2025-26": ["Q1","Q2","Q3","Q4"]},
     "forms": ["130", "131"],
     "override": true}            # client scope only; false => follow common

The resolver turns the selection into concrete jobs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import years
from .database import Database


@dataclass
class Selection:
    matrix: dict[str, list[str]] = field(default_factory=dict)
    forms: list[str] = field(default_factory=lambda: ["130", "131", "133"])
    override: bool = False

    # -- (de)serialisation ------------------------------------------------------
    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "Selection":
        if not d:
            return cls()
        matrix = {}
        for fy, qs in (d.get("matrix") or {}).items():
            try:
                fy_n = years.normalize(fy)
            except ValueError:
                continue
            qs = sorted({q for q in qs if q in years.QUARTERS})
            if qs:
                matrix[fy_n] = qs
        forms = [f for f in d.get("forms", ["130", "131"]) if f in years.FORMS]
        return cls(matrix=matrix, forms=forms, override=bool(d.get("override", False)))

    def to_dict(self) -> dict[str, Any]:
        return {"matrix": {k: sorted(v) for k, v in self.matrix.items() if v},
                "forms": list(self.forms), "override": self.override}

    # -- editing helpers -----------------------------------------------------------
    def set_cell(self, fy: str, quarter: str, on: bool) -> None:
        qs = set(self.matrix.get(fy, []))
        (qs.add if on else qs.discard)(quarter)
        if qs:
            self.matrix[fy] = sorted(qs)
        else:
            self.matrix.pop(fy, None)

    def is_on(self, fy: str, quarter: str) -> bool:
        return quarter in self.matrix.get(fy, [])

    def select_years(self, fys: list[str], quarters: list[str] | None = None) -> None:
        for fy in fys:
            self.matrix[fy] = sorted(set(quarters or years.QUARTERS))

    def clear(self) -> None:
        self.matrix.clear()

    def describe(self) -> str:
        if not self.matrix:
            return "Nothing selected"
        parts = []
        for fy in sorted(self.matrix, key=years.parse_year):
            qs = self.matrix[fy]
            parts.append(f"{fy}: {'All quarters' if len(qs) == 4 else ', '.join(qs)}")
        return "; ".join(parts)


@dataclass(frozen=True)
class Job:
    client_id: int
    client_name: str
    tan: str
    fy: str
    quarter: str
    form: str
    statement: str


def common(db: Database) -> Selection:
    return Selection.from_dict(db.load_selection("common"))


def for_client(db: Database, client_id: int) -> Selection:
    return Selection.from_dict(db.load_selection(f"client:{client_id}"))


def effective(db: Database, client_row) -> Selection:
    """Client override wins only when explicitly enabled."""
    own = for_client(db, client_row["id"])
    base = own if own.override else common(db)
    # Excel 'Download Form 130/131' flags act as a ceiling on what may be downloaded.
    allowed = [f for f in base.forms if f"form{f}" in client_row.keys() and client_row[f"form{f}"]]
    return Selection(matrix=dict(base.matrix), forms=allowed, override=own.override)


def resolve(db: Database, client_ids: list[int], form131_default: list[str],
            new_act_first: str = "2026-27", all_forms: bool = False) -> tuple[list[Job], list[str]]:
    """all_forms=True: every form the client is enabled for (Excel flags), ignoring the form ticks."""
    """Return (jobs, notes). Notes explain skipped/not-applicable combinations."""
    jobs: list[Job] = []
    notes: list[str] = []
    for cid in client_ids:
        c = db.client(cid)
        if not c or c["deleted"]:
            continue
        if not c["active"]:
            notes.append(f"{c['name']}: inactive - skipped")
            continue
        sel = effective(db, c)
        if all_forms:
            sel.forms = [f for f in years.FORMS if f"form{f}" in c.keys() and c[f"form{f}"]]
        if not sel.forms:
            notes.append(f"{c['name']}: no form selected / allowed")
            continue
        stypes = [s for s in (c["form131_statements"] or "").split(",") if s] or form131_default
        for fy in sorted(sel.matrix, key=years.parse_year):
            for q in sel.matrix[fy]:
                for form in sel.forms:
                    if not years.quarter_applicable(form, q):
                        continue
                    stmts = years.default_statements(form, stypes)
                    if years.parse_year(fy) >= years.parse_year(new_act_first):
                        stmts = stmts[:1]  # new portal: one 'All PANs' request covers 140 and 144
                    for st in stmts:
                        jobs.append(Job(c["id"], c["name"], c["tan"], fy, q, form, st))
        if any(q != "Q4" for qs in sel.matrix.values() for q in qs) and "130" in sel.forms:
            notes.append(f"{c['name']}: Form 130/16 is annual - only Q4 selections are used for it")
    return jobs, notes
