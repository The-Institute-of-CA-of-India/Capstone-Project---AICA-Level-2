import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.tax_config import TaxConfigRegistry  # noqa: E402


@pytest.fixture(scope="session")
def registry():
    approved = lambda code, h: {"status": "approved"}
    return TaxConfigRegistry(approval_lookup=approved)


@pytest.fixture(scope="session")
def cfg26(registry):
    return registry.require_approved(2026)


@pytest.fixture(scope="session")
def cfg25(registry):
    return registry.require_approved(2025)
