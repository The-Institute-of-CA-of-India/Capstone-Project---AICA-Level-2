from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ai_mapper import CODE_META


def safe_div(num: float, den: float, scale: float = 1.0) -> float:
    if pd.isna(num) or pd.isna(den) or abs(float(den)) < 1e-9:
        return np.nan
    return (float(num) / float(den)) * scale


def format_inr_cr(val: float, suffix: str = " Cr") -> str:
    if pd.isna(val):
        return "N/A"
    return f"₹{val:,.2f}{suffix}"


def _val(matrix: pd.DataFrame, code: str, year: str, default: float = 0.0) -> float:
    if code in matrix.index and year in matrix.columns:
        v = matrix.loc[code, year]
        if pd.notna(v):
            return float(v)
    return default


def compute_financial_model(matrix: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """
    Takes a canonical_code x fiscal_year matrix (in INR Crores) and computes:
    - derived: Key summary metrics (Revenue, EBITDA, EBIT, PAT, Total Debt, Net Debt, Equity, FCF)
    - ratios: Full corporate ratio suite, 3-Step DuPont, Working Capital CCC, and Altman Z''-Score
    - common_size_pl: P&L lines as % of Revenue
    - common_size_bs: BS lines as % of Total Assets
    """
    if matrix.empty:
        empty = pd.DataFrame()
        return {
            "derived": empty,
            "ratios": empty,
            "common_size_pl": empty,
            "common_size_bs": empty,
        }

    years = sorted(matrix.columns.tolist())
    derived_rows: Dict[str, Dict[str, float]] = {}
    ratio_rows: Dict[str, Dict[str, float]] = {}

    for i, yr in enumerate(years):
        rev = _val(matrix, "PL_REVENUE", yr)
        other_inc = _val(matrix, "PL_OTHER_INCOME", yr)
        cogs = _val(matrix, "PL_COGS", yr)
        emp = _val(matrix, "PL_EMPLOYEE_COST", yr)
        other_exp = _val(matrix, "PL_OTHER_EXPENSES", yr)
        dep = _val(matrix, "PL_DEPRECIATION", yr)
        fin_cost = _val(matrix, "PL_FINANCE_COST", yr)
        pbt = _val(matrix, "PL_PBT", yr)
        tax = _val(matrix, "PL_TAX", yr)
        pat = _val(matrix, "PL_PAT", yr)

        if (cogs + emp + other_exp) > 0:
            ebitda = rev - cogs - emp - other_exp
        else:
            ebitda = pbt + dep + fin_cost - other_inc
        ebit = ebitda - dep
        if pbt == 0.0 and pat != 0.0:
            pbt = pat + tax

        eq_cap = _val(matrix, "BS_EQUITY_SHARE_CAP", yr)
        oth_eq = _val(matrix, "BS_OTHER_EQUITY", yr)
        nci = _val(matrix, "BS_NCI", yr)
        tot_eq = _val(matrix, "BS_TOTAL_EQUITY", yr)
        if tot_eq == 0.0:
            tot_eq = eq_cap + oth_eq + nci

        lt_debt = _val(matrix, "BS_LT_BORROWINGS", yr)
        st_debt = _val(matrix, "BS_ST_BORROWINGS", yr)
        lease = _val(matrix, "BS_LEASE_LIAB", yr)
        tot_debt = lt_debt + st_debt + lease

        payables = _val(matrix, "BS_TRADE_PAYABLES", yr)
        curr_liab = _val(matrix, "BS_TOTAL_CURRENT_LIAB", yr)
        tot_liab = _val(matrix, "BS_TOTAL_LIAB", yr)

        ppe = _val(matrix, "BS_PPE_CWIP", yr)
        inv = _val(matrix, "BS_INVENTORIES", yr)
        rec = _val(matrix, "BS_TRADE_RECEIVABLES", yr)
        cash = _val(matrix, "BS_CASH_BANK", yr)
        curr_assets = _val(matrix, "BS_TOTAL_CURRENT_ASSETS", yr)
        tot_assets = _val(matrix, "BS_TOTAL_ASSETS", yr)
        if tot_liab == 0.0 and tot_assets > 0:
            tot_liab = max(tot_assets - tot_eq, 0.0)

        net_debt = tot_debt - cash
        nwc = curr_assets - curr_liab
        cap_employed = (tot_assets - curr_liab) if (tot_assets > curr_liab) else (tot_eq + lt_debt + lease)

        cfo = _val(matrix, "CF_CFO", yr)
        capex = abs(_val(matrix, "CF_CAPEX", yr))
        fcf = cfo - capex

        derived_rows[yr] = {
            "Revenue (₹ Cr)": rev,
            "EBITDA (₹ Cr)": ebitda,
            "EBIT (₹ Cr)": ebit,
            "PAT (₹ Cr)": pat,
            "Total Assets (₹ Cr)": tot_assets,
            "Total Equity (₹ Cr)": tot_eq,
            "Total Debt (₹ Cr)": tot_debt,
            "Cash & Bank (₹ Cr)": cash,
            "Net Debt (₹ Cr)": net_debt,
            "Net Working Capital (₹ Cr)": nwc,
            "Operating Cash Flow (₹ Cr)": cfo,
            "Capex (₹ Cr)": capex,
            "Free Cash Flow (₹ Cr)": fcf,
        }

        rev_yoy = np.nan
        ebitda_yoy = np.nan
        pat_yoy = np.nan
        assets_yoy = np.nan
        if i > 0:
            prev_yr = years[i - 1]
            p_rev = derived_rows[prev_yr]["Revenue (₹ Cr)"]
            p_ebitda = derived_rows[prev_yr]["EBITDA (₹ Cr)"]
            p_pat = derived_rows[prev_yr]["PAT (₹ Cr)"]
            p_assets = derived_rows[prev_yr]["Total Assets (₹ Cr)"]
            rev_yoy = safe_div(rev - p_rev, abs(p_rev), 100.0)
            ebitda_yoy = safe_div(ebitda - p_ebitda, abs(p_ebitda), 100.0)
            pat_yoy = safe_div(pat - p_pat, abs(p_pat), 100.0)
            assets_yoy = safe_div(tot_assets - p_assets, abs(p_assets), 100.0)

        gross_margin = safe_div(rev - cogs, rev, 100.0) if cogs > 0 else np.nan
        ebitda_margin = safe_div(ebitda, rev, 100.0)
        ebit_margin = safe_div(ebit, rev, 100.0)
        pat_margin = safe_div(pat, rev, 100.0)
        roe = safe_div(pat, tot_eq, 100.0)
        roa = safe_div(pat, tot_assets, 100.0)
        roce = safe_div(ebit, cap_employed, 100.0)

        asset_turnover = safe_div(rev, tot_assets)
        equity_multiplier = safe_div(tot_assets, tot_eq)

        current_ratio = safe_div(curr_assets, curr_liab)
        quick_ratio = safe_div(curr_assets - inv, curr_liab)
        debt_to_equity = safe_div(tot_debt, tot_eq)
        net_debt_ebitda = safe_div(net_debt, ebitda)
        icr = safe_div(ebit, fin_cost)
        debt_to_assets = safe_div(tot_debt, tot_assets)

        base_cogs = cogs if cogs > 0 else (rev - ebitda)
        dio = safe_div(inv, base_cogs, 365.0)
        dso = safe_div(rec, rev, 365.0)
        dpo = safe_div(payables, base_cogs, 365.0)
        ccc = (
            (dio if pd.notna(dio) else 0.0)
            + (dso if pd.notna(dso) else 0.0)
            - (dpo if pd.notna(dpo) else 0.0)
            if (pd.notna(dso) or pd.notna(dio))
            else np.nan
        )
        fixed_asset_turn = safe_div(rev, ppe)

        cfo_ebitda = safe_div(cfo, ebitda, 100.0)
        cfo_pat = safe_div(cfo, pat)
        capex_rev = safe_div(capex, rev, 100.0)

        x1 = safe_div(nwc, tot_assets)
        x2 = safe_div(oth_eq, tot_assets)
        x3 = safe_div(ebit, tot_assets)
        x4 = safe_div(tot_eq, tot_liab)
        if all(pd.notna(x) for x in [x1, x2, x3, x4]):
            altman_z = 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4
        else:
            altman_z = np.nan

        ratio_rows[yr] = {
            "Revenue Growth YoY (%)": rev_yoy,
            "EBITDA Growth YoY (%)": ebitda_yoy,
            "PAT Growth YoY (%)": pat_yoy,
            "Total Assets Growth YoY (%)": assets_yoy,
            "Gross Margin (%)": gross_margin,
            "EBITDA Margin (%)": ebitda_margin,
            "EBIT Margin (%)": ebit_margin,
            "PAT Margin (%)": pat_margin,
            "ROE (%)": roe,
            "ROCE (%)": roce,
            "ROA (%)": roa,
            "DuPont: Net Margin (%)": pat_margin,
            "DuPont: Asset Turnover (x)": asset_turnover,
            "DuPont: Equity Multiplier (x)": equity_multiplier,
            "Current Ratio (x)": current_ratio,
            "Quick Ratio (x)": quick_ratio,
            "Debt-to-Equity (x)": debt_to_equity,
            "Net Debt / EBITDA (x)": net_debt_ebitda,
            "Interest Coverage Ratio (x)": icr,
            "Debt-to-Assets (x)": debt_to_assets,
            "Inventory Days (DIO)": dio,
            "Receivable Days (DSO)": dso,
            "Payable Days (DPO)": dpo,
            "Cash Conversion Cycle (Days)": ccc,
            "Fixed Asset Turnover (x)": fixed_asset_turn,
            "CFO / EBITDA (%)": cfo_ebitda,
            "Earnings Quality (CFO / PAT)": cfo_pat,
            "Capex / Revenue (%)": capex_rev,
            "Altman Z''-Score": altman_z,
        }

    derived_df = pd.DataFrame(derived_rows)
    ratios_df = pd.DataFrame(ratio_rows)

    pl_codes = [c for c in matrix.index if c.startswith("PL_")]
    bs_codes = [c for c in matrix.index if c.startswith("BS_")]

    cs_pl = pd.DataFrame(index=[CODE_META[c]["label"] for c in pl_codes], columns=years, dtype=float)
    for c in pl_codes:
        lbl = CODE_META[c]["label"]
        for yr in years:
            cs_pl.loc[lbl, yr] = safe_div(_val(matrix, c, yr), derived_df.loc["Revenue (₹ Cr)", yr], 100.0)

    cs_bs = pd.DataFrame(index=[CODE_META[c]["label"] for c in bs_codes], columns=years, dtype=float)
    for c in bs_codes:
        lbl = CODE_META[c]["label"]
        for yr in years:
            cs_bs.loc[lbl, yr] = safe_div(_val(matrix, c, yr), derived_df.loc["Total Assets (₹ Cr)", yr], 100.0)

    return {
        "derived": derived_df,
        "ratios": ratios_df,
        "common_size_pl": cs_pl,
        "common_size_bs": cs_bs,
    }


def generate_management_alerts(
    company_name: str,
    model: Dict[str, pd.DataFrame],
    peer_df: Optional[pd.DataFrame] = None,
) -> List[Dict]:
    """Produces prioritized management decision alerts (CRITICAL, WATCH, STRENGTH)."""
    ratios = model["ratios"]
    derived = model["derived"]
    if ratios.empty:
        return []

    years = ratios.columns.tolist()
    latest = years[-1]
    prev = years[-2] if len(years) >= 2 else None
    alerts: List[Dict] = []

    def r(metric: str, yr: str = latest) -> float:
        return float(ratios.loc[metric, yr]) if (metric in ratios.index and pd.notna(ratios.loc[metric, yr])) else np.nan

    def d(metric: str, yr: str = latest) -> float:
        return float(derived.loc[metric, yr]) if (metric in derived.index and pd.notna(derived.loc[metric, yr])) else np.nan

    curr = r("Current Ratio (x)")
    icr = r("Interest Coverage Ratio (x)")
    de = r("Debt-to-Equity (x)")
    z_score = r("Altman Z''-Score")

    if pd.notna(curr) and curr < 1.15:
        alerts.append({
            "severity": "CRITICAL",
            "area": "Short-Term Liquidity",
            "finding": f"Current Ratio is tight at {curr:.2f}x in {latest} (below 1.15x comfort band).",
            "action": "Review short-term working capital limits, accelerate debtor collections, and avoid funding capex via short-term debt.",
        })
    if pd.notna(icr) and icr < 3.0:
        alerts.append({
            "severity": "CRITICAL",
            "area": "Debt Servicing Capacity",
            "finding": f"Interest Coverage Ratio dropped to {icr:.2f}x in {latest}.",
            "action": "Evaluate high-cost debt refinancing, pause non-core capex, and monitor banking covenants proactively.",
        })
    if pd.notna(z_score):
        if z_score < 1.1:
            alerts.append({
                "severity": "CRITICAL",
                "area": "Financial Distress Risk",
                "finding": f"Altman Z''-Score stands at {z_score:.2f} (Distress Zone: below 1.10).",
                "action": "Initiate balance-sheet deleveraging, working-capital release, and liquidity stress testing.",
            })
        elif z_score > 2.6:
            alerts.append({
                "severity": "STRENGTH",
                "area": "Balance Sheet Resilience",
                "finding": f"Altman Z''-Score is healthy at {z_score:.2f} (Safe Zone: above 2.60).",
                "action": "Balance sheet supports strategic expansion, favorable credit pricing, or shareholder distributions.",
            })

    cfo_pat = r("Earnings Quality (CFO / PAT)")
    fcf = d("Free Cash Flow (₹ Cr)")
    if pd.notna(cfo_pat) and cfo_pat < 0.70 and d("PAT (₹ Cr)") > 0:
        alerts.append({
            "severity": "WATCH",
            "area": "Earnings Quality (Profit-to-Cash Gap)",
            "finding": f"CFO / PAT ratio is {cfo_pat:.2f}x in {latest}; reported accounting profits are not fully converting to cash.",
            "action": "Audit working-capital lockup in receivables/inventory and review revenue-recognition timing.",
        })
    elif pd.notna(cfo_pat) and cfo_pat >= 1.0:
        alerts.append({
            "severity": "STRENGTH",
            "area": "Strong Cash Conversion",
            "finding": f"CFO / PAT is {cfo_pat:.2f}x with Free Cash Flow of {format_inr_cr(fcf)} in {latest}.",
            "action": "Deploy excess free cash toward high-ROCE projects or debt reduction.",
        })

    if prev:
        dso_now, dso_prev = r("Receivable Days (DSO)", latest), r("Receivable Days (DSO)", prev)
        if pd.notna(dso_now) and pd.notna(dso_prev) and (dso_now - dso_prev) > 8:
            alerts.append({
                "severity": "WATCH",
                "area": "Debtor Collection Stretch",
                "finding": f"Receivable Days lengthened by {dso_now - dso_prev:.1f} days (from {dso_prev:.1f} to {dso_now:.1f} days).",
                "action": "Tighten customer credit limits, introduce early-payment discounts, and review >90-day overdue ageing.",
            })

        eb_now, eb_prev = r("EBITDA Margin (%)", latest), r("EBITDA Margin (%)", prev)
        if pd.notna(eb_now) and pd.notna(eb_prev):
            diff = eb_now - eb_prev
            if diff <= -1.5:
                alerts.append({
                    "severity": "WATCH",
                    "area": "Operating Margin Compression",
                    "finding": f"EBITDA Margin contracted by {abs(diff):.2f}% pts ({eb_prev:.2f}% -> {eb_now:.2f}%).",
                    "action": "Analyze raw material pass-through pricing, product mix, and fixed-overhead absorption.",
                })
            elif diff >= 1.5:
                alerts.append({
                    "severity": "STRENGTH",
                    "area": "Operating Margin Expansion",
                    "finding": f"EBITDA Margin expanded by {diff:.2f}% pts ({eb_prev:.2f}% -> {eb_now:.2f}%).",
                    "action": "Sustain pricing discipline and lock in cost efficiencies achieved during the year.",
                })

    roce = r("ROCE (%)")
    if pd.notna(roce) and roce >= 18.0:
        alerts.append({
            "severity": "STRENGTH",
            "area": "Superior Capital Efficiency",
            "finding": f"ROCE reached {roce:.1f}% in {latest}, indicating strong returns on deployed capital.",
            "action": "Prioritize reinvesting internal accruals into high-return core business lines.",
        })
    elif pd.notna(roce) and roce < 10.0:
        alerts.append({
            "severity": "WATCH",
            "area": "Sub-Optimal Capital Returns",
            "finding": f"ROCE is muted at {roce:.1f}% in {latest}, likely close to or below corporate cost of capital.",
            "action": "Identify under-utilized fixed assets, divest low-margin lines, and optimize working capital.",
        })

    if peer_df is not None and not peer_df.empty and company_name in peer_df.columns and "Peer Median" in peer_df.columns:
        for metric, higher_better, thresh in [
            ("EBITDA Margin (%)", True, 2.0),
            ("ROCE (%)", True, 3.0),
            ("Cash Conversion Cycle (Days)", False, 15.0),
        ]:
            if metric in peer_df.index:
                c_val = peer_df.loc[metric, company_name]
                p_med = peer_df.loc[metric, "Peer Median"]
                if pd.notna(c_val) and pd.notna(p_med):
                    gap = (c_val - p_med) if higher_better else (p_med - c_val)
                    if gap < -thresh:
                        alerts.append({
                            "severity": "WATCH",
                            "area": f"Peer Gap — {metric}",
                            "finding": f"{company_name} ({c_val:.1f}) trails Peer Median ({p_med:.1f}) on {metric}.",
                            "action": "Benchmark cost structure and operational terms against top-quartile peers.",
                        })

    if pd.notna(de) and de > 1.5:
        alerts.append({
            "severity": "WATCH",
            "area": "Elevated Financial Leverage",
            "finding": f"Debt-to-Equity stands at {de:.2f}x in {latest}.",
            "action": "Prioritize debt paydown from operating cash flows before taking on fresh term loans.",
        })

    priority = {"CRITICAL": 0, "WATCH": 1, "STRENGTH": 2}
    alerts.sort(key=lambda a: priority.get(a["severity"], 9))
    return alerts


def build_peer_comparison(
    company_models: Dict[str, Dict[str, pd.DataFrame]],
    focus_company: str,
    target_year: str,
) -> pd.DataFrame:
    """Builds a side-by-side comparison DataFrame for target_year + Peer Average & Median."""
    key_derived = [
        "Revenue (₹ Cr)",
        "EBITDA (₹ Cr)",
        "PAT (₹ Cr)",
        "Total Assets (₹ Cr)",
        "Net Debt (₹ Cr)",
        "Free Cash Flow (₹ Cr)",
    ]
    key_ratios = [
        "Revenue Growth YoY (%)",
        "EBITDA Margin (%)",
        "PAT Margin (%)",
        "ROE (%)",
        "ROCE (%)",
        "Current Ratio (x)",
        "Debt-to-Equity (x)",
        "Interest Coverage Ratio (x)",
        "Receivable Days (DSO)",
        "Inventory Days (DIO)",
        "Cash Conversion Cycle (Days)",
        "CFO / EBITDA (%)",
        "Altman Z''-Score",
    ]

    metrics = key_derived + key_ratios
    data: Dict[str, List[float]] = {}

    for comp, mdl in company_models.items():
        col_vals: List[float] = []
        d_df, r_df = mdl["derived"], mdl["ratios"]
        yr = target_year if target_year in d_df.columns else (d_df.columns[-1] if not d_df.empty else None)
        for m in metrics:
            if yr is None:
                col_vals.append(np.nan)
            elif m in d_df.index:
                col_vals.append(d_df.loc[m, yr])
            elif m in r_df.index:
                col_vals.append(r_df.loc[m, yr])
            else:
                col_vals.append(np.nan)
        data[comp] = col_vals

    peer_df = pd.DataFrame(data, index=metrics)
    peer_cols = [c for c in peer_df.columns if c != focus_company]
    if peer_cols:
        peer_df["Peer Average"] = peer_df[peer_cols].mean(axis=1)
        peer_df["Peer Median"] = peer_df[peer_cols].median(axis=1)
    return peer_df
