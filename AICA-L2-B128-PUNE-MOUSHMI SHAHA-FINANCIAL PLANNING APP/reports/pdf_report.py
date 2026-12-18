"""
PDF reports with ReportLab (A4).

* build_client_report()     – the full multi-page financial plan for one client
* build_calculator_report() – a printout of one calculator's result

Every page carries the business header (logo, name, address, phone, email, ARN / EUIN /
RIA) and a footer (Confidential, report date, Page X of Y). Printing uses the very same
PDF (see reports/pdf_render.py), so paper and PDF always match.
"""
from __future__ import annotations

import math
import os
import re
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether,
                                PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)
from reportlab.platypus.flowables import HRFlowable

import config
from core import goals as gl
from core import recommendations as rc
from core import risk_profile as rp
from core.calculations import CalcError, fv_lumpsum, fv_sip
from core.formatting import inr, inr_with_words, lakh_crore
from data.clients import age_from_dob, totals
from data.products import ASSET_CLASSES, ProductStore
from data.storage import Storage
from reports import charts

PAGE_W, PAGE_H = A4
MARGIN = 15 * mm
CONTENT_W = PAGE_W - 2 * MARGIN
HEADER_H = 33 * mm
FOOTER_H = 14 * mm

NAVY = colors.HexColor(config.NAVY)
ORANGE = colors.HexColor(config.ORANGE)
GREEN = colors.HexColor(config.GREEN)
GOLD = colors.HexColor(config.GOLD)
RED = colors.HexColor(config.RED)
GREY = colors.HexColor("#5B6B7F")
LINE = colors.HexColor("#D5DBE5")
ZEBRA = colors.HexColor("#F4F6FA")
TOTAL_BG = colors.HexColor("#FFF1E8")

SECTIONS: list[tuple[str, str]] = [
    ("profile", "Client profile"),
    ("cashflow", "Cash flow & net worth"),
    ("risk", "Risk profile"),
    ("goals", "Goals & shortfall analysis"),
    ("allocation", "Recommended asset allocation"),
    ("products", "Recommended products & amounts"),
    ("projections", "Projections"),
    ("insurance", "Insurance gap"),
    ("action", "Action plan"),
    ("assumptions", "Assumptions used"),
    ("disclaimer", "Disclaimer & signatures"),
]

# ====================================================================== fonts
FONT, FONT_B = "Helvetica", "Helvetica-Bold"
RUPEE_OK = False


def _register_fonts() -> None:
    """Use Segoe UI (has the ₹ sign) from Windows; fall back to Arial, then Helvetica."""
    global FONT, FONT_B, RUPEE_OK
    folder = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for regular, bold in (("segoeui.ttf", "segoeuib.ttf"), ("arial.ttf", "arialbd.ttf")):
        r, b = folder / regular, folder / bold
        if r.exists() and b.exists():
            try:
                pdfmetrics.registerFont(TTFont("App", str(r)))
                pdfmetrics.registerFont(TTFont("App-Bold", str(b)))
                pdfmetrics.registerFontFamily("App", normal="App", bold="App-Bold",
                                              italic="App", boldItalic="App-Bold")
                FONT, FONT_B, RUPEE_OK = "App", "App-Bold", True
                return
            except Exception:   # damaged font file – try the next one
                continue


_register_fonts()


def clean(text: Any) -> str:
    """Plain text safe for the PDF fonts (symbols the font lacks are replaced)."""
    s = "" if text is None else str(text)
    s = s.replace("⚠", "(!)").replace("✔", "").replace("✖", "").replace("✓", "")
    if not RUPEE_OK:
        s = s.replace("₹", "Rs.")
    return s


def esc(text: Any) -> str:
    """Text for a Paragraph (escaped, line breaks kept)."""
    return escape(clean(text)).replace("\n", "<br/>")


# ====================================================================== styles
def _ps(name: str, size: float = 9, bold: bool = False, colour: Any = colors.black,
        align: int = 0, leading: float | None = None, space_after: float = 0,
        space_before: float = 0) -> ParagraphStyle:
    return ParagraphStyle(name, fontName=FONT_B if bold else FONT, fontSize=size,
                          leading=leading or size * 1.3, textColor=colour, alignment=align,
                          spaceAfter=space_after, spaceBefore=space_before)


ST = {
    "body": _ps("body", 9, space_after=4),
    "small": _ps("small", 7.5, colour=GREY),
    "h1": _ps("h1", 15, True, NAVY, space_before=2, space_after=2),
    "h2": _ps("h2", 11, True, NAVY, space_before=8, space_after=4),
    "cell": _ps("cell", 8),
    "cell_r": _ps("cell_r", 8, align=TA_RIGHT),
    "cell_b": _ps("cell_b", 8, True),
    "cell_br": _ps("cell_br", 8, True, align=TA_RIGHT),
    "head": _ps("head", 8, True, colors.white),
    "head_r": _ps("head_r", 8, True, colors.white, align=TA_RIGHT),
    "label": _ps("label", 7.5, colour=GREY),
    "value": _ps("value", 9.5, True, NAVY),
    "note": _ps("note", 8.5, True, colors.HexColor("#9A6B00")),
}
ST["h1"].keepWithNext = 1
ST["h2"].keepWithNext = 1
ST.update({
    "bad": _ps("bad", 9, True, RED),
    "good": _ps("good", 9, True, GREEN),
})


def P(text: Any, style: str = "body") -> Paragraph:
    return Paragraph(esc(text), ST[style])


def heading(title: str) -> list[Any]:
    return [CondPageBreak(75 * mm), Paragraph(esc(title), ST["h1"]),
            HRFlowable(width="100%", thickness=1.6, color=ORANGE, spaceBefore=1,
                       spaceAfter=6)]


def sub(title: str) -> Paragraph:
    return Paragraph(esc(title), ST["h2"])


def note_box(text: str, kind: str = "note") -> Table:
    bg = {"note": "#FFF6DB", "bad": "#FDECEA", "good": "#E8F5EC"}[kind]
    t = Table([[Paragraph(esc(text), ST[kind])]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
                           ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 6),
                           ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t


def table(header: list[str], rows: list[list[Any]], widths: list[float],
          right: tuple[int, ...] = (), total: bool = False, font: float = 8,
          width: float = CONTENT_W) -> Table:
    """Data table: navy header, zebra rows, optional bold total row at the bottom."""
    scale = width / sum(widths)
    widths = [w * scale for w in widths]
    cell = ParagraphStyle("c", parent=ST["cell"], fontSize=font, leading=font * 1.25)
    cell_r = ParagraphStyle("cr", parent=cell, alignment=TA_RIGHT)
    cell_b = ParagraphStyle("cb", parent=cell, fontName=FONT_B)
    cell_br = ParagraphStyle("cbr", parent=cell_r, fontName=FONT_B)
    data = [[Paragraph(esc(h), ST["head_r"] if i in right else ST["head"])
             for i, h in enumerate(header)]]
    for r_idx, row in enumerate(rows):
        is_total = total and r_idx == len(rows) - 1
        out = []
        for i, v in enumerate(row):
            if isinstance(v, (Paragraph, Image, Table)):
                out.append(v)
                continue
            st = (cell_br if i in right else cell_b) if is_total else \
                (cell_r if i in right else cell)
            out.append(Paragraph(esc(v), st))
        data.append(out)
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE),
             ("BOX", (0, 0), (-1, -1), 0.4, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
             ("LEFTPADDING", (0, 0), (-1, -1), 4),
             ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    for r in range(1, len(data)):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), ZEBRA))
    if total and rows:
        style += [("BACKGROUND", (0, -1), (-1, -1), TOTAL_BG),
                  ("LINEABOVE", (0, -1), (-1, -1), 0.8, ORANGE)]
    t.setStyle(TableStyle(style))
    return t


def kv_table(pairs: list[tuple[str, Any]], cols: int = 3) -> Table:
    """Grid of label / value figures (like the cards on screen)."""
    cells = [[Paragraph(esc(lbl), ST["label"]), Paragraph(esc(val), ST["value"])]
             for lbl, val in pairs]
    rows = []
    for i in range(0, len(cells), cols):
        chunk = cells[i:i + cols]
        chunk += [""] * (cols - len(chunk))
        rows.append(chunk)
    t = Table(rows, colWidths=[CONTENT_W / cols] * cols)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFBFD")),
                           ("TOPPADDING", (0, 0), (-1, -1), 3),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                           ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
    return t


def details_table(pairs: list[tuple[str, Any]], cols: int = 2) -> Table:
    """Label: value pairs laid out in *cols* columns (for profile details)."""
    rows, row = [], []
    for lbl, val in pairs:
        row += [Paragraph(esc(lbl), ST["label"]), Paragraph(esc(val or "-"), ST["cell_b"])]
        if len(row) == cols * 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row + [""] * (cols * 2 - len(row)))
    w = CONTENT_W / cols
    t = Table(rows, colWidths=[w * 0.38, w * 0.62] * cols)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE),
                           ("TOPPADDING", (0, 0), (-1, -1), 3),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def chart_image(buf: Any, width: float, height: float | None = None) -> Image:
    img = Image(buf)
    ratio = img.imageHeight / float(img.imageWidth)
    img.drawWidth = width
    img.drawHeight = height or width * ratio
    return img


def side_by_side(left: Any, right: Any, left_w: float) -> Table:
    t = Table([[left, right]], colWidths=[left_w, CONTENT_W - left_w])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
    return t


# ====================================================================== page frame
class ReportInfo:
    """Settings needed to draw every page."""

    def __init__(self, storage: Storage, title: str) -> None:
        s = storage.load_settings()
        self.business: dict[str, Any] = s.get("business", {})
        self.disclaimer: str = s.get("disclaimer", "")
        self.show_lakh: bool = bool(s.get("show_lakh_crore", True))
        self.assumptions: dict[str, Any] = s.get("assumptions", {})
        self.goal_inflation: dict[str, Any] = s.get("goal_inflation", {})
        logo = storage.logo_path()
        self.logo: str | None = str(logo) if logo and Path(logo).exists() else None
        self.title = title
        self.date = date.today().strftime("%d-%m-%Y")

    def money(self, v: float | None) -> str:
        return inr_with_words(v, self.show_lakh)

    def reg_line(self) -> str:
        b = self.business
        parts = []
        if b.get("arn"):
            parts.append(f"ARN: {str(b['arn']).replace('ARN-', '')}")
        if b.get("euin"):
            parts.append(f"EUIN: {b['euin']}")
        if b.get("ria"):
            parts.append(f"RIA Reg. No.: {b['ria']}")
        return "   |   ".join(parts)


def _draw_header_footer(c: rl_canvas.Canvas, info: ReportInfo, page: int, total: int) -> None:
    b = info.business
    top = PAGE_H - 10 * mm
    x_text = MARGIN
    if info.logo:
        try:
            c.drawImage(info.logo, MARGIN, top - 18 * mm, width=34 * mm, height=18 * mm,
                        preserveAspectRatio=True, anchor="w", mask="auto")
            x_text = MARGIN + 38 * mm
        except Exception:
            pass
    c.setFillColor(NAVY)
    c.setFont(FONT_B, 13)
    c.drawString(x_text, top - 4.5 * mm, clean(b.get("name", config.APP_NAME)))
    c.setFont(FONT, 7.8)
    c.setFillColor(colors.HexColor("#333F50"))
    c.drawString(x_text, top - 9 * mm, clean(b.get("address", "")))
    contact = "   |   ".join(x for x in (
        f"Mobile: {b['phone']}" if b.get("phone") else "",
        f"Email: {b['email']}" if b.get("email") else "") if x)
    c.drawString(x_text, top - 12.8 * mm, clean(contact))
    c.setFillColor(NAVY)
    c.setFont(FONT_B, 7.8)
    c.drawString(x_text, top - 16.6 * mm, clean(info.reg_line()))
    c.setStrokeColor(ORANGE)
    c.setLineWidth(1.6)
    c.line(MARGIN, top - 20.5 * mm, PAGE_W - MARGIN, top - 20.5 * mm)
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.6)
    c.line(MARGIN, top - 21.6 * mm, PAGE_W - MARGIN, top - 21.6 * mm)

    # footer
    y = 10 * mm
    c.setStrokeColor(LINE)
    c.setLineWidth(0.5)
    c.line(MARGIN, y + 4 * mm, PAGE_W - MARGIN, y + 4 * mm)
    c.setFont(FONT_B, 7.5)
    c.setFillColor(RED)
    c.drawString(MARGIN, y, "Confidential")
    c.setFont(FONT, 7.5)
    c.setFillColor(GREY)
    c.drawCentredString(PAGE_W / 2, y, clean(f"{info.title}   |   Report date: {info.date}"))
    c.drawRightString(PAGE_W - MARGIN, y, f"Page {page} of {total}")


def _canvas_maker(info: ReportInfo) -> type:
    """Canvas that knows the total page count, for 'Page X of Y'."""

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._pages: list[dict[str, Any]] = []
            self.setTitle(clean(info.title))
            self.setAuthor(clean(info.business.get("name", config.APP_NAME)))
            self.setCreator(f"{config.APP_NAME} {config.APP_VERSION}")

        def showPage(self) -> None:  # noqa: N802 (ReportLab name)
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total = len(self._pages)
            for n, state in enumerate(self._pages, 1):
                self.__dict__.update(state)
                _draw_header_footer(self, info, n, total)
                super().showPage()
            super().save()

    return NumberedCanvas


def _write(path: Path, story: list[Any], info: ReportInfo) -> Path:
    """Build the PDF to a temporary file, then move it into place (no half files)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=str(path.parent))
    os.close(fd)
    try:
        doc = BaseDocTemplate(tmp, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                              topMargin=HEADER_H, bottomMargin=FOOTER_H + 4 * mm,
                              title=clean(info.title))
        frame = Frame(MARGIN, FOOTER_H + 4 * mm, CONTENT_W,
                      PAGE_H - HEADER_H - FOOTER_H - 4 * mm, id="body",
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        doc.addPageTemplates([PageTemplate(id="page", frames=[frame])])
        doc.build(story, canvasmaker=_canvas_maker(info))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def safe_name(text: str) -> str:
    s = re.sub(r'[\\/:*?"<>|]+', "", text.replace("&", "and")).strip()
    return re.sub(r"\s+", "_", s)[:60] or "Client"


def client_folder(storage: Storage, client: dict[str, Any]) -> Path:
    name = client.get("personal", {}).get("full_name", "")
    return storage.reports_dir / f"{client.get('id', 'NEW')}_{safe_name(name)}"


def client_report_path(storage: Storage, client: dict[str, Any]) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    return client_folder(storage, client) / f"{client.get('id', 'NEW')}_Financial_Plan_{stamp}.pdf"


def calculator_report_path(storage: Storage, calc_name: str) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    return storage.reports_dir / "Calculators" / f"{safe_name(calc_name)}_{stamp}.pdf"


# ====================================================================== client report
class ClientReport:
    def __init__(self, storage: Storage, client: dict[str, Any]) -> None:
        self.storage = storage
        self.c = client
        self.p = client.get("personal", {})
        self.name = self.p.get("full_name", "")
        self.info = ReportInfo(storage, f"Financial Plan – {self.name}")
        self.t = totals(client)
        self.products = ProductStore(storage).load()
        self.reco = client.get("recommendation") or {}
        self.goal_results: list[tuple[dict[str, Any], dict[str, Any] | None, str]] = []
        for g in client.get("goals", []):
            try:
                self.goal_results.append((g, gl.compute_goal(g), ""))
            except CalcError as exc:
                self.goal_results.append((g, None, str(exc)))
        prot = client.get("protection") or {}
        self.life_inputs = prot.get("life") or gl.default_life_inputs(client,
                                                                      self.info.assumptions)
        self.health_inputs = prot.get("health") or gl.default_health_inputs(client)

    money = property(lambda self: self.info.money)

    # ------------------------------------------------------------------ cover
    def cover(self) -> list[Any]:
        b = self.info.business
        # The logo is already in the page header, so the cover does not repeat it.
        out: list[Any] = [Spacer(1, 45 * mm)]
        out.append(Paragraph("FINANCIAL PLAN", _ps("cv1", 30, True, NAVY, TA_CENTER,
                                                    space_after=4)))
        out.append(Paragraph("Personal financial planning report",
                             _ps("cv2", 12, colour=GREY, align=TA_CENTER)))
        out.append(Spacer(1, 6 * mm))
        out.append(HRFlowable(width="40%", thickness=3, color=ORANGE, hAlign="CENTER"))
        out.append(Spacer(1, 16 * mm))
        out.append(Paragraph("Prepared for", _ps("cv3", 11, colour=GREY, align=TA_CENTER)))
        out.append(Paragraph(esc(self.name), _ps("cv4", 24, True, NAVY, TA_CENTER,
                                                 space_before=4, space_after=4)))
        out.append(Paragraph(esc(f"Client ID: {self.c.get('id', '')}"),
                             _ps("cv5", 10, colour=GREY, align=TA_CENTER)))
        out.append(Paragraph(esc(f"Date: {self.info.date}"),
                             _ps("cv6", 10, colour=GREY, align=TA_CENTER)))
        out.append(Spacer(1, 22 * mm))
        by = [f"<b>{esc(b.get('name', ''))}</b>"]
        if b.get("advisor_name"):
            by.insert(0, f"Prepared by: <b>{esc(b['advisor_name'])}</b>")
        by += [esc(b.get("address", "")),
               esc("   |   ".join(x for x in (b.get("phone", ""), b.get("email", "")) if x)),
               esc(self.info.reg_line())]
        box = Table([[Paragraph("<br/>".join(x for x in by if x),
                                _ps("cv7", 9.5, align=TA_CENTER, leading=14))]],
                    colWidths=[120 * mm])
        box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, GOLD),
                                 ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FBF8EE")),
                                 ("TOPPADDING", (0, 0), (-1, -1), 8),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
        box.hAlign = "CENTER"
        out.append(box)
        if self.reco.get("rows") and self.reco.get("status") != "Accepted":
            out += [Spacer(1, 8 * mm), note_box(
                "DRAFT – the recommendation in this report has not yet been accepted.")]
        out.append(PageBreak())
        return out

    # ------------------------------------------------------------------ profile
    def profile(self) -> list[Any]:
        p = self.p
        age = age_from_dob(p.get("dob", ""))
        tax = self.c.get("tax", {})
        out = heading("Client profile")
        out.append(details_table([
            ("Name", p.get("full_name")), ("Client ID", self.c.get("id")),
            ("Date of birth", f"{p.get('dob', '')}" + (f"  (age {age})" if age else "")),
            ("Gender", p.get("gender")), ("Marital status", p.get("marital_status")),
            ("Residential status", p.get("residential_status")),
            ("Occupation", p.get("occupation")), ("PAN", p.get("pan")),
            ("Mobile", p.get("mobile")), ("Email", p.get("email")),
            ("City", p.get("city")), ("Nominee", p.get("nominee")),
            ("Tax regime", tax.get("regime")), ("Tax slab", tax.get("slab")),
        ]))
        if p.get("address"):
            out += [Spacer(1, 3), details_table([("Address", p["address"])], cols=1)]
        deps = p.get("dependents", [])
        out.append(sub("Family / dependents"))
        if deps:
            out.append(table(["Name", "Relation", "Age"],
                             [[d.get("name", ""), d.get("relation", ""), d.get("age", "")]
                              for d in deps], [90, 60, 30], right=(2,)))
        else:
            out.append(P("No dependents recorded."))
        return out

    # ------------------------------------------------------------------ cash flow
    def cashflow(self) -> list[Any]:
        cf, a, t = self.c.get("cashflow", {}), self.c.get("assets", {}), self.t
        out = heading("Cash flow & net worth")
        out.append(kv_table([
            ("Monthly income", inr(t["income"])), ("Monthly expenses", inr(t["expenses"])),
            ("Monthly surplus", inr(t["surplus"])),
            ("Savings ratio", f"{t['savings_ratio']:.1f}%"),
            ("Existing SIPs", inr(t["existing_sips"])), ("Loan EMIs", inr(t["loan_emis"])),
        ]))
        for title, key in (("Monthly income", "income"), ("Monthly expenses", "expenses")):
            items = cf.get(key, [])
            if not items:
                continue
            out.append(sub(title))
            rows = [[r.get("type", ""), r.get("description", ""), inr(_f(r.get("amount"))),
                     inr(_f(r.get("amount")) * 12)] for r in items]
            tot = sum(_f(r.get("amount")) for r in items)
            rows.append(["Total", "", inr(tot), inr(tot * 12)])
            out.append(table(["Type", "Description", "Monthly", "Yearly"], rows,
                             [40, 70, 35, 35], right=(2, 3), total=True))
        out.append(sub("Assets and liabilities"))
        out.append(kv_table([
            ("Investments (current value)", self.money(t["investments_value"])),
            ("Other assets", self.money(t["other_assets"])),
            ("Total assets", self.money(t["total_assets"])),
            ("Loans outstanding", self.money(t["loans"])),
            ("Net worth", self.money(t["net_worth"])),
            ("Invested so far", self.money(t["investments_cost"])),
        ]))
        inv = a.get("investments", [])
        if inv:
            out.append(sub("Investments"))
            rows = [[r.get("type", ""), r.get("name", ""), inr(_f(r.get("invested"))),
                     inr(_f(r.get("current"))), inr(_f(r.get("sip"))) if _f(r.get("sip"))
                     else "-"] for r in inv]
            rows.append(["Total", "", inr(t["investments_cost"]), inr(t["investments_value"]),
                         inr(t["existing_sips"])])
            out.append(table(["Type", "Scheme / name", "Invested", "Current value",
                              "Monthly SIP"], rows, [32, 58, 30, 30, 28], right=(2, 3, 4),
                             total=True))
        oth = a.get("other_assets", [])
        if oth:
            out.append(sub("Other assets"))
            rows = [[r.get("type", ""), r.get("description", ""), inr(_f(r.get("value")))]
                    for r in oth]
            rows.append(["Total", "", inr(t["other_assets"])])
            out.append(table(["Type", "Description", "Value"], rows, [40, 100, 40],
                             right=(2,), total=True))
        loans = a.get("loans", [])
        if loans:
            out.append(sub("Loans"))
            rows = [[r.get("type", ""), r.get("lender", ""), inr(_f(r.get("outstanding"))),
                     inr(_f(r.get("emi"))), f"{_f(r.get('rate')):g}%" if r.get("rate") else "-",
                     r.get("tenure", "") or "-"] for r in loans]
            rows.append(["Total", "", inr(t["loans"]), inr(t["loan_emis"]), "", ""])
            out.append(table(["Type", "Lender", "Outstanding", "EMI", "Rate", "Months left"],
                             rows, [32, 44, 32, 26, 18, 24], right=(2, 3, 4, 5), total=True))
        return out

    # ------------------------------------------------------------------ risk
    def risk(self) -> list[Any]:
        out = heading("Risk profile")
        last = rp.latest(self.c)
        if not last:
            return out + [note_box("The risk profile questionnaire has not been completed. "
                                   "A 'Moderate' profile has been assumed.")]
        name, _lo, _hi, colour, desc = rp.category_info(last["final_category"])
        out.append(kv_table([
            ("Assessment date", _iso_date(last.get("date"))),
            ("Score", f"{last.get('score')} out of {last.get('max_score', rp.MAX_SCORE)}"),
            ("Risk profile", name),
        ]))
        out.append(Spacer(1, 4))
        band = Table([[Paragraph(f"<b>{esc(name)}</b> – {esc(desc)}",
                                 _ps("band", 9, colour=colors.white, leading=12))]],
                     colWidths=[CONTENT_W])
        band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(colour)),
                                  ("TOPPADDING", (0, 0), (-1, -1), 5),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
        out.append(band)
        if last.get("final_category") != last.get("category"):
            out += [Spacer(1, 4), note_box(
                f"The questionnaire result was '{last.get('category')}'. The advisor changed "
                f"it to '{last.get('final_category')}'. Reason: "
                f"{last.get('override_reason') or '-'}")]
        rows = []
        for q in rp.QUESTIONS:
            ans = last.get("answers") or {}
            if not rp.selected(q, ans):
                rows.append([q.text, "Not answered", "-"])
            else:
                # The wording saved with the assessment, as options may be reworded later
                text = (last.get("answer_text") or {}).get(q.key) or rp.answer_text(q, ans)
                rows.append([q.text, text, str(rp.question_score(q, ans))])
        rows.append(["Total score", "", str(last.get("score"))])
        out.append(sub("Questionnaire answers"))
        out.append(table(["Question", "Answer", "Score"], rows, [88, 78, 14], right=(2,),
                         total=True))
        if last.get("note"):
            out.append(Spacer(1, 4))
            out.append(P(f"Advisor's note: {last['note']}"))
        return out

    # ------------------------------------------------------------------ goals
    def goals(self) -> list[Any]:
        out = heading("Goals & shortfall analysis")
        if not self.goal_results:
            return out + [P("No goals have been recorded.")]
        rows, labels, sips = [], [], []
        for g, r, err in self.goal_results:
            name = g.get("name") or g.get("type", "")
            if r is None:
                rows.append([name, "", "", "", "", "", "", f"Error: {err}", "", ""])
                continue
            if g.get("type") == "Retirement":
                cost = f"{inr(_f(g.get('expense')))} p.m."
                infl = f"{_f(g.get('pre_inflation')):g}%"
            else:
                cost = inr(_f(g.get("cost")))
                infl = f"{_f(g.get('inflation')):g}%"
            rows.append([name, str(r["years"]), cost, infl, f"{_f(g.get('rate')):g}%",
                         inr(r["future_cost"]), inr(r["existing_fv"]), inr(r["shortfall"]),
                         inr(r["sip"]), inr(r["lumpsum"])])
            labels.append(name)
            sips.append(r["sip"])
        s = gl.goals_summary(self.c, self.c.get("goals", []))
        rows.append(["Total", "", "", "", "", "", "", "", inr(s["total_sip"]),
                     inr(s["total_lumpsum"])])
        out.append(table(["Goal", "Yrs", "Cost today", "Infl.", "Ret.", "Future cost",
                          "Existing (grown)", "Shortfall", "Monthly SIP", "Or lumpsum today"],
                         rows, [30, 10, 21, 11, 12, 22, 20, 21, 19, 21],
                         right=tuple(range(1, 10)), total=True, font=7.3))
        out.append(Spacer(1, 3))
        out.append(P("Future cost = today's cost grown at the goal's inflation rate. Existing "
                     "savings earmarked for a goal are grown at its expected return. SIP is "
                     "the monthly amount needed to cover the shortfall.", "small"))
        out.append(Spacer(1, 5))
        out.append(kv_table([
            ("Total monthly SIP needed", inr(s["total_sip"])),
            ("Monthly surplus available", inr(s["surplus"])),
            ("Surplus left after SIPs" if s["gap"] >= 0 else "Short by",
             inr(abs(s["gap"]))),
        ]))
        out.append(Spacer(1, 4))
        kind = {"ok": "good", "tight": "note", "bad": "bad"}.get(s["status"], "note")
        out.append(note_box(s["message"], kind))
        for g, r, _e in self.goal_results:
            if r and g.get("type") == "Retirement":
                out.append(sub(f"Retirement – {g.get('name', 'Retirement')}"))
                out.append(kv_table([
                    ("Retirement age", str(g.get("ret_age"))),
                    ("Years in retirement", str(r.get("years_in_retirement"))),
                    ("Monthly expense at retirement", inr(r.get("expense_at_retirement"))),
                    ("Corpus required", self.money(r["future_cost"])),
                    ("Existing savings (grown)", self.money(r["existing_fv"])),
                    ("Shortfall", self.money(r["shortfall"])),
                ]))
        if labels:
            out.append(Spacer(1, 6))
            out.append(chart_image(charts.bar_chart(labels, sips, "Monthly SIP needed per goal",
                                                    s["surplus"], "Monthly surplus"),
                                   CONTENT_W * 0.85))
        return out

    # ------------------------------------------------------------------ allocation
    def _reco_missing(self) -> list[Any]:
        return [note_box("No recommendation has been saved for this client yet. Use the "
                         "Recommendations screen to generate and accept one.")]

    def allocation(self) -> list[Any]:
        out = heading("Recommended asset allocation")
        rows = self.reco.get("rows") or []
        if not rows:
            return out + self._reco_missing()
        if self.reco.get("status") != "Accepted":
            out += [note_box("DRAFT – this recommendation has not yet been accepted."),
                    Spacer(1, 4)]
        by = rc.totals_by_class(rows, self.products)
        vals = {a: by[a]["sip"] + by[a]["lumpsum"] for a in ASSET_CLASSES}
        tot = sum(vals.values())
        trows = [[a, inr(by[a]["sip"]), inr(by[a]["lumpsum"]),
                  f"{vals[a] / tot * 100:.1f}%" if tot else "-"] for a in ASSET_CLASSES]
        trows.append(["Total", inr(sum(by[a]["sip"] for a in ASSET_CLASSES)),
                      inr(sum(by[a]["lumpsum"] for a in ASSET_CLASSES)),
                      "100%" if tot else "-"])
        tbl = table(["Asset class", "Monthly SIP", "Lumpsum", "Share"], trows,
                    [30, 26, 26, 16], right=(1, 2, 3), total=True, width=CONTENT_W - 76 * mm)
        pie = charts.pie_chart(ASSET_CLASSES, [vals[a] for a in ASSET_CLASSES],
                               "Asset allocation")
        left: Any = chart_image(pie, 70 * mm) if pie else P("Nothing allocated.")
        out.append(side_by_side(left, tbl, 74 * mm))
        out.append(Spacer(1, 3))
        out.append(P(f"Risk profile used: {self.reco.get('risk_category', '-')}.   Goals "
                     f"funded by: {self.reco.get('funding', '-')}.   Recommendation dated "
                     f"{_iso_date(self.reco.get('date'))} ({self.reco.get('status', '')}).",
                     "small"))
        plan = self.reco.get("plan") or []
        if plan:
            out.append(sub("Allocation guideline applied to each goal"))
            prow = [[p["goal"], str(p["years"]), {"Short": "Short (< 3 yrs)",
                                                   "Medium": "Medium (3-5 yrs)",
                                                   "Long": "Long (> 5 yrs)"}.get(p["bucket"],
                                                                                p["bucket"])]
                    + [f"{p['allocation'].get(a, 0):g}%" for a in ASSET_CLASSES]
                    for p in plan]
            out.append(table(["Goal", "Years", "Term"] + ASSET_CLASSES, prow,
                             [40, 12, 28, 16, 16, 16, 16, 16], right=tuple(range(1, 8))))
        return out

    # ------------------------------------------------------------------ products
    def products_section(self) -> list[Any]:
        out = heading("Recommended products & amounts")
        rows = self.reco.get("rows") or []
        if not rows:
            return out + self._reco_missing()
        trows = [[r.get("goal", ""), r.get("product", ""),
                  inr(_f(r.get("sip"))) if _f(r.get("sip")) else "-",
                  inr(_f(r.get("lumpsum"))) if _f(r.get("lumpsum")) else "-",
                  inr(_f(r.get("cover"))) if _f(r.get("cover")) else "-",
                  r.get("notes", "")] for r in rows]
        trows.append(["Total", "", inr(sum(_f(r.get("sip")) for r in rows)),
                      inr(sum(_f(r.get("lumpsum")) for r in rows)),
                      inr(sum(_f(r.get("cover")) for r in rows)), ""])
        out.append(table(["Goal", "Product category", "Monthly SIP", "Lumpsum", "Cover",
                          "Notes"], trows, [30, 50, 20, 20, 22, 38], right=(2, 3, 4),
                         total=True, font=7.5))
        sip = sum(_f(r.get("sip")) for r in rows)
        if sip > self.t["surplus"]:
            out += [Spacer(1, 4), note_box(
                f"Total recommended SIP ({inr(sip)}) is more than the present monthly surplus "
                f"({inr(self.t['surplus'])}). Please see the action plan.", "bad")]
        if self.reco.get("notes"):
            out += [sub("Advisor's remarks"), P(self.reco["notes"])]
        used: list[dict[str, Any]] = []
        for r in rows:
            p = rc.find_product(self.products, r.get("product", ""))
            if p and p not in used:
                used.append(p)
        if used:
            out.append(sub("About the recommended product categories"))
            prow = [[p["name"], p.get("risk_level", ""),
                     f"{p['return_min']:g}–{p['return_max']:g}%" if p.get("return_max")
                     else "-", p.get("lock_in", ""), p.get("liquidity", ""), p.get("tax", "")]
                    for p in used]
            out.append(table(["Product category", "Risk", "Indicative return", "Lock-in",
                              "Liquidity", "Tax treatment"], prow,
                             [34, 20, 18, 26, 14, 68], font=7.2))
            out.append(Spacer(1, 2))
            out.append(P("Indicative returns are long-term ranges for illustration only; they "
                         "are not guaranteed. Rates of small-savings schemes and tax rules "
                         "change from time to time – please verify current figures before "
                         "investing.", "small"))
        return out

    # ------------------------------------------------------------------ projections
    def projections(self) -> list[Any]:
        out = heading("Projections")
        if not self.goal_results:
            return out + [P("No goals to project.")]
        rows = self.reco.get("rows") or []
        out.append(P("How the investment for each goal is expected to grow. Where a "
                     "recommendation is saved, its SIP and lumpsum amounts for the goal are "
                     "used; otherwise the SIP needed is used. Figures are illustrative, at the "
                     "assumed rate of return, and not guaranteed.", "small"))
        stepup_mode = self.reco.get("funding") == "Step-up SIP"
        for g, r, _e in self.goal_results:
            if r is None:
                continue
            name = g.get("name") or g.get("type", "")
            goal_rows = [x for x in rows if x.get("goal") == name]
            if goal_rows:
                sip = sum(_f(x.get("sip")) for x in goal_rows)
                lump = sum(_f(x.get("lumpsum")) for x in goal_rows)
            else:
                sip, lump = r["sip"], 0.0
            rate = _f(g.get("rate"))
            step = _f(g.get("stepup")) if stepup_mode else 0.0
            years = int(r["years"])
            if years < 1 or (sip <= 0 and lump <= 0 and _f(g.get("existing")) <= 0):
                continue
            xs, invested, value, target = [], [], [], []
            inst, paid, sip_val = sip, _f(g.get("existing")) + lump, 0.0
            for y in range(1, years + 1):
                for _m in range(12):
                    sip_val = (sip_val + inst) * (1 + rate / 1200)
                paid += inst * 12
                inst *= 1 + step / 100
                v = fv_lumpsum(_f(g.get("existing")) + lump, rate, y) + sip_val
                xs.append(y)
                invested.append(paid)
                value.append(v)
                target.append(r["future_cost"])
            final = value[-1]
            gap = final - r["future_cost"]
            block: list[Any] = [sub(f"{name}  –  {years} year{'s' if years != 1 else ''} at "
                                     f"{rate:g}% p.a.")]
            block.append(P(
                f"Monthly SIP {inr(sip)}" + (f" (rising {step:g}% a year)" if step else "") +
                (f", lumpsum {inr(lump)}" if lump else "") +
                f". Projected value {self.money(final)} against the goal of "
                f"{self.money(r['future_cost'])} – " +
                ("goal met." if gap >= -1 else f"short by {self.money(-gap)}."),
                "good" if gap >= -1 else "bad"))
            img = chart_image(charts.line_chart(xs, {"Projected value": value,
                                                     "Amount invested": invested,
                                                     "Goal target": target},
                                                "", "Year", size=(4.6, 3.0)), 98 * mm)
            step_n = 1 if years <= 25 else math.ceil(years / 25)
            idxs = [i for i in range(years) if (i + 1) % step_n == 0 or i == years - 1]
            trows = [[str(xs[i]), inr(invested[i]), inr(value[i])] for i in idxs]
            tbl = table(["Year", "Invested", "Value"], trows, [12, 30, 30], right=(0, 1, 2),
                        font=7, width=CONTENT_W - 102 * mm)
            block.append(side_by_side(img, tbl, 100 * mm))
            out.append(KeepTogether(block))
        return out

    # ------------------------------------------------------------------ insurance
    def insurance(self) -> list[Any]:
        out = heading("Insurance gap")
        life = gl.life_cover(self.c, self.c.get("goals", []), self.life_inputs)
        out.append(sub("Life insurance"))
        out.append(kv_table([
            ("Need – expense replacement", self.money(life["expense_need"])),
            ("Need – human life value", self.money(life["hlv"])),
            ("Method used", life["method"]),
            ("Cover needed", self.money(life["need"])),
            ("Existing life cover", self.money(life["existing"])),
            ("Gap", self.money(life["gap"])),
        ]))
        out.append(Spacer(1, 4))
        if life["gap"] > 0:
            out.append(note_box(f"Suggested additional term insurance: "
                                f"{self.money(life['suggested_term'])}.", "bad"))
        else:
            out.append(note_box("Existing life cover is adequate.", "good"))
        out.append(Spacer(1, 3))
        out.append(P("Expense replacement: family's share of living expenses for "
                     f"{self.life_inputs.get('support_years')} years (in today's value), plus "
                     "loans and children's goals, less existing investments. Human life value: "
                     "present value of the income the family would lose until retirement.",
                     "small"))
        h = gl.health_cover(self.c, self.health_inputs)
        out.append(sub("Health insurance"))
        out.append(kv_table([
            ("Recommended health cover", self.money(h["recommended"])),
            ("Existing health cover", self.money(h["existing"])),
            ("Gap", self.money(h["gap"])),
        ]))
        out.append(Spacer(1, 3))
        out.append(P("How it was worked out: " + "; ".join(h["notes"]) + ".", "small"))
        out.append(Spacer(1, 3))
        if h["gap"] > 0:
            out.append(note_box(f"Increase health cover by {self.money(h['gap'])} (a new policy "
                                "or a super top-up).", "bad"))
        else:
            out.append(note_box("Existing health cover is adequate.", "good"))
        return out

    # ------------------------------------------------------------------ action plan
    def action_plan(self) -> list[Any]:
        out = heading("Action plan")
        steps: list[str] = []
        rows = self.reco.get("rows") or []
        by_prod: dict[str, dict[str, Any]] = {}
        for r in rows:
            if r.get("asset_class") == "Insurance" or _f(r.get("cover")):
                continue
            d = by_prod.setdefault(r.get("product", ""), {"sip": 0.0, "lump": 0.0, "goals": []})
            d["sip"] += _f(r.get("sip"))
            d["lump"] += _f(r.get("lumpsum"))
            if r.get("goal") and r["goal"] not in d["goals"]:
                d["goals"].append(r["goal"])
        for prod, d in by_prod.items():
            name = prod.split(" – ", 1)[-1]
            what = []
            if d["sip"]:
                what.append(f"start a monthly SIP of {inr(d['sip'])}")
            if d["lump"]:
                what.append(f"invest a lumpsum of {inr(d['lump'])}")
            if what:
                text = " and ".join(what)
                steps.append(f"{text[0].upper()}{text[1:]} in {name} "
                             f"(for: {', '.join(d['goals'])}).")
        for r in rows:
            if _f(r.get("cover")):
                kind = "term life insurance" if "Term" in r.get("product", "") \
                    else "health insurance"
                steps.append(f"Buy {kind} cover of {self.money(_f(r['cover']))}.")
        if not rows:
            life = gl.life_cover(self.c, self.c.get("goals", []), self.life_inputs)
            h = gl.health_cover(self.c, self.health_inputs)
            if life["gap"] > 0:
                steps.append(f"Buy term life insurance of {self.money(life['suggested_term'])}.")
            if h["gap"] > 0:
                steps.append(f"Increase health cover by {self.money(h['gap'])}.")
            s = gl.goals_summary(self.c, self.c.get("goals", []))
            if s["total_sip"]:
                steps.append(f"Start SIPs totalling {inr(s['total_sip'])} a month towards the "
                             "goals listed in this plan.")
        sip = sum(_f(r.get("sip")) for r in rows)
        if sip > self.t["surplus"]:
            steps.append(f"The SIPs above total {inr(sip)}, which is more than today's surplus "
                         f"of {inr(self.t['surplus'])}. Start with the most important goals; "
                         "increase SIPs every year with income; consider extending goal dates "
                         "or reducing goal amounts.")
        if not any(g.get("type") == "Emergency Fund" for g in self.c.get("goals", [])):
            steps.append("Keep an emergency fund of about "
                         f"{self.info.assumptions.get('emergency_months', 6)} months' expenses "
                         "in a savings account or liquid fund.")
        dear = [l for l in self.c.get("assets", {}).get("loans", []) if _f(l.get("rate")) >= 12]
        if dear:
            steps.append("Consider prepaying high-interest loans first: " +
                         ", ".join(f"{l.get('type', '')} at {_f(l.get('rate')):g}%"
                                   for l in dear) + ".")
        if not self.p.get("nominee"):
            steps.append("Register a nominee for all investments, bank accounts and insurance "
                         "policies.")
        else:
            steps.append("Check that nominations are up to date on all investments and "
                         "policies.")
        steps.append("Keep KYC details (address, mobile, email, bank) up to date with all "
                     "investments.")
        steps.append("Review this plan at least once a year, and after any major event such as "
                     "marriage, a child's birth, a job change or a large expense.")
        data = [[Paragraph(f"<b>{i}.</b>", ST["cell"]), Paragraph(esc(s), ST["body"])]
                for i, s in enumerate(steps, 1)]
        t = Table(data, colWidths=[10 * mm, CONTENT_W - 10 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE),
                               ("TOPPADDING", (0, 0), (-1, -1), 3)]))
        out.append(t)
        return out

    # ------------------------------------------------------------------ assumptions
    def assumptions(self) -> list[Any]:
        a = self.info.assumptions
        out = heading("Assumptions used")
        out.append(kv_table([
            ("Equity return", f"{_f(a.get('equity_return')):g}% p.a."),
            ("Hybrid return", f"{_f(a.get('hybrid_return')):g}% p.a."),
            ("Debt return", f"{_f(a.get('debt_return')):g}% p.a."),
            ("Gold return", f"{_f(a.get('gold_return')):g}% p.a."),
            ("General inflation", f"{_f(a.get('general_inflation')):g}% p.a."),
            ("Return after retirement", f"{_f(a.get('post_retirement_return')):g}% p.a."),
            ("Retirement age", str(a.get("retirement_age", ""))),
            ("Life expectancy", str(a.get("life_expectancy", ""))),
            ("Emergency fund", f"{a.get('emergency_months', '')} months of expenses"),
        ]))
        if self.goal_results:
            out.append(sub("Rates used for each goal"))
            out.append(table(["Goal", "Type", "Inflation", "Expected return", "Yearly step-up"],
                             [[g.get("name", ""), g.get("type", ""),
                               f"{_f(g.get('pre_inflation') if g.get('type') == 'Retirement' else g.get('inflation')):g}%",
                               f"{_f(g.get('rate')):g}%",
                               f"{_f(g.get('stepup')):g}%" if _f(g.get("stepup")) else "-"]
                              for g, _r, _e in self.goal_results],
                             [55, 35, 25, 30, 25], right=(2, 3, 4)))
        out.append(sub("How the figures are calculated"))
        for line in (
                "Lumpsum investments grow with yearly compounding: Amount × (1 + r)^years.",
                "SIPs are invested at the start of every month, compounding monthly at r/12.",
                "Goal costs are increased every year at the goal's inflation rate.",
                "Retirement corpus is the amount needed at retirement to pay inflation-linked "
                "monthly expenses for the years in retirement, earning the post-retirement "
                "return.",
                "Expected returns are assumptions, not promises. Actual returns will vary."):
            out.append(Paragraph("•&nbsp;&nbsp;" + esc(line), ST["body"]))
        return out

    # ------------------------------------------------------------------ disclaimer
    def disclaimer(self) -> list[Any]:
        out = heading("Disclaimer")
        for para in (self.info.disclaimer or "").split("\n"):
            if para.strip():
                out.append(P(para.strip()))
        out.append(Spacer(1, 6))
        out.append(P("I / We have read and understood this financial plan, including the risks "
                     "of the recommended investments, and the information I / we have given "
                     "is correct to the best of my / our knowledge."))
        out.append(Spacer(1, 22 * mm))
        b = self.info.business
        line = "_" * 38

        def col(title: str, lines: list[str]) -> Paragraph:
            return Paragraph("<br/>".join([line, f"<b>{esc(title)}</b>"] +
                                          [esc(x) for x in lines if x]),
                             _ps("sig", 9, leading=14))

        sig = Table([[col("Advisor's signature",
                          [b.get("advisor_name", ""), b.get("name", ""), self.info.reg_line(),
                           "Date: ____________    Place: ____________"]),
                      col("Client's signature",
                          [self.name, f"Client ID: {self.c.get('id', '')}",
                           "Date: ____________    Place: ____________"])]],
                    colWidths=[CONTENT_W / 2] * 2)
        sig.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        out.append(KeepTogether([sig]))
        return out

    # ------------------------------------------------------------------ build
    def story(self, sections: list[str]) -> list[Any]:
        builders: dict[str, Callable[[], list[Any]]] = {
            "profile": self.profile, "cashflow": self.cashflow, "risk": self.risk,
            "goals": self.goals, "allocation": self.allocation,
            "products": self.products_section, "projections": self.projections,
            "insurance": self.insurance, "action": self.action_plan,
            "assumptions": self.assumptions, "disclaimer": self.disclaimer,
        }
        story = self.cover()
        page_breaks_before = {"goals", "projections", "disclaimer"}
        first = True
        for key, _title in SECTIONS:
            if key not in sections:
                continue
            if not first and key in page_breaks_before:
                story.append(PageBreak())
            story += builders[key]()
            story.append(Spacer(1, 8))
            first = False
        return story


def build_client_report(storage: Storage, client: dict[str, Any], path: Path,
                        sections: list[str] | None = None) -> Path:
    rep = ClientReport(storage, client)
    return _write(Path(path), rep.story(sections or [k for k, _ in SECTIONS]), rep.info)


# ====================================================================== calculator printout
def build_calculator_report(storage: Storage, path: Path, data: dict[str, Any]) -> Path:
    """*data* keys: name, description, inputs [(label, text)], summary [(label, text)],
    compare (headers, rows) | None, table (headers, rows, right_cols), chart
    (x, series, title, xlabel) | None, warning, notes [str], prepared_for."""
    info = ReportInfo(storage, f"{data['name']} Calculator")
    story: list[Any] = heading(f"{data['name']} Calculator")
    story.append(P(data.get("description", ""), "small"))
    if data.get("prepared_for"):
        story.append(P(f"Prepared for: {data['prepared_for']}"))
    story.append(Spacer(1, 4))
    story.append(sub("Inputs"))
    story.append(details_table(data.get("inputs", []), cols=2))
    if data.get("warning"):
        story += [Spacer(1, 5), note_box(data["warning"])]
    if data.get("summary"):
        story.append(sub("Result"))
        story.append(kv_table(data["summary"], cols=3))
    if data.get("compare"):
        heads, rows = data["compare"]
        story.append(sub("Comparison"))
        story.append(table(heads, rows, [40] + [30] * (len(heads) - 1),
                           right=tuple(range(1, len(heads)))))
    if data.get("chart"):
        x, series, title, xlabel = data["chart"]
        if series:
            story.append(Spacer(1, 6))
            story.append(chart_image(charts.line_chart(x, series, title, xlabel),
                                     CONTENT_W * 0.9))
    if data.get("table"):
        heads, rows, right = data["table"]
        if rows:
            story.append(sub("Year-wise details" if heads and "Month" not in heads[0]
                             else "Details"))
            story.append(table(heads, rows, [1] * len(heads), right=right, font=7.5))
    if data.get("notes"):
        story.append(sub("Notes"))
        for n in data["notes"]:
            story.append(Paragraph("•&nbsp;&nbsp;" + esc(n), ST["small"]))
    story.append(Spacer(1, 8))
    story.append(P(info.disclaimer or "Projections are illustrative and not guaranteed.",
                   "small"))
    return _write(Path(path), story, info)


# ====================================================================== printer test page
def build_test_page(storage: Storage, path: Path, printer_name: str = "") -> Path:
    """One-page printer test with the normal header and footer."""
    info = ReportInfo(storage, "Printer Test Page")
    story: list[Any] = heading("Printer Test Page")
    story.append(P("If you can read this page clearly, with the logo and the colours in the "
                   "header, printing from the app works."))
    story.append(Spacer(1, 6))
    story.append(details_table([("Printer", printer_name or "Windows default printer"),
                                ("Printed on", datetime.now().strftime("%d-%m-%Y %I:%M %p")),
                                ("Paper", "A4, portrait"),
                                ("Rupee sign and Indian format", inr(1234567.0))], cols=1))
    story.append(Spacer(1, 8))
    swatch = Table([["Navy", "Orange", "Green", "Gold"]], colWidths=[CONTENT_W / 4] * 4,
                   rowHeights=[14 * mm])
    swatch.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), NAVY),
                                ("BACKGROUND", (1, 0), (1, 0), ORANGE),
                                ("BACKGROUND", (2, 0), (2, 0), GREEN),
                                ("BACKGROUND", (3, 0), (3, 0), GOLD),
                                ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                                ("FONTNAME", (0, 0), (-1, -1), FONT_B),
                                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(swatch)
    return _write(Path(path), story, info)

# ====================================================================== helpers
def _f(v: Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _iso_date(iso: Any) -> str:
    try:
        return datetime.fromisoformat(str(iso)).strftime("%d-%m-%Y")
    except ValueError:
        return "-"


__all__ = ["SECTIONS", "build_client_report", "build_calculator_report",
           "client_report_path", "calculator_report_path", "client_folder", "lakh_crore"]
