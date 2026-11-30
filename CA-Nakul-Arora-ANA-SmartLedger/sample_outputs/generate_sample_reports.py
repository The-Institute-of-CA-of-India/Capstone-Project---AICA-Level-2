"""Generate sample Excel and PDF reports from the demo ledger in OFFLINE mode (no API call).

Usage:  python sample_outputs/generate_sample_reports.py
The interpretation section is clearly labelled as deterministic template output - not AI-generated.
"""
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules.ai_engine import generate_offline_observations  # noqa: E402
from modules.config import ScrutinyConfig  # noqa: E402
from modules.data_loader import apply_mapping, suggest_mapping  # noqa: E402
from modules.demo_data import DEMO_ENTITY, PERIOD, generate_demo_ledger  # noqa: E402
from modules.exception_engine import run_scrutiny, summarise  # noqa: E402
from modules.report_excel import build_excel_report  # noqa: E402
from modules.report_pdf import build_pdf_report  # noqa: E402
from modules.validator import validate_ledger  # noqa: E402

if __name__ == "__main__":
    ledger, _ = generate_demo_ledger()
    mapping = suggest_mapping(list(ledger.columns))
    v = validate_ledger(apply_mapping(ledger, mapping), mapping)
    cfg = ScrutinyConfig(period_start=PERIOD[0], period_end=PERIOD[1])
    f = run_scrutiny(v.clean_df, cfg, v.available_fields)
    f["review_status"], f["reviewer_remarks"] = "Pending", ""
    # Illustrative reviewer actions
    f.loc[f.index[:5], "review_status"] = "Accepted for further verification"
    f.loc[f.index[:5], "reviewer_remarks"] = "Supporting documents requested from client"
    f.loc[f["category"] == "WEEKEND", "review_status"] = "Rejected"
    f.loc[f["category"] == "WEEKEND", "reviewer_remarks"] = "Entity operates six days a week; posting date verified"
    f.loc[f["category"] == "MISSING_NARRATION", "review_status"] = "Resolved"
    f.loc[f["category"] == "MISSING_NARRATION", "reviewer_remarks"] = "Narration updated by accountant"
    s = summarise(v.clean_df, f)
    ai = generate_offline_observations(f, s)
    meta = {"entity": DEMO_ENTITY, "file_name": "demo_ledger.csv (synthetic)",
            "generated_at": datetime.now().strftime("%d-%b-%Y %H:%M"), "reviewer": "Demo Reviewer",
            "ai_reviewed": True, "validation": v.info}
    out = ROOT / "sample_outputs"
    (out / "Sample_Report_Offline_Mode.xlsx").write_bytes(build_excel_report(f, s, cfg, meta, ai, ai.content))
    (out / "Sample_Report_Offline_Mode.pdf").write_bytes(build_pdf_report(f, s, cfg, meta, ai, ai.content))
    print(f"Generated sample reports: {s['total_exceptions']} findings, exposure {s['unique_exposure']:,.2f}")
