"""Duplicate detection, each exception rule, risk classification and exposure calculations."""
from dataclasses import replace

from conftest import make_ledger, validate
from modules.exception_engine import classify_risk, run_scrutiny, summarise


def cats_for(findings, source_row):
    return set(findings.loc[findings["source_row"] == source_row, "category"])


def test_demo_matches_expected_results_exactly(demo_result):
    _, findings, _, expected = demo_result
    got = set(zip(findings["source_row"], findings["category"]))
    want = set(zip(expected["source_row"], expected["expected_category"]))
    assert got == want, f"missing={want - got} extra={got - want}"


def test_every_category_present_in_demo(demo_result):
    _, findings, _, _ = demo_result
    assert findings["category"].nunique() == 10


def test_duplicate_detection(cfg):
    raw = make_ledger([("01-04-2025", "V1", "Rent", "Landlord", "Rent Apr", "45000.50", ""),
                       ("01-04-2025", "V2", "Rent", "landlord ", "Rent Apr", "45000.50", ""),
                       ("01-04-2025", "V3", "Rent", "Landlord", "Rent Apr", "45000.50", ""),
                       ("02-04-2025", "V4", "Rent", "Landlord", "Rent Apr", "45000.50", ""),  # different date
                       ("01-04-2025", "V5", "Rent", "Landlord", "Rent Apr", "45000.51", "")])  # different amount
    f = run_scrutiny(validate(raw).clean_df, cfg)
    dups = f[f["category"] == "DUPLICATE"]
    assert sorted(dups["source_row"]) == [3, 4]  # first occurrence (row 2) is the reference, not flagged
    assert "3 identical entries" in dups.iloc[0]["reason"]


def test_individual_rules(cfg):
    rows = [("07-04-2025", f"V{i}", "Office", "Shop", "Stationery", f"{1000 + i}.25", "") for i in range(8)]
    rows += [
        ("08-04-2025", "V20", "Office", "Shop", "", "1100.10", ""),                       # missing narration
        ("09-04-2025", "", "Office", "Shop", "Paper", "1100.20", ""),                      # missing voucher
        ("10-04-2025", "V22", "Office", "Shop", "Laptop", "25000.30", ""),                 # large
        ("11-04-2025", "V23", "Purchases", "Mill", "Cloth", "60000", ""),                  # round
        ("12-04-2025", "V24", "Office", "Shop", "Paper", "1100.40", ""),                   # Saturday
        ("14-04-2025", "V25", "Office", "Shop", "School fees for son", "1100.50", ""),     # personal
        ("15-04-2025", "V26", "Office", "Shop", "Paper", "-1100.60", ""),                  # negative
        ("16-04-2025", "V27", "Office", "Shop", "Paper", "1100.70", "300.10"),             # both
        ("16-04-2026", "V28", "Office", "Shop", "Paper", "1100.80", ""),                   # out of period
    ]
    f = run_scrutiny(validate(make_ledger(rows)).clean_df, cfg)
    expected = {10: {"MISSING_NARRATION"}, 11: {"MISSING_VOUCHER"}, 12: {"LARGE_AMOUNT"}, 13: {"ROUND_AMOUNT", "LARGE_AMOUNT"},  # sole Purchases entry -> compared with overall median
               
                14: {"WEEKEND"}, 15: {"PERSONAL_EXPENSE"}, 16: {"NEGATIVE_AMOUNT"}, 17: {"BOTH_DR_CR"},
                18: {"OUT_OF_PERIOD"}}
    for row, cats in expected.items():
        assert cats_for(f, row) == cats, (row, cats_for(f, row))
    assert set(f["source_row"]) == set(expected)  # clean rows not flagged


def test_thresholds_are_configurable(cfg):
    raw = make_ledger([("07-04-2025", "V1", "Purchases", "Mill", "Cloth", "60000", "")])
    df = validate(raw).clean_df
    assert "ROUND_AMOUNT" in set(run_scrutiny(df, cfg)["category"])
    assert run_scrutiny(df, replace(cfg, round_threshold=75_000)).empty
    assert run_scrutiny(df, replace(cfg, enabled_checks=("WEEKEND",))).empty


def test_risk_classification_escalates_at_materiality():
    assert classify_risk("WEEKEND", 5_000, 100_000) == "Low"
    assert classify_risk("WEEKEND", 100_000, 100_000) == "Medium"
    assert classify_risk("ROUND_AMOUNT", 200_000, 100_000) == "High"
    assert classify_risk("DUPLICATE", 200_000, 100_000) == "High"  # capped


def test_finding_fields_complete(demo_result):
    _, f, _, _ = demo_result
    for col in ["finding_id", "txn_reference", "category_label", "amount", "risk", "reason", "procedure"]:
        assert f[col].notna().all() and (f[col].astype(str) != "").all()
    assert f["finding_id"].is_unique and f["finding_id"].iloc[0] == "EXC-0001"


def test_exposure_not_double_counted(cfg):
    # One Sunday, round, narration-less transaction -> 3 findings, exposure counted once.
    raw = make_ledger([("14-09-2025", "V1", "Purchases", "Mill", "", "250000", ""),
                       ("15-09-2025", "V2", "Purchases", "Mill", "Cloth", "1234.56", "")])
    df = validate(raw).clean_df
    f = run_scrutiny(df, cfg)
    s = summarise(df, f)
    assert s["total_exceptions"] == 3
    assert s["flagged_transactions"] == 1
    assert s["unique_exposure"] == 250000
    assert s["gross_flagged_amount"] == 750000
    assert s["multi_exception_transactions"] == 1
    assert (f["exceptions_on_txn"] == 3).all()


def test_demo_summary_metrics(demo_result):
    v, f, s, expected = demo_result
    assert s["total_transactions"] == len(v.clean_df) == 504
    assert s["total_exceptions"] == len(expected)
    assert s["flagged_transactions"] == expected["source_row"].nunique()
    exp_exposure = expected.drop_duplicates("source_row")["amount"].sum()
    assert round(s["unique_exposure"], 2) == round(exp_exposure, 2)
    assert s["unique_exposure"] < s["gross_flagged_amount"]
    assert s["high_risk_exceptions"] + s["medium_risk_exceptions"] + s["low_risk_exceptions"] == s["total_exceptions"]
