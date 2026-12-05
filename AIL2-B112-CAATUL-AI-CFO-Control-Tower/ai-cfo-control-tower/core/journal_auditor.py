"""
Module 1 — AI Journal Entry Auditor.

Pure-pandas anomaly detection over a General Ledger extract. Every function
here is deterministic and testable without any AI call; the Gemini layer
(core/ai_commentary.py) is only used afterwards, to EXPLAIN what Python has
already found — never to decide what counts as an exception.

Deliberately conservative: flags are risk signals for human review, not
fraud determinations. See RiskLevel docstrings.
"""

from __future__ import annotations

import pandas as pd

REQUIRED_COLUMNS = ["Date", "Voucher_No", "Ledger_Name", "Narration", "Voucher_Type",
                    "Debit_Amount", "Credit_Amount"]

ROUND_FIGURE_THRESHOLDS = [50_000, 100_000]  # amount must be an exact multiple of one of these
WEEKEND_DAYS = {5, 6}  # Saturday, Sunday (Python weekday())
MONTH_END_WINDOW_DAYS = 2


def validate_gl(df: pd.DataFrame) -> list[str]:
    """Return a list of human-readable problems; empty list means the file is usable."""
    problems = []
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        problems.append(f"Missing required column(s): {', '.join(missing)}")
        return problems
    if df.empty:
        problems.append("The General Ledger file has no data rows.")
    for col in ["Debit_Amount", "Credit_Amount"]:
        if not pd.api.types.is_numeric_dtype(df[col]):
            problems.append(f"Column '{col}' must be numeric.")
    return problems


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"])
    df["Amount"] = df["Debit_Amount"].fillna(0) - 0  # net amount view per leg
    df["Net_Amount"] = df["Debit_Amount"].fillna(0) + df["Credit_Amount"].fillna(0)
    df["Side"] = df.apply(lambda r: "Debit" if r["Debit_Amount"] > 0 else "Credit", axis=1)
    df["Txn_Amount"] = df[["Debit_Amount", "Credit_Amount"]].max(axis=1)
    return df


def flag_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Same ledger, same date, same amount, same side posted more than once."""
    key_cols = ["Date", "Ledger_Name", "Txn_Amount", "Side"]
    dup_mask = df.duplicated(subset=key_cols, keep=False) & (df["Txn_Amount"] > 0)
    out = df[dup_mask].copy()
    out["Exception_Type"] = "Duplicate Transaction"
    out["Risk_Level"] = "High"
    out["Flag_Reason"] = ("Same ledger, date and amount posted more than once ("
                           + out["Side"] + " side) — check for double booking.")
    return out


def flag_round_figures(df: pd.DataFrame) -> pd.DataFrame:
    def is_round(amt):
        if amt <= 0:
            return False
        for t in ROUND_FIGURE_THRESHOLDS:
            if amt % t == 0:
                return True
        return False

    mask = df["Txn_Amount"].apply(is_round) & (df["Ledger_Name"].isin(_expense_like_ledgers(df)))
    out = df[mask].copy()
    out["Exception_Type"] = "Round-Figure Transaction"
    out["Risk_Level"] = "Medium"
    out["Flag_Reason"] = "Exact round-sum amount on an expense-type ledger — unusual for invoiced costs."
    return out


_BALANCE_SHEET_KEYWORDS = ["debtor", "creditor", "bank", "cash", "tds", "gst", "provision",
                            "receivable", "payable", "loan", "capital", "reserve",
                            "fixed asset", "investment"]


def _expense_like_ledgers(df: pd.DataFrame) -> list[str]:
    """Heuristic: ledgers that are NOT balance-sheet/clearing accounts, by name pattern.
    Used only for the round-figure check, where P&L cost ledgers are the meaningful target."""
    def is_bs_ledger(name: str) -> bool:
        low = str(name).lower()
        return any(kw in low for kw in _BALANCE_SHEET_KEYWORDS)
    return [l for l in df["Ledger_Name"].unique() if not is_bs_ledger(l)]


def flag_weekend_postings(df: pd.DataFrame) -> pd.DataFrame:
    mask = df["Date"].dt.weekday.isin(WEEKEND_DAYS)
    out = df[mask].copy()
    out["Exception_Type"] = "Weekend Posting"
    out["Risk_Level"] = "Low"
    out["Flag_Reason"] = "Entry dated on a Saturday/Sunday — confirm this is a genuine business transaction."
    return out


def flag_month_end_postings(df: pd.DataFrame) -> pd.DataFrame:
    month_end = df["Date"].max()
    window_start = month_end - pd.Timedelta(days=MONTH_END_WINDOW_DAYS)
    big_threshold = df["Txn_Amount"].quantile(0.90)
    mask = (df["Date"] >= window_start) & (df["Txn_Amount"] >= big_threshold)
    out = df[mask].copy()
    out["Exception_Type"] = "Unusual Month-End Posting"
    out["Risk_Level"] = "Medium"
    out["Flag_Reason"] = (f"Large entry (top 10% by value) posted within the last "
                           f"{MONTH_END_WINDOW_DAYS} days of the month — common pattern for "
                           f"last-minute provisions needing review.")
    return out


def flag_unusual_direction(df: pd.DataFrame, dominance_threshold: float = 0.85,
                            min_postings: int = 5) -> pd.DataFrame:
    """Data-driven, ledger-name-agnostic: learns each ledger's dominant side from THIS period's
    own postings (e.g. a ledger posted 90% on the debit side is normally a debit-side ledger),
    then flags entries that run against that dominant side. Ledgers with no clear dominant side
    (e.g. Bank, Debtors, Creditors — genuinely two-way by nature) are left alone."""
    out_frames = []
    for ledger, grp in df.groupby("Ledger_Name"):
        if len(grp) < min_postings:
            continue
        total_debit = grp["Debit_Amount"].sum()
        total_credit = grp["Credit_Amount"].sum()
        total = total_debit + total_credit
        if total == 0:
            continue
        debit_share = total_debit / total
        if debit_share >= dominance_threshold:
            minority, direction_desc = grp[grp["Credit_Amount"] > 0], "normally debited"
        elif (1 - debit_share) >= dominance_threshold:
            minority, direction_desc = grp[grp["Debit_Amount"] > 0], "normally credited"
        else:
            continue
        if minority.empty:
            continue
        flagged = minority.copy()
        flagged["Exception_Type"] = "Unusual Debit/Credit Movement"
        flagged["Risk_Level"] = "High"
        flagged["Flag_Reason"] = (f"Ledger '{ledger}' is {direction_desc} based on this period's own "
                                   f"pattern; this entry runs the opposite way — verify supporting evidence.")
        out_frames.append(flagged)
    if not out_frames:
        return df.iloc[0:0].copy()
    return pd.concat(out_frames, ignore_index=True)


def flag_statistical_outliers(df: pd.DataFrame, z_threshold: float = 2.5) -> pd.DataFrame:
    """Per-ledger z-score outliers — transactions unusually large vs that ledger's own history."""
    out_rows = []
    for ledger, grp in df.groupby("Ledger_Name"):
        if len(grp) < 5:
            continue
        mean, std = grp["Txn_Amount"].mean(), grp["Txn_Amount"].std(ddof=0)
        if std == 0 or pd.isna(std):
            continue
        z = (grp["Txn_Amount"] - mean) / std
        flagged = grp[z.abs() >= z_threshold].copy()
        if not flagged.empty:
            flagged["Exception_Type"] = "Unusual vs Historical Pattern"
            flagged["Risk_Level"] = "Medium"
            flagged["Flag_Reason"] = (f"Amount is a statistical outlier for ledger '{ledger}' "
                                       f"(z-score beyond ±{z_threshold}).")
            out_rows.append(flagged)
    if not out_rows:
        return df.iloc[0:0].copy()
    return pd.concat(out_rows, ignore_index=True)


RISK_RANK = {"High": 3, "Medium": 2, "Low": 1}


def run_audit(gl_df: pd.DataFrame) -> dict:
    """Run every detector and return a consolidated, de-duplicated exception report."""
    df = _prep(gl_df)
    detectors = [flag_duplicates, flag_round_figures, flag_weekend_postings,
                 flag_month_end_postings, flag_unusual_direction, flag_statistical_outliers]

    all_flags = [d(df) for d in detectors]
    combined = pd.concat(all_flags, ignore_index=True) if all_flags else pd.DataFrame()

    if combined.empty:
        summary = {"total_entries": len(df), "total_flagged": 0, "high": 0, "medium": 0, "low": 0}
        return {"exceptions": combined, "summary": summary}

    # One row can trigger multiple detectors — collapse to one row per (Voucher_No, Ledger_Name),
    # keeping the highest risk level and concatenating reasons.
    collapsed = combined.groupby(["Voucher_No", "Ledger_Name"], as_index=False).agg(
        Date=("Date", "first"),
        Narration=("Narration", "first"),
        Txn_Amount=("Txn_Amount", "first"),
        Exception_Type=("Exception_Type", lambda s: ", ".join(sorted(set(s)))),
        Risk_Level=("Risk_Level", lambda s: max(s, key=lambda r: RISK_RANK[r])),
        Flag_Reason=("Flag_Reason", lambda s: " | ".join(sorted(set(s)))),
    )
    collapsed = collapsed.sort_values(
        by="Risk_Level", key=lambda s: s.map(RISK_RANK), ascending=False
    ).reset_index(drop=True)

    summary = {
        "total_entries": len(df),
        "total_flagged": len(collapsed),
        "high": int((collapsed["Risk_Level"] == "High").sum()),
        "medium": int((collapsed["Risk_Level"] == "Medium").sum()),
        "low": int((collapsed["Risk_Level"] == "Low").sum()),
    }
    return {"exceptions": collapsed, "summary": summary}


RECOMMENDED_PROCEDURES = {
    "Duplicate Transaction": "Trace both vouchers to source documents (invoice/PO/GRN); "
                              "reverse one if confirmed duplicate; strengthen duplicate-invoice controls.",
    "Round-Figure Transaction": "Request supporting invoice/contract; round provisions are not inherently "
                                 "wrong but warrant verification against actual billed amounts.",
    "Weekend Posting": "Confirm business justification and that maker-checker was followed outside "
                        "working days.",
    "Unusual Month-End Posting": "Verify the provision basis and subsequent reversal/settlement in the "
                                   "following month; check for cut-off/income-smoothing risk.",
    "Unusual Debit/Credit Movement": "Obtain the approval and rationale for the reversal; confirm the "
                                       "original entry and credit note/adjustment are both correctly evidenced.",
    "Unusual vs Historical Pattern": "Compare against budget/trend for that ledger; request explanation "
                                       "from the process owner.",
}


def recommended_procedure(exception_type: str) -> str:
    for key, proc in RECOMMENDED_PROCEDURES.items():
        if key in exception_type:
            return proc
    return "Perform standard substantive verification against supporting documentation."
