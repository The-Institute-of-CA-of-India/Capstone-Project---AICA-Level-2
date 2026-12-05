"""Read-only access to the InsureGuard tables.

A Store returns whole tables as lists of dicts. The data set is small (a few
hundred rows), so the tools work on full tables in Python, which keeps every
tool testable with an in-memory copy of the seed data. Nothing here writes.
"""

from __future__ import annotations

from typing import Any, Protocol

TABLES = (
    "policies", "policy_classes", "brokers", "insurers", "policy_layers", "premium_history",
    "claims", "claim_payments", "policy_analyses", "renewal_tasks",
)


class StoreError(Exception):
    """The database could not be read."""


class Store(Protocol):
    def table(self, name: str) -> list[dict[str, Any]]: ...


class MemoryStore:
    """Tables held in memory (tests, or a snapshot)."""

    def __init__(self, tables: dict[str, list[dict[str, Any]]]):
        self._tables = tables

    def table(self, name: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self._tables.get(name, [])]


class SupabaseStore:
    """Reads Supabase tables with select only, a page of 1,000 rows at a time."""

    PAGE = 1000

    def __init__(self, url: str, key: str):
        from supabase import create_client

        self._db = create_client(url, key)
        self._cache: dict[str, list[dict[str, Any]]] = {}

    def table(self, name: str) -> list[dict[str, Any]]:
        if name not in TABLES:
            raise StoreError(f"Unknown table {name}.")
        if name in self._cache:
            return self._cache[name]
        rows: list[dict[str, Any]] = []
        start = 0
        while True:
            try:
                res = self._db.table(name).select("*").range(start, start + self.PAGE - 1).execute()
            except Exception as e:  # network, auth, missing table
                code = getattr(e, "code", None)
                if code in ("PGRST205", "42P01"):
                    rows = []  # table not created yet (an optional migration)
                    break
                raise StoreError(f"Could not read {name} from Supabase.") from e
            rows.extend(res.data or [])
            if len(res.data or []) < self.PAGE:
                break
            start += self.PAGE
        self._cache[name] = rows
        return rows


def make_store(settings) -> Store:
    """A fresh Supabase store per tool call, so every answer reflects current data."""
    if not settings.supabase_configured:
        raise StoreError("Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env.")
    return SupabaseStore(settings.supabase_url, settings.supabase_key)
