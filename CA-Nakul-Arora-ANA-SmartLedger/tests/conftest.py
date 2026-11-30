import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules.config import ScrutinyConfig  # noqa: E402
from modules.data_loader import apply_mapping, suggest_mapping  # noqa: E402
from modules.demo_data import generate_demo_ledger  # noqa: E402
from modules.exception_engine import run_scrutiny, summarise  # noqa: E402
from modules.validator import validate_ledger  # noqa: E402


@pytest.fixture
def cfg():
    return ScrutinyConfig(period_start=date(2025, 4, 1), period_end=date(2026, 3, 31))


def validate(raw: pd.DataFrame):
    mapping = suggest_mapping(list(raw.columns))
    return validate_ledger(apply_mapping(raw, mapping), mapping)


@pytest.fixture(scope="session")
def demo():
    ledger, expected = generate_demo_ledger()
    return ledger, expected


@pytest.fixture
def demo_result(demo, cfg):
    ledger, expected = demo
    v = validate(ledger)
    findings = run_scrutiny(v.clean_df, cfg, v.available_fields)
    findings = findings.assign(review_status="Pending", reviewer_remarks="")
    return v, findings, summarise(v.clean_df, findings), expected


def make_ledger(rows):
    """rows: list of (date, voucher, ledger, party, narration, debit, credit)."""
    return pd.DataFrame(rows, columns=["Date", "Voucher No", "Ledger Name", "Party Name", "Narration", "Debit", "Credit"])
