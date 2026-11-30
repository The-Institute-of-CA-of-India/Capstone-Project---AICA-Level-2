"""Valid uploads, invalid/incomplete uploads and column mapping."""
import io

import pandas as pd
import pytest

from conftest import make_ledger, validate
from modules.data_loader import LedgerLoadError, apply_mapping, read_ledger_file, suggest_mapping
from modules.validator import parse_amount, validate_ledger


def test_valid_csv_upload(demo):
    ledger, _ = demo
    raw = read_ledger_file(ledger.to_csv(index=False).encode(), "ledger.csv")
    v = validate(raw)
    assert v.is_valid and not v.errors
    assert v.info["rows_valid"] == len(ledger)
    assert {"voucher_no", "party", "narration"} <= v.available_fields


def test_valid_xlsx_upload(demo):
    ledger, _ = demo
    buf = io.BytesIO()
    ledger.to_excel(buf, index=False)
    v = validate(read_ledger_file(buf.getvalue(), "ledger.xlsx"))
    assert v.is_valid and v.info["rows_valid"] == len(ledger)


def test_flexible_column_mapping():
    raw = pd.DataFrame({"Txn Date": ["01-04-2025"], "Vch No": ["V1"], "Account Name": ["Rent"],
                        "Vendor": ["X"], "Description": ["Rent"], "Dr Amount": ["1,000"], "Cr Amount": [""]})
    m = suggest_mapping(list(raw.columns))
    assert m == {"date": "Txn Date", "voucher_no": "Vch No", "ledger": "Account Name", "party": "Vendor",
                 "narration": "Description", "debit": "Dr Amount", "credit": "Cr Amount"}
    v = validate_ledger(apply_mapping(raw, m), m)
    assert v.is_valid and v.clean_df.loc[0, "debit"] == 1000.0


@pytest.mark.parametrize("text,expected", [("1,23,456.50", 123456.5), ("(500)", -500.0), ("", 0.0),
                                           ("₹ 2,000", 2000.0), ("abc", None), (-75, -75.0)])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


def test_unsupported_and_empty_files():
    with pytest.raises(LedgerLoadError):
        read_ledger_file(b"data", "ledger.pdf")
    with pytest.raises(LedgerLoadError):
        read_ledger_file(b"", "ledger.csv")
    with pytest.raises(LedgerLoadError):
        read_ledger_file(b"Date,Debit\n", "ledger.csv")


def test_missing_required_columns():
    raw = pd.DataFrame({"Narration": ["x"], "Party": ["y"]})
    m = suggest_mapping(list(raw.columns))
    v = validate_ledger(apply_mapping(raw, m), m)
    assert not v.is_valid
    assert any("Required column" in e for e in v.errors)


def test_duplicate_source_mapping_rejected():
    raw = pd.DataFrame({"Date": ["01-04-2025"], "Ledger": ["Rent"], "Amount": ["10"]})
    m = {"date": "Date", "ledger": "Ledger", "debit": "Amount", "credit": "Amount",
         "voucher_no": None, "party": None, "narration": None}
    assert not validate_ledger(apply_mapping(raw, m), m).is_valid


def test_bad_rows_excluded_with_warnings():
    raw = make_ledger([("01-04-2025", "V1", "Rent", "A", "Rent", "100", ""),
                       ("not a date", "V2", "Rent", "A", "Rent", "100", ""),
                       ("03-04-2025", "V3", "Rent", "A", "Rent", "abc", ""),
                       ("04-04-2025", "V4", "Rent", "A", "Rent", "200", "")])
    v = validate(raw)
    assert v.is_valid and v.info["rows_valid"] == 3 and v.info["rows_excluded"] == 1
    assert any("unreadable dates" in w for w in v.warnings)
    assert any("could not be read" in w for w in v.warnings)


def test_mostly_invalid_file_fails():
    raw = make_ledger([("x", "V1", "Rent", "A", "", "1", "")] * 5 + [("01-04-2025", "V2", "Rent", "A", "", "1", "")])
    assert not validate(raw).is_valid


def test_optional_columns_unmapped_skip_checks(cfg):
    from modules.exception_engine import run_scrutiny
    raw = pd.DataFrame({"Date": ["01-04-2025", "02-04-2025"], "Ledger": ["Rent", "Rent"],
                        "Debit": ["100", "200"], "Credit": ["", ""]})
    v = validate(raw)
    assert v.is_valid and any("Voucher Number" in w for w in v.warnings)
    f = run_scrutiny(v.clean_df, cfg, v.available_fields)
    assert not f["category"].isin(["MISSING_VOUCHER", "MISSING_NARRATION"]).any()
