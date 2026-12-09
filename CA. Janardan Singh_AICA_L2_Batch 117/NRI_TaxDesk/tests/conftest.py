"""Shared fixtures.  Every test uses its own temporary data folder."""
import os
import shutil
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import independent_expected  # noqa: E402

import NRI_TaxDesk as app  # noqa: E402

# The extra demo artefacts are generated for the tests instead of being shipped.
FULL_DEMO = Path(tempfile.mkdtemp(prefix="ntd_demo_")) / "demo_data"


@pytest.fixture(scope="session", autouse=True)
def full_demo_package():
    app.generate_demo_package(FULL_DEMO, full=True)
    independent_expected.write(FULL_DEMO / "Expected_Tax_Computations.xlsx")
    yield FULL_DEMO
    shutil.rmtree(FULL_DEMO.parent, ignore_errors=True)


@pytest.fixture
def service(tmp_path):
    svc = app.TaxDeskService(app.AppPaths(tmp_path / "data"))
    yield svc
    svc.close()


@pytest.fixture
def demo(service):
    summary = app.DemoService(service).load()
    assert summary["failures"] == []
    return service


class Builder:
    """Create a client and tax case with a fixed residential status, then add records."""

    def __init__(self, service, status="NR", fy="2025-26", regime="NEW", dob="1985-01-01",
                 citizenship="Indian Citizen", code="T-1", **case):
        self.service = service
        self.client_id = service.save("client", {
            "client_code": code, "name": "Test Person", "country_of_residence": "Singapore",
            "dob": dob, "citizenship": citizenship})
        self.case_id = service.ensure_case(self.client_id, fy)
        # Regime, return dates and brought-forward losses are Residency Facts fields.
        facts = {"regime": regime, **case}
        if status:
            facts.update(override_status=status, override_reason="test fixture")
        if status or case or regime != "NEW":
            service.save_profile(self.case_id, facts)

    def add(self, key, **values):
        if key in ("salary", "house", "business", "capital_gain", "other"):
            defaults = {"country": "India", "accrues_in_india": "Yes",
                        "received_in_india": "Yes", "deemed_accrual": "Yes"}
            values = {**defaults, **values}
        return self.service.save(key, values, parent_id=self.case_id)

    def interest(self, amount, kind="NRO deposit interest", **extra):
        return self.add("other", description=f"{kind} {amount}", income_type=kind,
                        amount=str(amount), **extra)

    def gain(self, **values):
        base = {"description": "asset", "asset_class": "Listed equity share (STT paid)",
                "acquisition_date": "2020-01-01", "transfer_date": "2025-10-01",
                "sale_consideration": "1000000", "cost": "400000"}
        return self.add("capital_gain", **{**base, **values})

    def compute(self):
        return self.service.compute(self.case_id)


@pytest.fixture
def build(service):
    counter = {"n": 0}

    def make(**kwargs):
        counter["n"] += 1
        kwargs.setdefault("code", f"T-{counter['n']}")
        return Builder(service, **kwargs)

    return make


def dec(value):
    return Decimal(str(value))
