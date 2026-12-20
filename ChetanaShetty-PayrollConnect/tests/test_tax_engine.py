"""Tax engine tests. Every expected figure is computed by hand in the comment beside it
from the slab rates enacted by the Finance Act, 2025 (carried forward for TY 2026-27)."""
from decimal import Decimal as Dec

import pytest

from core.tax_config import TaxConfigRegistry, ConfigError
from core.tax_engine import TaxInput, compute_tax, compare_regimes


def tax(cfg, **kw):
    kw.setdefault("regime", "new")
    return compute_tax(cfg, TaxInput(**kw))


# --- Scenario 9: rebate eligibility (new regime) ---------------------------------
def test_new_regime_rebate_full(cfg26):
    # 12,75,000 - 75,000 SD = 12,00,000; tax 20,000 + 40,000 = 60,000; rebate 60,000 -> nil
    r = tax(cfg26, gross_salary=1275000)
    assert r.total_income == Dec("1200000")
    assert r.tax_on_income == Dec("60000")
    assert r.rebate == Dec("60000")
    assert r.total_tax == 0


# --- Scenario 10/11: crossing the rebate threshold -> marginal relief -------------
def test_new_regime_rebate_marginal_relief(cfg26):
    # TI 12,10,000: slab tax 60,000 + 15% x 10,000 = 61,500; restricted to 10,000 (excess over 12 L)
    # cess 4% = 400 -> 10,400
    r = tax(cfg26, gross_salary=1285000)
    assert r.total_income == Dec("1210000")
    assert r.tax_on_income == Dec("61500")
    assert r.rebate == Dec("51500")
    assert r.total_tax == Dec("10400")


def test_new_regime_15_lakh(cfg26):
    # TI 14,25,000: 20,000 + 40,000 + 15% x 2,25,000 (33,750) = 93,750; cess 3,750 -> 97,500
    r = tax(cfg26, gross_salary=1500000)
    assert r.total_tax == Dec("97500")


# --- Scenario 12: surcharge and marginal relief on surcharge ----------------------
def test_surcharge_with_marginal_relief(cfg26):
    # TI 50,10,000: tax 10,80,000 + 30% x 10,000 = 10,83,000; SC 10% = 1,08,300
    # limit = tax at 50 L (10,80,000) + 10,000 = 10,90,000 -> relief 1,01,300
    # cess 4% x 10,90,000 = 43,600 -> 11,33,600
    r = tax(cfg26, gross_salary=5085000)
    assert r.total_income == Dec("5010000")
    assert r.tax_on_income == Dec("1083000")
    assert r.surcharge == Dec("108300")
    assert r.marginal_relief == Dec("101300")
    assert r.total_tax == Dec("1133600")


def test_surcharge_without_relief(cfg26):
    # TI 52,00,000: tax 11,40,000; SC 1,14,000; no relief (12,54,000 < 12,80,000); cess 50,160
    r = tax(cfg26, gross_salary=5275000)
    assert r.surcharge == Dec("114000")
    assert r.marginal_relief == 0
    assert r.total_tax == Dec("1304160")


# --- Scenario 13: old regime with deductions, HRA, PT, house property -------------
def test_old_regime_full_deductions(cfg26):
    # HRA exempt = min(2,40,000; 2,40,000 - 48,000 = 1,92,000; 50% x 4,80,000) = 1,92,000
    # Salary = 10,00,000 - 1,92,000 - 50,000 - 2,500 = 7,55,500
    # HP loss restricted to 2,00,000 -> GTI 5,55,500; VI-A: 80C 1,50,000 + 80D 25,000 = 1,75,000
    # TI 3,80,500 -> tax 5% x 1,30,500 = 6,525 -> rebate 6,525 -> nil
    r = tax(cfg26, regime="old", gross_salary=1000000, basic_da=480000, hra_received=240000,
            rent_paid=240000, metro=True, professional_tax=2500, hp_interest_self_occupied=250000,
            ded_80c=200000, ded_80d_self=30000)
    assert r.exempt_allowances == Dec("192000")
    assert r.income_from_salary == Dec("755500")
    assert r.gross_total_income == Dec("555500")
    assert r.chapter_via == Dec("175000")
    assert r.total_income == Dec("380500")
    assert r.total_tax == 0


def test_old_regime_without_house_property(cfg26):
    # TI = 7,55,500 - 1,75,000 = 5,80,500 -> 12,500 + 20% x 80,500 (16,100) = 28,600; cess 1,144
    # = 29,744 -> rounded to nearest 10 = 29,740
    r = tax(cfg26, regime="old", gross_salary=1000000, basic_da=480000, hra_received=240000,
            rent_paid=240000, metro=True, professional_tax=2500, ded_80c=200000, ded_80d_self=30000)
    assert r.total_tax == Dec("29740")


def test_old_regime_matches_ca_workbook_sample(cfg26):
    # CA workbook sample row: gross 6,98,581, old regime, no deductions.
    # Workbook shows 43,905 (unrounded). With s.288A/288B rounding: TI 6,48,580 ->
    # 12,500 + 20% x 1,48,580 = 42,216 + cess 1,688.64 = 43,904.64 -> 43,900
    r = tax(cfg26, regime="old", gross_salary=698581)
    assert r.total_income == Dec("648580")
    assert r.total_tax == Dec("43900")
    # new regime: TI 6,23,580 <= 12 L -> nil (workbook: 0)
    assert tax(cfg26, gross_salary=698581).total_tax == 0


def test_old_regime_senior_citizen(cfg26):
    # Age 65: TI 6,00,000 -> 5% x 2,00,000 + 20% x 1,00,000 = 30,000 + cess 1,200 = 31,200
    r = tax(cfg26, regime="old", gross_salary=650000, age=65)
    assert r.total_tax == Dec("31200")


# --- Scenario 14: new regime ignores old-regime deductions ------------------------
def test_new_regime_ignores_80c_and_pf(cfg26):
    a = tax(cfg26, gross_salary=1800000)
    b = tax(cfg26, gross_salary=1800000, ded_80c=150000, ded_80d_self=25000, hp_interest_self_occupied=200000,
            professional_tax=2500, rent_paid=300000, hra_received=200000, basic_da=900000)
    assert a.total_tax == b.total_tax
    assert any("not deductible under the new regime" in f for f in b.flags)


def test_employer_nps_80ccd2_new_regime(cfg26):
    # Salary 18,00,000 incl. employer NPS 1,26,000 (14% of basic 9,00,000 = 1,26,000) -> fully deductible
    # TI = 18,00,000 - 75,000 - 1,26,000 = 15,99,000 -> 60,000 + 15% x 3,99,000 = 1,19,850 + cess 4,794
    # = 1,24,644 -> 1,24,640
    r = tax(cfg26, gross_salary=1800000, basic_da=900000, employer_nps=126000)
    assert r.chapter_via == Dec("126000")
    assert r.total_tax == Dec("124640")


def test_non_resident_no_rebate(cfg26):
    # TI 10,00,000 non-resident: 20,000 + 20,000 = 40,000 + cess 1,600 = 41,600
    r = tax(cfg26, gross_salary=1075000, resident=False)
    assert r.total_tax == Dec("41600")


# --- Scenario 16: missing PAN ------------------------------------------------------
def test_missing_pan_higher_rate(cfg26):
    # Normal tax 97,500 (see 15 lakh test); 20% x 14,25,000 = 2,85,000 is higher
    r = tax(cfg26, gross_salary=1500000, pan_available=False)
    assert r.pan_206aa_applied
    assert r.total_tax == Dec("285000")


def test_missing_pan_but_no_tax(cfg26):
    r = tax(cfg26, gross_salary=900000, pan_available=False)
    assert r.total_tax == 0 and not r.pan_206aa_applied


def test_regime_comparison(cfg26):
    res = compare_regimes(cfg26, TaxInput(regime="new", gross_salary=1500000, ded_80c=150000, basic_da=600000))
    assert res["new"].total_tax == Dec("97500")
    # old: 15,00,000 - 50,000 - 1,50,000 = 13,00,000 -> 1,12,500 + 30% x 3,00,000 = 2,02,500 + cess 8,100
    assert res["old"].total_tax == Dec("210600")


# --- Scenario 29/30: configuration versions and missing configuration -------------
def test_unapproved_config_blocks_computation():
    reg = TaxConfigRegistry(approval_lookup=lambda c, h: None)
    with pytest.raises(ConfigError, match="not been approved"):
        reg.require_approved(2026)


def test_missing_year_config(registry):
    with pytest.raises(ConfigError, match="No statutory configuration"):
        registry.get(2030)


def test_two_years_loaded_with_distinct_versions(registry):
    a, b = registry.get(2025), registry.get(2026)
    assert a.year_code == "FY2025-26" and b.year_code == "TY2026-27"
    assert "Section 392" in b.salary_tds_section and "Section 192" in a.salary_tds_section
    assert a.calc_version != b.calc_version


def test_invalid_config_rejected(tmp_path):
    (tmp_path / "TY_2099_00.json").write_text('{"year_code": "TY2099-00"}', encoding="utf-8")
    reg = TaxConfigRegistry(directory=tmp_path, approval_lookup=lambda c, h: {"status": "approved"})
    assert reg.configs == {}
    assert "TY_2099_00.json" in reg.errors
