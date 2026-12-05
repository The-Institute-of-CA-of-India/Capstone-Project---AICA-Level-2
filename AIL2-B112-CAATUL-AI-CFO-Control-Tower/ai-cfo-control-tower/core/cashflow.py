"""
Module 3 — Cash Flow and Working Capital Intelligence.

All forecasting here is a simple, fully-transparent rolling cash model:
opening balance + cumulative(collections - payments) per week, checked
against a minimum operating cash threshold. This is NOT a sophisticated
treasury model — assumptions and limitations are returned explicitly
alongside every result so the AI commentary (and the CFO reading it) can
see exactly what the forecast does and does not account for.
"""

from __future__ import annotations

import pandas as pd

AGEING_BUCKETS = ["0-30 Days", "31-60 Days", "61-90 Days", "91-180 Days", "Above 180 Days"]
OVERDUE_BUCKETS = ["61-90 Days", "91-180 Days", "Above 180 Days"]
DEFAULT_MIN_CASH_THRESHOLD = 16_000_000  # INR 1.6 crore — adjustable per company treasury policy

FORECAST_ASSUMPTIONS = [
    "Collections and payments are taken as given per week; no probability-weighting of ageing "
    "buckets is applied beyond what the input file already encodes.",
    "The model assumes no additional financing (overdraft drawdown, short-term borrowing) is "
    "arranged during the 13-week window — a breach of the minimum threshold is a planning signal, "
    "not a prediction of actual default.",
    "Figures are not adjusted for GST timing, TDS, or other statutory cash flow timing differences.",
    "This is a liquidity planning aid for the CFO team, not a substitute for a full treasury cash "
    "management system.",
]


def validate_ageing(df: pd.DataFrame, label: str = "Ageing") -> list[str]:
    missing = [c for c in ["Name", "Total_Outstanding_INR"] if c not in df.columns]
    return [f"{label}: missing column(s) {', '.join(missing)}"] if missing else []


def validate_cashflow_inputs(df: pd.DataFrame) -> list[str]:
    missing = [c for c in ["Week", "Expected_Collections_INR", "Expected_Payments_INR"] if c not in df.columns]
    return [f"Weekly forecast inputs: missing column(s) {', '.join(missing)}"] if missing else []


def ageing_summary(ageing_df: pd.DataFrame) -> dict:
    present_buckets = [b for b in AGEING_BUCKETS if b in ageing_df.columns]
    bucket_totals = {b: float(ageing_df[b].sum()) for b in present_buckets}
    total = float(ageing_df["Total_Outstanding_INR"].sum())
    overdue_cols = [b for b in OVERDUE_BUCKETS if b in ageing_df.columns]
    overdue_total = float(ageing_df[overdue_cols].sum().sum()) if overdue_cols else 0.0
    return {
        "total_outstanding": total,
        "bucket_totals": bucket_totals,
        "overdue_total": overdue_total,
        "overdue_pct": round(overdue_total / total * 100, 1) if total else 0.0,
    }


def overdue_receivables(customer_ageing: pd.DataFrame, min_overdue: float = 100_000) -> pd.DataFrame:
    cols = [b for b in OVERDUE_BUCKETS if b in customer_ageing.columns]
    out = customer_ageing.copy()
    out["Overdue_61Plus_INR"] = out[cols].sum(axis=1) if cols else 0
    out = out[out["Overdue_61Plus_INR"] >= min_overdue].sort_values("Overdue_61Plus_INR", ascending=False)
    return out[["Name", "Overdue_61Plus_INR", "Total_Outstanding_INR"]].reset_index(drop=True)


def major_customer_exposures(customer_ageing: pd.DataFrame, concentration_pct: float = 10.0) -> pd.DataFrame:
    total = customer_ageing["Total_Outstanding_INR"].sum()
    out = customer_ageing.copy()
    out["Pct_of_Total_Outstanding"] = (out["Total_Outstanding_INR"] / total * 100).round(1)
    out = out[out["Pct_of_Total_Outstanding"] >= concentration_pct]
    return out[["Name", "Total_Outstanding_INR", "Pct_of_Total_Outstanding"]].sort_values(
        "Pct_of_Total_Outstanding", ascending=False).reset_index(drop=True)


def collection_priority(customer_ageing: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
    """Simple priority score: overdue amount weighted toward the oldest buckets."""
    weights = {"61-90 Days": 1.0, "91-180 Days": 2.0, "Above 180 Days": 3.0}
    out = customer_ageing.copy()
    out["Priority_Score"] = sum(
        out[b] * w for b, w in weights.items() if b in out.columns
    )
    out = out[out["Priority_Score"] > 0].sort_values("Priority_Score", ascending=False).head(top_n)
    cols = ["Name", "Priority_Score", "Total_Outstanding_INR"] + \
           [b for b in OVERDUE_BUCKETS if b in out.columns]
    return out[cols].reset_index(drop=True)


def working_capital_indicators(customer_ageing: pd.DataFrame, vendor_ageing: pd.DataFrame,
                                 monthly_revenue: float | None = None,
                                 monthly_purchases: float | None = None) -> dict:
    receivables = float(customer_ageing["Total_Outstanding_INR"].sum())
    payables = float(vendor_ageing["Total_Outstanding_INR"].sum())
    indicators = {
        "total_receivables": receivables,
        "total_payables": payables,
        "net_working_capital_gap": receivables - payables,
    }
    if monthly_revenue:
        indicators["dso_days_approx"] = round(receivables / monthly_revenue * 30, 1)
    if monthly_purchases:
        indicators["dpo_days_approx"] = round(payables / monthly_purchases * 30, 1)
    return indicators


def thirteen_week_forecast(opening_balance: float, weekly_df: pd.DataFrame,
                             min_cash_threshold: float = DEFAULT_MIN_CASH_THRESHOLD) -> pd.DataFrame:
    out = weekly_df.copy()
    out["Net_Movement_INR"] = out["Expected_Collections_INR"] - out["Expected_Payments_INR"]
    out["Closing_Balance_INR"] = opening_balance + out["Net_Movement_INR"].cumsum()
    out["Below_Minimum_Threshold"] = out["Closing_Balance_INR"] < min_cash_threshold
    out["Shortfall_vs_Threshold_INR"] = (min_cash_threshold - out["Closing_Balance_INR"]).clip(lower=0)
    return out


def shortfall_weeks(forecast_df: pd.DataFrame) -> pd.DataFrame:
    return forecast_df[forecast_df["Below_Minimum_Threshold"]].reset_index(drop=True)


def cash_recommendations(forecast_df: pd.DataFrame, overdue_df: pd.DataFrame) -> list[str]:
    recs = []
    shortfalls = shortfall_weeks(forecast_df)
    if not shortfalls.empty:
        first_week = shortfalls.iloc[0]["Week"]
        peak_shortfall = shortfalls["Shortfall_vs_Threshold_INR"].max()
        recs.append(f"Cash is projected to fall below the minimum operating threshold starting "
                     f"{first_week}, with a peak shortfall of INR {peak_shortfall:,.0f}. Plan a "
                     f"collection push or a short-term credit line ahead of that week.")
    if not overdue_df.empty:
        top = overdue_df.iloc[0]
        recs.append(f"Prioritise collection from '{top['Name']}' — INR {top['Overdue_61Plus_INR']:,.0f} "
                     f"is overdue beyond 60 days.")
    if not recs:
        recs.append("No near-term cash shortfall or major overdue concentration detected against the "
                     "current assumptions — maintain routine monitoring.")
    return recs
