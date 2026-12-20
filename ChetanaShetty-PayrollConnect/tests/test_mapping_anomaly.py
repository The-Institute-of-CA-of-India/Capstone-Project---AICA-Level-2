"""Column mapping (scenario 29) and anomaly detection (scenario 30)."""
import random

from core import anomaly_detection as ad
from core.column_mapping import suggest, suggest_all


def test_client_headings_map_with_group_disambiguation():
    heads = ["Emp. Code", "Name of the Employee", "PAN", "Basic", "HRA", "Gross", "Basic", "HRA", "Gross",
             "Incentive", "TDS", "Net Salary"]
    groups = ["", "", "", "FIXED SALARY", "FIXED SALARY", "FIXED SALARY", "EARNED SALARY", "EARNED SALARY",
              "EARNED SALARY", "", "", ""]
    t = [s.target for s in suggest_all(heads, groups=groups)]
    assert t[:3] == ["emp_code", "name", "pan"]
    assert t[3:6] == ["fixed_basic", "fixed_hra", "fixed_gross"]
    assert t[6:9] == ["earned_basic", "earned_hra", "earned_gross"]
    assert t[9] == "incentives" and t[11] == "net_pay"


def test_variant_headings_and_unknown_column():
    assert suggest("Employee Code").target == "emp_code"
    assert suggest("Prof. Tax").target == "professional_tax"
    s = suggest("Canteen coupons xyz")
    assert s.target is None and s.confidence < 0.6


def test_remembered_mapping_wins():
    s = suggest("Spl Allw", remembered={"Spl Allw": "earned_other_allowance"})
    assert s.target == "earned_other_allowance" and s.confidence == 1.0


def test_remembered_mapping_keeps_fixed_and_earned_apart():
    from core.column_mapping import memory_key
    heads = ["Emp. Code", "Conveyance", "Basic", "Conveyance", "Basic", "Spl Allw"]
    groups = ["", "FIXED SALARY", "FIXED SALARY", "EARNED SALARY", "EARNED SALARY", ""]
    # memory saved by an older version under the bare heading: one entry for both Conveyance columns
    old = {"Conveyance": "holiday_days", "Basic": "earned_basic", "Spl Allw": "earned_other_allowance"}
    t = [s.target for s in suggest_all(heads, old, groups)]
    assert t == ["emp_code", "fixed_conveyance", "fixed_basic", "earned_conveyance", "earned_basic",
                 "earned_other_allowance"]
    # memory saved now: keyed by group + heading, so each column keeps its own confirmed field
    new = {memory_key(h, g): x for h, g, x in zip(heads, groups, ["emp_code", "fixed_conveyance", "fixed_basic",
                                                                   "holiday_days", "earned_basic", "bonus"])}
    s = suggest_all(heads, new, groups)
    assert [x.target for x in s] == ["emp_code", "fixed_conveyance", "fixed_basic", "holiday_days",
                                     "earned_basic", "bonus"]
    assert all(x.reason.startswith("Previously confirmed") for x in s)
    # a remembered field never lands on two columns
    clash = {memory_key("Conveyance", "FIXED SALARY"): "holiday_days",
             memory_key("Conveyance", "EARNED SALARY"): "holiday_days"}
    t = [x.target for x in suggest_all(heads, clash, groups)]
    assert t[1] == "holiday_days" and t[3] == "earned_conveyance"


def _row(eid, code, gross, inc=0, tds=0, ded=1800, status="Active"):
    return {"employee_id": eid, "emp_code": code, "earned_gross": gross + inc, "incentives": inc,
            "tds_normal": tds, "tds_incentive": 0, "total_deductions": ded + tds,
            "net_pay": gross + inc - ded - tds, "paid_days": 30, "month_days": 30, "emp_status": status}


def test_rule_based_anomalies_are_explained():
    hist = {1: [_row(1, "E1", 40000) for _ in range(6)], 2: [_row(2, "E2", 30000, inc=2000) for _ in range(6)],
            3: [_row(3, "E3", 50000) for _ in range(6)]}
    cur = [_row(1, "E1", 60000), _row(2, "E2", 30000, inc=90000), _row(3, "E3", 50000, status="Inactive")]
    cur[0]["pan_key"] = cur[2]["pan_key"] = "ABCPE1234F"
    kinds = {(i["employee_id"], i["kind"]) for i in ad.rule_checks(cur, hist)}
    assert (1, "salary_increase") in kinds
    assert (2, "high_incentive") in kinds
    assert (3, "inactive_paid") in kinds
    assert (1, "possible_duplicate") in kinds and (3, "possible_duplicate") in kinds
    for item in ad.rule_checks(cur, hist):
        assert item["explanation"].startswith(("E1", "E2", "E3"))


def test_isolation_forest_flags_outlier_only_with_enough_history():
    rng = random.Random(1)
    hist = {i: [_row(i, f"E{i}", 30000 + rng.randint(-500, 500)) for _ in range(6)] for i in range(1, 11)}
    cur = [_row(i, f"E{i}", 30000) for i in range(1, 10)] + [_row(10, "E10", 30000, inc=400000, ded=20000)]
    res = ad.detect(cur, hist)
    assert res["model_used"] and res["training_rows"] == 60
    flagged = {i["employee_id"] for i in res["items"] if i["method"] == "statistical"}
    assert 10 in flagged
    small = ad.detect(cur, {1: hist[1]})
    assert not small["model_used"]
    assert not [i for i in small["items"] if i["method"] == "statistical"]
