"""Excel and PDF report generation."""
import io

from openpyxl import load_workbook

from modules.ai_engine import AIResult, SOURCE_GEMINI, generate_offline_observations
from modules.report_excel import build_excel_report
from modules.report_pdf import build_pdf_report

META = {"entity": "Test Entity", "file_name": "demo.csv", "generated_at": "01-Jan-2026 10:00",
        "reviewer": "Reviewer", "validation": {}}
SHEETS = ["Executive Summary", "Exception Register", "Client Queries", "Review Status", "Analysis Methodology"]


def test_excel_without_ai(demo_result, cfg):
    _, f, s, _ = demo_result
    wb = load_workbook(io.BytesIO(build_excel_report(f, s, cfg, META)))
    assert wb.sheetnames == SHEETS
    reg = wb["Exception Register"]
    assert reg.max_row - 6 == len(f)
    assert reg["A7"].value == "EXC-0001"


def test_excel_with_offline_and_review_status(demo_result, cfg):
    _, f, s, _ = demo_result
    f = f.copy()
    f.loc[0, "review_status"] = "Resolved"
    f.loc[0, "reviewer_remarks"] = "Agreed to invoice"
    ai = generate_offline_observations(f, s)
    wb = load_workbook(io.BytesIO(build_excel_report(f, s, cfg, META, ai, ai.content)))
    values = [c.value for row in wb["Review Status"].iter_rows() for c in row]
    assert "Agreed to invoice" in values and "Resolved" in values
    summary_text = " ".join(str(c.value) for row in wb["Executive Summary"].iter_rows() for c in row if c.value)
    assert "NOT AI-generated" in summary_text


def test_pdf_generation(demo_result, cfg):
    _, f, s, _ = demo_result
    pdf = build_pdf_report(f, s, cfg, META)
    assert pdf.startswith(b"%PDF") and len(pdf) > 5_000
    ai = AIResult(SOURCE_GEMINI, {"executive_summary": "Summary", "observations": ["Obs"],
                                  "accounting_implications": ["Imp"], "verification_procedures": ["Proc"],
                                  "client_queries": [{"finding_ids": ["EXC-0001"], "query": "Q?"}],
                                  "corrective_actions": ["Act"]}, model="test", guard_warnings=["warn <&>"])
    pdf2 = build_pdf_report(f, s, cfg, META, ai, ai.content)
    assert pdf2.startswith(b"%PDF") and len(pdf2) > len(pdf)


def test_reports_handle_no_findings(cfg):
    import pandas as pd
    from conftest import make_ledger, validate
    from modules.exception_engine import run_scrutiny, summarise
    df = validate(make_ledger([("07-04-2025", "V1", "Rent", "A", "Rent", "1234.56", "")])).clean_df
    f = run_scrutiny(df, cfg).assign(review_status="Pending", reviewer_remarks="")
    s = summarise(df, f)
    assert s["total_exceptions"] == 0
    assert build_pdf_report(f, s, cfg, META).startswith(b"%PDF")
    assert load_workbook(io.BytesIO(build_excel_report(f, s, cfg, META))).sheetnames == SHEETS
