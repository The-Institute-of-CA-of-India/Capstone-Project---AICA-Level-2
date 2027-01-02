"""Tests for the segmented chart of accounts checks."""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import coa


def base():
    seg = lambda bu, na, cc="0000", pg="000", ic="0000": [bu, "101", na, cc, pg, ic, "0000", "000"]
    return {
        "tb": [["Bank", "Bank Accounts", 100, 0], ["Sales", "Sales Accounts", 0, 160], ["Rent", "Indirect Expenses", 60, 0]],
        "map": [["Bank"] + seg("1000", "11000001"), ["Sales"] + seg("1000", "45000000", pg="P10"),
                ["Rent"] + seg("1000", "61000001", cc="CC10")],
        "values": [["business_unit", "1000", ""], ["business_unit", "2000", ""], ["cost_centre", "CC10", ""], ["product_group", "P10", ""]],
    }


def run(d):
    f = lambda k: pd.DataFrame(d[k], columns=coa.FILES[k][1], dtype=object)
    return coa.run(f("tb"), f("map"), f("values"))


def put(row, column, value):
    def change(d):
        d["map"][row][coa.FILES["map"][1].index(column)] = value
    return change


def tb(row, column, value):
    def change(d):
        d["tb"][row][coa.FILES["tb"][1].index(column)] = value
    return change


def intercompany_mismatch(d):
    put(0, "intercompany", "2000")(d)


CASES = [
    ("CO-00", tb(0, "debit", "abc")),
    ("CO-01", lambda d: d["map"].pop(0)),
    ("CO-02", lambda d: d["map"].append(list(d["map"][0]))),
    ("CO-03", put(0, "natural_account", "")),
    ("CO-04", put(0, "location", "1")),
    ("CO-05", put(0, "business_unit", "9999")),
    ("CO-06", put(0, "natural_account", "91000001")),
    ("CO-07", put(0, "natural_account", "21000001")),
    ("CO-08", put(2, "cost_centre", "0000")),
    ("CO-09", put(1, "product_group", "000")),
    ("CO-10", put(0, "cost_centre", "CC10")),
    ("CO-11", put(0, "intercompany", "1000")),
    ("CO-12", put(0, "business_unit", "2000")),
    ("CO-13", tb(0, "debit", 90)),
    ("CO-14", intercompany_mismatch),
]


def test_clean_data_and_combination():
    r = run(base())
    assert r["status"] == "Ready" and r["findings"].empty
    assert "1000-101-11000001-0000-000-0000-0000-000" in [b["combination"] for b in r["balances"]]
    for target in ("Fusion", "EBS"):
        assert len(coa.load_file(r, target, dt.date(2026, 9, 30))) > 1000


@pytest.mark.parametrize("rule,change", CASES)
def test_rule(rule, change):
    d = base()
    change(d)
    assert rule in set(run(d)["findings"].rule_id)


def test_no_load_file_when_not_ready():
    d = base()
    d["map"].pop(0)
    with pytest.raises(ValueError):
        coa.load_file(run(d), "Fusion", dt.date(2026, 9, 30))


def _f(columns):
    return pd.DataFrame(columns=columns)


def test_upload_guidance():
    import engine as E
    cols = lambda k: E.DATASETS[k][1]
    for key in ("map", "values", "structure"):
        level, message = coa.upload_problem("x.xlsx", _f(coa.FILES[key][1]))
        assert level == "reject" and "8 Oracle COA" in message
    for key in E.DATASETS:
        assert coa.upload_problem("4 AP invoices.xlsx", _f(cols(key)), key) is None
    assert coa.upload_problem("x.xlsx", _f(["foo", "bar"]))[0] == "reject"
    assert coa.upload_problem("x.xlsx", _f(["foo"]), "tb")[0] == "reject"
    assert "looks like" in coa.upload_problem("x.xlsx", _f(cols("masters")), "tb")[1]
    assert coa.upload_problem("x.xlsx", _f(["ledger", "group", "debit", "Cr Amount"]), "tb")[0] == "warn"


def test_oracle_trial_balance_rejected_on_tab_1():
    row = ["1000-101-11000000-0000-000-0000-0000-000", "x", 1, 0]
    df = pd.DataFrame([row], columns=["ledger", "group", "debit", "credit"])
    level, message = coa.upload_problem("1 Segmented TB.xlsx", df, "tb")
    assert level == "reject" and "8 Oracle COA" in message


def coded_run(edit):
    d = base()
    tb = pd.DataFrame(d["tb"], columns=coa.FILES["tb"][1], dtype=object)
    mp = pd.DataFrame(d["map"], columns=coa.FILES["map"][1], dtype=object)
    codes = ["0010", "0020", "0030"]
    tb["account_code"], mp["legacy_account_code"] = codes, codes
    edit(tb, mp)
    values = pd.DataFrame(d["values"], columns=coa.FILES["values"][1], dtype=object)
    return set(coa.run(tb, mp, values)["findings"].rule_id)


@pytest.mark.parametrize("rule, table, column, value", [
    ("CO-15", "map", "legacy_ledger", "Current Account"),
    ("CO-17", "map", "legacy_account_code", "9999"),
    ("CO-18", "tb", "account_code", ""),
])
def test_code_rules(rule, table, column, value):
    def edit(tb, mp):
        {"tb": tb, "map": mp}[table].loc[0, column] = value
    assert rule in coded_run(edit)


def test_name_and_series_both_differ_is_high():
    def edit(tb, mp):
        mp.loc[0, "legacy_ledger"] = "Loan"
        mp.loc[0, "natural_account"] = "21000001"
    assert "CO-16" in coded_run(edit)


def test_matching_codes_are_clean():
    assert coded_run(lambda tb, mp: None) == set()


def test_suggestion_signoff_and_cross_reference():
    d = base()
    d["tb"].append(["Rents", "Indirect Expenses", 0, 0])
    result = run(d)
    ledger, _, account = result["suggestions"][0][:3]
    assert ledger == "Rents" and account == "61000001"
    assert len(result["xref"]) == 3
    assert coa.signoff_excel(result, "A", "B", {}) and coa.signoff_word(result, "A", "B", {})
