import re
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

def fill(text, values):
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), text)

def values_for(u):
    s = u.summary
    due = s.due_date.strftime("%d-%m-%Y") if s.due_date else "Not specified in the document"
    status = "Approved" if s.approved else "AI draft - pending review"
    return {"subject": s.subject_line, "number": u.number, "authority": u.authority, "type": u.type,
            "date": u.issue_date.strftime("%d-%m-%Y"), "act": u.act, "old": s.old_position,
            "new": s.new_position, "effective": s.effective_date, "due": due, "affected": s.affected,
            "action": s.action, "sections": s.sections, "rules": s.rules, "forms": s.forms,
            "supersedes": s.supersedes, "impact": s.impact, "reason": s.impact_reason,
            "learning": s.learning_points or "None added", "plain": s.plain_summary or s.new_position,
            "link": u.official_link or "Not specified in the document", "status": status}

def compose(template, updates):
    """Return (subject, body). The client name stays as {client_name} until a recipient is chosen."""
    first = values_for(updates[0])
    subject = fill(template.subject, first)
    if len(updates) > 1:
        subject = f"Tax update digest: {len(updates)} updates"
    parts = [template.opening]
    parts += [fill(template.item, values_for(u)) for u in updates]
    if template.kind == "client" and not any("{comments}" in p for p in parts + [template.signature, template.disclaimer]):
        parts.append("{comments}")
    parts += [template.signature, template.disclaimer]
    body = "\n\n".join(p.strip() for p in parts if p.strip())
    if any(u.is_sample for u in updates):
        body = "SAMPLE DATA - NOT A REAL UPDATE\n\n" + body
        subject = "[SAMPLE] " + subject
    return subject[:200], body.replace("\r\n", "\n")

def add_comments(body, comments):
    """Puts the user's comments where {comments} stands; removes the marker if there are none."""
    text = comments.strip()
    block = "Our comments:\n" + text if text else ""
    if "{comments}" in body:
        body = body.replace("{comments}", block)
    elif block and block not in body:
        body += "\n\n" + block
    return re.sub(r"\n{3,}", "\n\n", body)

def make_pdf(title, body):
    buf = BytesIO()
    st = getSampleStyleSheet()
    story = [Paragraph("C S Hora &amp; Co, Chartered Accountants", st["Title"]),
             Paragraph(escape(title), st["Heading2"]), Spacer(1, 8)]
    for line in body.split("\n"):
        story.append(Paragraph(escape(line), st["BodyText"]) if line.strip() else Spacer(1, 8))
    SimpleDocTemplate(buf, pagesize=A4, title=title).build(story)
    return buf.getvalue()

def read_pdf(fileobj):
    """Return (text, needs_manual_review)."""
    from pypdf import PdfReader
    try:
        pages = [p.extract_text() or "" for p in PdfReader(fileobj).pages]
    except Exception:
        return "", True
    raw = "\n".join(pages).strip()
    # Some PDFs yield broken characters that cannot be saved. Replace them and ask for a manual check.
    text = raw.encode("utf-8", "replace").decode("utf-8")
    return text, text != raw or not pages or any(len(p.strip()) < 40 for p in pages)
