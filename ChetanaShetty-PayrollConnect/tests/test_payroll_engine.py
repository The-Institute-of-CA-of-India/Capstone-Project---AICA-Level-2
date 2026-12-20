"""Monthly salary computation: proration, leave without pay (scenario 20), rounding and invalid values."""
from decimal import Decimal as Dec

import pytest

from core.payroll_engine import MonthlyInput, ProrationPolicy, compute_month

FIXED = {"basic": 25000, "hra": 10000, "supplementary": 10450, "conveyance": 3300, "medical": 1250,
         "other_allowance": 0}          # fixed gross 50,000


def test_full_month():
    r = compute_month(MonthlyInput(30, Dec(30), FIXED))
    assert r.fixed_gross == 50000 and r.earned_gross == 50000 and r.net_pay == 50000


def test_leave_without_pay_prorates_each_component():
    # 30-day month, 3 days LWP -> 27 paid days; each component x 27/30, rounded to nearest rupee
    r = compute_month(MonthlyInput(30, Dec(27), FIXED, lwp_days=Dec(3)))
    assert r.earned == {"basic": 22500, "hra": 9000, "supplementary": 9405, "conveyance": 2970, "medical": 1125,
                        "other_allowance": 0}
    assert r.earned_gross == 45000


def test_lwp_31_day_month_rounding():
    # 31-day month, 29.5 paid days: basic 25000 x 29.5/31 = 23790.32 -> 23790
    r = compute_month(MonthlyInput(31, Dec("29.5"), FIXED))
    assert r.earned["basic"] == 23790
    assert r.earned["hra"] == 9516            # 9516.13
    assert r.earned["supplementary"] == 9944  # 10450 x 29.5 / 31 = 9944.35


def test_prorate_gross_method_absorbs_rounding():
    pol = ProrationPolicy(method="prorate_gross")
    r = compute_month(MonthlyInput(31, Dec("29.5"), FIXED), pol)
    assert r.earned_salary == 47581          # 50000 x 29.5 / 31 = 47580.65 -> 47581, components add up exactly
    assert sum(r.earned.values()) == r.earned_salary


def test_component_not_prorated():
    pol = ProrationPolicy(prorate={"basic": True, "hra": True, "supplementary": True, "conveyance": False,
                                   "medical": True, "other_allowance": True})
    r = compute_month(MonthlyInput(30, Dec(15), FIXED), pol)
    assert r.earned["conveyance"] == 3300 and r.earned["basic"] == 12500


def test_additional_earnings_and_deductions():
    r = compute_month(MonthlyInput(30, Dec(30), FIXED, earnings={"incentives": 8000, "holiday_payment": 1667},
                                   deductions={"pf": 1800, "esi": 0, "lwf": 10, "advance_recovery": 2000}))
    assert r.irregular_total == 8000
    assert r.earned_gross == 59667
    assert r.deductions_ex_tds == 3810
    r.apply_tds(Dec(1200), Dec(800))
    assert r.total_deductions == 5810 and r.net_pay == 53857


def test_invalid_attendance_rejected():
    with pytest.raises(ValueError, match="exceed"):
        compute_month(MonthlyInput(30, Dec(31), FIXED))
    with pytest.raises(ValueError, match="negative"):
        compute_month(MonthlyInput(30, Dec(-1), FIXED))
    with pytest.raises(ValueError):
        compute_month(MonthlyInput(0, Dec(0), FIXED))


def test_negative_amounts_warned():
    r = compute_month(MonthlyInput(30, Dec(30), FIXED, earnings={"bonus": -500}, deductions={"pf": -10}))
    assert len(r.warnings) == 2
