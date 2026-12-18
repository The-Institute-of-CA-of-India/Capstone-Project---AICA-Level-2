"""Client data export: Excel, PDF, CSV, JSON; single-client KYC summary; audit log export."""
from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path

from ..core import naming
from ..core.detect import display_date
from ..core.security import format_aadhaar, mask_aadhaar
from .clients import FLAG_NAMES, ClientService
from .context import AppContext

# (key, header) in the required order; the first nine are the core columns
COLUMNS = [
    ("code", "Code No."),
    ("full_name", "Name of Client"),
    ("father_name", "Father's Name"),
    ("spouse_name", "Spouse's Name"),
    ("dob", "DOB"),
    ("pan", "PAN No."),
    ("aadhaar", "Aadhaar No."),
    ("mobile", "Mobile No."),
    ("email", "Email ID"),
    ("gender", "Gender"),
    ("address", "Address"),
    ("gstin", "GSTIN"),
    ("udyam_no", "Udyam No."),
    ("fssai_no", "FSSAI No."),
    ("shop_act_no", "Shop Act No."),
    ("sansthan_aadhaar_no", "Sansthan Aadhaar No."),
    ("documents", "Documents Available"),
    ("pending", "Pending Items"),
    ("expiries", "Upcoming Expiries"),
    ("consent", "KYC Consent"),
    ("created_by", "Created By"),
    ("created_on", "Created On"),
]
CORE_KEYS = [k for k, _ in COLUMNS[:9]]
HEADERS = dict(COLUMNS)


class ExportError(Exception):
    pass


class ExportService:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.clients = ClientService(ctx)

    # ---------------------------------------------------------------- data
    def rows(self, codes: list[str] | None = None, only_incomplete: bool = False,
             date_from: str = "", date_to: str = "", has_doc_type: str = "",
             full_aadhaar: bool = False, sort: str = "code") -> list[dict]:
        alerts = {}
        for a in self.clients.expiry_alerts():
            alerts.setdefault(a["code"], []).append(f"{a['document']} {display_date(a['expiry'])}")
        with self.ctx.db.read() as c:
            sql = "SELECT code FROM clients WHERE deleted=0"
            args: list = []
            if codes:
                sql += f" AND code IN ({','.join('?' * len(codes))})"
                args += codes
            if only_incomplete:
                sql += " AND status<>'Complete'"
            if date_from:
                sql += " AND created_on >= ?"
                args.append(date_from)
            if date_to:
                sql += " AND created_on <= ?"
                args.append(date_to + "T23:59:59")
            all_codes = [r["code"] for r in c.execute(sql, args)]
        out = []
        for code in all_codes:
            d = self.clients.get(code)
            docs = self.clients.documents(code)
            types = sorted({naming.DOC_DISPLAY_NAMES.get(x["doc_type"], x["doc_type"]) +
                            (f" ({x['description']})" if x["description"] else "") for x in docs})
            if has_doc_type and has_doc_type not in {x["doc_type"] for x in docs}:
                continue
            b = d["business"]
            out.append({
                "code": code,
                "full_name": d["full_name"],
                "father_name": d["father_name"] or "",
                "spouse_name": d["spouse_name"] or "",
                "dob": display_date(d["dob"]),
                "pan": d["pan"],
                "aadhaar": format_aadhaar(d["aadhaar"]) if full_aadhaar else mask_aadhaar(d["aadhaar"]),
                "mobile": d["mobile"],
                "email": d["email"],
                "gender": d["gender"] or "",
                "address": d["address"],
                "gstin": b.get("gstin") or "",
                "udyam_no": b.get("udyam_no") or "",
                "fssai_no": b.get("fssai_no") or "",
                "shop_act_no": b.get("shop_act_no") or "",
                "sansthan_aadhaar_no": b.get("sansthan_aadhaar_no") or "",
                "documents": ", ".join(types),
                "pending": ", ".join(FLAG_NAMES[f] for f in d["flags"] if f in FLAG_NAMES),
                "expiries": "; ".join(alerts.get(code, [])),
                "consent": "Yes" if d["consent"] else "No",
                "created_by": d["created_by"] or "",
                "created_on": display_date(d["created_on"][:10]),
            })
        if sort == "name":
            out.sort(key=lambda r: r["full_name"])
        elif sort == "created":
            out.sort(key=lambda r: (r["created_on"][6:] + r["created_on"][3:5] + r["created_on"][:2], r["code"]))
        return out

    # ---------------------------------------------------------------- writers
    def export(self, path: str, fmt: str, columns: list[str] | None = None, full_aadhaar: bool = False,
               reason: str = "", **filters) -> Path:
        columns = columns or CORE_KEYS
        if full_aadhaar:
            self.ctx.require_admin()
            if not reason.strip():
                raise ExportError("Type a reason to export full Aadhaar numbers.")
        data = self.rows(full_aadhaar=full_aadhaar, **filters)
        if not data:
            raise ExportError("No clients match these filters.")
        path = Path(path)
        fmt = fmt.lower()
        writer = {"xlsx": self._xlsx, "csv": self._csv, "pdf": self._pdf, "json": self._json}.get(fmt)
        if not writer:
            raise ExportError(f"Unsupported format: {fmt}")
        if path.suffix.lower() != f".{fmt}":
            path = path.with_suffix(f".{fmt}")
        writer(path, data, columns)
        details = f"{fmt.upper()}, {len(data)} client(s)"
        if full_aadhaar:
            details += f", FULL AADHAAR, reason: {reason.strip()[:200]}"
        self.ctx.audit("data exported", details=details)
        return path

    def _xlsx(self, path: Path, data: list[dict], columns: list[str]) -> None:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        ws = wb.active
        ws.title = "Clients"
        ws.append([HEADERS[c] for c in columns])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        for r in data:
            ws.append([r.get(c, "") for c in columns])
        for i, c in enumerate(columns, start=1):
            width = max(len(HEADERS[c]), *(len(str(r.get(c, ""))) for r in data)) + 2
            ws.column_dimensions[get_column_letter(i)].width = min(width, 50)
            for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                row[0].number_format = "@"  # keep codes like 000001 as text
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        wb.save(path)

    def _csv(self, path: Path, data: list[dict], columns: list[str]) -> None:
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:  # BOM so Excel shows Hindi
            w = csv.writer(fh)
            w.writerow([HEADERS[c] for c in columns])
            for r in data:
                w.writerow([r.get(c, "") for c in columns])

    def _json(self, path: Path, data: list[dict], columns: list[str]) -> None:
        path.write_text(json.dumps([{HEADERS[c]: r.get(c, "") for c in columns} for r in data],
                                   ensure_ascii=False, indent=2), encoding="utf-8")

    def _font(self) -> str:
        """Register a Unicode font if one is available (Hindi names)."""
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        for cand in (r"C:\Windows\Fonts\Nirmala.ttf", r"C:\Windows\Fonts\arial.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            if Path(cand).exists():
                try:
                    pdfmetrics.registerFont(TTFont("KYCFont", cand))
                    return "KYCFont"
                except Exception:
                    continue
        return "Helvetica"

    def _pdf(self, path: Path, data: list[dict], columns: list[str]) -> None:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

        font = self._font()
        firm = self.ctx.db.get_setting("firm_name") or "KYC Document Manager"
        cell = ParagraphStyle("c", fontName=font, fontSize=7, leading=8.5)
        head = ParagraphStyle("h", fontName=font, fontSize=7.5, leading=9, textColor=colors.white)
        title = ParagraphStyle("t", fontName=font, fontSize=12, leading=15)

        def on_page(canvas, doc):
            canvas.saveState()
            canvas.setFont(font, 8)
            canvas.drawString(12 * mm, 8 * mm, f"{firm} · Client register · {date.today():%d/%m/%Y}")
            canvas.drawRightString(landscape(A4)[0] - 12 * mm, 8 * mm, f"Page {doc.page}")
            canvas.restoreState()

        doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm,
                                topMargin=12 * mm, bottomMargin=14 * mm)
        table = [[Paragraph(HEADERS[c], head) for c in columns]]
        for r in data:
            table.append([Paragraph(str(r.get(c, "")).replace("&", "&amp;").replace("<", "&lt;"), cell)
                          for c in columns])
        avail = landscape(A4)[0] - 20 * mm
        weights = {"address": 3, "documents": 3, "email": 2, "full_name": 2, "father_name": 1.6,
                   "spouse_name": 1.6, "pending": 2, "expiries": 2}
        total = sum(weights.get(c, 1) for c in columns)
        widths = [avail * weights.get(c, 1) / total for c in columns]
        t = Table(table, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B0B7C3")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F9")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        doc.build([Paragraph(f"{firm} – Client register ({len(data)} clients)", title), t],
                  onFirstPage=on_page, onLaterPages=on_page)

    # ---------------------------------------------------------------- single client summary
    def client_summary_pdf(self, code: str, path: str) -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        rows = self.rows(codes=[code])
        if not rows:
            raise ExportError("Client not found.")
        r = rows[0]
        font = self._font()
        firm = self.ctx.db.get_setting("firm_name") or "KYC Document Manager"
        p = ParagraphStyle("p", fontName=font, fontSize=9.5, leading=12)
        h = ParagraphStyle("h", fontName=font, fontSize=14, leading=18)
        h2 = ParagraphStyle("h2", fontName=font, fontSize=11, leading=14, spaceBefore=8)
        details = [[Paragraph(HEADERS[k], p), Paragraph(str(r.get(k, "")) or "–", p)]
                   for k in [c for c, _ in COLUMNS if c not in ("documents", "pending", "expiries")]]
        docs = self.clients.documents(code)
        doc_rows = [[Paragraph(x, p) for x in ("Document", "File name", "Number", "Expiry")]]
        for d in docs:
            doc_rows.append([Paragraph(naming.DOC_DISPLAY_NAMES.get(d["doc_type"], d["doc_type"]) +
                                       (f" – {d['description']}" if d["description"] else ""), p),
                             Paragraph(d["file_name"], p), Paragraph(d["doc_number"] or "–", p),
                             Paragraph(display_date(d["expiry_date"]) or "–", p)])
        style = TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B0B7C3")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP")])
        out = Path(path)
        doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm)
        t1 = Table(details, colWidths=[50 * mm, 120 * mm])
        t1.setStyle(style)
        t2 = Table(doc_rows, colWidths=[45 * mm, 70 * mm, 35 * mm, 20 * mm], repeatRows=1)
        t2.setStyle(style)
        story = [Paragraph(f"{firm} – KYC summary", h),
                 Paragraph(f"{r['full_name']} · Code {code} · {date.today():%d/%m/%Y}", p), Spacer(1, 6),
                 t1, Paragraph("Documents held", h2), t2,
                 Paragraph("Pending: " + (r["pending"] or "None"), h2)]
        doc.build(story)
        self.ctx.audit("KYC summary exported", code)
        return out

    # ---------------------------------------------------------------- audit log
    def audit_log(self, user: str = "", action: str = "", date_from: str = "", date_to: str = "",
                  client_code: str = "", limit: int = 5000):
        sql = "SELECT * FROM audit_log WHERE 1=1"
        args: list = []
        if user:
            sql += " AND user_email LIKE ?"
            args.append(f"%{user}%")
        if action:
            sql += " AND action LIKE ?"
            args.append(f"%{action}%")
        if client_code:
            sql += " AND client_code=?"
            args.append(client_code)
        if date_from:
            sql += " AND ts >= ?"
            args.append(date_from)
        if date_to:
            sql += " AND ts <= ?"
            args.append(date_to + "T23:59:59")
        with self.ctx.db.read() as c:
            return c.execute(sql + " ORDER BY id DESC LIMIT ?", args + [limit]).fetchall()

    def export_audit(self, path: str, **filters) -> Path:
        self.ctx.require_admin()
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "Audit log"
        ws.append(["Date-time", "User", "Action", "Client code", "Details"])
        for r in self.audit_log(**filters):
            ws.append([r["ts"].replace("T", " "), r["user_email"], r["action"], r["client_code"], r["details"]])
        out = Path(path).with_suffix(".xlsx")
        wb.save(out)
        self.ctx.audit("audit log exported")
        return out

    # ---------------------------------------------------------------- templates
    def save_template(self, name: str, columns: list[str]) -> None:
        with self.ctx.db.write() as c:
            c.execute("INSERT INTO export_templates(name, columns) VALUES(?,?) "
                      "ON CONFLICT(name) DO UPDATE SET columns=excluded.columns", (name, json.dumps(columns)))

    def templates(self) -> dict[str, list[str]]:
        with self.ctx.db.read() as c:
            return {r["name"]: json.loads(r["columns"]) for r in c.execute("SELECT * FROM export_templates")}


def timestamped(name: str) -> str:
    return f"{name}_{datetime.now():%Y%m%d_%H%M}"
