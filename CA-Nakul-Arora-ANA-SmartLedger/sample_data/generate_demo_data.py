"""Regenerate the synthetic demonstration ledger and its expected-results file.

Usage:  python sample_data/generate_demo_data.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules.demo_data import DEMO_ENTITY, generate_demo_ledger  # noqa: E402

if __name__ == "__main__":
    ledger, expected = generate_demo_ledger()
    out = ROOT / "sample_data"
    ledger.to_csv(out / "demo_ledger.csv", index=False)
    ledger.to_excel(out / "demo_ledger.xlsx", index=False, sheet_name="Ledger")
    expected.to_csv(out / "expected_results.csv", index=False)
    print(f"{DEMO_ENTITY}: {len(ledger)} transactions, {len(expected)} expected exceptions "
          f"on {expected['source_row'].nunique()} transactions")
    print(expected["expected_category"].value_counts().to_string())
