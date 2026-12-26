"""Scoring and report writing."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from .rules import Finding

# Weight applied to each flagged entry when the risk score is computed. A high
# severity entry counts for its full value, a low severity entry for a quarter.
SEVERITY_WEIGHT = {"High": 1.0, "Medium": 0.6, "Low": 0.25}


def inr(value: float | None) -> str:
    """Format a number in the Indian numbering system."""
    if value is None:
        return "n.a."
    negative = value < 0
    whole = f"{abs(value):.2f}"
    units, decimals = whole.split(".")
    if len(units) > 3:
        head, tail = units[:-3], units[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        units = ",".join(groups + [tail])
    out = f"Rs {units}.{decimals}"
    return f"({out})" if negative else out


def risk_score(findings: list[Finding], total_rows: int) -> dict:
    """A single 0 to 100 figure summarising how much attention the file needs.

    The score is the weighted proportion of entries that a rule has picked up. A
    file where nothing is flagged scores zero. A file where every entry carries a
    high severity observation scores 100. One entry can be picked up by more than
    one rule, which is intentional: an entry that trips three rules should weigh
    more than an entry that trips one.
    """
    weighted = sum(SEVERITY_WEIGHT.get(f.severity, 0.5) * f.count for f in findings)
    score = min(round(weighted / max(total_rows, 1) * 100), 100)
    if score >= 60:
        band, guidance = "High", "Extend substantive testing and raise the sample size."
    elif score >= 30:
        band, guidance = "Moderate", "Test the high severity findings in full and sample the rest."
    else:
        band, guidance = "Low", "Normal substantive procedures appear sufficient."
    return {"score": score, "band": band, "guidance": guidance}


def build_summary(
    frame: pd.DataFrame,
    findings: list[Finding],
    benford: dict,
    ratios: dict | None,
    client_name: str,
) -> dict:
    """Assemble everything the dashboard and the report need."""
    fy_start, fy_end = frame["date"].min(), frame["date"].max()
    top_parties = (
        frame.groupby("party")["abs_amount"].sum().sort_values(ascending=False).head(10)
    )
    monthly = (
        frame.set_index("date")["abs_amount"].resample("ME").sum().sort_index()
    )
    by_ledger = (
        frame.groupby("ledger")["abs_amount"].sum().sort_values(ascending=False).head(10)
    )

    flagged_rows = sum(f.count for f in findings)
    return {
        "meta": {
            "client_name": client_name,
            "generated_at": datetime.now().strftime("%d-%m-%Y %H:%M"),
            "period_from": fy_start.strftime("%d-%m-%Y"),
            "period_to": fy_end.strftime("%d-%m-%Y"),
            "total_entries": int(len(frame)),
            "total_value": round(float(frame["abs_amount"].sum()), 2),
            "flagged_entries": int(flagged_rows),
            "unique_parties": int(frame["party"].nunique()),
            "unique_ledgers": int(frame["ledger"].nunique()),
        },
        "risk": risk_score(findings, len(frame)),
        "findings": [f.to_dict() for f in findings],
        "benford": benford,
        "ratios": ratios,
        "charts": {
            "severity": {
                level: sum(1 for f in findings if f.severity == level)
                for level in ("High", "Medium", "Low")
            },
            "monthly_value": [
                {"month": idx.strftime("%b %Y"), "value": round(float(val), 2)}
                for idx, val in monthly.items()
            ],
            "top_parties": [
                {"party": party, "value": round(float(val), 2)}
                for party, val in top_parties.items()
            ],
            "by_ledger": [
                {"ledger": ledger, "value": round(float(val), 2)}
                for ledger, val in by_ledger.items()
            ],
        },
    }


def write_markdown(summary: dict, path) -> None:
    """Write the scrutiny report that goes into the audit file."""
    meta, risk = summary["meta"], summary["risk"]
    lines: list[str] = []
    add = lines.append

    add(f"# Ledger scrutiny report: {meta['client_name']}")
    add("")
    add(f"Period covered: {meta['period_from']} to {meta['period_to']}  ")
    add(f"Report generated: {meta['generated_at']}  ")
    add("Prepared with LedgerLens, an AI assisted scrutiny tool. Every observation")
    add("below requires the judgement of the engagement partner before it is acted on.")
    add("")
    add("## 1. The file at a glance")
    add("")
    add("| Measure | Figure |")
    add("| --- | --- |")
    add(f"| Entries examined | {meta['total_entries']:,} |")
    add(f"| Value examined | {inr(meta['total_value'])} |")
    add(f"| Entries flagged for review | {meta['flagged_entries']:,} |")
    add(f"| Distinct parties | {meta['unique_parties']:,} |")
    add(f"| Distinct ledgers | {meta['unique_ledgers']:,} |")
    add(f"| Risk score | {risk['score']} of 100 ({risk['band']}) |")
    add("")
    add(f"**Audit response suggested:** {risk['guidance']}")
    add("")
    add("## 2. Observations")
    add("")

    if not summary["findings"]:
        add("No observation was raised by the rule set on this data.")
    for finding in summary["findings"]:
        add(f"### {finding['code']} - {finding['title']}")
        add("")
        add(f"- **Severity:** {finding['severity']}")
        add(f"- **Entries picked up:** {finding['count']:,}")
        add(f"- **Value involved:** {inr(finding['value'])}")
        add(f"- **Reference:** {finding['basis']}")
        add("")
        add(f"**Why it matters.** {finding['why_it_matters']}")
        add("")
        add(f"**Suggested procedure.** {finding['suggested_action']}")
        add("")
        if finding["vouchers"]:
            add("Largest entries under this observation:")
            add("")
            add("| Date | Voucher | Ledger | Party | Amount |")
            add("| --- | --- | --- | --- | --- |")
            for voucher in finding["vouchers"][:8]:
                add(
                    f"| {voucher['date']} | {voucher['voucher_no']} | {voucher['ledger']} "
                    f"| {voucher['party']} | {inr(voucher['amount'])} |"
                )
            add("")

    benford = summary["benford"]
    add("## 3. Benford first digit test")
    add("")
    if not benford["applicable"]:
        add(benford["reason"])
    else:
        add(
            f"Sample size {benford['sample_size']:,}. Mean absolute deviation "
            f"{benford['mad']}, which reads as **{benford['conformity']}**."
        )
        add("")
        add("| Leading digit | Observed % | Expected % | z | Flagged |")
        add("| --- | --- | --- | --- | --- |")
        for row in benford["digits"]:
            mark = "yes" if row["significant"] else ""
            add(
                f"| {row['digit']} | {row['observed_pct']} | {row['expected_pct']} "
                f"| {row['z']} | {mark} |"
            )
        add("")
        if benford["flagged_digits"]:
            digits = ", ".join(str(d) for d in benford["flagged_digits"])
            add(
                f"Digits {digits} depart from the expected frequency. Draw an "
                "additional sample from amounts beginning with those digits."
            )
    add("")

    if summary.get("ratios"):
        add("## 4. Ratio analysis")
        add("")
        add("| Ratio | Value | Unit | Basis |")
        add("| --- | --- | --- | --- |")
        for ratio in summary["ratios"]["ratios"]:
            value = "n.a." if ratio["value"] is None else ratio["value"]
            add(f"| {ratio['name']} | {value} | {ratio['unit']} | {ratio['basis']} |")
        add("")
        cycle = summary["ratios"].get("cycle", {})
        if cycle:
            add("Working capital cycle:")
            add("")
            for name, value in cycle.items():
                add(f"- {name}: {'n.a.' if value is None else value}")
            add("")

    add("## 5. Limitation")
    add("")
    add("The tool reads the data placed before it. It cannot confirm the")
    add("completeness of that data, cannot read the supporting documents, and does")
    add("not express any opinion. The observations are pointers for the audit team,")
    add("and the conclusion on each of them stays with the auditor.")
    add("")

    path.write_text("\n".join(lines), encoding="utf-8")
