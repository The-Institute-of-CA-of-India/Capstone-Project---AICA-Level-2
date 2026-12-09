"""PDF handling: validation, the working copy (master + attachments + verification record),
and QR/barcode labels."""
from __future__ import annotations

import io
import json

import segno
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import storage
from .constants import ATTACH_KINDS, DOC_TYPES, PAYMENT_LABELS
from .db import Ctx, DMSError
from .engine import get_doc, package_members, root_doc
from .workflow import get_version


def inspect_pdf(data: bytes, max_mb: int = 50) -> int:
    """Return the page count, or raise DMSError if this is not an acceptable PDF."""
    if len(data) > max_mb * 1024 * 1024:
        raise DMSError(f"The file is larger than {max_mb} MB.")
    if not data[:1024].lstrip().startswith(b"%PDF"):
        raise DMSError("Only PDF files are accepted. Scan to PDF first.")
    try:
        r = PdfReader(io.BytesIO(data))
        if r.is_encrypted:
            raise DMSError("The PDF is password-protected; remove the protection and scan again.")
        n = len(r.pages)
    except DMSError:
        raise
    except Exception:
        raise DMSError("The file could not be read as a PDF.")
    if n < 1:
        raise DMSError("The PDF has no pages.")
    return n


def qr_svg(serial: str, scale: int = 4) -> str:
    """A QR code as a scalable SVG: white background and a 4-module quiet zone (both needed by scanners).
    It has a viewBox, so CSS can size it to any printed size without losing the pattern."""
    q = segno.make(serial, error="m")
    border = 4
    n = len(q.matrix)
    cells = []
    for y, row in enumerate(q.matrix):
        x = 0
        while x < n:
            if row[x]:
                x0 = x
                while x < n and row[x]:
                    x += 1
                cells.append(f"M{x0 + border} {y + border}h{x - x0}v1h-{x - x0}z")
            else:
                x += 1
    size = n + 2 * border
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size * scale}" '
            f'height="{size * scale}" shape-rendering="crispEdges"><rect width="{size}" height="{size}" fill="#fff"/>'
            f'<path d="{"".join(cells)}" fill="#000"/></svg>')


def _s(text) -> str:
    """Standard PDF fonts cover Latin-1 only; replace anything else rather than fail."""
    return str(text if text is not None else "").encode("latin-1", "replace").decode("latin-1")


def _esc(text) -> str:
    return _s(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _record_pages(ctx: Ctx, root) -> bytes:
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontSize=15, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=styles["Heading3"], fontSize=10.5, spaceBefore=8, spaceAfter=2)
    small = ParagraphStyle("sm", parent=styles["BodyText"], fontSize=8.5, leading=11)
    warn = ParagraphStyle("warn", parent=small, textColor=colors.HexColor("#9a3412"))
    bad = ParagraphStyle("bad", parent=small, textColor=colors.HexColor("#b91c1c"))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm)
    flow = [Paragraph(_esc(f"Verification record: {root['serial']}"), h1)]
    wf = get_version(ctx, root["workflow_version_id"]) if root["workflow_version_id"] else None
    members = package_members(ctx, root["id"])
    top = [
        ["Supplier / payee", root["supplier"], "Document type", DOC_TYPES.get(root["doc_type"], root["doc_type"])],
        ["Invoice no.", root["invoice_number"] or "-", "PO no.", root["po_number"] or "-"],
        ["Document date", root["doc_date"] or "-", "Division", root["division"] or "-"],
        ["GRN", " ".join(x for x in (root["grn_number"], root["grn_date"]) if x) or "-",
         "Workflow", f"{wf['name']} (v{wf['version_no']})" if wf else "-"],
        ["Payment", PAYMENT_LABELS.get(root["payment_status"], "-"),
         "Cheque No / Bank Trf Ref", " ".join(x for x in (root["voucher_number"], root["paid_date"]) if x) or "-"],
    ]
    t = Table([[Paragraph(f"<b>{_esc(a)}</b>", small), Paragraph(_esc(b), small),
                Paragraph(f"<b>{_esc(c)}</b>", small), Paragraph(_esc(d), small)] for a, b, c, d in top],
              colWidths=[30 * mm, 55 * mm, 30 * mm, 59 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    flow += [t]
    if members:
        flow.append(Paragraph("Package: credit notes approved together with this invoice", h2))
        rows = [[Paragraph(_esc(m["serial"]), small), Paragraph(_esc(m["invoice_number"] or "-"), small),
                 Paragraph(_esc(m["amount"] or "-"), small)] for m in members]
        flow.append(Table(rows, colWidths=[60 * mm, 60 * mm, 54 * mm],
                          style=[("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
    visits = ctx.q("SELECT v.*, u.full_name cname, u.stamp_code cstamp, a.full_name aname FROM step_visits v "
                   "LEFT JOIN users u ON u.id=v.completed_by LEFT JOIN users a ON a.id=v.acting_for "
                   "WHERE v.document_id=? ORDER BY v.id", (root["id"],))
    flow.append(Paragraph("Steps, ticks and stamps", h2))
    for v in visits:
        if v["step_key"] == "_rejected":
            head = f"{v['step_name']}: from {ctx.fmt(v['entered_at'])}"
        else:
            head = f"{v['step_name']}: {v['outcome'] or 'open'}"
        who = ""
        if v["cname"]:
            who = f" by {v['cname']} [{v['cstamp']}] on {ctx.fmt(v['completed_at'])}"
        flow.append(Paragraph(f"<b>{_esc(head + who)}</b>", small))
        if v["aname"]:
            flow.append(Paragraph(_esc(f"ACTING FOR {v['aname']} (delegation)"), warn))
        ticks = ctx.q("SELECT t.*, u.full_name FROM ticks t JOIN users u ON u.id=t.user_id "
                      "WHERE t.step_visit_id=? ORDER BY t.id", (v["id"],))
        if ticks:
            rows = [[Paragraph("<font name='ZapfDingbats'>4</font> " + _esc(k["label"]), small),
                     Paragraph(_esc(f"{k['stamp_code']} {k['full_name']}"), small),
                     Paragraph(_esc(ctx.fmt(k["ts"])), small)] for k in ticks]
            tt = Table(rows, colWidths=[85 * mm, 52 * mm, 37 * mm])
            tt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.2, colors.lightgrey)]))
            flow.append(tt)
    rej = ctx.q("SELECT r.*, u.full_name FROM rejections r JOIN users u ON u.id=r.rejected_by "
                "WHERE r.document_id=? ORDER BY r.id", (root["id"],))
    for r in rej:
        flow.append(Paragraph("Rejection", h2))
        flow.append(Paragraph(_esc(f"{r['category']}: {r['reason']}"), bad))
        flow.append(Paragraph(_esc(f"Rejected by {r['full_name']} on {ctx.fmt(r['ts'])}"), small))
        if r["supplier_note"]:
            flow.append(Paragraph(_esc(f"Sent to supplier: {r['supplier_note']}"), small))
        if r["resolution"]:
            flow.append(Paragraph(_esc(f"Resolution: {r['resolution']}"), small))
    flow.append(Spacer(1, 6))
    flow.append(Paragraph(_esc(f"Generated {ctx.fmt(ctx.now_iso())}. The master copy is untouched; this record is "
                               "built from the permanent log."), small))
    doc.build(flow)
    return buf.getvalue()


def build_working_copy(ctx: Ctx, doc_id: int) -> bytes:
    """Master copy + attached GRN/DO/etc. + credit notes riding with it + the verification record."""
    root = root_doc(ctx, doc_id)
    w = PdfWriter()
    ids = [root["id"]] + [m["id"] for m in package_members(ctx, root["id"])]
    for did in ids:
        rows = ctx.q("SELECT * FROM attachments WHERE document_id=? ORDER BY CASE kind WHEN 'master' THEN 0 ELSE 1 END, id",
                     (did,))
        for a in rows:
            p = storage.full_path(ctx.cfg, a["rel_path"])
            if not p.exists():
                continue
            for page in PdfReader(str(p)).pages:
                w.add_page(page)
    rec = PdfReader(io.BytesIO(_record_pages(ctx, root)))
    for page in rec.pages:
        w.add_page(page)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()
