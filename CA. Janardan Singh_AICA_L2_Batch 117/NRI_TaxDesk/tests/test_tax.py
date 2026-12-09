"""Tax engine.  Expected figures are worked by hand in the comments."""
from decimal import Decimal

import pytest
from conftest import dec
from independent_expected import EXPECTED, WORKINGS, evaluate

import NRI_TaxDesk as app


# -- demonstration cases against the hand-worked workbook ---------------------
@pytest.mark.parametrize("expected", EXPECTED, ids=[f"{r[0]}-{r[1]}" for r in EXPECTED])
def test_demo_cases_match_hand_worked_results(demo, expected):
    (code, fy, regime, status, salary, house, business, gains, other, gti, deductions,
     total, tax, tds, ftc, interest, net) = expected
    case = next(c for c in demo.case_list()
                if c["client_code"] == code and c["financial_year"] == fy)
    result = demo.compute(case["id"])
    assert (result["regime"], result["residential_status"]) == (regime, status)
    assert list(result["heads"].values()) == [dec(v) for v in
                                              (salary, house, business, gains, other)]
    got = [result[k] for k in ("gti", "deductions", "total_income", "gross_tax", "tds", "ftc")]
    assert got == [dec(v) for v in (gti, deductions, total, tax, tds, ftc)]
    assert result["i234b"] + result["i234c"] == dec(interest)
    assert result["net_payable"] == dec(net)
    assert not result["provisional"]


def test_hand_workings_are_arithmetically_consistent():
    for case, step, expression, value in WORKINGS:
        assert evaluate(expression) == Decimal(value), f"{case}: {step}"


# -- slabs, rebate, surcharge -------------------------------------------------
def test_empty_case_gives_zero(build):
    result = build().compute()
    assert (result["total_income"], result["gross_tax"], result["net_payable"]) == (0, 0, 0)


@pytest.mark.parametrize("income, tax", [
    ("0", "0"), ("400000", "0"),
    ("400100", "5.20"),          # 100 x 5% = 5, cess 0.20
    ("800000", "20800"),         # 20,000 x 1.04
    ("2400000", "312000"),       # 3,00,000 x 1.04
])
def test_new_regime_slab_boundaries_non_resident(build, income, tax):
    case = build()
    case.interest(income)
    assert case.compute()["gross_tax"] == dec(tax)


@pytest.mark.parametrize("status, income, rebate, tax", [
    ("ROR", 1200000, "60000", "0"),
    ("NR", 1200000, "0", "62400"),           # no rebate for a non-resident
    ("ROR", 1210000, "51500", "10400"),      # marginal relief: tax = excess 10,000 + cess
])
def test_rebate_only_for_residents(build, status, income, rebate, tax):
    case = build(status=status)
    case.interest(income)
    result = case.compute()
    assert (result["rebate"], result["gross_tax"]) == (dec(rebate), dec(tax))


def test_senior_slabs_only_for_residents_old_regime(build):
    for status, tax in (("ROR", "10400"), ("NR", "13000")):
        # resident 60+: (5,00,000-3,00,000)x5% = 10,000; NR: 12,500 (rebate not for NR)
        case = build(status=status, regime="OLD", dob="1950-01-01")
        case.interest(500000)
        result = case.compute()
        expected = Decimal(0) if status == "ROR" else dec(tax)
        assert result["gross_tax"] == expected
        assert result["slab_tax"] == dec("10000" if status == "ROR" else "12500")


def test_surcharge_and_marginal_relief(build):
    plain = build()
    plain.interest(6000000)      # slab 13,80,000 + 10% + 4% = 15,78,720
    result = plain.compute()
    assert (result["surcharge"], result["marginal_relief"]) == (138000, 0)
    assert result["gross_tax"] == 1578720
    edge = build()
    edge.interest(5010000)
    # tax 10,83,000; surcharge 1,08,300; ceiling 10,80,000 + 10,000 = 10,90,000
    result = edge.compute()
    assert result["marginal_relief"] == 101300
    assert result["gross_tax"] == 1133600


def test_surcharge_cap_on_equity_gains(build):
    case = build()
    case.gain(sale_consideration="30125000", cost="0")     # 112A: 3,00,00,000 chargeable
    result = case.compute()
    assert result["special_tax"] == 3750000
    assert result["surcharge"] == 562500                   # capped at 15%


# -- capital gains --------------------------------------------------------------
def gains(case):
    return case.compute()["capital_gains"]


@pytest.mark.parametrize("sold, term", [("2025-06-15", "Short-term"),
                                        ("2025-06-16", "Long-term")])
def test_listed_holding_period_boundary(build, sold, term):
    case = build()
    case.gain(acquisition_date="2024-06-15", transfer_date=sold)
    assert gains(case)[0]["term"] == term


def test_rules_change_on_23_july_2024(build):
    before, after = build(fy="2024-25"), build(fy="2024-25")
    common = dict(asset_class="Land / non-residential building", cost="1000000",
                  acquisition_date="2010-06-01", sale_consideration="4000000")
    before.gain(transfer_date="2024-07-22", **common)
    after.gain(transfer_date="2024-07-23", **common)
    old, new = gains(before)[0], gains(after)[0]
    # indexed cost 10,00,000 x 363 / 167 = 21,73,652.69
    assert (old["rate"], old["gain"]) == (20, dec("1826347.31"))
    assert (new["rate"], new["gain"]) == (dec("12.5"), dec("3000000"))


def test_grandfathering_and_stamp_duty_value(build):
    case = build()
    case.gain(description="old shares", acquisition_date="2015-01-01", cost="100000",
              fmv_2018="700000")
    case.gain(description="flat", asset_class="Residential house property",
              stamp_duty_value="1200000")
    shares, flat = gains(case)
    assert shares["gain"] == 300000          # cost stepped up to 7,00,000
    assert flat["gain"] == 800000            # stamp value 12,00,000 > 110%


def test_exemptions(build):
    case = build()
    case.gain(description="land", asset_class="Land / non-residential building",
              exemption_section="54F", exemption_investment="500000",
              exemption_date="2026-01-01")
    case.gain(description="late bonds", asset_class="Land / non-residential building",
              exemption_section="54EC", exemption_investment="500000",
              exemption_date="2026-04-02")
    land, late = gains(case)
    assert land["exemption"] == 300000       # 6,00,000 x 5,00,000 / 10,00,000
    assert late["exemption"] == 0 and "6-month" in " ".join(late["notes"])


def test_foreign_currency_proviso(build):
    case = build()
    case.gain(asset_class="Unlisted share", cost="100000", sale_consideration="300000",
              fx_proviso="Yes", fx_rate_acq="50", fx_rate_transfer="80")
    # (3,00,000/80 - 1,00,000/50) x 80 = 1,40,000
    row = gains(case)[0]
    assert (row["gain"], row["category"]) == (140000, "112U")


def test_chapter_xiia_and_specified_mutual_fund(build):
    case = build()
    case.gain(description="nri asset", asset_class="Unlisted share", forex_asset="Yes",
              apply_115e="Yes")
    case.gain(description="debt fund", asset_class="Debt / specified mutual fund unit",
              acquisition_date="2023-05-01")
    nri, debt = gains(case)
    assert nri["category"] == "115E"
    assert (debt["term"], debt["category"]) == ("Short-term", "slab")


def test_loss_set_off_rules(build):
    case = build()
    case.gain(description="short gain", acquisition_date="2025-04-02",
              sale_consideration="500000", cost="300000")
    case.gain(description="long loss", sale_consideration="100000", cost="250000")
    result = case.compute()
    # a long-term loss cannot reduce a short-term gain
    assert result["heads"]["Capital gains"] == 200000
    assert result["carried_forward"]["Long-term capital loss"] == 150000


def test_brought_forward_loss(build):
    case = build(bf_stcl="100000")
    case.gain(acquisition_date="2025-04-02", sale_consideration="500000", cost="300000")
    assert case.compute()["heads"]["Capital gains"] == 100000


def test_basic_exemption_shortfall_only_for_residents(build):
    resident, outsider = build(status="ROR"), build()
    for case in (resident, outsider):
        case.gain(acquisition_date="2025-04-02", sale_consideration="1400000", cost="400000")
    assert outsider.compute()["special_tax"] == 200000        # 10,00,000 x 20%
    assert resident.compute()["special_tax"] == 120000        # (10,00,000-4,00,000) x 20%


def test_transfer_outside_year_rejected(build):
    case = build()
    with pytest.raises(app.ValidationError, match="within FY"):
        case.gain(transfer_date="2026-04-01")


# -- other heads ------------------------------------------------------------------
def test_house_property_loss_by_regime(build):
    for regime, used, carried in (("OLD", -200000, 100000), ("NEW", 0, 300000)):
        case = build(regime=regime)
        case.add("house", address="A", property_type="Residential", occupancy="Let-out",
                 ownership_pct="100", interest="300000")
        case.interest(1000000)
        result = case.compute()
        assert result["heads"]["House property"] == used
        assert result["carried_forward"]["House property loss"] == carried


def test_self_occupied_and_co_ownership(build):
    case = build(regime="OLD")
    case.add("house", address="Home", property_type="Residential", occupancy="Self-occupied",
             ownership_pct="100", interest="500000")
    case.add("house", address="Let", property_type="Residential", occupancy="Let-out",
             ownership_pct="50", annual_rent="1000000")
    # let: 10,00,000 x 70% x 50% = 3,50,000; less self-occupied cap 2,00,000
    assert case.compute()["heads"]["House property"] == 150000


def test_salary_business_and_loss(build):
    case = build()
    case.add("salary", employer="E", salary_due="40000")
    assert case.compute()["heads"]["Salaries"] == 0       # standard deduction capped
    case.add("business", business_name="B", nature="Business", gross_receipts="100000",
             expenses="300000", indian_pe="Yes")
    result = case.compute()
    assert result["carried_forward"]["Business loss"] == 200000   # not set off against salary


@pytest.mark.parametrize("amount, taxable", [("50000", "0"), ("50001", "50001")])
def test_gift_threshold(build, amount, taxable):
    case = build()
    case.add("other", description="gift", income_type="Gift / receipt without consideration",
             amount=amount)
    assert case.compute()["heads"]["Other sources"] == dec(taxable)


def test_decimal_amounts_and_nre_exemption(build):
    case = build()
    case.interest("0.10")
    case.interest("0.20")
    case.interest("999999", "NRE interest")
    assert case.compute()["gti"] == Decimal("0.30")


def test_deductions_by_regime_and_residency(build):
    for regime, status, allowed in (("OLD", "NR", 150000), ("NEW", "NR", 0)):
        case = build(regime=regime, status=status)
        case.interest(1000000)
        case.add("deduction", section="80C", description="PPF", amount="200000")
        case.add("deduction", section="80U", description="disability", amount="75000")
        assert case.compute()["deductions"] == allowed


def test_deductions_never_reduce_special_rate_income(build):
    case = build(regime="OLD")
    case.gain()
    case.add("deduction", section="80C", description="x", amount="100000")
    assert case.compute()["deductions"] == 0


def test_regime_comparison(demo):
    case = next(c for c in demo.case_list() if c["client_code"] == "DEMO-002"
                and c["financial_year"] == "2025-26")
    both = demo.compare_regimes(case["id"])
    assert (both["NEW"]["gross_tax"], both["OLD"]["gross_tax"]) == (6760, 6240)


def test_multiple_years_and_copy_forward(demo):
    client = next(c for c in demo.list("client") if c["client_code"] == "DEMO-001")
    rows = demo.compare_years(client["id"])
    assert [(r["financial_year"], r["net_payable"]) for r in rows] == [
        ("2024-25", -2800), ("2025-26", -35200)]
    new_case = demo.save("case", {"financial_year": "2026-27"}, parent_id=client["id"])
    assert "Copied" in demo.copy_from_previous(new_case)
    assert demo.list("salary", new_case) and demo.list("tds", new_case) == []
    assert any(h["fy"] == "2025-26" for h in demo.list("history", new_case))


# -- DTAA and foreign tax credit ---------------------------------------------------
def treaty_case(build, **changes):
    case = build()
    case.interest(2400000)
    case.add("dtaa", **{"country": "Singapore", "category": "Interest", "treaty_rate": "10",
                        "trc": "Yes", "form10f": "Yes", "no_pe": "Yes", "conditions_met": "Yes",
                        "apply_benefit": "Yes", **changes})
    return case.compute()


def test_treaty_applied_when_every_condition_is_met(build):
    result = treaty_case(build)
    assert result["gross_tax"] == 240000           # 10% flat, no cess
    assert result["dtaa_rows"][0]["benefit"] == 72000


@pytest.mark.parametrize("field", ["trc", "form10f", "no_pe", "conditions_met",
                                   "apply_benefit"])
def test_treaty_not_automatic(build, field):
    result = treaty_case(build, **{field: "No"})
    assert result["gross_tax"] == 312000
    assert result["dtaa_rows"][0]["result"].startswith("Not applied")


def test_treaty_ignored_when_domestic_is_better(build):
    result = treaty_case(build, treaty_rate="30")
    assert result["gross_tax"] == 312000
    assert "Domestic" in result["dtaa_rows"][0]["result"]


def ftc_result(build, status="ROR", **changes):
    case = build(status=status)
    case.interest(2000000, "Foreign interest", country="United States")
    case.add("ftc", **{"country": "United States", "income_nature": "Interest",
                       "income_inr": "2000000", "foreign_tax_inr": "500000",
                       "treaty_rate": "5", **changes})
    return case.compute()


def test_ftc_limits(build):
    assert ftc_result(build)["ftc"] == 100000                  # treaty cap 5%
    full = ftc_result(build, treaty_rate="")
    assert full["ftc"] == full["gross_tax"] == 208000          # Indian tax is the ceiling
    assert full["ftc_rows"][0]["unrelieved"] == 292000
    assert ftc_result(build, disputed="Yes")["ftc"] == 0


def test_no_ftc_for_non_resident(build):
    case = build()
    case.interest(2000000)
    case.add("ftc", country="United States", income_nature="x", income_inr="100000",
             foreign_tax_inr="10000")
    assert case.compute()["ftc"] == 0


# -- interest and fee ---------------------------------------------------------------
def test_late_filing_interest_and_fee(build):
    case = build(filing_date="2026-09-10")
    case.interest(2400000)        # tax 3,12,000, nothing paid
    result = case.compute()
    assert result["late_fee"] == 5000
    assert result["i234a"] == 6240       # 3,12,000 x 1% x 2 months
    assert result["i234b"] == 18720      # Apr-Sep = 6 months


def test_advance_tax_paid_on_time_avoids_interest(build):
    case = build()
    case.interest(2400000)
    for when, amount in (("2025-06-15", 46800), ("2025-09-15", 93600),
                         ("2025-12-15", 93600), ("2026-03-15", 78000)):
        case.add("tds", record_type="Advance Tax", deductor="challan",
                 tax_amount=str(amount), tax_date=when)
    result = case.compute()
    assert (result["i234b"], result["i234c"], result["net_payable"]) == (0, 0, 0)


# -- withholding ----------------------------------------------------------------------
def analyse(service, **changes):
    record = {"payment_nature": "NRO interest", "recipient_status": "Non-Resident",
              "gross_payment": "100000", "chargeable": "Yes", "pan_available": "Yes",
              "certificate": "None", **changes}
    return app.WithholdingEngine.analyse(service.rulebook("2025-26"), record)


@pytest.mark.parametrize("changes, rate", [
    ({}, "31.20"),
    ({"payment_nature": "Dividend"}, "20.80"),
    ({"treaty_rate": "15"}, "31.20"),                                    # no TRC
    ({"treaty_rate": "15", "trc": "Yes", "form10f": "Yes", "no_pe": "Yes"}, "15"),
    ({"certificate": "Obtained", "certificate_rate": "5"}, "5"),
    ({"chargeable": "No"}, "0"),
    ({"gross_payment": "60000000", "payment_nature": "LTCG - other assets / property"},
     "14.95"),                                                           # 12.5 x 1.15 x 1.04
    ({"payment_nature": "Royalty / fees for technical services", "treaty_rate": "10",
      "trc": "Yes", "form10f": "Yes", "no_pe": "Yes", "pan_available": "No"}, "20"),
])
def test_withholding_rates(service, changes, rate):
    assert analyse(service, **changes)["rate"] == Decimal(rate)


@pytest.mark.parametrize("changes", [
    {"chargeable": "Unsure"}, {"recipient_status": "Uncertain"},
    {"recipient_status": "Resident"}, {"payment_nature": "Salary"},
    {"certificate": "Obtained"}])
def test_withholding_refuses_to_guess(service, changes):
    result = analyse(service, **changes)
    assert result["rate"] is None and result["review"]


def test_withholding_override_needs_reason(build):
    case = build()
    values = dict(payer="P", payment_nature="Rent", gross_payment="1000", chargeable="Yes",
                  applied_rate="10")
    with pytest.raises(app.ValidationError, match="Remarks"):
        case.add("withholding", **values)
    case.add("withholding", remarks="Agreed with payer", **values)
    [record] = case.service.list("withholding", case.case_id)
    assert (record["analysed_rate"], record["tds_amount"]) == ("31.20", "100.00")


# -- rule management ----------------------------------------------------------------------
def test_unconfigured_year_is_refused_then_copy_marks_unverified(build, service):
    case = build(fy="2027-28")
    with pytest.raises(app.AppError, match="No tax rules are configured"):
        case.compute()
    assert service.copy_rules_to_year("2026-27", "2027-28") > 40
    assert {r["status"] for r in service.list("rule") if r["fy"] == "2027-28"} \
        == {"UNVERIFIED"}


def test_editing_one_year_does_not_change_another(build, service):
    this_year, last_year = build(), build(fy="2024-25")
    this_year.interest(2000000)
    last_year.interest(2000000)
    before = last_year.compute()["gross_tax"]
    rule = next(r for r in service.list("rule")
                if (r["rule_key"], r["fy"], r["regime"]) == ("cess", "2025-26", "ALL"))
    service.save("rule", {"value": "5"}, rule["id"])
    assert this_year.compute()["cess"] == 10000      # 2,00,000 x 5%
    assert last_year.compute()["gross_tax"] == before


def test_not_configured_and_invalid_rules(build, service):
    case = build()
    case.interest(500000)
    rule = next(r for r in service.list("rule")
                if (r["rule_key"], r["fy"]) == ("cess", "2025-26"))
    with pytest.raises(app.ValidationError, match="JSON"):
        service.save("rule", {"value": "four"}, rule["id"])
    service.save("rule", {"status": "NOT_CONFIGURED"}, rule["id"])
    with pytest.raises(app.AppError, match="professional configuration"):
        case.compute()


def test_computation_reports_unverified_rules(demo):
    case = next(c for c in demo.case_list() if c["client_code"] == "DEMO-002")
    result = demo.compute(case["id"])
    assert any(r["status"] == "UNVERIFIED" for r in result["rules_used"])
    assert any("professional verification" in w for w in result["warnings"])


def test_indian_number_format():
    assert app.inr("12345678.5") == "1,23,45,678.50"
    assert app.inr(-100000) == "-1,00,000.00"
    assert app.inr(999) == "999.00"


# -- resident cap on land / building bought before 23-07-2024 ----------------------
def property_sale(build, status, **changes):
    case = build(status=status)
    case.interest(400000, "Other interest")          # uses up the basic exemption
    case.gain(**{"asset_class": "Residential house property", "cost": "1000000",
                 "acquisition_date": "2010-06-01", "sale_consideration": "3000000",
                 **changes})
    return case.compute()


def test_resident_tax_capped_at_20_percent_of_indexed_gain(build):
    resident = property_sale(build, "ROR")
    # indexed cost 10,00,000 x 376 / 167 = 22,51,497.01; 20% of 7,48,502.99 = 1,49,700.60
    assert resident["special_tax"] == dec("149700.60")
    assert resident["total_income"] == 2400000       # income still uses the unindexed gain
    assert property_sale(build, "NR")["special_tax"] == 250000


def test_resident_cap_ignored_when_not_beneficial(build):
    result = property_sale(build, "ROR", acquisition_date="2022-06-01", cost="500000")
    assert result["special_tax"] == 312500           # 25,00,000 x 12.5%


def test_resident_cap_not_for_assets_bought_after_cut_off(build):
    case = build(status="ROR", fy="2026-27")
    case.gain(asset_class="Residential house property", acquisition_date="2024-07-23",
              transfer_date="2026-08-01")
    assert case.compute()["capital_gains"][0]["rate"] == dec("12.5")


def test_resident_cap_flags_missing_cost_inflation_index(build):
    case = build(status="ROR", fy="2026-27")
    case.gain(asset_class="Residential house property", transfer_date="2026-08-01")
    assert any("Cost Inflation Index" in w for w in case.compute()["warnings"])


def test_official_confirmations_and_safe_refresh_of_existing_rules(service):
    def rule(key, regime="ALL"):
        return next(r for r in service.list("rule") if (r["rule_key"], r["fy"], r["regime"])
                    == (key, "2025-26", regime))

    assert rule("hp_std_pct")["status"] == "OFFICIAL"
    assert rule("salary_std_deduction", "NEW")["status"] == "OFFICIAL"
    assert rule("gift_threshold")["status"] == "UNVERIFIED"
    # Simulate an older database: one untouched stale rule and one the user edited.
    service.db.execute("UPDATE tax_rules SET status='UNVERIFIED', created_at='a', "
                       "updated_at='a' WHERE id=?", (rule("hp_std_pct")["id"],))
    edited = rule("sdv_tolerance_pct")["id"]
    service.db.execute("UPDATE tax_rules SET value='105', status='UNVERIFIED', "
                       "created_at='a', updated_at='b' WHERE id=?", (edited,))
    service.db.set_setting("rules_seeded", "1.0.0")
    service.initialise_masters()
    assert rule("hp_std_pct")["status"] == "OFFICIAL"
    assert (rule("sdv_tolerance_pct")["value"], rule("sdv_tolerance_pct")["status"]) \
        == ("105", "UNVERIFIED")
