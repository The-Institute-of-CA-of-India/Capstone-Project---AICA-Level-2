"""
Unit tests for the compliance engine of GST_Return_Tracker.py
(due dates, filing status, portal-table parsing, sequential-filing inference).

Run:   python tests/test_engine.py        (or:  pytest tests/)
All GSTINs below are dummy numbers with valid check digits — no real taxpayer data.
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "desktop-app", "GST_Return_Tracker.py")
spec = importlib.util.spec_from_file_location("gst_app", APP)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)  # does not open the window (main() runs only when executed directly)

OV = app.DEFAULT_OVERRIDES
MONTHLY = {"gstin": "07AABCD1234E1ZA", "freq": "M"}          # Delhi
QRMP_22 = {"gstin": "27AAACX5678K1ZO", "freq": "Q"}          # Maharashtra -> 22nd
QRMP_24 = {"gstin": "06AABCM2468N1Z6", "freq": "Q"}          # Haryana -> 24th
COMP = {"gstin": "09AAAFS4321Q1ZV", "freq": "C"}             # composition dealer


def test_gstin_check_digit():
    assert app.validate_gstin("07AABCD1234E1ZA")[0]
    assert not app.validate_gstin("07AABCD1234E1ZB")[0]      # wrong check digit
    assert not app.validate_gstin("07AABCD1234E1Z")[0]       # 14 characters


def test_due_dates_regular():
    assert app.due_date(MONTHLY, "GSTR1", "2026-10", OV) == "2026-11-11"
    assert app.due_date(MONTHLY, "GSTR3B", "2026-10", OV) == "2026-11-20"
    assert app.due_date(MONTHLY, "GSTR3B", "2026-12", OV) == "2027-01-20"
    assert app.due_date(QRMP_22, "GSTR1", "2026-09", OV) == "2026-10-13"
    assert app.due_date(QRMP_22, "GSTR3B", "2026-09", OV) == "2026-10-22"
    assert app.due_date(QRMP_24, "GSTR3B", "2026-09", OV) == "2026-10-24"
    assert app.due_date(QRMP_24, "GSTR3B", "2026-08", OV) is None   # no return in a QRMP mid-quarter month


def test_due_date_extension_override():
    # N/N 01/2026-CT: March 2026 GSTR-3B extended to 21 April 2026 for monthly filers only
    assert app.due_date(MONTHLY, "GSTR3B", "2026-03", OV) == "2026-04-21"
    assert app.due_date(QRMP_22, "GSTR3B", "2026-03", OV) == "2026-04-22"


def test_due_dates_composition():
    assert app.due_date(COMP, "CMP08", "2026-09", OV) == "2026-10-18"
    assert app.due_date(COMP, "GSTR4", "2026-03", OV) == "2026-06-30"   # FY 2025-26
    assert app.due_date(COMP, "GSTR4", "2024-03", OV) == "2024-04-30"   # FY 2023-24 (old date)
    assert app.due_date(COMP, "GSTR1", "2026-09", OV) is None
    assert app.due_date(MONTHLY, "CMP08", "2026-09", OV) is None


def test_status_codes():
    data = {"clients": [MONTHLY], "overrides": OV, "checks": {}, "settings": {"warnDays": 5, "trackFrom": "2026-04"},
            "status": {"07AABCD1234E1ZA": {"GSTR1": {"2026-10": {"filed": True, "date": "2026-11-10"}},
                                           "GSTR3B": {"2026-09": {"filed": True, "date": "2026-10-25"}}}}}
    today = "2026-11-17"
    assert app.cell_state(MONTHLY, "GSTR1", "2026-10", data, today)["code"] == "filed"
    assert app.cell_state(MONTHLY, "GSTR3B", "2026-09", data, today)["code"] == "late"
    assert app.cell_state(MONTHLY, "GSTR3B", "2026-10", data, today)["code"] == "soon"      # due 20 Nov
    assert app.cell_state(MONTHLY, "GSTR3B", "2026-11", data, today)["code"] == "future"


def test_period_parsing():
    assert app.parse_period("October", "2025-2026") == "2025-10"
    assert app.parse_period("January", "2025-2026") == "2026-01"
    assert app.parse_period("Oct-Dec", "2025-26") == "2025-12"
    assert app.parse_period("Q4", "2025-26") == "2026-03"
    assert app.parse_period("102025", "") == "2025-10"


def test_portal_table_parsing():
    tables = [
        {"title": "Filing details for GSTR3B", "rows": [["Financial Year", "Tax Period", "Date of filing", "Status"],
                                                        ["2026-2027", "October", "20/11/2026", "Filed"]]},
        {"title": "Filing details for CMP08", "rows": [["Financial Year", "Tax Period", "Date of filing", "Status"],
                                                       ["2026-2027", "Jul-Sep", "17/10/2026", "Filed"]]},
        {"title": "Filing details for GSTR4", "rows": [["Financial Year", "Tax Period", "Date of filing", "Status"],
                                                       ["2025-2026", "Annual", "28/06/2026", "Filed"]]},
    ]
    got = [(e["ret"], e["key"], e["date"]) for e in app.parse_filing_tables(tables)]
    assert got == [("GSTR3B", "2026-10", "2026-11-20"), ("CMP08", "2026-09", "2026-10-17"), ("GSTR4", "2026-03", "2026-06-28")]


def test_sequential_filing_inference():
    # Portal search shows only the latest 10 returns of a year; April/May are inferred as filed
    # because a later return is filed (sec 37(4) / 39(10), from October 2022).
    data = {"clients": [MONTHLY], "checks": {}, "settings": {"warnDays": 5, "trackFrom": "2022-04"},
            "status": {"07AABCD1234E1ZA": {"GSTR3B": {"2025-06": {"filed": True, "date": "2025-07-20"}},
                                           "GSTR1": {"2025-06": {"filed": True, "date": "2025-07-11"}}}}}
    today = "2026-12-13"
    assert app.cell_state(MONTHLY, "GSTR3B", "2025-04", data, today).get("inferred")
    assert app.cell_state(MONTHLY, "GSTR1", "2025-05", data, today).get("inferred")
    assert app.cell_state(MONTHLY, "GSTR3B", "2025-08", data, today)["code"] == "unverified"


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS  {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL  {t.__name__}  {e}")
    print(f"\n{len(tests) - failed} of {len(tests)} tests passed")
    sys.exit(1 if failed else 0)
