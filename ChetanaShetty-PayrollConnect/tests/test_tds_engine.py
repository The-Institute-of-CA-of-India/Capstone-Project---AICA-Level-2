"""Monthly TDS engine tests (projection, allocation, reconciliation)."""
from datetime import date
from decimal import Decimal as Dec

from core.tds_engine import (TdsContext, MonthFigures, SalaryStructure, Declaration, compute_tds,
                             compare_regimes)

STRUCT_150K = SalaryStructure(from_index=1, basic=Dec("75000"), hra=Dec("30000"), other_regular=Dec("45000"))


def month(salary=150000, irregular=0, tds=0, basic=75000, hra=30000, pf=0):
    return MonthFigures(salary_regular=Dec(salary), irregular=Dec(irregular), tds=Dec(tds),
                        basic=Dec(basic), hra=Dec(hra), pf_vpf=Dec(pf))


def ctx(cfg, m, history=None, current=None, decl=None, **kw):
    return TdsContext(cfg=cfg, start_year=2026, month_index=m, current=current or month(),
                      history=history or {}, structures=kw.pop("structures", [STRUCT_150K]),
                      declaration=decl or Declaration(regime="new"), **kw)


# Annual 18,00,000 new regime: TI 17,25,000 -> 1,45,000 + cess 5,800 = 1,50,800
ANNUAL = Dec("150800")


def test_full_year_employee_april(cfg26):
    # Scenario 1: complete year, April: 1,50,800 / 12 = 12,566.67 -> 12,567
    r = compute_tds(ctx(cfg26, 1))
    assert r.annual_tax == ANNUAL
    assert r.remaining_periods == 12
    assert r.tds_total == Dec("12567") and r.tds_incentive == 0


def test_midyear_uses_actual_history_not_x12(cfg26):
    # November (index 8): 7 months deducted at 12,567 = 87,969; (1,50,800 - 87,969) / 5 = 12,566.2
    hist = {i: month(tds=12567) for i in range(1, 8)}
    r = compute_tds(ctx(cfg26, 8, history=hist))
    assert r.tds_prior == Dec("87969")
    assert r.tds_total == Dec("12566")
    assert r.actual_salary == Dec("1050000") and r.projected_salary == Dec("600000")


def test_year_end_reconciliation(cfg26):
    # Scenario 25: March - remaining exactly equals the balance
    hist = {i: month(tds=12567) for i in range(1, 12)}
    r = compute_tds(ctx(cfg26, 12, history=hist))
    assert r.tds_total == ANNUAL - Dec("12567") * 11
    assert sum((h.tds for h in hist.values()), Dec(0)) + r.tds_total == ANNUAL


def test_incentive_spread_method(cfg26):
    # Scenario 5: one-time incentive 1,00,000 in November
    # with incentive: TI 18,25,000 -> 1,65,000 + 6,600 = 1,71,600; incremental = 20,800
    # spread: total (1,71,600 - 87,969)/5 = 16,726.2 -> 16,726; incentive 20,800/5 = 4,160
    hist = {i: month(tds=12567) for i in range(1, 8)}
    r = compute_tds(ctx(cfg26, 8, history=hist, current=month(irregular=100000), allocation="spread"))
    assert r.annual_tax == Dec("171600")
    assert r.incremental_tax_on_irregular == Dec("20800")
    assert r.tds_incentive == Dec("4160")
    assert r.tds_normal == Dec("12566")
    assert r.tds_total == Dec("16726")


def test_incentive_incremental_method(cfg26):
    # Existing CA practice: full incremental tax in month of payment
    hist = {i: month(tds=12567) for i in range(1, 8)}
    r = compute_tds(ctx(cfg26, 8, history=hist, current=month(irregular=100000), allocation="incremental"))
    assert r.tds_incentive == Dec("20800")
    assert r.tds_normal == Dec("12566")
    assert r.tds_total == Dec("33366")


def test_recurring_incentive_projection_ytd_average(cfg26):
    # Scenario 6: incentives of 10,000 every month so far -> projected 10,000 for future months
    hist = {i: month(irregular=10000, tds=0) for i in range(1, 6)}
    r = compute_tds(ctx(cfg26, 6, history=hist, current=month(irregular=10000), projection_method="ytd_average"))
    projected = [row for row in r.rows if row.kind == "projected"]
    assert all(row.figures.irregular == Dec("10000") for row in projected)
    # annual 18,00,000 + 1,20,000 = 19,20,000 -> TI 18,45,000: 1,20,000 + 20% x 2,45,000 = 1,69,000 + 6,760
    assert r.annual_tax == Dec("175760")


def test_joining_mid_year(cfg26):
    # Scenario 2: joins 15 Oct 2026 (index 7). Months Apr-Sep not employed.
    # Oct actual 150000 x 17/31 = 82,258 (current) + Nov-Mar 5 x 1,50,000 = 8,32,258
    # TI 7,57,260 (rounded) -> 5% x 3,57,260 = 17,863 -> rebate -> nil
    cur = month(salary=82258, basic=41129, hra=16452)
    r = compute_tds(ctx(cfg26, 7, current=cur, doj=date(2026, 10, 15)))
    assert r.remaining_periods == 6
    assert all(row.kind == "not employed" for row in r.rows[:6])
    assert r.annual_tax == 0 and r.tds_total == 0


def test_resigning_during_year(cfg26):
    # Scenario 3: resigns 31 Dec 2026 -> 9 months of 1,50,000 = 13,50,000; TI 12,75,000
    # 60,000 + 15% x 75,000 = 71,250 + cess 2,850 = 74,100; Nov: 2 periods left
    hist = {i: month(tds=5000) for i in range(1, 8)}
    r = compute_tds(ctx(cfg26, 8, history=hist, dor=date(2026, 12, 31)))
    assert r.annual_tax == Dec("74100")
    assert r.remaining_periods == 2
    assert r.tds_total == (Dec("74100") - Dec("35000")) / 2


def test_salary_increment_from_january(cfg26):
    # Scenario 4: revision to 2,00,000 from January (index 10)
    # 9 x 1,50,000 + 3 x 2,00,000 = 19,50,000 -> TI 18,75,000: 1,20,000 + 20% x 2,75,000 = 1,75,000 + 7,000
    revised = SalaryStructure(from_index=10, basic=Dec("100000"), hra=Dec("40000"), other_regular=Dec("60000"))
    r = compute_tds(ctx(cfg26, 1, structures=[STRUCT_150K, revised]))
    assert r.annual_tax == Dec("182000")


def test_arrears_treated_as_irregular(cfg26):
    # Scenario 7: arrears are included in annual salary and shown as incremental (incentive) TDS
    r = compute_tds(ctx(cfg26, 1, current=month(irregular=50000)))
    assert r.incremental_tax_on_irregular > 0
    assert r.tds_incentive > 0


def test_previous_employer(cfg26):
    # Scenario 8: joins July; previous employer salary 3,00,000 with TDS 10,000
    # Annual = 3,00,000 + 9 x 1,50,000 = 16,50,000 -> TI 15,75,000: 60,000 + 15% x 3,75,000 = 1,16,250
    # + cess 4,650 = 1,20,900; remaining = 1,10,900 / 9 = 12,322.2
    decl = Declaration(regime="new", prev_employer_salary=Dec("300000"), prev_employer_tds=Dec("10000"))
    r = compute_tds(ctx(cfg26, 4, decl=decl, doj=date(2026, 7, 1)))
    assert r.annual_tax == Dec("120900")
    assert r.tds_total == Dec("12322")


def test_no_regime_declaration_defaults_to_new(cfg26):
    # Scenario 15
    r = compute_tds(ctx(cfg26, 1, decl=Declaration(regime=None)))
    assert r.regime == "new"
    assert any("statutory default" in f for f in r.flags)


def test_excess_tds_flagged_never_negative(cfg26):
    # Scenario 17: TDS deducted far exceeds liability
    hist = {i: month(tds=40000) for i in range(1, 8)}
    r = compute_tds(ctx(cfg26, 8, history=hist))
    assert r.tds_total == 0
    assert r.excess_deducted == Dec("280000") - ANNUAL
    assert any("Excess TDS" in f for f in r.flags)


def test_short_tds_caught_up(cfg26):
    # Scenario 18: nothing deducted April-October
    hist = {i: month(tds=0) for i in range(1, 8)}
    r = compute_tds(ctx(cfg26, 8, history=hist))
    assert r.tds_total == Dec("30160")       # 1,50,800 / 5
    assert any("short" in f for f in r.flags)


def test_zero_salary_month(cfg26):
    # Scenario 19: zero salary current month; projection still uses structure
    r = compute_tds(ctx(cfg26, 3, current=month(salary=0, basic=0, hra=0)))
    assert r.current_salary == 0
    assert r.tds_total >= 0


def test_old_regime_with_pf_in_80c(cfg26):
    # Scenario 13 via TDS engine: PF 1,800/month counted in 80C automatically (old regime)
    decl = Declaration(regime="old", ded_80c=Dec("100000"))
    r = compute_tds(ctx(cfg26, 1, current=month(pf=1800), decl=decl,
                        structures=[SalaryStructure(1, Dec("75000"), Dec("30000"), Dec("45000"), pf_vpf=Dec("1800"))]))
    # 80C = 1,00,000 + 21,600 PF = 1,21,600 (<1,50,000)
    assert r.tax.step("VIA") == Dec("121600")


def test_regime_comparison_tds(cfg26):
    res = compare_regimes(ctx(cfg26, 1, decl=Declaration(regime="new", ded_80c=Dec("150000"))))
    assert set(res) == {"new", "old"}
    assert res["new"].annual_tax == ANNUAL
    # old: 18,00,000 - 50,000 - 1,50,000 = 16,00,000 -> 1,12,500 + 30% x 6,00,000 = 2,92,500 + 11,700
    assert res["old"].annual_tax == Dec("304200")


def test_missing_history_flagged(cfg26):
    # strict option: months not received count as nil
    r = compute_tds(ctx(cfg26, 3, history={1: month(tds=12567)}, missing_months="nil"))
    assert any("No approved payroll found for May" in f for f in r.flags)


# ---- new client taken on in December (index 9): April-November never received -------------------------------
DEC = 9
S135 = [SalaryStructure(from_index=DEC, basic=Dec("125000"), hra=Dec("10000"))]
S170 = [SalaryStructure(from_index=DEC, basic=Dec("150000"), hra=Dec("20000"))]


def test_new_client_first_month_assumed_for_whole_year(cfg26):
    # 12 x 1,35,000 = 16,20,000 - 75,000 = 15,45,000
    # tax 20,000 + 40,000 + 15% x 3,45,000 (51,750) = 1,11,750 + cess 4,470 = 1,16,220
    # monthly share 1,16,220 / 12 = 9,685; Apr-Nov taken as deducted 8 x 9,685 = 77,480
    # December TDS (1,16,220 - 77,480) / 4 = 9,685
    r = compute_tds(ctx(cfg26, DEC, current=month(salary=135000, basic=125000, hra=10000), structures=S135))
    assert [row.kind for row in r.rows[:8]] == ["assumed"] * 8
    assert r.assumed_salary == Dec("1080000") and r.annual_tax == Dec("116220")
    assert r.assumed_tds == Dec("77480")
    assert r.tds_total == Dec("9685") and r.remaining_periods == 4
    assert any("not received: salary assumed" in f for f in r.flags)
    assert not any("No approved payroll found" in f for f in r.flags)


def test_new_client_second_case_170k(cfg26):
    # 12 x 1,70,000 = 20,40,000 - 75,000 = 19,65,000
    # 20,000 + 40,000 + 60,000 + 20% x 3,65,000 (73,000) = 1,93,000 + cess 7,720 = 2,00,720
    # share 2,00,720 / 12 = 16,726.67 -> 16,727; 8 x 16,727 = 1,33,816; (2,00,720 - 1,33,816) / 4 = 16,726
    r = compute_tds(ctx(cfg26, DEC, current=month(salary=170000, basic=150000, hra=20000), structures=S170))
    assert r.annual_tax == Dec("200720")
    assert r.tds_total == Dec("16726")


def test_new_client_catch_up_option(cfg26):
    # same as the 1,35,000 case but no TDS assumed for April-November: 1,16,220 / 4 = 29,055
    r = compute_tds(ctx(cfg26, DEC, current=month(salary=135000, basic=125000, hra=10000), structures=S135,
                        missing_months="assume_catch_up"))
    assert r.assumed_tds == 0
    assert r.tds_total == Dec("29055")


def test_new_client_next_month_uses_first_month_and_actual_tds(cfg26):
    # January (index 10): December received with TDS 9,685; April-November assumed from December
    # 1,16,220 - 8 x 9,685 - 9,685 = 29,055 over 3 months = 9,685
    hist = {DEC: month(salary=135000, basic=125000, hra=10000, tds=9685)}
    r = compute_tds(ctx(cfg26, 10, history=hist, current=month(salary=135000, basic=125000, hra=10000),
                        structures=S135))
    assert [row.kind for row in r.rows[:9]] == ["assumed"] * 8 + ["actual"]
    assert r.tds_total == Dec("9685")


def test_new_client_incentive_with_assumed_months(cfg26):
    # December incentive 1,00,000 (spread): TI 16,45,000 -> 1,29,000 + 5,160 = 1,34,160; incremental 17,940
    # share uses tax without the incentive: 9,685 x 8 = 77,480
    # total (1,34,160 - 77,480) / 4 = 14,170; incentive 17,940 / 4 = 4,485; salary 9,685
    r = compute_tds(ctx(cfg26, DEC, current=month(salary=135000, irregular=100000, basic=125000, hra=10000),
                        structures=S135))
    assert r.annual_tax == Dec("134160") and r.incremental_tax_on_irregular == Dec("17940")
    assert (r.tds_normal, r.tds_incentive) == (Dec("9685"), Dec("4485"))


def test_new_client_joined_mid_year_assumed_from_joining_date(cfg26):
    # joined 16 Oct 2026 (index 7, 16 of 31 days); first data received in December
    # Oct 1,35,000 x 16/31 = 69,677.42 -> 69,677; Nov assumed 1,35,000; Dec-Mar 4 x 1,35,000
    # salary 69,677 + 1,35,000 + 5,40,000 = 7,44,677 -> TI 6,69,677 -> 6,69,680 -> under 12 L: nil
    r = compute_tds(ctx(cfg26, DEC, current=month(salary=135000, basic=125000, hra=10000), structures=S135,
                        doj=date(2026, 10, 16)))
    assert [row.kind for row in r.rows[:8]] == ["not employed"] * 6 + ["assumed"] * 2
    assert r.rows[6].figures.salary_regular == Dec("69677")
    assert r.assumed_salary == Dec("204677")
    assert r.annual_tax == 0 and r.tds_total == 0
