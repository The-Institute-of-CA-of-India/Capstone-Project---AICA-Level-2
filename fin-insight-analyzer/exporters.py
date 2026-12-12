import io
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd
from jinja2 import Template
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ai_mapper import CANONICAL_ACCOUNTS

NAVY_FILL = PatternFill("solid", fgColor="1B365D")
SUB_FILL = PatternFill("solid", fgColor="D9E2EC")
ZEBRA_FILL = PatternFill("solid", fgColor="F8FAFC")
THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)


def _auto_fit(ws) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max((len(str(cell.value or "")) for cell in col), default=10)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 48)


def generate_excel_workbook(
    company_name: str,
    basis: str,
    matrix: pd.DataFrame,
    model: Dict[str, pd.DataFrame],
    alerts: List[Dict],
    peer_df: Optional[pd.DataFrame] = None,
    peer_year: str = "",
) -> bytes:
    wb = Workbook()
    years = sorted(matrix.columns.tolist())

    # ---------------------------------------------------------
    # Sheet 1: Executive Summary & Management Decision Alerts
    # ---------------------------------------------------------
    ws_exec = wb.active
    ws_exec.title = "Executive_Summary"
    ws_exec["A1"] = f"{company_name} — Financial Analysis & Management Decision Pack"
    ws_exec["A1"].font = Font(name="Calibri", size=15, bold=True, color="1B365D")
    ws_exec["A2"] = f"Reporting Basis: {basis} | Units: INR Crores | Generated: {datetime.now():%d-%b-%Y %H:%M}"
    ws_exec["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")

    ws_exec["A4"] = "Key Performance Snapshot (Latest Year)"
    ws_exec["A4"].font = Font(size=12, bold=True, color="1B365D")

    latest_yr = years[-1]
    derived = model["derived"]
    ratios = model["ratios"]
    kpi_rows = [
        ("Revenue (₹ Cr)", derived.loc["Revenue (₹ Cr)", latest_yr], "#,##0.00"),
        ("EBITDA (₹ Cr)", derived.loc["EBITDA (₹ Cr)", latest_yr], "#,##0.00"),
        ("EBITDA Margin (%)", ratios.loc["EBITDA Margin (%)", latest_yr] / 100.0, "0.00%"),
        ("PAT (₹ Cr)", derived.loc["PAT (₹ Cr)", latest_yr], "#,##0.00"),
        ("ROCE (%)", ratios.loc["ROCE (%)", latest_yr] / 100.0, "0.00%"),
        ("ROE (%)", ratios.loc["ROE (%)", latest_yr] / 100.0, "0.00%"),
        ("Debt-to-Equity (x)", ratios.loc["Debt-to-Equity (x)", latest_yr], '0.00"x"'),
        ("Free Cash Flow (₹ Cr)", derived.loc["Free Cash Flow (₹ Cr)", latest_yr], "#,##0.00"),
        ("Cash Conversion Cycle (Days)", ratios.loc["Cash Conversion Cycle (Days)", latest_yr], "0.0"),
        ("Altman Z''-Score", ratios.loc["Altman Z''-Score", latest_yr], "0.00"),
    ]
    ws_exec.append(["Metric", latest_yr])
    for col_i in (1, 2):
        cell = ws_exec.cell(row=5, column=col_i)
        cell.fill = NAVY_FILL
        cell.font = Font(bold=True, color="FFFFFF")

    for idx, (m_name, val, num_fmt) in enumerate(kpi_rows, start=6):
        ws_exec.cell(row=idx, column=1, value=m_name).border = THIN_BORDER
        c_val = ws_exec.cell(row=idx, column=2, value=None if pd.isna(val) else float(val))
        c_val.number_format = num_fmt
        c_val.border = THIN_BORDER

    alert_start = 18
    ws_exec.cell(row=alert_start, column=1, value="Areas Requiring Management Attention & Action Plan").font = Font(
        size=12, bold=True, color="1B365D"
    )
    headers = ["Priority", "Focus Area", "Key Finding", "Recommended Management Action"]
    for ci, h in enumerate(headers, start=1):
        c = ws_exec.cell(row=alert_start + 1, column=ci, value=h)
        c.fill = NAVY_FILL
        c.font = Font(bold=True, color="FFFFFF")

    for idx, al in enumerate(alerts, start=alert_start + 2):
        ws_exec.cell(row=idx, column=1, value=al["severity"]).border = THIN_BORDER
        ws_exec.cell(row=idx, column=2, value=al["area"]).border = THIN_BORDER
        ws_exec.cell(row=idx, column=3, value=al["finding"]).border = THIN_BORDER
        ws_exec.cell(row=idx, column=4, value=al["action"]).border = THIN_BORDER
        for ci in range(1, 5):
            ws_exec.cell(row=idx, column=ci).alignment = Alignment(wrap_text=True, vertical="top")

    _auto_fit(ws_exec)

    # ---------------------------------------------------------
    # Sheet 2: Standardized Financials (INR Crores)
    # ---------------------------------------------------------
    ws_fin = wb.create_sheet("Standardized_Financials")
    ws_fin.cell(row=1, column=1, value=f"{company_name} — Standardized Financials ({basis}, INR Crores)").font = Font(
        size=13, bold=True, color="1B365D"
    )

    header_row = 3
    ws_fin.cell(row=header_row, column=1, value="Statement").fill = NAVY_FILL
    ws_fin.cell(row=header_row, column=2, value="Canonical Line Item").fill = NAVY_FILL
    ws_fin.cell(row=header_row, column=1).font = Font(bold=True, color="FFFFFF")
    ws_fin.cell(row=header_row, column=2).font = Font(bold=True, color="FFFFFF")
    for yi, yr in enumerate(years, start=3):
        c = ws_fin.cell(row=header_row, column=yi, value=yr)
        c.fill = NAVY_FILL
        c.font = Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(horizontal="right")

    row_map: Dict[str, int] = {}
    cur_r = 4
    stmt_titles = {
        "BS": "BALANCE SHEET (Schedule III Corporate)",
        "PL": "STATEMENT OF PROFIT & LOSS",
        "CF": "CASH FLOW STATEMENT",
    }
    for stmt in ["BS", "PL", "CF"]:
        ws_fin.cell(row=cur_r, column=1, value=stmt_titles[stmt]).font = Font(bold=True, color="1B365D")
        for ci in range(1, len(years) + 3):
            ws_fin.cell(row=cur_r, column=ci).fill = SUB_FILL
        cur_r += 1

        for acct in [a for a in CANONICAL_ACCOUNTS if a["statement"] == stmt]:
            code = acct["code"]
            row_map[code] = cur_r
            ws_fin.cell(row=cur_r, column=1, value=stmt).border = THIN_BORDER
            ws_fin.cell(row=cur_r, column=2, value=acct["label"]).border = THIN_BORDER
            for yi, yr in enumerate(years, start=3):
                val = 0.0
                if code in matrix.index and yr in matrix.columns and pd.notna(matrix.loc[code, yr]):
                    val = float(matrix.loc[code, yr])
                c = ws_fin.cell(row=cur_r, column=yi, value=val)
                c.number_format = "#,##0.00"
                c.border = THIN_BORDER
            cur_r += 1
        cur_r += 1

    _auto_fit(ws_fin)

    # ---------------------------------------------------------
    # Sheet 3: Ratio & DuPont Model (LIVE EXCEL FORMULAS)
    # ---------------------------------------------------------
    ws_rat = wb.create_sheet("Ratio_and_DuPont_Model")
    ws_rat.cell(row=1, column=1, value=f"{company_name} — Live-Formula Ratio & DuPont Model ({basis})").font = Font(
        size=13, bold=True, color="1B365D"
    )
    ws_rat.cell(row=3, column=1, value="Financial Metric / Ratio").fill = NAVY_FILL
    ws_rat.cell(row=3, column=1).font = Font(bold=True, color="FFFFFF")
    for yi, yr in enumerate(years, start=2):
        c = ws_rat.cell(row=3, column=yi, value=yr)
        c.fill = NAVY_FILL
        c.font = Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(horizontal="right")

    def fref(code: str, col_letter: str) -> str:
        return f"Standardized_Financials!{col_letter}{row_map[code]}"

    formula_specs = [
        ("EBITDA (₹ Cr)", lambda c: f"={fref('PL_REVENUE', c)}-{fref('PL_COGS', c)}-{fref('PL_EMPLOYEE_COST', c)}-{fref('PL_OTHER_EXPENSES', c)}", "#,##0.00"),
        ("EBIT (₹ Cr)", lambda c: f"=({fref('PL_REVENUE', c)}-{fref('PL_COGS', c)}-{fref('PL_EMPLOYEE_COST', c)}-{fref('PL_OTHER_EXPENSES', c)})-{fref('PL_DEPRECIATION', c)}", "#,##0.00"),
        ("Total Debt (₹ Cr)", lambda c: f"={fref('BS_LT_BORROWINGS', c)}+{fref('BS_ST_BORROWINGS', c)}+{fref('BS_LEASE_LIAB', c)}", "#,##0.00"),
        ("Net Debt (₹ Cr)", lambda c: f"=({fref('BS_LT_BORROWINGS', c)}+{fref('BS_ST_BORROWINGS', c)}+{fref('BS_LEASE_LIAB', c)})-{fref('BS_CASH_BANK', c)}", "#,##0.00"),
        ("Free Cash Flow (₹ Cr)", lambda c: f"={fref('CF_CFO', c)}-ABS({fref('CF_CAPEX', c)})", "#,##0.00"),
        ("EBITDA Margin (%)", lambda c: f"=IFERROR(({fref('PL_REVENUE', c)}-{fref('PL_COGS', c)}-{fref('PL_EMPLOYEE_COST', c)}-{fref('PL_OTHER_EXPENSES', c)})/{fref('PL_REVENUE', c)},0)", "0.00%"),
        ("PAT Margin (%)", lambda c: f"=IFERROR({fref('PL_PAT', c)}/{fref('PL_REVENUE', c)},0)", "0.00%"),
        ("ROE (%)", lambda c: f"=IFERROR({fref('PL_PAT', c)}/{fref('BS_TOTAL_EQUITY', c)},0)", "0.00%"),
        ("ROCE (%)", lambda c: f"=IFERROR((({fref('PL_REVENUE', c)}-{fref('PL_COGS', c)}-{fref('PL_EMPLOYEE_COST', c)}-{fref('PL_OTHER_EXPENSES', c)})-{fref('PL_DEPRECIATION', c)})/({fref('BS_TOTAL_ASSETS', c)}-{fref('BS_TOTAL_CURRENT_LIAB', c)}),0)", "0.00%"),
        ("ROA (%)", lambda c: f"=IFERROR({fref('PL_PAT', c)}/{fref('BS_TOTAL_ASSETS', c)},0)", "0.00%"),
        ("DuPont: Asset Turnover (x)", lambda c: f"=IFERROR({fref('PL_REVENUE', c)}/{fref('BS_TOTAL_ASSETS', c)},0)", '0.00"x"'),
        ("DuPont: Equity Multiplier (x)", lambda c: f"=IFERROR({fref('BS_TOTAL_ASSETS', c)}/{fref('BS_TOTAL_EQUITY', c)},0)", '0.00"x"'),
        ("Current Ratio (x)", lambda c: f"=IFERROR({fref('BS_TOTAL_CURRENT_ASSETS', c)}/{fref('BS_TOTAL_CURRENT_LIAB', c)},0)", '0.00"x"'),
        ("Quick Ratio (x)", lambda c: f"=IFERROR(({fref('BS_TOTAL_CURRENT_ASSETS', c)}-{fref('BS_INVENTORIES', c)})/{fref('BS_TOTAL_CURRENT_LIAB', c)},0)", '0.00"x"'),
        ("Debt-to-Equity (x)", lambda c: f"=IFERROR(({fref('BS_LT_BORROWINGS', c)}+{fref('BS_ST_BORROWINGS', c)}+{fref('BS_LEASE_LIAB', c)})/{fref('BS_TOTAL_EQUITY', c)},0)", '0.00"x"'),
        ("Interest Coverage Ratio (x)", lambda c: f"=IFERROR((({fref('PL_REVENUE', c)}-{fref('PL_COGS', c)}-{fref('PL_EMPLOYEE_COST', c)}-{fref('PL_OTHER_EXPENSES', c)})-{fref('PL_DEPRECIATION', c)})/{fref('PL_FINANCE_COST', c)},0)", '0.00"x"'),
        ("Receivable Days (DSO)", lambda c: f"=IFERROR({fref('BS_TRADE_RECEIVABLES', c)}/{fref('PL_REVENUE', c)}*365,0)", "0.0"),
        ("Inventory Days (DIO)", lambda c: f"=IFERROR({fref('BS_INVENTORIES', c)}/{fref('PL_COGS', c)}*365,0)", "0.0"),
        ("Payable Days (DPO)", lambda c: f"=IFERROR({fref('BS_TRADE_PAYABLES', c)}/{fref('PL_COGS', c)}*365,0)", "0.0"),
        ("CFO / PAT (Earnings Quality)", lambda c: f"=IFERROR({fref('CF_CFO', c)}/{fref('PL_PAT', c)},0)", '0.00"x"'),
    ]

    for r_offset, (label, formula_fn, num_fmt) in enumerate(formula_specs, start=4):
        lbl_cell = ws_rat.cell(row=r_offset, column=1, value=label)
        lbl_cell.border = THIN_BORDER
        if r_offset % 2 == 0:
            lbl_cell.fill = ZEBRA_FILL
        for yi in range(len(years)):
            fin_col_letter = get_column_letter(yi + 3)
            c = ws_rat.cell(row=r_offset, column=yi + 2, value=formula_fn(fin_col_letter))
            c.number_format = num_fmt
            c.border = THIN_BORDER
            if r_offset % 2 == 0:
                c.fill = ZEBRA_FILL

    _auto_fit(ws_rat)

    # ---------------------------------------------------------
    # Sheet 4: Peer Comparison (if peers selected)
    # ---------------------------------------------------------
    if peer_df is not None and not peer_df.empty:
        ws_peer = wb.create_sheet("Peer_Comparison")
        ws_peer.cell(row=1, column=1, value=f"Peer Benchmarking Matrix — {peer_year} ({basis})").font = Font(
            size=13, bold=True, color="1B365D"
        )
        comp_cols = [c for c in peer_df.columns if c not in ("Peer Average", "Peer Median")]
        all_headers = ["Metric"] + comp_cols + (["Peer Average", "Peer Median"] if len(comp_cols) > 1 else [])
        for ci, h in enumerate(all_headers, start=1):
            cell = ws_peer.cell(row=3, column=ci, value=h)
            cell.fill = NAVY_FILL
            cell.font = Font(bold=True, color="FFFFFF")

        for ri, metric in enumerate(peer_df.index, start=4):
            ws_peer.cell(row=ri, column=1, value=metric).border = THIN_BORDER
            for ci, comp in enumerate(comp_cols, start=2):
                val = peer_df.loc[metric, comp]
                c = ws_peer.cell(row=ri, column=ci, value=None if pd.isna(val) else float(val))
                c.number_format = "#,##0.00"
                c.border = THIN_BORDER
            if len(comp_cols) > 1:
                start_col = get_column_letter(3)
                end_col = get_column_letter(1 + len(comp_cols))
                c_avg = ws_peer.cell(
                    row=ri, column=len(comp_cols) + 2, value=f"=IFERROR(AVERAGE({start_col}{ri}:{end_col}{ri}),0)"
                )
                c_med = ws_peer.cell(
                    row=ri, column=len(comp_cols) + 3, value=f"=IFERROR(MEDIAN({start_col}{ri}:{end_col}{ri}),0)"
                )
                c_avg.number_format = "#,##0.00"
                c_med.number_format = "#,##0.00"
                c_avg.border = THIN_BORDER
                c_med.border = THIN_BORDER
        _auto_fit(ws_peer)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


HTML_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{{ company_name }} — Offline Financial Dashboard</title>
<style>
  body { font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; background: #f1f5f9; color: #0f172a; margin: 0; padding: 0; }
  .header { background: linear-gradient(135deg, #0f172a, #1e3a5f); color: #fff; padding: 28px 36px; }
  .header h1 { margin: 0 0 6px 0; font-size: 26px; }
  .header p { margin: 0; opacity: 0.85; font-size: 14px; }
  .container { max-width: 1320px; margin: 24px auto; padding: 0 20px 48px 20px; }
  .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 14px; margin-bottom: 24px; }
  .kpi { background: #fff; border-radius: 10px; padding: 16px 18px; box-shadow: 0 1px 4px rgba(15,23,42,0.08); border-top: 4px solid #1e3a5f; }
  .kpi .label { font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; color: #64748b; }
  .kpi .value { font-size: 22px; font-weight: 700; margin-top: 6px; color: #0f172a; }
  .section { background: #fff; border-radius: 10px; padding: 22px; margin-bottom: 22px; box-shadow: 0 1px 4px rgba(15,23,42,0.08); }
  .section h2 { margin: 0 0 14px 0; font-size: 18px; color: #1e3a5f; border-bottom: 2px solid #e2e8f0; padding-bottom: 8px; }
  .alert { padding: 12px 16px; border-radius: 8px; margin-bottom: 10px; border-left: 5px solid #64748b; background: #f8fafc; }
  .alert.CRITICAL { border-left-color: #dc2626; background: #fef2f2; }
  .alert.WATCH { border-left-color: #d97706; background: #fffbeb; }
  .alert.STRENGTH { border-left-color: #16a34a; background: #f0fdf4; }
  .alert strong { display: block; margin-bottom: 4px; }
  .charts-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(540px, 1fr)); gap: 18px; }
  .chart-card { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 8px; }
  th { background: #1e3a5f; color: #fff; text-align: right; padding: 9px 10px; }
  th:first-child { text-align: left; }
  td { padding: 8px 10px; border-bottom: 1px solid #e2e8f0; text-align: right; }
  td:first-child { text-align: left; font-weight: 500; }
  tr:nth-child(even) { background: #f8fafc; }
  .footer { text-align: center; color: #64748b; font-size: 12px; margin-top: 24px; }
</style>
</head>
<body>
  <div class="header">
    <h1>{{ company_name }} — Management Financial Dashboard</h1>
    <p>Basis: {{ basis }} | Period: {{ period }} | Units: INR Crores | 100% Offline Self-Contained Interactive Report | Generated: {{ timestamp }}</p>
  </div>
  <div class="container">
    <div class="kpi-grid">
      {% for k in kpis %}
      <div class="kpi">
        <div class="label">{{ k.label }}</div>
        <div class="value">{{ k.value }}</div>
      </div>
      {% endfor %}
    </div>

    <div class="section">
      <h2>Management Decision Signals & Priority Focus Areas</h2>
      {% for a in alerts %}
      <div class="alert {{ a.severity }}">
        <strong>[{{ a.severity }}] {{ a.area }}</strong>
        <div>{{ a.finding }}</div>
        <div style="margin-top:4px; color:#334155;"><em>Recommended Action:</em> {{ a.action }}</div>
      </div>
      {% endfor %}
    </div>

    <div class="section">
      <h2>Interactive Financial Analytics</h2>
      <div class="charts-grid">
        {% for c_html in chart_divs %}
        <div class="chart-card">{{ c_html | safe }}</div>
        {% endfor %}
      </div>
    </div>

    <div class="section">
      <h2>Multi-Year Ratio & Efficiency Summary</h2>
      {{ ratios_table | safe }}
    </div>

    {% if peer_table %}
    <div class="section">
      <h2>Peer Comparison Matrix ({{ peer_year }})</h2>
      {{ peer_table | safe }}
    </div>
    {% endif %}

    <div class="footer">Generated offline by FinInsight Corporate Analyzer (Python + Streamlit + Plotly). Hover, zoom, or click legends on any chart above without an internet connection.</div>
  </div>
</body>
</html>
"""
)


def generate_offline_html_dashboard(
    company_name: str,
    basis: str,
    model: Dict[str, pd.DataFrame],
    alerts: List[Dict],
    figures: List,
    peer_df: Optional[pd.DataFrame] = None,
    peer_year: str = "",
) -> bytes:
    """Embeds Plotly JS inline once so the exported HTML file works completely offline."""
    derived = model["derived"]
    ratios = model["ratios"]
    years = derived.columns.tolist()
    latest = years[-1]

    def fmt(df, row, suffix="", prefix=""):
        if row not in df.index or pd.isna(df.loc[row, latest]):
            return "N/A"
        return f"{prefix}{df.loc[row, latest]:,.2f}{suffix}"

    kpis = [
        {"label": f"Revenue ({latest})", "value": fmt(derived, "Revenue (₹ Cr)", " Cr", "₹")},
        {"label": f"EBITDA Margin ({latest})", "value": fmt(ratios, "EBITDA Margin (%)", "%")},
        {"label": f"PAT ({latest})", "value": fmt(derived, "PAT (₹ Cr)", " Cr", "₹")},
        {"label": f"ROCE ({latest})", "value": fmt(ratios, "ROCE (%)", "%")},
        {"label": f"Debt / Equity ({latest})", "value": fmt(ratios, "Debt-to-Equity (x)", "x")},
        {"label": f"Free Cash Flow ({latest})", "value": fmt(derived, "Free Cash Flow (₹ Cr)", " Cr", "₹")},
    ]

    chart_divs: List[str] = []
    for idx, fig in enumerate(figures):
        if fig is None:
            continue
        div_html = fig.to_html(
            full_html=False,
            include_plotlyjs=True if idx == 0 else False,
            config={"responsive": True, "displaylogo": False},
        )
        chart_divs.append(div_html)

    ratios_html = ratios.round(2).fillna("-").to_html(classes="data-table", border=0)
    peer_html = (
        peer_df.round(2).fillna("-").to_html(classes="data-table", border=0)
        if (peer_df is not None and not peer_df.empty)
        else ""
    )

    rendered = HTML_TEMPLATE.render(
        company_name=company_name,
        basis=basis,
        period=f"{years[0]} to {years[-1]}" if len(years) > 1 else years[0],
        timestamp=datetime.now().strftime("%d %b %Y, %H:%M"),
        kpis=kpis,
        alerts=alerts,
        chart_divs=chart_divs,
        ratios_table=ratios_html,
        peer_table=peer_html,
        peer_year=peer_year,
    )
    return rendered.encode("utf-8")
