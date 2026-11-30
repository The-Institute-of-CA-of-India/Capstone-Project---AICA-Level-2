"""Excel report.

Detail sheets hold the data. The Summary sheet holds only live formulas
(COUNTIF / COUNTIFS / SUM) that point at the detail sheets, with links to
each one, so every figure can be traced and re-checked in Excel. Every
sheet is print-ready (see excel_rules.py).
"""

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .fieldmap import field_map_rows
from .loader import CANONICAL_FIELDS
from .config import PINT_VERSION
from .catalogue import CATALOGUE, CATEGORIES, SEVERITY_ORDER, catalogue_rows
from .excel_rules import back_link, col_of, print_setup, sheet_link
from .scoring import TIERS

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(size=14, bold=True, color="1F3864")
SECTION_FONT = Font(size=12, bold=True, color="1F3864")
NOTE_FONT = Font(italic=True, color="595959", size=9)
TOTAL_FONT = Font(bold=True)
SEV_FILL = {
    "Critical": PatternFill("solid", fgColor="F4CCCC"),
    "High": PatternFill("solid", fgColor="FCE5CD"),
    "Medium": PatternFill("solid", fgColor="FFF2CC"),
    "Low": PatternFill("solid", fgColor="E2EFDA"),
}
RR = "Record risk ranking"
DC = "Duplicate clusters"


def _q(sheet):
    return f"'{sheet}'"


def _header(ws, row, values, start_col=1):
    for j, v in enumerate(values):
        c = ws.cell(row=row, column=start_col + j, value=v)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(wrap_text=True, vertical="center")


def _autowidth(ws, max_width=60):
    widths = {}
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 400)):
        for c in row:
            if c.value is not None:
                widths[c.column] = max(widths.get(c.column, 0), len(str(c.value)))
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = min(max(10, w + 2), max_width)


def _data_sheet(writer, sheet, df, sev_col=None):
    df.to_excel(writer, sheet_name=sheet, index=False)
    ws = writer.sheets[sheet]
    _header(ws, 1, list(df.columns))
    if sev_col and sev_col in df.columns:
        k = list(df.columns).index(sev_col) + 1
        for i in range(2, len(df) + 2):
            cell = ws.cell(row=i, column=k)
            if cell.value in SEV_FILL:
                cell.fill = SEV_FILL[cell.value]
    ws.freeze_panes = "A2"
    if len(df):
        ws.auto_filter.ref = f"A1:{get_column_letter(len(df.columns))}{len(df) + 1}"
    _autowidth(ws)
    last_col = get_column_letter(max(len(df.columns), 1))
    print_setup(ws, landscape=True, title_rows="1:1", last_col=last_col, last_row=len(df) + 1)
    back_link(ws)
    return ws


def write_report(path, p, findings, records, clusters, mapping, unmapped, meta):
    findings = findings.copy()
    in_use = set(records.loc[records["active"] & ~records["dormant"], "record_id"])
    findings["in_use"] = findings["record_id"].isin(in_use).map({True: "Yes", False: "No"})

    cat_sheets = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        pd.DataFrame().to_excel(writer, sheet_name="Summary")      # placeholder, first tab

        # ---- detail sheets
        for idx, (prefix, cat_name) in enumerate(CATEGORIES.items(), start=1):
            sheet = f"{idx} {cat_name}"[:31]
            sub = findings[findings["category"] == cat_name].drop(columns=["category"])
            if sub.empty:
                sub = pd.DataFrame(columns=[c for c in findings.columns if c != "category"])
            _data_sheet(writer, sheet, sub, sev_col="severity")
            cat_sheets[cat_name] = (sheet, len(sub), list(sub.columns), prefix)

        _data_sheet(writer, RR, records)
        has_clusters = not clusters.empty
        if has_clusters:
            _data_sheet(writer, DC, clusters)
        mtype = meta.get("master_type", "Customer")
        _data_sheet(writer, "Error catalogue", pd.DataFrame(catalogue_rows(mtype)), sev_col="Severity")

        fm = pd.DataFrame(field_map_rows(mapping, mtype))
        ws = _data_sheet(writer, "Field map", fm)
        ws.cell(row=len(fm) + 3, column=1,
                value="Source: " + PINT_VERSION + " Rule codes match the official OTA validation messages.")
        print_setup(ws, landscape=True, last_col="E", last_row=len(fm) + 3)

        mp = pd.DataFrame([{"Canonical field": k, "Source column": mapping.get(k, "(not found)")}
                           for k in CANONICAL_FIELDS])
        ws = _data_sheet(writer, "Column mapping", mp)
        ws.cell(row=len(mp) + 3, column=1,
                value="Source columns not loaded (data minimisation): " + (", ".join(map(str, unmapped)) or "none"))
        print_setup(ws, landscape=False, last_col="B", last_row=len(mp) + 3)

        # ---- Summary: formulas only
        ws = writer.sheets["Summary"]
        ws.delete_rows(1, ws.max_row)
        _build_summary(ws, records, cat_sheets, has_clusters, meta)


def _build_summary(ws, records, cat_sheets, has_clusters, meta):
    n_rec = len(records) + 1                      # last data row on Record risk ranking
    rc = list(records.columns)
    rr_ent, rr_tier, rr_act = (f"{_q(RR)}!${col_of(rc, c)}:${col_of(rc, c)}" for c in ("entity", "tier", "action"))
    rr_issues = f"{_q(RR)}!${col_of(rc, 'issues')}:${col_of(rc, 'issues')}"
    rr_active = f"{_q(RR)}!${col_of(rc, 'active')}:${col_of(rc, 'active')}"
    rr_dormant = f"{_q(RR)}!${col_of(rc, 'dormant')}:${col_of(rc, 'dormant')}"
    rr_codes = f"{_q(RR)}!${col_of(rc, 'codes')}:${col_of(rc, 'codes')}"

    ws["A1"] = "Fawtara master data readiness: summary"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = ("Every figure below is a live formula on the detail sheets. "
                "Click a blue name to open its sheet; select a figure to see its formula.")
    ws["A2"].font = NOTE_FONT
    r = 4

    # ---- category tables (go-live view, then all records)
    def cat_table(title, live_only):
        nonlocal r
        ws.cell(row=r, column=1, value=title).font = SECTION_FONT
        r += 1
        _header(ws, r, ["Error category"] + SEVERITY_ORDER + ["Total findings", "Records affected"])
        first = r + 1
        for cat_name, (sheet, n, cols, prefix) in cat_sheets.items():
            r += 1
            sev = f"{_q(sheet)}!$E:$E"
            use = f"{_q(sheet)}!${col_of(cols, 'in_use')}:${col_of(cols, 'in_use')}"
            sheet_link(ws.cell(row=r, column=1), sheet, text=cat_name)
            for j, s in enumerate(SEVERITY_ORDER, start=2):
                f = f'=COUNTIFS({sev},"{s}",{use},"Yes")' if live_only else f'=COUNTIF({sev},"{s}")'
                ws.cell(row=r, column=j, value=f)
            ws.cell(row=r, column=6, value=f"=SUM(B{r}:E{r})")
            if live_only:
                ws.cell(row=r, column=7, value=f'=COUNTIFS({rr_codes},"*{prefix}-*",{rr_active},TRUE,{rr_dormant},FALSE)')
            else:
                ws.cell(row=r, column=7, value=f'=COUNTIF({rr_codes},"*{prefix}-*")')
        r += 1
        ws.cell(row=r, column=1, value="Total").font = TOTAL_FONT
        for j in range(2, 7):
            col = get_column_letter(j)
            c = ws.cell(row=r, column=j, value=f"=SUM({col}{first}:{col}{r - 1})")
            c.font = TOTAL_FONT
        total_cell = f"F{r}"
        r += 3
        return total_cell

    # ---- KPIs first (they reference the tables, which are placed below)
    kpi_row = r
    ws.cell(row=r, column=1, value="Key measures").font = SECTION_FONT
    r += 1
    _header(ws, r, ["Measure", "Value", "Review in"])
    kpi_start = r + 1
    r += 12                                         # reserve rows for KPIs
    live_total = cat_table("Go-live view: active, in-use records only (dormant and blocked excluded)", True)
    all_total = cat_table("All records: findings by error category and severity", False)

    auto = "+".join(f'COUNTIF({_q(s)}!${col_of(cols, "auto_fixable")}:${col_of(cols, "auto_fixable")},"Yes")'
                    for s, _, cols, _p in cat_sheets.values())
    kpis = [
        ("Records analysed", f"=COUNTA({_q(RR)}!$A:$A)-1", RR),
        ("Entities", "ENTITIES_PLACEHOLDER", RR),
        ("Records with at least one issue", f'=COUNTIF({rr_issues},">0")', RR),
        ("Clean records (%)", f"=IF(B{kpi_start}=0,0,(B{kpi_start}-B{kpi_start + 2})/B{kpi_start})", RR),
        ("Total findings", f"={all_total}", None),
        ("Findings on active, in-use records", f"={live_total}", None),
        ("Fix before go-live (active, Critical)", f'=COUNTIF({rr_act},"Fix before go-live")', RR),
        ("Dormant records to block instead of fix", f'=COUNTIF({rr_act},"Block (dormant): do not clean")', RR),
        ("Records in duplicate clusters", f"=COUNTA({_q(DC)}!$A:$A)-1" if has_clusters else "=0", DC if has_clusters else None),
        ("Auto-fixable findings", f"={auto}", None),
        ("Active records", f"=COUNTIF({rr_active},TRUE)", RR),
    ]
    for i, (label, formula, target) in enumerate(kpis):
        row = kpi_start + i
        ws.cell(row=row, column=1, value=label)
        c = ws.cell(row=row, column=2, value=formula)
        if label == "Clean records (%)":
            c.number_format = "0.0%"
        else:
            c.number_format = "#,##0"
        if target:
            sheet_link(ws.cell(row=row, column=3), target, text=target)
        else:
            ws.cell(row=row, column=3, value="Category tables below")

    # ---- entity x tier
    ws.cell(row=r, column=1, value="Records by entity and risk tier").font = SECTION_FONT
    r += 1
    _header(ws, r, ["Entity"] + TIERS + ["Total"])
    first = r + 1
    for ent in sorted(records["entity"].unique()):
        r += 1
        ws.cell(row=r, column=1, value=ent)
        for j, t in enumerate(TIERS, start=2):
            ws.cell(row=r, column=j, value=f'=COUNTIFS({rr_ent},$A{r},{rr_tier},"{t}")')
        ws.cell(row=r, column=len(TIERS) + 2, value=f"=SUM(B{r}:{get_column_letter(len(TIERS) + 1)}{r})")
    ent_first, ent_last = first, r
    r += 1
    ws.cell(row=r, column=1, value="Total").font = TOTAL_FONT
    for j in range(2, len(TIERS) + 3):
        col = get_column_letter(j)
        ws.cell(row=r, column=j, value=f"=SUM({col}{first}:{col}{r - 1})").font = TOTAL_FONT
    r += 3

    for row in range(kpi_start, kpi_start + 12):
        if ws.cell(row=row, column=2).value == "ENTITIES_PLACEHOLDER":
            ws.cell(row=row, column=2, value=f"=COUNTA(A{ent_first}:A{ent_last})")

    # ---- actions
    ws.cell(row=r, column=1, value="Recommended actions").font = SECTION_FONT
    r += 1
    _header(ws, r, ["Recommended action", "Records"])
    first = r + 1
    for a in ["Fix before go-live", "Fix in clean-up cycle", "Fix when convenient",
              "Block (dormant): do not clean", "Already blocked: no action", "No action"]:
        r += 1
        ws.cell(row=r, column=1, value=a)
        ws.cell(row=r, column=2, value=f'=COUNTIF({rr_act},$A{r})')
    r += 1
    ws.cell(row=r, column=1, value="Total").font = TOTAL_FONT
    ws.cell(row=r, column=2, value=f"=SUM(B{first}:B{r - 1})").font = TOTAL_FONT
    r += 3

    # ---- by error code
    ws.cell(row=r, column=1, value="Findings by error code").font = SECTION_FONT
    r += 1
    _header(ws, r, ["Error", "Code", "Severity", "Category", "Findings"])
    for code, d in CATALOGUE.items():
        cat_name = CATEGORIES[d.category]
        sheet = cat_sheets[cat_name][0]
        r += 1
        ws.cell(row=r, column=1, value=d.title).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=r, column=2, value=code)
        c = ws.cell(row=r, column=3, value=d.severity)
        c.fill = SEV_FILL[d.severity]
        sheet_link(ws.cell(row=r, column=4), sheet, text=cat_name)
        ws.cell(row=r, column=5, value=f'=COUNTIF({_q(sheet)}!$D:$D,$B{r})')
    r += 3

    # ---- run details
    ws.cell(row=r, column=1, value="Run details").font = SECTION_FONT
    for k, v in [(a, b) for a, b in meta.items() if a != "master_type"]:
        r += 1
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=2, value=str(v))
    r += 2
    ws.cell(row=r, column=1, value="All formulas use COUNTIF, COUNTIFS and SUM, so they work in every "
                                   "Excel version and in LibreOffice.").font = NOTE_FONT

    ws.column_dimensions["A"].width = 58
    for col in "BCDEFGHI":
        ws.column_dimensions[col].width = 17
    ws.freeze_panes = "A4"
    print_setup(ws, landscape=True, title_rows="1:2", last_col="H", last_row=r)
    ws.sheet_view.zoomScale = 90
    _ = kpi_row
