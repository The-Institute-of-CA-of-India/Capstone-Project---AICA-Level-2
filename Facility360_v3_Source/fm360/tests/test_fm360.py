import sys
from pathlib import Path
import pandas as pd
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fm import kpi, store

@pytest.fixture()
def env(tmp_path):
    conn = store.connect(tmp_path / "t.db"); store.init(conn)
    T = store.load(conn); P = kpi.panel(T)
    return conn, T, P

def test_twelve_sites_and_rag_mix(env):
    conn, T, P = env
    assert len(T["sites"]) == 12
    sc = kpi.scorecard(P, T, "2026-11")
    assert sc.rating.value_counts().to_dict() == {"GREEN": 5, "AMBER": 4, "RED": 3}

def test_margin_identity(env):
    _, T, P = env
    x = P.dropna(subset=["revenue"])
    assert ((x.revenue - x.direct_cost) - x.gross_margin).abs().max() < 1

def test_red_sites_lose_money_green_earn(env):
    _, T, P = env
    sc = kpi.scorecard(P, T, "2026-11")
    assert (sc[sc.rating == "RED"].margin_pct < 0).all()
    assert (sc[sc.rating == "GREEN"].margin_pct > 8).all()

def test_forecast_flags_red_sites(env):
    _, T, P = env
    f = kpi.forecast(P, T, "2026-11")
    assert set(f[f.risk == "HIGH"].site_id) >= {"S10", "S11", "S12"}

def test_import_error_file_rejects_bad_rows(env):
    conn, T, P = env
    f = store.TEST / "7_attendance_2026-12_with_errors.csv"
    sheets = store.read_upload(f.name, f.read_bytes())
    name, df = next(iter(sheets.items()))
    res = store.prepare(conn, store.detect_kind(f.name, name, df), df)
    assert len(res["rejected"]) == 6
    n = store.commit(conn, res, f.name)
    assert n == len(res["clean"])

def test_reimport_is_idempotent(env):
    conn, *_ = env
    f = store.TEST / "3_consumption_2026-12.csv"
    for expect_new in (True, False):
        sheets = store.read_upload(f.name, f.read_bytes())
        name, df = next(iter(sheets.items()))
        res = store.prepare(conn, "consumption", df)
        assert (len(res["clean"]) > 0) == expect_new
        store.commit(conn, res, f.name)

def test_excel_pack_all_sheets_detected(env):
    conn, *_ = env
    f = store.TEST / "6_december_pack.xlsx"
    sheets = store.read_upload(f.name, f.read_bytes())
    kinds = {store.detect_kind(f.name, s, d) for s, d in sheets.items()}
    assert kinds == {"consumption", "financials", "complaints"}

def test_new_month_appears_after_loading_pack(env):
    conn, *_ = env
    for p in sorted(store.TEST.glob("[1-5]_*.csv")):
        s = store.read_upload(p.name, p.read_bytes()); n, d = next(iter(s.items()))
        store.commit(conn, store.prepare(conn, store.detect_kind(p.name, n, d), d), p.name)
    T = store.load(conn); P = kpi.panel(T)
    assert "2026-12" in set(P.month) and len(kpi.scorecard(P, T, "2026-12")) == 12

def test_add_site(env):
    conn, *_ = env
    sid = store.add_site(conn, "Test Client", "Retail", "Margao", 10, 28000, 20000)
    S = store.load(conn)["sites"].set_index("site_id")
    assert S.loc[sid, "taluka"] == "Salcete" and 15 < S.loc[sid, "lat"] < 16

PAGES = [("p_exec","overview"),("p_exec","goa_map"),("p_exec","client360"),("p_analysis","revenue"),("p_analysis","margin"),
         ("p_analysis","shortage"),("p_analysis","attrition"),("p_analysis","consumption"),("p_analysis","complaints"),("p_import","import_data")]

@pytest.mark.parametrize("mod,fn", PAGES)
def test_page_renders(mod, fn):
    from streamlit.testing.v1 import AppTest
    root = str(Path(__file__).resolve().parent.parent)
    code = f"import sys; sys.path.insert(0, {root!r})\nfrom ui import {mod}\n{mod}.{fn}()"
    at = AppTest.from_string(code, default_timeout=180); at.run()
    assert not at.exception
