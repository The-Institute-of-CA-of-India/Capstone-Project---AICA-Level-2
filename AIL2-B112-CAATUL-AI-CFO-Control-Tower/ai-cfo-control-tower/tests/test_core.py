"""
Core logic test suite — run with: pytest tests/test_core.py -v

Covers: data integrity of the synthetic generator, detection recall/precision on the
journal auditor, correctness of variance/ratio math, cash flow forecasting, input
validation (missing/invalid columns), and that the AI layer never raises regardless of
whether Gemini is configured.
"""
import json
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import ai_commentary as ac
from core import cashflow as cf
from core import journal_auditor as ja
from core import mis_variance as mv
from core import synthetic_data as sd

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "sample")
FIXTURES_DIR = os.path.dirname(__file__)


@pytest.fixture(scope="module")
def gl_and_exceptions():
    return sd.generate_general_ledger(2025, 9, n_entries=480)


@pytest.fixture(scope="module")
def sample_gl():
    return pd.read_excel(os.path.join(SAMPLE_DIR, "General_Ledger_Sep2025.xlsx"),
                          sheet_name="General Ledger", skiprows=1)


# --- Synthetic data integrity ---

def test_gl_is_balanced(gl_and_exceptions):
    gl_df, _ = gl_and_exceptions
    assert abs(gl_df["Debit_Amount"].sum() - gl_df["Credit_Amount"].sum()) < 0.01


def test_every_voucher_balances(gl_and_exceptions):
    gl_df, _ = gl_and_exceptions
    per_voucher = gl_df.groupby("Voucher_No").apply(
        lambda d: d["Debit_Amount"].sum() - d["Credit_Amount"].sum(), include_groups=False)
    assert (per_voucher.abs() < 0.01).all()


def test_sample_files_exist():
    expected = ["General_Ledger_Sep2025.xlsx", "Trial_Balance_Sep2025.xlsx",
                "PL_Current_Sep2025.xlsx", "PL_Previous_Aug2025.xlsx",
                "Budget_vs_Actual_Sep2025.xlsx", "Customer_Ageing_Sep2025.xlsx",
                "Vendor_Ageing_Sep2025.xlsx", "Cashflow_Inputs_Sep2025.xlsx"]
    for f in expected:
        assert os.path.exists(os.path.join(SAMPLE_DIR, f)), f"missing sample file: {f}"


# --- Module 1: Journal Entry Auditor ---

def test_validate_gl_catches_missing_columns():
    bad = pd.DataFrame({"Date": [], "Ledger_Name": []})
    problems = ja.validate_gl(bad)
    assert problems and "Voucher_No" in problems[0]


def test_validate_gl_accepts_good_file(sample_gl):
    assert ja.validate_gl(sample_gl) == []


def test_audit_catches_most_planted_exceptions(sample_gl):
    with open(os.path.join(FIXTURES_DIR, "_fixtures_answer_key.json")) as f:
        key = json.load(f)
    planted = {e["voucher_no"] for e in key["planted_exceptions"]}

    result = ja.run_audit(sample_gl)
    detected = set(result["exceptions"]["Voucher_No"])
    recall = len(planted & detected) / len(planted)
    assert recall >= 0.9, f"recall too low: {recall:.0%}"


def test_audit_precision_is_reasonable(sample_gl):
    """Flagged rows should be a small minority of total entries — otherwise the report
    is noise, not a usable exception list."""
    result = ja.run_audit(sample_gl)
    flag_rate = result["summary"]["total_flagged"] / result["summary"]["total_entries"]
    assert flag_rate < 0.15


def test_audit_handles_empty_gl():
    empty = pd.DataFrame(columns=ja.REQUIRED_COLUMNS)
    problems = ja.validate_gl(empty)
    assert problems  # empty file should be flagged, not silently processed


# --- Module 2: MIS & Variance Analyst ---

def test_validate_pl_catches_missing_columns():
    assert mv.validate_pl(pd.DataFrame({"Head": []})) != []


def test_period_over_period_classifies_adverse_cost_increase():
    cur = pd.DataFrame([{"Head": "Other Operating Expenses", "Amount_INR": -1_000_000}])
    prev = pd.DataFrame([{"Head": "Other Operating Expenses", "Amount_INR": -500_000}])
    out = mv.period_over_period(cur, prev)
    row = out[out["Head"] == "Other Operating Expenses"].iloc[0]
    assert row["Movement"] == "Adverse"  # cost got bigger (more negative) = adverse


def test_period_over_period_classifies_favourable_revenue_increase():
    cur = pd.DataFrame([{"Head": "Revenue from Operations", "Amount_INR": 1_100_000}])
    prev = pd.DataFrame([{"Head": "Revenue from Operations", "Amount_INR": 1_000_000}])
    out = mv.period_over_period(cur, prev)
    row = out[out["Head"] == "Revenue from Operations"].iloc[0]
    assert row["Movement"] == "Favourable"


def test_key_ratios_computed_correctly():
    pl = pd.DataFrame([
        {"Head": "Total Income", "Amount_INR": 1_000_000},
        {"Head": "Gross Profit", "Amount_INR": 500_000},
        {"Head": "EBITDA", "Amount_INR": 200_000},
        {"Head": "Profit Before Tax (PBT)", "Amount_INR": 100_000},
    ])
    ratios = mv.key_ratios(pl)
    assert ratios["Gross Margin %"] == 50.0
    assert ratios["EBITDA Margin %"] == 20.0
    assert ratios["PBT Margin %"] == 10.0


# --- Module 3: Cash Flow & Working Capital ---

def test_validate_ageing_catches_missing_columns():
    assert cf.validate_ageing(pd.DataFrame({"Name": []})) != []


def test_forecast_flags_known_shortfall_week():
    sample_cf = os.path.join(SAMPLE_DIR, "Cashflow_Inputs_Sep2025.xlsx")
    opening = pd.read_excel(sample_cf, sheet_name="Opening Balance", skiprows=1).iloc[0, 0]
    weekly = pd.read_excel(sample_cf, sheet_name="Weekly Forecast Inputs", skiprows=1)
    forecast = cf.thirteen_week_forecast(float(opening), weekly)
    assert forecast["Below_Minimum_Threshold"].any(), "expected the planted shortfall week to be flagged"


def test_major_customer_exposure_flags_planted_anchors():
    cust = pd.read_excel(os.path.join(SAMPLE_DIR, "Customer_Ageing_Sep2025.xlsx"),
                          sheet_name="Customer Ageing", skiprows=1)
    major = cf.major_customer_exposures(cust)
    assert "Civic Municipal Corporation" in set(major["Name"])


# --- AI commentary: must never raise, regardless of Gemini availability ---

def test_ai_commentary_never_raises_without_gemini():
    r1 = ac.explain_journal_exceptions({"total_entries": 10, "total_flagged": 2, "high": 1,
                                         "medium": 1, "low": 0}, "preview")
    r2 = ac.explain_variances("csv", {"EBITDA Margin %": 20.0}, "csv")
    r3 = ac.explain_cashflow("csv", ["rec1"], {"total_receivables": 100})
    r4 = ac.cfo_assistant_answer("What are the risks?", "bundle")
    for r in (r1, r2, r3, r4):
        assert r.text  # always returns *something*, never crashes, never empty
        assert r.source in ("gemini", "offline")


def test_ai_availability_status_reports_reason():
    status = ac.availability_status()
    assert "available" in status
    if not status["available"]:
        assert status["reason"]
