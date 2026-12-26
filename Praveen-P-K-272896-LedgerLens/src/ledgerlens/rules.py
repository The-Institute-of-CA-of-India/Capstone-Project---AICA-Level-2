"""The scrutiny rule set.

Every rule takes the normalised ledger and returns a Finding. A rule reports the
vouchers it has picked up, the rupee value involved, a severity, and the reason a
Chartered Accountant would want to look at those vouchers. Nothing here replaces
professional judgement: the engine narrows a day book of thousands of entries
down to the handful that deserve a human eye.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Callable

import pandas as pd

from .loader import financial_year

# Thresholds kept in one place so they can be tuned per client without touching
# the rule logic.
CASH_PAYMENT_LIMIT = 10_000          # section 40A(3)
CASH_RECEIPT_LIMIT = 200_000         # section 269ST
TDS_194C_SINGLE = 30_000             # single contract payment
TDS_194C_AGGREGATE = 100_000         # aggregate contract payments in a year
TDS_194J_AGGREGATE = 50_000          # professional or technical services
ROUND_SUM_MULTIPLE = 50_000
MATERIALITY_FLOOR = 25_000           # ignore small value noise
DUPLICATE_WINDOW_DAYS = 7
SPLIT_WINDOW_DAYS = 1
NEAR_THRESHOLD_BAND = 0.10           # within 10 per cent below a statutory limit

SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


@dataclass
class Finding:
    """One observation raised by one rule."""

    code: str
    title: str
    severity: str
    basis: str
    why_it_matters: str
    suggested_action: str
    count: int
    value: float
    vouchers: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["value"] = round(float(self.value), 2)
        return data


def _vouchers(frame: pd.DataFrame, limit: int = 25) -> list[dict]:
    """Serialise the sample of vouchers attached to a finding."""
    columns = ["date", "voucher_no", "voucher_type", "ledger", "party", "amount", "narration"]
    sample = frame.sort_values("abs_amount", ascending=False).head(limit)
    records = []
    for _, row in sample.iterrows():
        records.append(
            {
                "date": row["date"].strftime("%d-%m-%Y"),
                "voucher_no": row["voucher_no"],
                "voucher_type": row["voucher_type"],
                "ledger": row["ledger"],
                "party": row["party"],
                "amount": round(float(row["amount"]), 2),
                "narration": row["narration"] or "(no narration)",
            }
        )
    return records


def _finding(frame: pd.DataFrame, **kwargs) -> Finding:
    return Finding(
        count=int(len(frame)),
        value=float(frame["abs_amount"].sum()),
        vouchers=_vouchers(frame),
        **kwargs,
    )


# --------------------------------------------------------------------------- #
# Rules
# --------------------------------------------------------------------------- #

def rule_round_sum_entries(frame: pd.DataFrame) -> Finding | None:
    """Amounts that are exact multiples of a round figure."""
    mask = (
        (frame["abs_amount"] >= ROUND_SUM_MULTIPLE)
        & (frame["abs_amount"] % ROUND_SUM_MULTIPLE == 0)
    )
    hits = frame[mask]
    if hits.empty:
        return None
    return _finding(
        hits,
        code="R01",
        title="Round sum entries",
        severity="Medium",
        basis="SA 240 - the auditor's responsibilities relating to fraud",
        why_it_matters=(
            "Genuine trade transactions rarely land on an exact multiple of "
            f"Rs {ROUND_SUM_MULTIPLE:,}. Round figures usually point to an estimate, a "
            "provision or a balancing entry rather than a supported invoice."
        ),
        suggested_action=(
            "Call for the supporting invoice or the working behind the estimate. "
            "Where the entry is a provision, verify the basis and the reversal in "
            "the following year."
        ),
    )


def rule_year_end_journals(frame: pd.DataFrame) -> Finding | None:
    """Large journals booked in the closing days of the financial year."""
    _, fy_end = financial_year(frame)
    window_start = fy_end - pd.Timedelta(days=6)
    mask = (
        frame["date"].between(window_start, fy_end)
        & frame["voucher_type"].str.lower().eq("journal")
        & (frame["abs_amount"] >= MATERIALITY_FLOOR)
    )
    hits = frame[mask]
    if hits.empty:
        return None
    return _finding(
        hits,
        code="R02",
        title="Journals passed in the last week of the year",
        severity="High",
        basis="SA 330 and SA 240 - journal entry testing and cut-off",
        why_it_matters=(
            "Entries concentrated in the final days of the year are the classic "
            "place for cut-off errors and for results to be shaped. They often "
            "carry no third party document behind them."
        ),
        suggested_action=(
            "Vouch each journal to its supporting document, confirm the period it "
            "belongs to, and check whether a reversal was passed in April."
        ),
    )


def rule_cash_payments_above_limit(frame: pd.DataFrame) -> Finding | None:
    """Cash payments crossing the section 40A(3) ceiling."""
    is_cash = frame["mode"].str.lower().eq("cash") | frame["party"].str.lower().str.contains(
        "cash", na=False
    )
    mask = is_cash & (frame["debit"] > CASH_PAYMENT_LIMIT)
    hits = frame[mask]
    if hits.empty:
        return None
    return _finding(
        hits,
        code="R03",
        title=f"Cash payments above Rs {CASH_PAYMENT_LIMIT:,}",
        severity="High",
        basis="Section 40A(3) of the Income tax Act, 1961",
        why_it_matters=(
            "A single day's cash payment to one person above the ceiling is "
            "disallowed outright while computing business income, so the entry "
            "carries a direct tax cost."
        ),
        suggested_action=(
            "Confirm the mode of payment from the bank statement or cash book. If "
            "the payment is genuinely in cash, check whether rule 6DD covers it, "
            "and otherwise report the disallowance in clause 21(d) of Form 3CD."
        ),
    )


def rule_near_threshold_splitting(frame: pd.DataFrame) -> Finding | None:
    """Several payments to one party on one day, each just under the cash limit."""
    band_low = CASH_PAYMENT_LIMIT * (1 - NEAR_THRESHOLD_BAND)
    candidates = frame[
        frame["debit"].between(band_low, CASH_PAYMENT_LIMIT, inclusive="left")
    ].copy()
    if candidates.empty:
        return None

    candidates["day"] = candidates["date"].dt.date
    grouped = candidates.groupby(["party", "day"]).size()
    repeated = grouped[grouped >= 3].index
    if len(repeated) == 0:
        return None

    keys = set(repeated)
    hits = candidates[
        candidates.apply(lambda r: (r["party"], r["day"]) in keys, axis=1)
    ]
    return _finding(
        hits,
        code="R04",
        title="Payments split to stay below the cash limit",
        severity="High",
        basis="Section 40A(3) read with section 269ST",
        why_it_matters=(
            "Three or more payments to the same party on the same day, each sitting "
            "just below the ceiling, suggests one larger payment broken up. The "
            "limit applies to the aggregate paid to a person in a day, so splitting "
            "does not save the disallowance."
        ),
        suggested_action=(
            "Aggregate the day's payments party-wise and test the total against the "
            "limit. Ask management why the payment was made in parts."
        ),
    )


def rule_duplicate_payments(frame: pd.DataFrame) -> Finding | None:
    """The same amount paid twice to the same party within a short window."""
    payments = frame[frame["debit"] > MATERIALITY_FLOOR].copy()
    if payments.empty:
        return None

    payments = payments.sort_values(["party", "debit", "date"])
    payments["prev_date"] = payments.groupby(["party", "debit"])["date"].shift(1)
    payments["gap"] = (payments["date"] - payments["prev_date"]).dt.days

    second_legs = payments[payments["gap"].between(0, DUPLICATE_WINDOW_DAYS)]
    if second_legs.empty:
        return None

    pairs = set(zip(second_legs["party"], second_legs["debit"]))
    hits = payments[
        payments.apply(lambda r: (r["party"], r["debit"]) in pairs, axis=1)
    ]
    return _finding(
        hits,
        code="R05",
        title="Possible duplicate payments",
        severity="High",
        basis="SA 315 - risk of error in the purchase and payment cycle",
        why_it_matters=(
            "An identical amount paid to the same party within a few days is most "
            "often one invoice paid twice, which leaves the company out of pocket "
            "and the creditor's account understated."
        ),
        suggested_action=(
            "Match each leg to its invoice number and bank reference. Where the "
            "payment is duplicated, confirm whether a refund or an adjustment was "
            "received and whether it has been accounted."
        ),
    )


def rule_tds_thresholds(frame: pd.DataFrame) -> Finding | None:
    """Expense heads crossing a TDS threshold with no deduction visible."""
    heads = {
        "contract": (
            ["contract", "labour", "job work", "transport", "freight", "carriage"],
            TDS_194C_AGGREGATE,
            "194C",
        ),
        "professional": (
            ["professional", "consultancy", "legal", "technical", "audit fee"],
            TDS_194J_AGGREGATE,
            "194J",
        ),
    }

    has_tds_ledger = frame["ledger"].str.lower().str.contains("tds|tax deducted", na=False)
    rows: list[pd.DataFrame] = []
    sections: list[str] = []

    for keywords, limit, section in heads.values():
        pattern = "|".join(keywords)
        bucket = frame[
            frame["ledger"].str.lower().str.contains(pattern, na=False) & (frame["debit"] > 0)
        ]
        if bucket.empty:
            continue
        by_party = bucket.groupby("party")["debit"].sum()
        crossed = by_party[by_party > limit].index
        if len(crossed) == 0:
            continue
        subset = bucket[bucket["party"].isin(crossed)]
        if has_tds_ledger.any():
            # A TDS ledger exists somewhere in the file, so only flag parties with
            # no TDS entry of their own anywhere in the data.
            parties_with_tds = set(frame[has_tds_ledger]["party"])
            subset = subset[~subset["party"].isin(parties_with_tds)]
        if subset.empty:
            continue
        rows.append(subset)
        sections.append(section)

    if not rows:
        return None

    hits = pd.concat(rows)
    return _finding(
        hits,
        code="R06",
        title="TDS thresholds crossed with no deduction traced",
        severity="High",
        basis=f"Sections {', '.join(sorted(set(sections)))} of the Income tax Act, 1961",
        why_it_matters=(
            "Once the annual aggregate for a party crosses the threshold, tax has to "
            "be deducted on the whole of it. A shortfall attracts disallowance of 30 "
            "per cent of the expense along with interest under section 201."
        ),
        suggested_action=(
            "Reconcile the party-wise aggregate with Form 26Q for all four quarters. "
            "Report any shortfall in clause 34 of Form 3CD and quantify the "
            "disallowance under section 40(a)(ia)."
        ),
    )


def rule_weekend_postings(frame: pd.DataFrame) -> Finding | None:
    """Material entries dated on a Sunday."""
    mask = (frame["date"].dt.weekday == 6) & (frame["abs_amount"] >= MATERIALITY_FLOOR)
    hits = frame[mask]
    if hits.empty:
        return None
    return _finding(
        hits,
        code="R07",
        title="Material entries dated on a Sunday",
        severity="Low",
        basis="SA 240 - unusual timing of transactions",
        why_it_matters=(
            "A transaction dated on a day the business is normally closed is worth a "
            "second look. It is often a back-dated entry rather than a genuine "
            "Sunday transaction."
        ),
        suggested_action=(
            "Compare the voucher date with the date the entry was created in the "
            "accounting software and with the supporting document."
        ),
    )


def rule_missing_narration(frame: pd.DataFrame) -> Finding | None:
    """Material entries carrying no narration."""
    mask = frame["narration"].str.strip().eq("") & (frame["abs_amount"] >= MATERIALITY_FLOOR)
    hits = frame[mask]
    if hits.empty:
        return None
    return _finding(
        hits,
        code="R08",
        title="Material entries without a narration",
        severity="Low",
        basis="Section 128 of the Companies Act, 2013 - proper books of account",
        why_it_matters=(
            "An entry with no narration cannot be understood without going back to "
            "the person who passed it, which weakens the audit trail and the "
            "company's own record keeping."
        ),
        suggested_action=(
            "Ask the accounts team to complete the narration for these vouchers and "
            "make a narration mandatory in the software going forward."
        ),
    )


def rule_dormant_party_activity(frame: pd.DataFrame) -> Finding | None:
    """A party with a single large transaction and nothing else all year."""
    grouped = frame.groupby("party").agg(
        entries=("row_id", "count"), value=("abs_amount", "sum")
    )
    threshold = max(frame["abs_amount"].quantile(0.97), MATERIALITY_FLOOR * 10)
    suspect = grouped[(grouped["entries"] <= 2) & (grouped["value"] >= threshold)].index
    if len(suspect) == 0:
        return None
    hits = frame[frame["party"].isin(suspect)]
    return _finding(
        hits,
        code="R09",
        title="Large value parties with almost no transaction history",
        severity="Medium",
        basis="SA 240 and SA 550 - related parties and unusual transactions",
        why_it_matters=(
            "A party that appears once or twice for a large sum, and never again, is "
            "the pattern seen with accommodation entries and with one-off "
            "arrangements that have not been put through the usual approval route."
        ),
        suggested_action=(
            "Obtain the party's GST registration and PAN, verify the registration on "
            "the GST portal, and confirm delivery of the goods or services. Check "
            "whether the party is a related party under section 2(76)."
        ),
    )


def rule_circular_funds(frame: pd.DataFrame) -> Finding | None:
    """The same amount leaving and returning for the same party."""
    debits = frame[frame["debit"] > MATERIALITY_FLOOR][["party", "debit", "date", "row_id"]]
    credits = frame[frame["credit"] > MATERIALITY_FLOOR][["party", "credit", "date", "row_id"]]
    if debits.empty or credits.empty:
        return None

    merged = debits.merge(
        credits, left_on=["party", "debit"], right_on=["party", "credit"], suffixes=("_d", "_c")
    )
    if merged.empty:
        return None
    merged["gap"] = (merged["date_c"] - merged["date_d"]).dt.days
    merged = merged[merged["gap"].between(0, 45)]
    if merged.empty:
        return None

    row_ids = set(merged["row_id_d"]) | set(merged["row_id_c"])
    hits = frame[frame["row_id"].isin(row_ids)]
    return _finding(
        hits,
        code="R10",
        title="Funds paid out and received back at the same figure",
        severity="Medium",
        basis="SA 240 - transactions lacking an apparent business rationale",
        why_it_matters=(
            "An identical amount going out and coming back within a few weeks has no "
            "trading effect. It is usually an advance that was reversed, but it is "
            "also how funds are routed to dress up a bank balance or a turnover "
            "figure."
        ),
        suggested_action=(
            "Read the correspondence behind the advance and its refund, and confirm "
            "that both legs sit in the bank statement on the dates recorded."
        ),
    )


RULES: list[Callable[[pd.DataFrame], Finding | None]] = [
    rule_round_sum_entries,
    rule_year_end_journals,
    rule_cash_payments_above_limit,
    rule_near_threshold_splitting,
    rule_duplicate_payments,
    rule_tds_thresholds,
    rule_weekend_postings,
    rule_missing_narration,
    rule_dormant_party_activity,
    rule_circular_funds,
]


def run_rules(frame: pd.DataFrame) -> list[Finding]:
    """Apply every rule and return the findings, most serious first."""
    findings = []
    for rule in RULES:
        try:
            result = rule(frame)
        except Exception as exc:  # a broken rule must not stop the scrutiny
            print(f"  ! rule {rule.__name__} could not be applied: {exc}")
            continue
        if result is not None:
            findings.append(result)
    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), -f.value))
    return findings
