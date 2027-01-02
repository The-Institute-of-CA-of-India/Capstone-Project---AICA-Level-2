"""One or more tests for every check. Test data is created inside this file."""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook
import io

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine as E

CUT = dt.date(2026, 9, 30)


def E_gstin(first14):
    return first14 + E.gstin_check_digit(first14)


def base():
    party = lambda code, name, kind, gstin, pan: [code, name, kind, gstin, pan, "Tamil Nadu", "1 Test Street", "600001"]
    return {
        "masters": [party("S1", "Alpha Supplies", "Supplier", E_gstin("33ZZZCA0001Z1Z"), "ZZZCA0001Z"),
                    party("C1", "Omega Retail", "Customer", E_gstin("33ZZZCO0002Z1Z"), "ZZZCO0002Z")],
        "tb": [["Debtors", "Assets", 500, 0], ["Creditors", "Liabilities", 0, 300], ["Capital", "Capital", 0, 200]],
        "mapping": [["Debtors", "1200", "AR"], ["Creditors", "2100", "AP"], ["Capital", "3100", "Capital"]],
        "ap": [["S1", "B1", dt.date(2026, 9, 1), dt.date(2026, 10, 1), 300]],
        "ar": [["C1", "I1", dt.date(2026, 9, 1), dt.date(2026, 10, 1), 500]],
    }


def run(data):
    tables = {}
    for k, rows in data.items():
        columns = E.columns_for(k)
        rows = [list(r) + [""] * (len(columns) - len(r)) for r in rows]
        df = pd.DataFrame(rows, columns=columns, dtype=object)
        tables[k] = E.apply_columns(df, k, E.auto_columns(df, k))
    return E.run_checks(tables, CUT, "Creditors", "Debtors", 1.0)


def rules(data):
    return set(run(data)["findings"].rule_id)


def test_clean_data_is_ready():
    result = run(base())
    assert result["status"] == "Ready" and result["findings"].empty


def cell(key, row, col, value):
    def change(d):
        d[key][row][E.DATASETS[key][1].index(col)] = value
    return change


def add(key, row):
    return lambda d: d[key].append(row)


def coded(edit):
    """Give every ledger a legacy code and account type, then apply one change."""
    def change(d):
        d["tb"] = [r + [f"00{i}0"] for i, r in enumerate(d["tb"], 1)]
        kinds = ["Asset", "Liability", "Equity"]
        d["mapping"] = [r + [f"00{i}0", kinds[i - 1]] for i, r in enumerate(d["mapping"], 1)]
        edit(d)
    return change


def set_map(row, column, value):
    return lambda d: d["mapping"][row].__setitem__(E.columns_for("mapping").index(column), value)


CASES = [
    ("LM-03", coded(set_map(0, "legacy_ledger", "Trade Debtors"))),
    ("LM-04", coded(lambda d: (set_map(0, "legacy_ledger", "Bank Loan")(d), set_map(0, "account_type", "Liability")(d)))),
    ("LM-05", coded(set_map(0, "legacy_account_code", "9999"))),
    ("LM-06", coded(set_map(0, "legacy_account_code", ""))),
    ("MD-01", cell("masters", 0, "address", "")),
    ("MD-02", add("masters", ["S2", "Alpha Supplies", "Supplier", E_gstin("33ZZZCA0001Z1Z"), "ZZZCA0001Z", "Tamil Nadu", "1 Test Street", "600001"])),
    ("MD-03", add("masters", ["S2", "A.lpha Supplies Private Limited", "Supplier", "", "", "Tamil Nadu", "9 Other Road", "600002"])),
    ("MD-04", cell("masters", 0, "gstin", "33ABC")),
    ("MD-05", cell("masters", 0, "pan", "ABC12")),
    ("MD-06", cell("masters", 0, "pin_code", "6000")),
    ("MD-07", cell("masters", 0, "pan", "ZZZCB0009Z")),
    ("MD-08", cell("masters", 0, "state", "Kerala")),
    ("MD-09", cell("masters", 0, "gstin", "33ZZZCA0001Z1Z" + ("0" if E.gstin_check_digit("33ZZZCA0001Z1Z") != "0" else "1"))),
    ("LM-00", cell("mapping", 0, "account_description", "")),
    ("LM-01", cell("mapping", 0, "new_erp_account", "")),
    ("LM-02", add("mapping", ["Capital", "3200", "Other"])),
    ("TB-00", cell("tb", 0, "group", "")),
    ("TB-01", cell("tb", 2, "credit", 100)),
    ("TB-02", cell("mapping", 0, "new_erp_account", "")),
]
for p, k in (("AP", "ap"), ("AR", "ar")):
    party = "S1" if k == "ap" else "C1"
    CASES += [
        (f"{p}-00", cell(k, 0, "due_date", "")),
        (f"{p}-01", add(k, [party, "B1" if k == "ap" else "I1", dt.date(2026, 9, 2), dt.date(2026, 10, 2), 1])),
        (f"{p}-02", cell(k, 0, "party_code", "C1" if k == "ap" else "S1")),
        (f"{p}-03", cell(k, 0, "invoice_date", "31-09-2026")),
        (f"{p}-03", cell(k, 0, "invoice_date", dt.date(2026, 10, 1))),
        (f"{p}-04", cell(k, 0, "due_date", dt.date(2026, 8, 1))),
        (f"{p}-05", cell(k, 0, "amount", 0)),
        (f"{p}-06", cell(k, 0, "amount", 1000)),
    ]


@pytest.mark.parametrize("rule,change", CASES)
def test_rule(rule, change):
    data = base()
    change(data)
    assert rule in rules(data)


def test_every_rule_has_a_test():
    assert {r for r in E.RULES if not r.startswith("CO-")} == {r for r, _ in CASES}


def test_tolerance_boundary():
    data = base()
    data["ap"][0][4] = 301
    assert "AP-06" not in rules(data)
    data["ap"][0][4] = 301.01
    assert "AP-06" in rules(data)


def test_same_pan_in_another_state_is_not_duplicate():
    data = base()
    data["masters"].append(["S2", "Alpha Supplies", "Supplier", E_gstin("29ZZZCA0001Z1Z"), "ZZZCA0001Z", "Karnataka", "2 Road", "560001"])
    assert "MD-03" not in rules(data)


def test_outputs_and_compare():
    good = run(base())
    for blob in (E.correction_file(good), E.signoff_excel(good, "A", "B"), E.signoff_word(good, "A", "B"), E.erp_export(good)):
        assert len(blob) > 1000
    data = base()
    data["masters"][0][6] = ""
    bad = run(data)
    with pytest.raises(ValueError):
        E.erp_export(bad)
    as_run = lambda r: {"findings": r["findings"].to_dict("records")}
    cleared, new, still = E.compare_runs(as_run(bad), as_run(good))
    assert len(cleared) == 1 and new.empty and still.empty


def test_source_text_cannot_become_a_formula():
    data = base()
    data["masters"][0][1] = "=1+1"
    ws = load_workbook(io.BytesIO(E.erp_export(run(data))))["Suppliers"]
    assert ws["B2"].data_type == "s"


def test_files_are_recognised():
    frame = lambda key, names=None: pd.DataFrame(columns=names or E.DATASETS[key][1])
    assert E.detect("a.xlsx", frame("masters")) == "masters"
    assert E.detect("b.xlsx", frame("tb")) == "tb"
    assert E.detect("c.xlsx", frame("mapping", ["tally_ledger", "oracle_natural_account", "account_description"])) == "mapping"
    assert E.detect("4 AP open invoices.xlsx", frame("ap")) == "ap"
    assert E.detect("5 AR open invoices.xlsx", frame("ar")) == "ar"
    assert E.detect("invoices.xlsx", frame("ar")) is None


def test_correct_check_digit_passes():
    assert "MD-09" not in rules(base())


def test_codes_that_match_are_clean_and_keep_leading_zeros():
    d = base()
    coded(lambda x: None)(d)
    result = run(d)
    assert result["findings"].empty
    assert result["clean"]["ledgers"][0]["code"] == "0010"


def test_same_name_under_two_codes_and_merged_accounts_are_allowed():
    d = base()
    def change(x):
        x["tb"][0][2] = 400
        x["tb"].append(["Debtors", "Assets", 100, 0, "0040"])
        x["mapping"].append(["Debtors", "1200", "AR", "0040", "Asset"])
    coded(change)(d)
    assert "LM-02" not in rules(d) and "TB-00" not in rules(d) and "TB-02" not in rules(d)


def test_suggestions_are_listed_but_never_applied():
    d = base()
    d["tb"].append(["Debtors Export", "Assets", 0, 0])
    result = run(d)
    assert E.suggestions(result)[0][:3] == ["Debtors Export", "", "1200"]
    assert "LM-01" in set(result["findings"].rule_id)


def test_suggestion_never_crosses_account_type():
    out = E.suggest([("Loan to Director", "", "Loans and Advances (Asset)")],
                    [("Loan from Director", "Unsecured Loans", "2500", "Loan")])
    assert out[0][2] == ""


def test_rule_list_and_cross_reference():
    import io
    result = run(base())
    assert load_workbook(io.BytesIO(E.rules_file()))["Rules"].max_row == len(E.RULES) + 1
    assert "Code cross-reference" in load_workbook(io.BytesIO(E.signoff_excel(result, "A", "B"))).sheetnames
