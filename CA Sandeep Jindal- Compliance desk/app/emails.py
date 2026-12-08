"""Email: the standard templates, writing a draft, sending through Gmail and saving Gmail drafts
(CLAUDE.md sections 8 item 9 and 9).

- compose_email() is the ONE place an email's words are put together. The live preview on screen
  and the email actually sent both come from it, so they are always word-for-word the same.
- send_email() uses SMTP (smtp.gmail.com:587 with STARTTLS).
- save_gmail_draft() uses IMAP APPEND to put the email in the Gmail Drafts folder.
- The App Password is passed in, used to log in, and never logged or stored here.
"""
import imaplib
import re
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587          # Gmail's port for STARTTLS (connection upgraded to encrypted)
IMAP_HOST = "imap.gmail.com"
TIMEOUT_SECONDS = 20

TONES = {"first": "First request", "gentle": "Gentle reminder", "urgent": "Urgent"}


class EmailError(Exception):
    """A sending problem explained in plain words, safe to show on screen."""


# ============================================================================
# The 7 standard templates (seeded once; Admin can edit them in Settings)
# ============================================================================

# Not stored in the database: which box colour each topic uses, and what period to suggest.
#   last_fy = the financial year that has ended, current_fy = this year, last_month, none
TOPIC_META = {
    "Tax audit": ("tax_audits", "last_fy"),
    "Income tax return": ("itr", "last_fy"),
    "Statutory audit": ("stat_audits", "last_fy"),
    "Advance tax": ("advance_tax", "current_fy"),
    "GST notice reply": ("gst_notices", "none"),
    "Income tax notice reply": ("it_notices", "none"),
    "GST return data": ("gst_returns", "last_month"),
}

DEFAULT_TEMPLATES = [
    {
        "topic": "Tax audit",
        "subject": "Tax audit – {period} – documents required",
        "first": "We hope you are doing well. We are starting work on your tax audit for {period} "
                 "and need a few documents from you.",
        "gentle": "This is a gentle reminder about the documents we requested for your tax audit for {period}. "
                  "Some of them have not reached us yet.",
        "urgent": "We still need the documents below to complete your tax audit for {period}. "
                  "The due date is close, so please treat this as urgent.",
        "checklist": ["Bank statements for all accounts", "Sales and purchase registers",
                      "Fixed asset additions with invoices", "Loan confirmations and interest certificates",
                      "TDS returns and challans", "GSTR-1 and GSTR-3B filed for the year",
                      "Closing stock statement as on 31 March", "Details of cash payments above Rs 10,000"],
    },
    {
        "topic": "Income tax return",
        "subject": "Income tax return – {period} – documents required",
        "first": "We hope you are doing well. We are preparing your income tax return for {period} "
                 "and need the following from you.",
        "gentle": "This is a gentle reminder about the documents for your income tax return for {period}.",
        "urgent": "We still need the documents below to file your income tax return for {period}. "
                  "The due date is close, so please treat this as urgent.",
        "checklist": ["Form 16 from your employer", "Bank statements and interest certificates",
                      "Capital gains statements (shares, mutual funds, property)",
                      "Rent received and house property details", "Investment and insurance proofs for deductions",
                      "Home loan interest certificate", "Details of any foreign assets or income",
                      "Bank account details for the refund"],
    },
    {
        "topic": "Statutory audit",
        "subject": "Statutory audit – {period} – documents required",
        "first": "We hope you are doing well. We are planning the statutory audit for {period} "
                 "and need the following documents.",
        "gentle": "This is a gentle reminder about the documents requested for the statutory audit for {period}.",
        "urgent": "We still need the documents below to complete the statutory audit for {period}. "
                  "Please treat this as urgent.",
        "checklist": ["Trial balance and ledgers", "Bank statements and bank reconciliations",
                      "Fixed asset register", "Stock statement and valuation",
                      "Debtor and creditor confirmations", "Board minutes and statutory registers",
                      "Loan agreements and confirmations", "Related party transaction details"],
    },
    {
        "topic": "Advance tax",
        "subject": "Advance tax – {period} – information required",
        "first": "We hope you are doing well. To work out your next advance tax instalment for {period}, "
                 "we need the following information.",
        "gentle": "This is a gentle reminder about the information needed for your advance tax for {period}.",
        "urgent": "The advance tax instalment for {period} is due soon. Please send the information below "
                  "urgently so the tax can be paid on time and interest avoided.",
        "checklist": ["Profit and loss up to the latest month", "Expected income for the rest of the year",
                      "Capital gains during the year", "Interest and dividend income",
                      "TDS already deducted (Form 26AS / AIS)", "Advance tax already paid (challans)"],
    },
    {
        "topic": "GST notice reply",
        "subject": "GST notice {period} – documents required for reply",
        "first": "We have received the GST notice {period} and are preparing the reply. "
                 "Please share the following.",
        "gentle": "This is a gentle reminder about the documents needed to reply to the GST notice {period}.",
        "urgent": "The reply to the GST notice {period} is due very soon. Please send the documents below "
                  "urgently so we can file the reply on time.",
        "checklist": ["Copy of the notice received", "Sales and purchase registers for the period",
                      "GSTR-1, GSTR-3B and GSTR-2B for the period",
                      "Reconciliation of the differences mentioned in the notice",
                      "Supporting invoices and e-way bills", "Authorisation letter for us to reply"],
    },
    {
        "topic": "Income tax notice reply",
        "subject": "Income tax notice {period} – documents required for reply",
        "first": "We have received the income tax notice {period} and are preparing the reply. "
                 "Please share the following.",
        "gentle": "This is a gentle reminder about the documents needed to reply to the income tax notice {period}.",
        "urgent": "The reply to the income tax notice {period} is due very soon. Please send the documents "
                  "below urgently so we can respond on time.",
        "checklist": ["Copy of the notice", "Return of income and computation for the year",
                      "Bank statements for the year", "Documents supporting the items asked in the notice",
                      "Form 26AS / AIS for the year", "Authorisation letter for us to reply"],
    },
    {
        "topic": "GST return data",
        "subject": "GST return data – {period}",
        "first": "We hope you are doing well. To prepare your GST returns for {period}, please share the following.",
        "gentle": "This is a gentle reminder to share your GST return data for {period}.",
        "urgent": "Your GST returns for {period} are due very soon. Please send the data below urgently "
                  "to avoid late fees.",
        "checklist": ["Sales invoices or sales register", "Purchase invoices or purchase register",
                      "Credit and debit notes", "Expense bills with GST",
                      "Details of advances received", "E-way bills generated"],
    },
]


def seed_templates(conn):
    """Add the standard templates that are missing (by topic). Used by the database upgrade."""
    for t in DEFAULT_TEMPLATES:
        conn.execute(
            "INSERT OR IGNORE INTO email_templates (topic, subject_template, opening_first, opening_gentle, "
            "opening_urgent, checklist) VALUES (?, ?, ?, ?, ?, ?)",
            (t["topic"], t["subject"], t["first"], t["gentle"], t["urgent"], "\n".join(t["checklist"])),
        )


def default_template(topic):
    return next((t for t in DEFAULT_TEMPLATES if t["topic"] == topic), None)


# ============================================================================
# Writing the draft
# ============================================================================

class _KeepUnknown(dict):
    """Fill {placeholders}; any unknown one (e.g. a typo in an edited template) is left as it is."""
    def __missing__(self, key):
        return "{" + key + "}"


def fill(text, values):
    return (text or "").format_map(_KeepUnknown(values))


def nice_long_date(day):
    """date(2026, 12, 15) -> 'Tuesday, 15 December 2026'."""
    return f"{day:%A}, {day.day} {day:%B %Y}"


def phone_text(digits):
    """'919876543210' -> '+91 98765 43210' (other lengths: '+' and the digits)."""
    if not digits:
        return ""
    if len(digits) == 12:
        return f"+{digits[:2]} {digits[2:7]} {digits[7:]}"
    return f"+{digits}"


def _tidy_subject(text):
    """Remove leftover dashes/spaces when {period} is empty, e.g. 'GST notice  – ...'."""
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"(\s–\s*)+–", " –", text)
    return text.strip(" –")


def compose_email(template, tone, items, client, staff, firm_name, period, reply_by):
    """Put an email together. Returns {to_name, to_email, cc_name, cc_email, subject, body}.

    template: email_templates row; tone: 'first' / 'gentle' / 'urgent'; items: documents in order;
    client: clients row (name, contact_person, email); staff: users row or None; reply_by: a date.
    """
    greet = client["contact_person"] or client["name"]
    staff_name = staff["name"] if staff else ""
    values = {
        "client": client["name"], "contact": greet, "period": period, "topic": template["topic"],
        "reply_by": nice_long_date(reply_by), "staff": staff_name, "firm": firm_name,
    }
    opening = fill(template[f"opening_{tone}"], values)

    lines = [f"Dear {greet},", "", re.sub(r"\s+", " ", opening).strip(), ""]
    if items:
        lines.append("Please share the following:")
        lines += [f"{n}. {item}" for n, item in enumerate(items, start=1)]
        lines.append("")
        lines.append(f"Kindly send these by {values['reply_by']}. You can reply to this email with the documents.")
    else:
        lines.append(f"Kindly reply by {values['reply_by']}.")
    lines.append("")
    if staff and staff["whatsapp"]:
        lines.append(f"If anything is unclear, please call {staff_name.split()[0]} on {phone_text(staff['whatsapp'])}.")
    else:
        lines.append("If anything is unclear, please reply to this email.")
    lines += ["", "Warm regards,"]
    if staff_name:
        lines.append(staff_name)
    lines.append(f"{firm_name}, Chartered Accountants")

    return {
        "to_name": greet, "to_email": client["email"] or "",
        "cc_name": staff_name, "cc_email": staff["email"] if staff else "",
        "subject": _tidy_subject(fill(template["subject_template"], values)),
        "body": "\n".join(lines),
    }


# ============================================================================
# Sending and drafts
# ============================================================================

def build_message(gmail_address, to, subject, body, cc=None, to_name=None, cc_name=None, headers=None):
    msg = EmailMessage()
    msg["From"] = gmail_address
    msg["To"] = formataddr((to_name, to)) if to_name else to
    if cc:
        msg["Cc"] = formataddr((cc_name, cc)) if cc_name else cc
    msg["Subject"] = subject
    for name, value in (headers or {}).items():   # e.g. In-Reply-To, so a reply stays in the same thread
        msg[name] = value
    msg.set_content(body)
    return msg


def send_email(gmail_address, app_password, to, subject, body, cc=None, to_name=None, cc_name=None, headers=None):
    msg = build_message(gmail_address, to, subject, body, cc, to_name, cc_name, headers)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=TIMEOUT_SECONDS) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(gmail_address, app_password)
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise EmailError("Gmail rejected the login. Check the Gmail address and the 16-letter "
                         "App Password (not your normal Gmail password).") from None
    except smtplib.SMTPException as exc:
        # Must come before OSError: Python treats SMTP errors as a kind of OSError.
        raise EmailError(f"Gmail refused the email: {exc}") from None
    except OSError:
        # No internet, DNS failure, firewall or timeout.
        raise EmailError("Could not reach Gmail. Check that this PC is connected to the internet.") from None


DRAFTS_FALLBACK = '"[Gmail]/Drafts"'


def find_drafts_folder(conn):
    """Gmail marks its Drafts folder with the special label \\Drafts (whatever the language)."""
    status, folders = conn.list()
    if status == "OK":
        for raw in folders:
            line = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
            match = re.match(r'\((?P<flags>[^)]*)\) "[^"]*" (?P<name>.+)$', line)
            if match and "\\Drafts" in match.group("flags"):
                return match.group("name")
    return DRAFTS_FALLBACK


def save_gmail_draft(gmail_address, app_password, to, subject, body, cc=None, to_name=None, cc_name=None):
    """Put the email into the Gmail Drafts folder (IMAP APPEND), to finish and send from Gmail."""
    msg = build_message(gmail_address, to, subject, body, cc, to_name, cc_name)
    try:
        with imaplib.IMAP4_SSL(IMAP_HOST, timeout=TIMEOUT_SECONDS) as conn:
            conn.login(gmail_address, app_password)
            status, _ = conn.append(find_drafts_folder(conn), "\\Draft",
                                    imaplib.Time2Internaldate(time.time()), msg.as_bytes())
            if status != "OK":
                raise EmailError("Gmail did not accept the draft. Please try again.")
    except imaplib.IMAP4.error:
        raise EmailError("Gmail rejected the login for drafts. Check the App Password, and that IMAP is "
                         "switched on in Gmail settings (See all settings → Forwarding and POP/IMAP).") from None
    except OSError:
        raise EmailError("Could not reach Gmail. Check that this PC is connected to the internet.") from None
