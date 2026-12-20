import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app  # noqa: E402


def case(margin=None, **kw):
    inp = app.indiamart_case()
    if margin is not None:
        inp["ebitda_margin"] = margin
    inp.update(kw)
    return inp


def test_base_case():
    res = app.run_test(case())
    assert res["value_in_use"] == pytest.approx(631.88, abs=0.01)
    assert res["carrying"] == pytest.approx(562.23, abs=0.001)
    assert res["headroom"] == pytest.approx(69.65, abs=0.01)
    assert res["impairment"] == 0


def test_low_margin_impairment():
    res = app.run_test(case(margin=0.10))
    assert res["value_in_use"] == pytest.approx(182.30, abs=0.01)
    assert res["impairment"] == pytest.approx(379.93, abs=0.01)
    assert res["goodwill_after"] == pytest.approx(32.30, abs=0.01)
    assert res["allocation"]["other"] == 0


def test_r_not_above_g_rejected():
    for r in (0.04, 0.03):
        with pytest.raises(app.ImpairmentInputError, match="greater than terminal growth"):
            app.run_test(case(discount_rate=r))


def test_negative_cash_flows_warn_and_floor():
    res = app.run_test(case(margin=0.01))
    assert res["rows"][-1]["Cash flow"] < 0
    assert res["warnings"]
    assert res["recoverable"] >= 0
    # loss never exceeds carrying amount
    assert res["impairment"] <= res["carrying"] + 1e-9
    assert sum(res["allocation"].values()) == pytest.approx(res["impairment"])


def test_zero_cash_flows():
    inp = case(margin=0.0, capex_pct=0.0, wc_pct=0.0)
    res = app.run_test(inp)
    assert res["value_in_use"] == pytest.approx(0)
    assert res["impairment"] == pytest.approx(res["carrying"])
    assert res["goodwill_after"] == pytest.approx(0)
    assert res["warnings"]


def test_fvlcd_higher_wins():
    res = app.run_test(case(margin=0.10, fvlcd=500.0))
    assert res["recoverable"] == 500.0
    assert res["basis"].startswith("Fair value")
    assert res["impairment"] == pytest.approx(62.23)


def test_allocation_across_several_assets():
    assets = {"goodwill": 100.0, "intangibles": 50.0, "ppe": 150.0, "nwc": 0.0, "other": 100.0}
    # loss 200: goodwill 100, remaining 100 pro rata over 50/150/100 (300)
    a = app.allocate_loss(assets, 200.0)
    assert a["loss"]["goodwill"] == 100.0
    assert a["loss"]["intangibles"] == pytest.approx(100 * 50 / 300)
    assert a["loss"]["ppe"] == pytest.approx(100 * 150 / 300)
    assert a["loss"]["other"] == pytest.approx(100 * 100 / 300)
    assert sum(a["loss"].values()) == pytest.approx(200.0)


def test_allocation_respects_floors_and_zero():
    assets = {"goodwill": 10.0, "intangibles": 50.0, "ppe": 50.0, "nwc": 0.0, "other": 0.0}
    # ppe cannot go below 45 -> max 5; the rest re-spreads to intangibles
    a = app.allocate_loss(assets, 40.0, floors={"ppe": 45.0})
    assert a["loss"]["goodwill"] == 10.0
    assert a["loss"]["ppe"] == pytest.approx(5.0)
    assert a["loss"]["intangibles"] == pytest.approx(25.0)
    assert a["unallocated"] == pytest.approx(0)
    # loss bigger than everything -> nothing below zero, remainder unallocated
    b = app.allocate_loss(assets, 500.0)
    assert all(b["loss"][k] <= assets[k] + 1e-9 for k in assets)
    assert b["unallocated"] == pytest.approx(500 - 110)


def test_break_even_gives_zero_headroom():
    inp = case()
    r = app.breakeven_discount_rate(inp)
    m = app.breakeven_margin(inp)
    assert r > inp["discount_rate"]
    assert m < inp["ebitda_margin"]
    assert app.headroom_for(inp, discount_rate=r) == pytest.approx(0, abs=1e-6)
    assert app.headroom_for(inp, ebitda_margin=m) == pytest.approx(0, abs=1e-6)


def test_sensitivity_centre_matches_base():
    inp = case()
    base = app.run_test(inp)["headroom"]
    s1 = app.sensitivity_rate_vs_growth(inp)
    s2 = app.sensitivity_margin_vs_growth(inp)
    assert s1["grid"][2][2] == pytest.approx(base)
    assert s2["grid"][2][2] == pytest.approx(base)


def test_csv_round_trip():
    inp = case()
    back = app.inputs_from_csv(app.inputs_to_csv(inp))
    assert app.run_test(back)["headroom"] == pytest.approx(app.run_test(inp)["headroom"])


def test_csv_missing_keys():
    with pytest.raises(app.ImpairmentInputError):
        app.inputs_from_csv("key,value\ngoodwill,10\n")


def test_excel_and_note_build():
    from openpyxl import load_workbook
    import io

    inp = case()
    res = app.run_test(inp)
    note, extra = app.build_note(inp, res)
    data = app.build_excel(inp, res, app.sensitivity_rate_vs_growth(inp),
                           app.sensitivity_margin_vs_growth(inp), note,
                           {"be_rate": extra["be_rate"], "be_margin": extra["be_margin"]})
    wb = load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["Inputs", "Cash Flows", "Result", "Allocation", "Sensitivity", "Draft Note"]
    assert "412.23" in note and "sensitiv" in note.lower()
    png = app.chart_png(app.make_chart(inp, res))
    assert png[:4] == b"\x89PNG"


def test_csv_parameter_style_decimals():
    text = """Parameter,Value
Company,X
Test_Date,31-Mar-2026
Goodwill,180
Intangibles,60
PPE,220
Net_Working_Capital,50
Other_Net_Assets,10
Base_Revenue,600
Growth_Year_1,0.12
Growth_Year_2,0.1
Growth_Year_3,0.09
Growth_Year_4,0.08
Growth_Year_5,0.07
EBITDA_Margin,0.1
Capex_Pct_Revenue,0.06
WC_Pct_Incremental_Revenue,0.1
Pre_Tax_Discount_Rate,0.14
Terminal_Growth,0.035
FVLCD,440
"""
    inp = app.inputs_from_csv(text)
    assert inp["assets"]["nwc"] == 50 and inp["discount_rate"] == pytest.approx(0.14)
    assert inp["test_date"] == "2026-03-31" and inp["fvlcd"] == 440
    res = app.run_test(inp)
    assert res["recoverable"] == 440 and res["impairment"] == pytest.approx(80)
