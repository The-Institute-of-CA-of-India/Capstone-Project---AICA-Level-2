"""Command line entry point.

    python -m ledgerlens.cli --ledger data/sample_ledger.csv \
        --trial-balance data/sample_trial_balance.csv \
        --client "Demo Manufacturing Pvt Ltd"
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from .benford import benford_analysis
from .loader import load_ledger, load_trial_balance
from .ai_notes import generate_notes
from .ratios import compute_ratios
from .report import build_summary, inr, write_markdown
from .rules import run_rules

ROOT = Path(__file__).resolve().parents[2]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ledgerlens",
        description="AI assisted ledger scrutiny for Chartered Accountants.",
    )
    parser.add_argument(
        "--ledger",
        default=str(ROOT / "data" / "sample_ledger.csv"),
        help="Ledger or day book export in CSV or Excel.",
    )
    parser.add_argument(
        "--trial-balance",
        default=str(ROOT / "data" / "sample_trial_balance.csv"),
        help="Trial balance for the ratio analysis. Optional.",
    )
    parser.add_argument(
        "--client",
        default="Demo Manufacturing Pvt Ltd",
        help="Client name as it should appear on the report.",
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / "output"),
        help="Folder for findings.json and the scrutiny report.",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Skip the drafting step and produce the findings only.",
    )
    parser.add_argument(
        "--no-publish",
        action="store_true",
        help="Do not copy findings.json into the web dashboard folder.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("LedgerLens")
    print("=" * 60)

    print(f"Reading ledger: {args.ledger}")
    frame = load_ledger(args.ledger)
    print(f"  {len(frame):,} entries, {inr(float(frame['abs_amount'].sum()))} in value")

    trial_balance = None
    tb_path = Path(args.trial_balance) if args.trial_balance else None
    if tb_path and tb_path.exists():
        print(f"Reading trial balance: {tb_path}")
        trial_balance = load_trial_balance(tb_path)
    else:
        print("No trial balance supplied, so the ratio analysis is skipped.")

    print("Applying the rule set")
    findings = run_rules(frame)
    for finding in findings:
        print(
            f"  [{finding.severity:<6}] {finding.code} {finding.title}: "
            f"{finding.count} entries, {inr(finding.value)}"
        )
    if not findings:
        print("  no observation raised")

    print("Running the Benford first digit test")
    benford = benford_analysis(frame)
    if benford["applicable"]:
        print(f"  {benford['conformity']} (mean absolute deviation {benford['mad']})")
    else:
        print(f"  skipped: {benford['reason']}")

    ratios = compute_ratios(trial_balance) if trial_balance is not None else None

    summary = build_summary(frame, findings, benford, ratios, args.client)
    risk = summary["risk"]
    print(f"Risk score: {risk['score']} of 100 ({risk['band']})")

    findings_path = output_dir / "findings.json"
    findings_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote {findings_path}")

    report_path = output_dir / "scrutiny_report.md"
    write_markdown(summary, report_path)
    print(f"Wrote {report_path}")

    if not args.no_publish:
        web_data = ROOT / "web" / "data"
        web_data.mkdir(parents=True, exist_ok=True)
        shutil.copy(findings_path, web_data / "findings.json")
        print(f"Copied findings to {web_data / 'findings.json'} for the dashboard")

    if not args.no_ai:
        print("Preparing the drafting layer")
        for task, outcome in generate_notes(summary, output_dir / "ai").items():
            print(f"  {task}: {outcome}")

    print("=" * 60)
    print("Done. Open web/index.html to view the dashboard.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
