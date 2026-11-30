"""One-page steering committee summary (PDF, A4 landscape), v2.0.

Built from a finished run: readiness, findings by category and severity, the
top error types, the workload by owner team, the trend from saved snapshots
and the decisions the committee is asked to take. Contains counts only: no
names, VATINs or other personal data, so it can be circulated.
"""

from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from . import __version__
from .catalogue import CATALOGUE, CATEGORIES
from .config import PINT_VERSION
from .history import readiness

NAVY = colors.HexColor("#1F3864")
TEAL = colors.HexColor("#0F7B7B")
GREY = colors.HexColor("#5A6270")
LIGHT = colors.HexColor("#EEF2F7")
SEV_COL = {"Critical": colors.HexColor("#C0392B"), "High": colors.HexColor("#E67E22"),
           "Medium": colors.HexColor("#F1C40F"), "Low": colors.HexColor("#7F8C8D")}
SEV = ["Critical", "High", "Medium", "Low"]


def _tile(c, x, y, w, h, label, value, sub=""):
    c.setFillColor(LIGHT)
    c.roundRect(x, y, w, h, 3 * mm, stroke=0, fill=1)
    c.setFillColor(GREY)
    c.setFont("Helvetica", 8)
    c.drawString(x + 4 * mm, y + h - 6 * mm, label.upper())
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 19)
    c.drawString(x + 4 * mm, y + 3.5 * mm, value)
    if sub:
        c.setFont("Helvetica", 7)
        c.setFillColor(GREY)
        c.drawString(x + 4 * mm, y + h - 10 * mm, sub)


def _heading(c, x, y, text):
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(x, y, text)
    c.setStrokeColor(TEAL)
    c.setLineWidth(1.2)
    c.line(x, y - 2 * mm, x + 25 * mm, y - 2 * mm)


def build_steering_pdf(result: dict, out_path, entity_label="", trend=None, decisions=None, golive=None):
    """result: the dict returned by engine.run(). trend: list of (label, readiness %) oldest first."""
    f, rec = result["findings_df"], result["records_df"]
    out_path = Path(out_path)
    W, H = landscape(A4)
    c = canvas.Canvas(str(out_path), pagesize=(W, H))
    c.setTitle("Fawtara readiness: steering committee summary")
    c.setAuthor("Daqeeq: Fawtara Master Data Control")
    m = 12 * mm

    # ---- header band
    c.setFillColor(NAVY)
    c.rect(0, H - 22 * mm, W, 22 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(m, H - 12 * mm, "Fawtara e-invoicing readiness: master data")
    c.setFont("Helvetica", 9)
    mtype = result.get("master_type", "Customer")
    c.drawString(m, H - 18 * mm, f"{mtype} master  |  {entity_label or Path(str(result.get('input', ''))).name}  |  "
                                 f"{datetime.now():%d %b %Y}  |  Steering committee summary")
    c.setFont("Helvetica-Bold", 9)
    c.drawRightString(W - m, H - 12 * mm, "Go-live: Phase 1, 1 April 2027")
    c.setFont("Helvetica", 7.5)
    c.drawRightString(W - m, H - 18 * mm, "Tax Authority Decision 189/2026")

    # ---- KPI tiles
    in_use = rec[rec["active"] & ~rec["dormant"]]
    ready = readiness(rec, f)
    crit = int((f["severity"] == "Critical").sum())
    p1 = int((rec["tier"] == "P1 Fix before go-live").sum())
    dormant = int((rec["active"] & rec["dormant"]).sum())
    tiles = [("Readiness", f"{ready:.1f}%", "in-use records with no Critical/High"),
             ("Records analysed", f"{len(rec):,}", f"{len(in_use):,} in use"),
             ("Findings", f"{len(f):,}", f"{crit:,} critical"),
             ("Fix before go-live (P1)", f"{p1:,}", "records"),
             ("Dormant, still active", f"{dormant:,}", "block, do not clean")]
    tw = (W - 2 * m - 4 * 4 * mm) / 5
    for k, (lab, val, sub) in enumerate(tiles):
        _tile(c, m + k * (tw + 4 * mm), H - 47 * mm, tw, 20 * mm, lab, val, sub)

    # ---- left: findings by category, stacked by severity
    top = H - 57 * mm
    _heading(c, m, top, "Findings by error category")
    cats = list(CATEGORIES.values())
    counts = {cat: {s: int(((f["category"] == cat) & (f["severity"] == s)).sum()) for s in SEV} for cat in cats}
    cats = [x for x in cats if sum(counts[x].values())]
    mx = max([sum(counts[x].values()) for x in cats] + [1])
    bx, bw, row_h = m + 46 * mm, 80 * mm, 7.2 * mm
    y = top - 9 * mm
    for cat in cats:
        c.setFillColor(GREY)
        c.setFont("Helvetica", 8)
        c.drawRightString(bx - 2 * mm, y + 1.5 * mm, cat[:30])
        x = bx
        for s in SEV:
            n = counts[cat][s]
            if n:
                w = bw * n / mx
                c.setFillColor(SEV_COL[s])
                c.rect(x, y, w, 4.5 * mm, stroke=0, fill=1)
                x += w
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(x + 1.5 * mm, y + 1.2 * mm, f"{sum(counts[cat].values()):,}")
        y -= row_h
    lx = bx
    for s in SEV:
        c.setFillColor(SEV_COL[s])
        c.rect(lx, y + 1 * mm, 3 * mm, 3 * mm, stroke=0, fill=1)
        c.setFillColor(GREY)
        c.setFont("Helvetica", 7.5)
        c.drawString(lx + 4 * mm, y + 1.4 * mm, s)
        lx += 20 * mm

    # ---- middle: top error types
    cx = m + 140 * mm
    _heading(c, cx, top, "Top error types")
    top_codes = f["code"].value_counts().head(7)
    y = top - 9 * mm
    for code, n in top_codes.items():
        d = CATALOGUE.get(code)
        c.setFillColor(SEV_COL.get(d.severity if d else "Low", GREY))
        c.circle(cx + 1.5 * mm, y + 1.5 * mm, 1.3 * mm, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(cx + 4.5 * mm, y + 0.5 * mm, code)
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.black)
        title = (d.title if d else code)
        c.drawString(cx + 19 * mm, y + 0.5 * mm, title[:52] + ("..." if len(title) > 52 else ""))
        c.drawRightString(cx + 120 * mm, y + 0.5 * mm, f"{n:,}")
        rule = d.rule_ref if d else ""
        if rule:
            c.setFont("Helvetica", 6.5)
            c.setFillColor(GREY)
            c.drawString(cx + 19 * mm, y - 2.8 * mm, rule[:70])
        y -= 7.2 * mm

    # ---- bottom left: owner workload
    y0 = 62 * mm
    _heading(c, m, y0, "Workload by owner team (records to fix)")
    own = f.groupby("owner")["record_id"].nunique().sort_values(ascending=False).head(6)
    y = y0 - 8 * mm
    for owner, n in own.items():
        c.setFont("Helvetica", 8.5)
        c.setFillColor(colors.black)
        c.drawString(m, y, str(owner)[:34])
        c.setFont("Helvetica-Bold", 8.5)
        c.drawRightString(m + 80 * mm, y, f"{n:,}")
        y -= 5.5 * mm

    # ---- bottom middle: trend
    tx = m + 95 * mm
    _heading(c, tx, y0, "Readiness trend")
    pts = list(trend or [])[-8:] + [("This run", ready)]
    gw, gh, gy = 70 * mm, 34 * mm, y0 - 44 * mm
    c.setStrokeColor(colors.HexColor("#D0D5DD"))
    c.setLineWidth(0.4)
    for pct in (0, 50, 100):
        yy = gy + gh * pct / 100
        c.line(tx, yy, tx + gw, yy)
        c.setFont("Helvetica", 6.5)
        c.setFillColor(GREY)
        c.drawRightString(tx - 1.5 * mm, yy - 1, f"{pct}%")
    bwid = gw / max(len(pts), 1)
    for k, (lab, val) in enumerate(pts):
        h = gh * max(min(val, 100), 0) / 100
        c.setFillColor(TEAL if k == len(pts) - 1 else colors.HexColor("#9DB4CF"))
        c.rect(tx + k * bwid + bwid * 0.18, gy, bwid * 0.64, h, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 6.5)
        c.drawCentredString(tx + k * bwid + bwid / 2, gy + h + 1.2 * mm, f"{val:.0f}%")
        c.setFont("Helvetica", 6)
        c.setFillColor(GREY)
        c.drawCentredString(tx + k * bwid + bwid / 2, gy - 3.5 * mm, str(lab)[:10])

    # ---- bottom right: decisions requested
    dx = m + 185 * mm
    _heading(c, dx, y0, "Decisions requested")
    decisions = decisions or [
        f"Approve blocking {dormant:,} dormant records instead of cleaning them.",
        f"Fund the task forces to clear {p1:,} P1 records before UAT.",
        "Confirm VATIN verification on the OTA portal for all Critical VAT findings.",
        "Confirm zone (Mainland / free zone) and SZLN owners for special-zone parties.",
        "Set the next readiness review date and target.",
    ]
    y = y0 - 8 * mm
    c.setFont("Helvetica", 8)
    for k, d in enumerate(decisions[:5], 1):
        c.setFillColor(TEAL)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(dx, y, f"{k}.")
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 8)
        words, line, lines = d.split(), "", []
        for w_ in words:
            if c.stringWidth(line + " " + w_, "Helvetica", 8) > 72 * mm:
                lines.append(line)
                line = w_
            else:
                line = (line + " " + w_).strip()
        lines.append(line)
        for ln in lines:
            c.drawString(dx + 4 * mm, y, ln)
            y -= 3.8 * mm
        y -= 1.2 * mm

    # ---- go-live checklist line
    if golive:
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(m, 12 * mm, f"Go-live checklist: {golive['pct']:.0f}% done  |  {golive['red']} red  |  "
                                 f"{golive['amber']} amber  |  {golive['not_started']} not started")
    # ---- footer
    c.setFillColor(GREY)
    c.setFont("Helvetica", 6.5)
    c.drawString(m, 7 * mm, f"Rules: {PINT_VERSION}")
    c.drawString(m, 4 * mm, f"Daqeeq {__version__}: Detect, Analyse, Qualify, Eliminate, Ensure, Quantify. Counts only: "
                            "no personal data. Readiness = in-use records with no Critical or High finding "
                            "(payment controls excluded).")
    c.drawRightString(W - m, 4 * mm, "Page 1 of 1")
    c.showPage()
    c.save()
    return out_path
