"""One-click MIS & Audit pack (Word .docx) and the reviewer log."""
import io
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor, Inches

from . import loader

LOG_COLS = ["timestamp", "reviewer", "period", "module", "item", "ai_output", "decision", "final_text", "source"]


# ---------------------------------------------------------------------------- review log
# The log lives in the user's own browser session (never in a shared file on the server), so when the
# app is published, each visitor sees only their own review trail. It can be downloaded as CSV.
def new_log():
    return pd.DataFrame(columns=LOG_COLS)


def add_log(log, reviewer, period, module, item, ai_output, decision, final_text, source):
    row = dict(timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), reviewer=reviewer, period=str(period),
               module=module, item=item, ai_output=ai_output, decision=decision, final_text=final_text, source=source)
    return pd.concat([log if log is not None and len(log) else new_log(), pd.DataFrame([row])], ignore_index=True)


# ---------------------------------------------------------------------------- charts
def _chart_trend(summary, title):
    fig, ax = plt.subplots(figsize=(7.5, 3.0), dpi=150)
    x = [str(c) for c in summary.columns]
    ax.plot(x, summary.loc["Revenue from Operations"] / 1e5, color="#1f4e79", lw=2, label="Revenue")
    ax.plot(x, summary.loc["Total Expenses"] / 1e5, color="#c0504d", lw=2, label="Total expenses")
    ax.bar(x, summary.loc["EBITDA"] / 1e5, color="#9bbb59", alpha=0.6, label="EBITDA")
    ax.set_title(title, fontsize=10, loc="left")
    ax.set_ylabel("Rs lakh", fontsize=8)
    ax.tick_params(axis="x", labelrotation=90, labelsize=6)
    ax.tick_params(axis="y", labelsize=7)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=7, frameon=False, ncol=3)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def _table(doc, df, col_widths=None, font=8):
    t = doc.add_table(rows=1, cols=len(df.columns))
    t.style = "Light Grid Accent 1"
    for i, c in enumerate(df.columns):
        cell = t.rows[0].cells[i]
        cell.text = str(c)
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].runs[0].font.size = Pt(font)
    for _, r in df.iterrows():
        cells = t.add_row().cells
        for i, v in enumerate(r):
            cells[i].text = "" if pd.isna(v) else str(v)
            for p in cells[i].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(font)
    return t


# ---------------------------------------------------------------------------- MIS pack
def build_pack(company, period_label, freq, summary, variance_df, exec_summary, commentaries,
               audit, review_log, reviewer):
    """
    summary: head-level P&L (loader.pl_summary)    variance_df: variance.analyse output
    commentaries: list of dicts {account, text, decision}
    audit: dict with DataFrames anomalies, exact_dups, fuzzy_dups, missing, splitting and benford dict
    """
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10)

    h = doc.add_heading(company, level=0)
    p = doc.add_paragraph(f"MIS & Close Review Pack - {period_label} ({'Monthly' if freq == 'M' else 'Quarterly'} view)")
    p.runs[0].font.size = Pt(13)
    doc.add_paragraph(f"Prepared with FinSight AI Close & Audit Assistant on {datetime.now():%d-%b-%Y %H:%M}. "
                      f"Reviewed by: {reviewer or '-'}").runs[0].font.size = Pt(8)
    note = doc.add_paragraph("AI-generated content in this pack has been reviewed by the reviewer named above. "
                             "Figures are computed by the analytics engine; AI is used only for narrative.")
    note.runs[0].font.size = Pt(8)
    note.runs[0].font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    doc.add_heading("1. Executive summary", level=1)
    for para in str(exec_summary).split("\n"):
        if para.strip():
            doc.add_paragraph(para.strip().lstrip("*-• ").replace("**", ""),
                              style="List Bullet" if para.strip()[:1] in "-*•" else None)

    doc.add_heading("2. Key performance indicators", level=1)
    cols = list(summary.columns)[-6:]
    rows = ["Revenue from Operations", "Total Income", "Cost of Materials Consumed", "Employee Benefits Expense",
            "Total Expenses", "EBITDA", "Profit Before Tax"]
    kt = pd.DataFrame({"Particulars (Rs lakh)": rows})
    for c in cols:
        kt[str(c)] = [f"{summary.loc[r, c]/1e5:,.1f}" for r in rows]
    pct_rows = ["EBITDA Margin %", "Material Cost % of Revenue", "Employee Cost % of Revenue"]
    kp = pd.DataFrame({"Particulars (Rs lakh)": pct_rows})
    for c in cols:
        kp[str(c)] = [f"{summary.loc[r, c]:.1f}%" for r in pct_rows]
    _table(doc, pd.concat([kt, kp], ignore_index=True))
    doc.add_picture(_chart_trend(summary, "Revenue, expenses and EBITDA trend (Rs lakh)"), width=Inches(6.5))

    doc.add_heading("3. Variance analysis (history-based)", level=1)
    doc.add_paragraph("Each account is compared with an expected value derived from its own history (same period "
                      "last year adjusted for recent trend). Red = beyond 3 standard deviations of its normal "
                      "range and material; Amber = beyond 2.")
    flagged = variance_df[variance_df.status != "Green"].copy()
    if flagged.empty:
        doc.add_paragraph("No account moved outside its normal range.")
    else:
        vt = pd.DataFrame({
            "Account": flagged.account_name, "Actual (L)": (flagged.actual / 1e5).round(2),
            "Expected (L)": (flagged.expected / 1e5).round(2),
            "Dev %": flagged.vs_expected_pct.round(1), "Normal +/- %": flagged.normal_band_pct.round(1),
            "Budget (L)": (flagged.budget / 1e5).round(2), "Status": flagged.status, "Direction": flagged.direction})
        _table(doc, vt)
    if commentaries:
        doc.add_heading("Commentary on key variances", level=2)
        for c in commentaries:
            pp = doc.add_paragraph()
            r = pp.add_run(f"{c['account']}  ")
            r.bold = True
            pp.add_run(f"[{c.get('decision', 'Draft')}] ").italic = True
            doc.add_paragraph(c["text"].replace("**", ""))

    doc.add_heading("4. Audit analytics - exceptions", level=1)
    def sect(title, df, cols_map, empty="None found."):
        doc.add_heading(title, level=2)
        if df is None or len(df) == 0:
            doc.add_paragraph(empty)
            return
        x = df[list(cols_map)].rename(columns=cols_map).head(15)
        for col in x.columns:
            if "Amount" in col or "Expected" in col or "Actual" in col:
                x[col] = x[col].map(loader.fmt_inr)
        _table(doc, x)

    sect("4.1 High-risk transactions (ML + red-flag rules)", audit.get("anomalies"),
         {"date": "Date", "account_name": "Account", "party": "Party", "amount": "Amount", "posted_by": "User",
          "anomaly_score": "Risk score", "reasons": "Why flagged"})
    sect("4.2 Exact duplicate payments", audit.get("exact_dups"),
         {"date": "Date", "party": "Party", "invoice_no": "Invoice", "amount": "Amount", "txn_id": "Txn"})
    sect("4.3 Possible (fuzzy) duplicates", audit.get("fuzzy_dups"),
         {"date_a": "Date A", "party_a": "Party A", "invoice_a": "Inv A", "date_b": "Date B", "party_b": "Party B",
          "invoice_b": "Inv B", "amount": "Amount"})
    sect("4.4 Missing / unusual recurring entries", audit.get("missing"),
         {"month": "Month", "account_name": "Account", "party": "Party", "expected": "Expected", "actual": "Actual",
          "issue": "Issue"})
    sect("4.5 Bills just below approval limit", audit.get("splitting"),
         {"party": "Party", "bills": "Bills", "total": "Amount", "first": "First", "last": "Last"})
    b = audit.get("benford")
    if b:
        doc.add_heading("4.6 Benford's Law test", level=2)
        doc.add_paragraph(f"{b['n']:,} amounts tested. Mean absolute deviation (MAD) = {b['mad']:.4f} -> {b['verdict']}.")

    doc.add_heading("5. Human review log (AI governance)", level=1)
    if review_log is None or len(review_log) == 0:
        doc.add_paragraph("No AI outputs reviewed yet.")
    else:
        _table(doc, review_log[["timestamp", "reviewer", "module", "item", "decision"]].tail(25))
    doc.add_paragraph("Controls: AI does not post entries or change data; all AI narrative is reviewed and "
                      "accepted/edited/rejected by a Chartered Accountant before use. Aligned with ISO/IEC 42001 "
                      "principles of human oversight, transparency and traceability.").runs[0].font.size = Pt(8)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf
