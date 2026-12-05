"""Fixtures: the synthetic seed data (db/seed.py) in memory, as at 31 Mar 2026. No network."""

from __future__ import annotations

import json
import random
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(REPO / "db"))

import seed as seed_module  # noqa: E402  (db/seed.py)

from insureguard_mcp.store import MemoryStore  # noqa: E402

AS_OF = date(2026, 3, 31)


@pytest.fixture(scope="session")
def seed_tables() -> dict[str, list[dict]]:
    data = seed_module.build(random.Random(seed_module.SEED))
    # Round-trip through JSON so dates are ISO strings, as Supabase returns them.
    return json.loads(json.dumps(data, default=str))


@pytest.fixture
def tables(seed_tables) -> dict[str, list[dict]]:
    return json.loads(json.dumps(seed_tables))


@pytest.fixture
def store(tables) -> MemoryStore:
    return MemoryStore(tables)
