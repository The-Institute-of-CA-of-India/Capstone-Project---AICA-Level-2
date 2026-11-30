"""Stage 3 - deterministic, rule-based exception detection.

Every finding is an *indicator requiring professional verification*, never a confirmed error or fraud.
All numbers are computed here in Python; the language model never calculates anything.
"""
from __future__ import annotations

import re

import pandas as pd

from .config import CATEGORIES, NARRATION_PLACEHOLDERS, RISK_ORDER, ScrutinyConfig
from .utils import format_inr

FINDING_COLUMNS = [
    "finding_id", "review_key", "row_id", "source_row", "voucher_no", "date", "ledger", "party",
    "narration", "category", "category_label", "amount", "risk", "reason", "procedure",
    "exceptions_on_txn", "txn_reference",
]
_RISK_LEVELS = ["Low", "Medium", "High"]
_WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def classify_risk(category: str, amount: float, materiality: float) -> str:
    """Base risk for the category, escalated one level when the amount is at/above materiality."""
    base = CATEGORIES[category]["base_risk"]
    idx = _RISK_LEVELS.index(base)
    if amount >= materiality:
        idx = min(idx + 1, 2)
    return _RISK_LEVELS[idx]


def _ref(row) -> str:
    vch = row["voucher_no"] or "no voucher"
    return f"Row {int(row['source_row'])} | {vch} | {row['date']:%d-%b-%Y}"


# ---------------------------------------------------------------- individual rules
# Each rule returns a list of (row_id, category, reason).

def _rule_duplicates(df: pd.DataFrame, cfg: ScrutinyConfig, fields: set[str]):
    key = df["ledger"].str.lower().str.strip() + "|" + df["party"].str.lower().str.strip()
    work = df.assign(_key=key, _d=df["date"])
    work = work[work["amount"] > 0]
    out = []
    for _, grp in work.groupby(["_key", "_d", "debit", "credit"], sort=False):
        if len(grp) < 2:
            continue
        first = grp.iloc[0]
        for _, row in grp.iloc[1:].iterrows():
            out.append((row["row_id"], "DUPLICATE",
                        f"Same date, ledger, party and amount (INR {format_inr(row['amount'])}) as "
                        f"{_ref(first)}; {len(grp)} identical entries in group."))
    return out


def _rule_missing_narration(df, cfg, fields):
    if "narration" not in fields:
        return []
    mask = df["narration"].str.strip().str.lower().isin(NARRATION_PLACEHOLDERS)
    return [(r, "MISSING_NARRATION", "Narration is blank or a placeholder; nature of transaction not evident.")
            for r in df.loc[mask, "row_id"]]


def _rule_missing_voucher(df, cfg, fields):
    if "voucher_no" not in fields:
        return []
    mask = df["voucher_no"].str.strip().str.lower().isin(NARRATION_PLACEHOLDERS)
    return [(r, "MISSING_VOUCHER", "Voucher number is blank; entry cannot be traced to a numbered document.")
            for r in df.loc[mask, "row_id"]]


def _rule_large(df, cfg, fields):
    valued = df[df["amount"] > 0]
    if valued.empty:
        return []
    overall_median = valued["amount"].median()
    stats = valued.groupby("ledger")["amount"].agg(["median", "count"])
    out = []
    for _, row in valued.iterrows():
        led = stats.loc[row["ledger"]]
        if led["count"] >= cfg.large_min_ledger_txns:
            median, basis = led["median"], f"median of '{row['ledger']}' ({int(led['count'])} entries)"
        else:
            median, basis = overall_median, "overall median (ledger has too few entries)"
        limit = cfg.large_multiplier * median
        if row["amount"] > limit and row["amount"] >= cfg.large_min_amount:
            out.append((row["row_id"], "LARGE_AMOUNT",
                        f"Amount INR {format_inr(row['amount'])} is {row['amount'] / median:.1f}x the {basis} "
                        f"of INR {format_inr(median)} (threshold {cfg.large_multiplier:g}x)."))
    return out


def _rule_round(df, cfg, fields):
    if cfg.round_base <= 0:
        return []
    amt = df["amount"]
    mask = (amt >= cfg.round_threshold) & ((amt.round(2) % cfg.round_base) == 0)
    return [(r, "ROUND_AMOUNT",
             f"Amount INR {format_inr(a)} is an exact multiple of INR {format_inr(cfg.round_base, 0)} "
             f"and at/above INR {format_inr(cfg.round_threshold, 0)}.")
            for r, a in zip(df.loc[mask, "row_id"], amt[mask])]


def _rule_weekend(df, cfg, fields):
    wd = df["date"].dt.weekday
    mask = wd.isin(cfg.weekend_days)
    return [(r, "WEEKEND", f"Recorded on a {_WEEKDAY_NAMES[d]} ({dt:%d-%b-%Y}).")
            for r, d, dt in zip(df.loc[mask, "row_id"], wd[mask], df.loc[mask, "date"])]


def _rule_personal(df, cfg, fields):
    keywords = [k.strip().lower() for k in cfg.personal_keywords if k.strip()]
    if not keywords:
        return []
    pattern = re.compile(r"\b(" + "|".join(re.escape(k) for k in keywords) + r")\b", re.IGNORECASE)
    out = []
    for _, row in df.iterrows():
        text = " ".join([row["narration"], row["ledger"], row["party"]])
        hits = sorted({m.lower() for m in pattern.findall(text)})
        if hits:
            out.append((row["row_id"], "PERSONAL_EXPENSE",
                        f"Narration/ledger/party contains keyword(s): {', '.join(hits)}."))
    return out


def _rule_negative(df, cfg, fields):
    mask = (df["debit"] < 0) | (df["credit"] < 0)
    return [(row["row_id"], "NEGATIVE_AMOUNT",
             f"Negative value recorded (Debit {format_inr(row['debit'])}, Credit {format_inr(row['credit'])}).")
            for _, row in df[mask].iterrows()]


def _rule_both(df, cfg, fields):
    mask = (df["debit"] != 0) & (df["credit"] != 0)
    return [(row["row_id"], "BOTH_DR_CR",
             f"Line carries both Debit {format_inr(row['debit'])} and Credit {format_inr(row['credit'])}.")
            for _, row in df[mask].iterrows()]


def _rule_period(df, cfg, fields):
    start, end = pd.Timestamp(cfg.period_start), pd.Timestamp(cfg.period_end)
    mask = (df["date"] < start) | (df["date"] > end)
    return [(r, "OUT_OF_PERIOD",
             f"Date {d:%d-%b-%Y} is outside the period {start:%d-%b-%Y} to {end:%d-%b-%Y}.")
            for r, d in zip(df.loc[mask, "row_id"], df.loc[mask, "date"])]


RULES = {
    "DUPLICATE": _rule_duplicates,
    "MISSING_NARRATION": _rule_missing_narration,
    "MISSING_VOUCHER": _rule_missing_voucher,
    "LARGE_AMOUNT": _rule_large,
    "ROUND_AMOUNT": _rule_round,
    "WEEKEND": _rule_weekend,
    "PERSONAL_EXPENSE": _rule_personal,
    "NEGATIVE_AMOUNT": _rule_negative,
    "BOTH_DR_CR": _rule_both,
    "OUT_OF_PERIOD": _rule_period,
}


# ---------------------------------------------------------------- orchestration

def run_scrutiny(df: pd.DataFrame, cfg: ScrutinyConfig, available_fields: set[str] | None = None) -> pd.DataFrame:
    """Run every enabled rule and return the exception register (one row per finding)."""
    fields = available_fields if available_fields is not None else {"voucher_no", "party", "narration"}
    raw = []
    for code in cfg.enabled_checks:
        raw.extend(RULES[code](df, cfg, fields))
    if not raw:
        return pd.DataFrame(columns=FINDING_COLUMNS)

    hits = pd.DataFrame(raw, columns=["row_id", "category", "reason"])
    txn = df.set_index("row_id")
    findings = hits.join(txn, on="row_id")
    findings["category_label"] = findings["category"].map(lambda c: CATEGORIES[c]["label"])
    findings["procedure"] = findings["category"].map(lambda c: CATEGORIES[c]["procedure"])
    findings["risk"] = [classify_risk(c, a, cfg.materiality) for c, a in zip(findings["category"], findings["amount"])]
    findings["exceptions_on_txn"] = findings.groupby("row_id")["category"].transform("count")
    findings["review_key"] = findings["row_id"].astype(str) + ":" + findings["category"]
    findings["txn_reference"] = findings.apply(_ref, axis=1)

    findings["_r"] = findings["risk"].map(RISK_ORDER)
    findings = findings.sort_values(["_r", "amount", "row_id"], ascending=[True, False, True]).reset_index(drop=True)
    findings["finding_id"] = [f"EXC-{i:04d}" for i in range(1, len(findings) + 1)]
    return findings[FINDING_COLUMNS]


def summarise(df: pd.DataFrame, findings: pd.DataFrame) -> dict:
    """Python-computed metrics. Exposure is de-duplicated: a transaction counts once however many flags it has."""
    unique_txn = findings.drop_duplicates("row_id")
    by_cat = (findings.groupby("category_label")
              .agg(findings=("finding_id", "count"), amount=("amount", "sum"))
              .sort_values("findings", ascending=False))
    by_risk = findings.groupby("risk")["finding_id"].count().reindex(["High", "Medium", "Low"], fill_value=0)
    high_txn = findings.loc[findings["risk"] == "High"].drop_duplicates("row_id")
    return {
        "total_transactions": int(len(df)),
        "total_value": float(df["amount"].sum()),
        "total_debit": float(df["debit"].sum()),
        "total_credit": float(df["credit"].sum()),
        "flagged_transactions": int(unique_txn["row_id"].nunique()),
        "flagged_pct": float(100 * unique_txn["row_id"].nunique() / len(df)) if len(df) else 0.0,
        "total_exceptions": int(len(findings)),
        "high_risk_exceptions": int(by_risk.get("High", 0)),
        "medium_risk_exceptions": int(by_risk.get("Medium", 0)),
        "low_risk_exceptions": int(by_risk.get("Low", 0)),
        "unique_exposure": float(unique_txn["amount"].sum()),
        "gross_flagged_amount": float(findings["amount"].sum()),
        "high_risk_exposure": float(high_txn["amount"].sum()),
        "multi_exception_transactions": int((unique_txn["exceptions_on_txn"] > 1).sum()),
        "by_category": by_cat.reset_index().to_dict("records"),
        "by_risk": {k: int(v) for k, v in by_risk.items()},
    }
