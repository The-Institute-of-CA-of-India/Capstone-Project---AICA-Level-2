"""Opt-in SMTP report delivery. Passwords live in Windows Credential Manager via keyring."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

SERVICE = "WorkPulse SMTP"


def save_password(account: str, password: str) -> None:
    import keyring
    keyring.set_password(SERVICE, account, password)


def send(host: str, port: int, account: str, recipients: list[str], password: str, subject: str, body: str,
         attachment) -> None:
    if not recipients:
        raise ValueError("Add at least one recipient address.")
    msg = EmailMessage()
    msg["From"] = account
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.set_content(body)
    path = attachment
    mime = "application/pdf" if path.suffix.lower() == ".pdf" else "application/octet-stream"
    major, minor = mime.split("/")
    msg.add_attachment(path.read_bytes(), maintype=major, subtype=minor, filename=path.name)
    with smtplib.SMTP_SSL(host, int(port), timeout=25) as smtp:
        smtp.login(account, password)
        smtp.send_message(msg, to_addrs=recipients)
