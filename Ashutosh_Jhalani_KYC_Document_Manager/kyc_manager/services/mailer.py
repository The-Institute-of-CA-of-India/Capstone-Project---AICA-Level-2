"""Sends verification and password-reset emails through the firm's own mail account.

This is the app's only internet use.  The emails never contain client data.
"""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from .. import APP_NAME, URL_SCHEME
from .context import AppContext


class MailNotConfigured(RuntimeError):
    pass


def smtp_settings(ctx: AppContext) -> dict:
    db = ctx.db
    return {
        "host": db.get_setting("smtp_host"),
        "port": int(db.get_setting("smtp_port", "587") or 587),
        "user": db.get_setting("smtp_user"),
        "password": ctx.cipher.decrypt(db.get_setting("smtp_password_enc")),
        "tls": db.get_setting("smtp_use_tls", "1") == "1",
        "sender": db.get_setting("smtp_sender") or db.get_setting("smtp_user"),
    }


def save_smtp_settings(ctx: AppContext, host: str, port: int, user: str, password: str | None,
                       use_tls: bool, sender: str) -> None:
    db = ctx.db
    db.set_setting("smtp_host", host.strip())
    db.set_setting("smtp_port", str(port))
    db.set_setting("smtp_user", user.strip())
    if password:
        db.set_setting("smtp_password_enc", ctx.cipher.encrypt(password) or "")
    db.set_setting("smtp_use_tls", "1" if use_tls else "0")
    db.set_setting("smtp_sender", sender.strip())


def send(ctx: AppContext, to: str, subject: str, body: str) -> None:
    s = smtp_settings(ctx)
    if not s["host"] or not s["user"]:
        raise MailNotConfigured("Email is not set up. Admin must enter the firm's mail account in Settings.")
    msg = EmailMessage()
    msg["From"] = s["sender"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    context = ssl.create_default_context()
    if s["port"] == 465:
        with smtplib.SMTP_SSL(s["host"], s["port"], context=context, timeout=30) as server:
            server.login(s["user"], s["password"])
            server.send_message(msg)
    else:
        with smtplib.SMTP(s["host"], s["port"], timeout=30) as server:
            if s["tls"]:
                server.starttls(context=context)
            server.login(s["user"], s["password"])
            server.send_message(msg)


def verification_body(purpose: str, token: str, code: str) -> tuple[str, str]:
    action = "activate" if purpose == "verify" else "reset"
    link = f"{URL_SCHEME}://{action}?token={token}"
    if purpose == "verify":
        subject = f"{APP_NAME}: verify your email"
        intro = "Please verify your email address to activate your account."
    else:
        subject = f"{APP_NAME}: reset your password"
        intro = "A password reset was requested for your account."
    body = (
        f"{intro}\n\n"
        f"Click this link on the computer where {APP_NAME} is installed:\n{link}\n\n"
        f"If the link does not open the app, type this code in the app instead: {code}\n\n"
        "The link and code work once and expire in 24 hours.\n"
        "If you did not ask for this, ignore this email."
    )
    return subject, body
