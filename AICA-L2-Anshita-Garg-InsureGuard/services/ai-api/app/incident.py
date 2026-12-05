"""Incident report emails: request validation and checks on Claude's extraction.

An email is treated as a one-page document, so every extracted item carries
`source_text` (a verbatim passage from the subject or body) and `page: 1`,
which meets the project rule that AI-extracted values keep their source.
Each item also gets a `provenance_check` of `verified` or `not_found`.
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from pydantic import BaseModel, Field

from .errors import ApiError
from .provenance import locate
from .schemas import IncidentExtraction

IST = timezone(timedelta(hours=5, minutes=30))
MAX_EMAIL_CHARS = 50_000
FIELDS = ("date_of_loss", "location", "cause", "description", "estimated_loss", "policy_reference")


class IncidentEmail(BaseModel):
    subject: str = Field(default="", description="Email subject")
    body: str | None = Field(default=None, description="Plain-text body")
    body_html: str | None = Field(default=None, description="HTML body, used only when body is empty")
    sender: str | None = Field(default=None, description="From address, as received")
    sent_at: str | None = Field(default=None, description="Sent date: ISO 8601 or the email Date header (RFC 2822)")
    message_id: str | None = Field(default=None, description="Message-ID header, echoed back for de-duplication")


def html_to_text(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def parse_sent(value: str | None) -> datetime | None:
    """Sent time in IST, from ISO 8601 or an RFC 2822 Date header; None if absent or unreadable."""
    if not value or not value.strip():
        return None
    text = value.strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)  # a bare time is read as Indian time
    return dt.astimezone(IST)


def prepare(email: IncidentEmail) -> tuple[str, str, datetime | None]:
    """Validate the email; return (subject, body, sent time in IST)."""
    subject = (email.subject or "").strip()
    body = (email.body or "").strip()
    if not body and email.body_html:
        body = re.sub(r"[ \t]+", " ", html_to_text(email.body_html))
        body = re.sub(r"\n\s*\n+", "\n\n", body).strip()
    if not body and not subject:
        raise ApiError(400, "email_empty", "The email has no subject or body text to read.")
    if len(subject) + len(body) > MAX_EMAIL_CHARS:
        raise ApiError(413, "email_too_long", f"The email is longer than {MAX_EMAIL_CHARS:,} characters. Send the incident report on its own.")
    return subject, body, parse_sent(email.sent_at)


def finish(extraction: IncidentExtraction, subject: str, body: str, sent: datetime | None) -> tuple[dict, list[str], list[str]]:
    """Add page and provenance_check to each item and sanity-check values.

    Returns (incident, missing field names, warnings).
    """
    data = extraction.model_dump()
    pages = [f"{subject}\n{body}"]
    warnings: list[str] = []

    for name in FIELDS:
        item = data.get(name)
        if item is None:
            continue
        status, _ = locate(item.get("source_text") or "", pages, 1)
        item["page"] = 1
        item["provenance_check"] = status
        if status == "not_found":
            warnings.append(f"{name}: the quoted text was not found in the email; check this value by hand.")

    item = data.get("date_of_loss")
    if item and item["value"] is not None:
        try:
            loss = date.fromisoformat(item["value"])
        except ValueError:
            warnings.append(f"date_of_loss: '{item['value']}' is not a valid date, so it was cleared.")
            item["value"] = None
        else:
            if sent and loss > sent.date():
                warnings.append("date_of_loss is after the email was sent; check the date.")
            if sent and (sent.date() - loss).days > 365:
                warnings.append("date_of_loss is more than a year before the email; check the date.")

    item = data.get("estimated_loss")
    if item and item["value"] is not None and item["value"] < 0:
        warnings.append("estimated_loss was negative, so it was cleared.")
        item["value"] = None

    # An item with no usable value counts as missing.
    missing = [n for n in FIELDS if n != "policy_reference" and (data.get(n) is None or data[n].get("value") in (None, ""))]
    return data, missing, warnings
