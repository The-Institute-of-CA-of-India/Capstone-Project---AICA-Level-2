"""Stage 5a - Excel workbook export (generated in memory; nothing written to disk)."""
from __future__ import annotations

import io

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .config import APP_NAME, APP_TAGLINE, FIRM_NAME, FIRM_URL, REVIEW_STATUSES
from .report_common import (DISCLAIMER, EXPOSURE_NOTE, GENERATOR, LIMITATIONS, RISK_NOTE, WORKFLOW,
                            rule_descriptions)
from .utils import format_inr

NAVY, GOLD = "0B1F3A", "B8975A"
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
BAND_FILL = PatternFill("solid", fgColor="F3EEE3")
TITLE_FONT = Font(name="Calibri", size=16, bold=True, color=NAVY)
SUB_FONT = Font(name="Calibri", size=10, italic=True, color="6B7280")
HEAD_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
SECTION_FONT = Font(name="Calibri", size=12, bold=True, color=NAVY)
WRAP = Alignment(wrap_text=True, vertical="top")
THIN = Border(bottom=Side(style="thin", color="D1D5DB"))
RISK_FILL = {"High": "FBE4E2", "Medium": "FDF0D9", "Low": "E3EDF4"}
INR_FMT = "#,##,##0.00"


def _banner(ws, title: str, meta: dict, width: int = 8):
    ws["A1"] = f"{APP_NAME} - {title}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"{APP_TAGLINE} | {FIRM_NAME} | {FIRM_URL}"
    ws["A2"].font = SUB_FONT
    ws["A3"] = f"Entity: {meta.get('entity', '-')}   |   Source: {meta.get('file_name', '-')}   |   " \
               f"Generated: {meta.get('generated_at', '-')}"
    ws["A3"].font = SUB_FONT
    for col in range(1, width + 1):
        ws.cell(row=4, column=col).fill = PatternFill("solid", fgColor=GOLD)
    ws.row_dimensions[4].height = 3
    ws.sheet_view.showGridLines = False


def _table(ws, start_row: int, headers: list[str], rows: list[list], widths: list[int] | None = None,
           money_cols: tuple[int, ...] = (), risk_col: int | None = None) -> int:
    for j, h in enumerate(headers, 1):
        c = ws.cell(row=start_row, column=j, value=h)
        c.font, c.fill, c.alignment = HEAD_FONT, HEADER_FILL, Alignment(wrap_text=True, vertical="center")
    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(row=start_row + i, column=j, value=v)
            c.alignment, c.border = WRAP, THIN
            if j in money_cols:
                c.number_format = INR_FMT
            if risk_col and j == risk_col and v in RISK_FILL:
                c.fill = PatternFill("solid", fgColor=RISK_FILL[v])
                c.font = Font(bold=True)
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    return start_row + len(rows) + 2


def _section(ws, row: int, text: str) -> int:
    ws.cell(row=row, column=1, value=text).font = SECTION_FONT
    return row + 1


def _para(ws, row: int, text: str, width_cols: int = 6, height: int | None = None) -> int:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=width_cols)
    c = ws.cell(row=row, column=1, value=text)
    c.alignment = WRAP
    ws.row_dimensions[row].height = height or max(15, 15 * (len(text) // 110 + 1))
    return row + 1


def build_excel_report(findings: pd.DataFrame, summary: dict, cfg, meta: dict, ai=None,
                       ai_content: dict | None = None) -> bytes:
    """Return the five-sheet workbook as bytes. `findings` must contain review_status / reviewer_remarks."""
    wb = Workbook()

    # ---- Sheet 1: Executive Summary
    ws = wb.active
    ws.title = "Executive Summary"
    _banner(ws, "Executive Summary", meta, 6)
    r = _section(ws, 6, "Scope of analysis")
    scope = [
        ["Entity", meta.get("entity", "-")],
        ["Source file", meta.get("file_name", "-")],
        ["Financial period", f"{cfg.period_start:%d-%b-%Y} to {cfg.period_end:%d-%b-%Y}"],
        ["Materiality threshold (INR)", cfg.materiality],
        ["Reviewer", meta.get("reviewer") or "Not specified"],
    ]
    scope_start = r
    r = _table(ws, r, ["Item", "Detail"], scope, [34, 22, 18, 18, 18, 30])
    ws.cell(row=scope_start + 4, column=2).number_format = INR_FMT  # materiality row

    r = _section(ws, r, "Key metrics (computed by Python - deterministic)")
    kpis = [
        ["Total transactions", summary["total_transactions"]],
        ["Total transaction value (INR, gross)", summary["total_value"]],
        ["Unique transactions flagged", summary["flagged_transactions"]],
        ["Total exceptions", summary["total_exceptions"]],
        ["High-risk exceptions", summary["high_risk_exceptions"]],
        ["Unique financial exposure (INR)", summary["unique_exposure"]],
        ["Gross flagged amount before de-duplication (INR)", summary["gross_flagged_amount"]],
        ["Transactions with multiple flags", summary["multi_exception_transactions"]],
    ]
    first = r + 1  # first data row
    r = _table(ws, r, ["Metric", "Value"], kpis)
    for row in (first + 1, first + 5, first + 6):  # value, exposure, gross flagged
        ws.cell(row=row, column=2).number_format = INR_FMT
    r = _para(ws, r - 1, EXPOSURE_NOTE) + 1

    r = _section(ws, r, "Exceptions by category")
    r = _table(ws, r, ["Category", "Findings", "Gross amount (INR)"],
               [[c["category_label"], c["findings"], c["amount"]] for c in summary["by_category"]], money_cols=(3,))
    r = _section(ws, r, "Exceptions by risk")
    r = _table(ws, r, ["Risk", "Findings"], [[k, v] for k, v in summary["by_risk"].items()], risk_col=1)

    if ai is not None and ai_content:
        title = "AI-assisted executive summary" if ai.is_ai else "Offline template summary"
        r = _section(ws, r, f"{title} - {ai.label}")
        r = _para(ws, r, ai_content.get("executive_summary", ""), height=120) + 1
    else:
        r = _section(ws, r, "AI-assisted interpretation")
        r = _para(ws, r, "Not generated for this report. Findings above are deterministic only.") + 1
    r = _section(ws, r, "Professional judgement disclaimer")
    _para(ws, r, DISCLAIMER, height=90)

    # ---- Sheet 2: Exception Register
    ws = wb.create_sheet("Exception Register")
    _banner(ws, "Exception Register (deterministic findings)", meta, 14)
    headers = ["Finding ID", "Source Row", "Voucher No", "Date", "Ledger", "Party", "Narration", "Category",
               "Amount (INR)", "Risk", "Reason for flagging", "Recommended verification procedure",
               "Flags on txn", "Review status"]
    rows = [[f.finding_id, int(f.source_row), f.voucher_no or "(blank)", f.date.strftime("%d-%m-%Y"), f.ledger,
             f.party, f.narration, f.category_label, float(f.amount), f.risk, f.reason, f.procedure,
             int(f.exceptions_on_txn), f.review_status] for f in findings.itertuples()]
    _table(ws, 6, headers, rows, [11, 8, 12, 11, 22, 22, 30, 24, 14, 9, 45, 50, 7, 18], money_cols=(9,), risk_col=10)
    ws.freeze_panes = "B7"
    ws.auto_filter.ref = f"A6:{get_column_letter(len(headers))}{6 + len(rows)}"

    # ---- Sheet 3: Client Queries
    ws = wb.create_sheet("Client Queries")
    _banner(ws, "Draft Client Queries", meta, 4)
    if ai is not None and ai_content and ai_content.get("client_queries"):
        ws["A5"] = f"Source: {ai.label}. Draft only - review and edit before sending to the client."
        q_rows = [[i, ", ".join(q.get("finding_ids", [])), q.get("query", ""), "Draft - pending reviewer approval"]
                  for i, q in enumerate(ai_content["client_queries"], 1)]
    else:
        ws["A5"] = "Source: deterministic template (no AI interpretation generated). Draft only."
        q_rows = [[i, f.finding_id, f"Please provide supporting documents and an explanation for the entry on "
                   f"{f.date:%d-%b-%Y} in '{f.ledger}' for INR {format_inr(f.amount)} ({f.category_label.lower()}).",
                   "Draft - pending reviewer approval"]
                  for i, f in enumerate(findings[findings["risk"] == "High"].head(15).itertuples(), 1)]
    ws["A5"].font = SUB_FONT
    _table(ws, 7, ["#", "Finding ID(s)", "Draft query", "Status"], q_rows, [5, 20, 90, 30])

    # ---- Sheet 4: Review Status
    ws = wb.create_sheet("Review Status")
    _banner(ws, "Human-in-the-loop Review Status", meta, 7)
    counts = findings["review_status"].value_counts().reindex(REVIEW_STATUSES, fill_value=0)
    r = _table(ws, 6, ["Review status", "Findings"], [[k, int(v)] for k, v in counts.items()])
    _table(ws, r, ["Finding ID", "Category", "Risk", "Amount (INR)", "Review status", "Reviewer remarks",
                   "Transaction reference"],
           [[f.finding_id, f.category_label, f.risk, float(f.amount), f.review_status, f.reviewer_remarks,
             f.txn_reference] for f in findings.itertuples()],
           [12, 30, 9, 14, 30, 50, 40], money_cols=(4,), risk_col=3)

    # ---- Sheet 5: Analysis Methodology
    ws = wb.create_sheet("Analysis Methodology")
    _banner(ws, "Analysis Methodology", meta, 4)
    r = _section(ws, 6, "AI-assisted automated workflow (sequential, human-reviewed)")
    r = _table(ws, r, ["Stage", "Performed by", "Description"], [list(w) for w in WORKFLOW], [36, 26, 80, 12])
    r = _section(ws, r, "Deterministic exception rules")
    r = _table(ws, r, ["Category", "Rule applied", "Base risk"], [list(x) for x in rule_descriptions(cfg)])
    r = _para(ws, r - 1, RISK_NOTE.format(mat=format_inr(cfg.materiality, 0)), 3) + 1
    r = _section(ws, r, "AI usage")
    ai_text = (f"{ai.label}. Generated {ai.generated_at}." if ai is not None else "No AI interpretation generated.") + \
        " Only masked, structured exception data is transmitted after explicit user confirmation; party names are " \
        "tokenised and identifiers scrubbed; narrations are excluded unless authorised. All numbers are computed " \
        "by Python."
    r = _para(ws, r, ai_text, 3, 60) + 1
    if ai is not None and ai.guard_warnings:
        r = _section(ws, r, "Hallucination guard warnings")
        for w in ai.guard_warnings:
            r = _para(ws, r, w, 3)
        r += 1
    r = _section(ws, r, "Limitations")
    for item in LIMITATIONS:
        r = _para(ws, r, f"- {item}", 3)
    r = _section(ws, r + 1, "Disclaimer")
    r = _para(ws, r, DISCLAIMER, 3, 90)
    ws.cell(row=r + 1, column=1, value=f"Generated by {GENERATOR}").font = SUB_FONT

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
