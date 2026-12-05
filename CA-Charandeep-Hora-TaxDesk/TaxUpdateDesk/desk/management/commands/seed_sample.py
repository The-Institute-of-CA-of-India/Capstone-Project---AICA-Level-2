from datetime import timedelta
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone
from desk import sharing
from desk.models import INDUSTRIES, NS, Client, Source, Summary, Tag, Template, Update

CLIENT_ITEM = """UPDATE: {subject}
Reference: {authority} {type} {number} dated {date}

What it means for you:
{plain}

Impact: {impact}
Effective date: {effective}
Due date: {due}
Action required: {action}
Official document: {link}"""

STAFF_ITEM = """[{status}] {subject}
{authority} {type} {number} dated {date} ({act})

Old position: {old}
New position: {new}
Effective date: {effective} | Due date: {due}
Who is affected: {affected}
Action required: {action}
Sections to study: {sections}
Rules: {rules} | Forms: {forms}
Amends or supersedes: {supersedes}
Impact: {impact} - {reason}
Learning points: {learning}
Official document: {link}"""

class Command(BaseCommand):
    help = "Loads templates, and clearly labelled sample data if the database has no updates."

    def handle(self, *args, **opts):
        tags = {n: Tag.objects.get_or_create(name=n)[0] for n in INDUSTRIES}
        sign = "Regards,\nC S Hora & Co\nChartered Accountants"
        Template.objects.get_or_create(kind="client", defaults=dict(
            subject="Tax update: {subject}", opening="Dear {client_name},", item=CLIENT_ITEM, signature=sign,
            disclaimer="Disclaimer: This is general information and not advice on your specific facts. "
                       "Please consult us before acting."))
        Template.objects.get_or_create(kind="staff", defaults=dict(
            subject="Study note: {subject}", opening="Dear {client_name},\nPlease read and study the following.",
            item=STAFF_ITEM, signature=sign, disclaimer="For internal use of the firm."))
        if Update.objects.exists() or Source.objects.filter(automated=True).exists():
            return
        now, today = timezone.now(), timezone.localdate()
        for name, url, method, failed in [
                ("Income Tax", "https://www.incometaxindia.gov.in/", "RSS", False),
                ("CBIC", "https://taxinformation.cbic.gov.in/", "Page listing", True),
                ("GSTN", "https://www.gst.gov.in/", "Page listing", False),
                ("GST Council", "https://gstcouncil.gov.in/", "Page listing", False),
                ("e-Gazette", "https://egazette.gov.in/", "Page listing", False),
                ("PIB", "https://www.pib.gov.in/", "RSS", False)]:
            Source.objects.create(name=name, url=url, method=method, failed=failed, last_checked=now,
                                  message="Sample alert: check failed. Use manual upload." if failed else "")
        rows = [
            ("IT", "CBDT", "Notification", "Change in a TDS return form", "High", False, 0, 28, ["Trader", "Service Provider"]),
            ("GST", "CBIC", "Central Tax", "Extension of a return due date", "High", True, 0, 9, ["Manufacturers", "Hotels"]),
            ("GST", "GSTN", "Advisory", "New validation on the GST portal", "Medium", False, 1, None, ["Trader"]),
            ("IT", "CBDT", "Circular", "Clarification for charitable trusts", "Medium", True, 2, 40, ["Others"]),
            ("IT", "PIB", "Press release", "Statistics release, no action needed", "Low", True, 3, None, []),
            ("GST", "CBIC", "Integrated Tax (Rate)", "Change affecting export supplies", "High", True, 9, 20, ["Ecommerce"]),
            ("GST", "CBIC", "Circular", "Clarification on real estate supplies", "Medium", True, 34, None, ["Real Estate"]),
            ("IT", "CBDT", "Order", "Order on condonation of delay", "Low", False, 47, 15, ["Service Provider"]),
            ("GST", "GST Council", "Press release", "Council meeting recommendations", "Medium", True, 56, None, ["Mining", "Restaurants"]),
            ("IT", "Gazette", "Notification", "Amendment to a rule", "Medium", False, 70, None, ["Manufacturers"])]
        for i, (head, auth, typ, subject, impact, approved, ago, due, inds) in enumerate(rows, 1):
            number, issued = f"SAMPLE-{i:02d}", today - timedelta(days=ago)
            body = (f"SAMPLE DOCUMENT - NOT A REAL {typ.upper()}\n\n{subject}\n\nReference {number}.\n"
                    "This page exists only to show how the official PDF will appear beside its summary.")
            u = Update.objects.create(
                head=head, authority=auth, type=typ, number=number, subject="Sample: " + subject,
                act="Income-tax Act, 2025" if head == "IT" else "GST law", issue_date=issued,
                official_link=Source.objects.get(name={"CBDT": "Income Tax", "Gazette": "e-Gazette"}.get(auth, auth)).url,
                pdf_text=body, is_sample=True, needs_manual_review=i == 10)
            u.pdf.save(f"sample-{i:02d}.pdf", ContentFile(sharing.make_pdf("SAMPLE - " + subject, body)))
            u.industries.set([tags[n] for n in inds])
            Summary.objects.create(
                update=u, subject_line="Sample: " + subject, impact=impact, approved=approved,
                approved_at=now if approved else None,
                old_position="Sample text: the earlier position would appear here.",
                new_position="Sample text: the changed position would appear here.",
                effective_date=NS, due_date=today + timedelta(days=due) if due else None,
                affected="Sample: " + (", ".join(inds) or "general readers"),
                action="Sample: review and confirm applicability.",
                sections="Sample Section A" if head == "IT" else "Sample Section B",
                impact_reason="Sample reason for the rating.",
                learning_points="Sample: read the official document before relying on any summary.",
                plain_summary="Sample plain-language explanation for a client.")
        a, b = Update.objects.get(number="SAMPLE-01"), Update.objects.get(number="SAMPLE-04")
        a.related.add(b)
        for name, profile, ok, out in [("Sample Client A", "Manufacturers", True, False), ("Sample Client B", "Hotels", True, False),
                                       ("Sample Client C", "Real Estate", False, False), ("Sample Client D", "Manufacturers", True, True),
                                       ("Sample Client E", "Trader", True, False), ("Sample Client F", "Restaurants", True, False),
                                       ("Sample Client G", "Mining", True, False), ("Sample Client H", "Ecommerce", True, False),
                                       ("Sample Client I", "Service Provider", True, False), ("Sample Client J", "Others", True, False)]:
            c = Client.objects.create(name=name, email=f"{name[-1].lower()}@example.com", mobile="910000000000",
                                      consent_email=today if ok else None, consent_whatsapp=today if ok else None,
                                      consent_method="Sample record" if ok else "", opted_out=today if out else None,
                                      is_sample=True)
            c.profiles.add(tags[profile])
        self.stdout.write("Sample data loaded.")
