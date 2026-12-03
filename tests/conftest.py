import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
# isolate all app data in a temporary folder before any gstrecon import
os.environ["GST_RECON_HOME"] = tempfile.mkdtemp(prefix="gstrecon_test_")

SAMPLES = ROOT / "sample_data"


@pytest.fixture(scope="session")
def sample_files():
    return {"8a": SAMPLES / "Sample_GSTR-8A.xlsx", "tally": SAMPLES / "Sample_Tally_Purchase_Register.xlsx",
            "clients": SAMPLES / "Sample_Client_Master.xlsx"}


@pytest.fixture()
def sides(sample_files):
    from gstrecon import dataset as D
    T = D.apply_mapping(D.new_file(sample_files["tally"].read_bytes(), sample_files["tally"].name, "T"))
    G = D.apply_mapping(D.new_file(sample_files["8a"].read_bytes(), sample_files["8a"].name, "G"))
    return T, G


@pytest.fixture()
def db(tmp_path):
    from gstrecon.db import Database
    return Database(tmp_path / "t.db")
