"""Sends email through the firm's ordinary Gmail account, using an app password kept in the data folder."""
import json, smtplib
from contextlib import contextmanager
from email.message import EmailMessage
from email.utils import formataddr
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from .collector import secure_context

HOST, PORT = "smtp.gmail.com", 465
MAX_ATTACH = 18 * 1024 * 1024

class MailError(Exception):
    pass

def config():
    try:
        data = json.loads((settings.DATA_DIR / "mail.json").read_text())
        password = Fernet(settings.FIELD_KEY).decrypt(data["password"].encode()).decode()
        return data["address"], password
    except (OSError, ValueError, KeyError, InvalidToken):
        return None

def save(address, password):
    token = Fernet(settings.FIELD_KEY).encrypt(password.encode()).decode()
    (settings.DATA_DIR / "mail.json").write_text(json.dumps({"address": address, "password": token}))

@contextmanager
def connection():
    """Yields a send(to, subject, body, attachments) function on one signed-in connection."""
    cfg = config()
    if not cfg:
        raise MailError("Gmail is not set up. Run SET-GMAIL.bat on the dashboard computer.")
    address, password = cfg
    try:
        server = smtplib.SMTP_SSL(HOST, PORT, timeout=60, context=secure_context())
    except OSError as e:
        raise MailError(f"Could not reach Gmail: {str(e)[:120]}")
    try:
        try:
            server.login(address, password)
        except smtplib.SMTPAuthenticationError:
            raise MailError("Gmail refused the sign-in. Create a new app password and run SET-GMAIL.bat.")
        except (smtplib.SMTPException, OSError) as e:
            raise MailError(f"Gmail sign-in failed: {str(e)[:120]}")

        def send(to, subject, body, attachments=()):
            m = EmailMessage()
            m["From"] = formataddr((f"{settings.FIRM_NAME}, {settings.FIRM_LINE}", address))
            m["To"] = to
            m["Subject"] = " ".join(subject.split())
            m.set_content(body)
            for name, data in attachments:
                m.add_attachment(data, maintype="application", subtype="pdf", filename=name)
            try:
                server.send_message(m)
            except (smtplib.SMTPException, OSError, ValueError) as e:
                raise MailError(str(e)[:120])
        yield send
    finally:
        try:
            server.quit()
        except (smtplib.SMTPException, OSError):
            pass

def official_pdfs(updates):
    """Returns the stored PDFs, or raises if they are too large for one email."""
    files, total = [], 0
    for u in updates:
        if not u.pdf:
            continue
        with u.pdf.open("rb") as f:
            data = f.read()
        total += len(data)
        files.append((f"{u.type} {u.number}".replace("/", "-").replace(" ", "_")[:80] + ".pdf", data))
    if total > MAX_ATTACH:
        raise MailError("The PDFs are too large for one email. Untick 'Attach official PDFs' or select fewer updates.")
    return files
