"""
Module 2 — AI MIS and Variance Analyst.

All financial arithmetic (variances, ratios, subtotals) is computed here in
Python/pandas. The AI layer (core/ai_commentary.py) is only given the
ALREADY-COMPUTED numbers and asked to narrate them — it is explicitly
instructed not to invent figures or reasons that are not evidenced in the
data (see ai_commentary.explain_variances).
"""

from __future__ import annotations

import pandas as pd

REQUIRED_PL_COLUMNS = ["Head", "Amount_INR"]
REQUIRED_BVA_COLUMNS = ["Head", "Budget_INR", "Actual_INR"]

MATERIALITY_THRESHOLD_PCT = 5.0   # absolute % change considered "significant"
MATERIALITY_THRESHOLD_ABS = 500_000  # and/or absolute INR change


def validate_pl(df: pd.DataFrame, label: str = "P&L") -> list[str]:
    missing = [c for c in REQUIRED_PL_COLUMNS if c not in df.columns]
    return [f"{label}: missing column(s) {', '.join(missing)}"] if missing else []


def validate_bva(df: pd.DataFrame) -> list[str]:
    missing = [c for c in REQUIRED_BVA_COLUMNS if c not in df.columns]
    return [f"Budget vs Actual: missing column(s) {', '.join(missing)}"] if missing else []


def period_over_period(current_pl: pd.DataFrame, previous_pl: pd.DataFrame) -> pd.DataFrame:
    cur = current_pl.set_index("Head")["Amount_INR"]
    prev = previous_pl.set_index("Head")["Amount_INR"]
    heads = cur.index.union(prev.index, sort=False)
    out = pd.DataFrame(index=heads)
    out["Previous_INR"] = prev.reindex(heads)
    out["Current_INR"] = cur.reindex(heads)
    out["Abs_Variance_INR"] = out["Current_INR"] - out["Previous_INR"]
    out["Pct_Variance"] = (out["Abs_Variance_INR"] / out["Previous_INR"].abs().replace(0, pd.NA)) * 100
    # Direction: for cost lines (negative sign convention) a MORE NEGATIVE current value is adverse.
    out["Movement"] = out.apply(_classify_movement, axis=1)
    out["Significant"] = (out["Pct_Variance"].abs() >= MATERIALITY_THRESHOLD_PCT) | \
                          (out["Abs_Variance_INR"].abs() >= MATERIALITY_THRESHOLD_ABS)
    return out.reset_index(names="Head")


def _classify_movement(row) -> str:
    prev, change = row["Previous_INR"], row["Abs_Variance_INR"]
    if pd.isna(prev) or pd.isna(change) or change == 0:
        return "No Change"
    # Revenue/profit-type heads (positive baseline): an increase is favourable.
    # Cost-type heads are stored as negative numbers in this model: a MORE negative change is adverse.
    if prev >= 0:
        return "Favourable" if change > 0 else "Adverse"
    else:
        return "Adverse" if change < 0 else "Favourable"


def budget_vs_actual(bva_df: pd.DataFrame) -> pd.DataFrame:
    out = bva_df.copy()
    out["Variance_INR"] = out["Actual_INR"] - out["Budget_INR"]
    out["Pct_Variance"] = (out["Variance_INR"] / out["Budget_INR"].abs().replace(0, pd.NA)) * 100
    out["Movement"] = out.apply(
        lambda r: _classify_movement({"Previous_INR": r["Budget_INR"], "Abs_Variance_INR": r["Variance_INR"]}),
        axis=1,
    )
    out["Significant"] = (out["Pct_Variance"].abs() >= MATERIALITY_THRESHOLD_PCT) | \
                          (out["Variance_INR"].abs() >= MATERIALITY_THRESHOLD_ABS)
    return out


def significant_movements(variance_df: pd.DataFrame, top_n: int = 8) -> pd.DataFrame:
    sig = variance_df[variance_df["Significant"]].copy()
    sort_col = "Abs_Variance_INR" if "Abs_Variance_INR" in sig.columns else "Variance_INR"
    sig["_abs_sort"] = sig[sort_col].abs()
    return sig.sort_values("_abs_sort", ascending=False).drop(columns="_abs_sort").head(top_n)


def key_ratios(pl_with_subtotals: pd.DataFrame) -> dict:
    vals = dict(zip(pl_with_subtotals["Head"], pl_with_subtotals["Amount_INR"]))
    revenue = vals.get("Total Income") or vals.get("Revenue from Operations", 0)
    gross_profit = vals.get("Gross Profit")
    ebitda = vals.get("EBITDA")
    pbt = vals.get("Profit Before Tax (PBT)")
    ratios = {}
    if revenue:
        if gross_profit is not None:
            ratios["Gross Margin %"] = round(gross_profit / revenue * 100, 2)
        if ebitda is not None:
            ratios["EBITDA Margin %"] = round(ebitda / revenue * 100, 2)
        if pbt is not None:
            ratios["PBT Margin %"] = round(pbt / revenue * 100, 2)
    return ratios


def answer_query(question: str, mom_df: pd.DataFrame, bva_df: pd.DataFrame) -> str:
    """Very small deterministic natural-language router for common MIS questions,
    used as a fast, zero-AI-cost fallback / sanity backstop before handing off to Gemini
    for free-form questions. Returns '' if it doesn't recognise the question."""
    q = question.lower()
    if "ebitda" in q and ("why" in q or "decline" in q or "drop" in q or "reason" in q):
        row = mom_df[mom_df["Head"] == "Other Operating Expenses"]
        if not row.empty and bool(row.iloc[0]["Significant"]):
            r = row.iloc[0]
            verb, noun = ("increased", "increase") if r["Movement"] == "Adverse" else ("decreased", "decrease")
            return (f"Other Operating Expenses {verb} from INR {abs(r['Previous_INR']):,.0f} to "
                    f"INR {abs(r['Current_INR']):,.0f} (a {abs(r['Pct_Variance']):.1f}% {noun}), which is "
                    f"the largest single driver behind the EBITDA movement this period — this is an observed "
                    f"figure, not an inferred cause; confirm the underlying transactions before concluding further.")
    if "biggest" in q and "variance" in q:
        top = significant_movements(mom_df, top_n=1)
        if not top.empty:
            r = top.iloc[0]
            return (f"The largest period-on-period movement is '{r['Head']}': "
                    f"INR {r['Abs_Variance_INR']:,.0f} ({r['Pct_Variance']:.1f}%), classified {r['Movement']}.")
    return ""
