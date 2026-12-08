"""WhatsApp click-to-send links (CLAUDE.md section 9, option 1).

We only BUILD a link like https://wa.me/919876543210?text=Hello%20there and open it in a new tab.
WhatsApp then opens with the message typed in, and the person presses Send themselves.
No WhatsApp API is used, so nothing is sent automatically.
"""
import re
from urllib.parse import quote


def wa_link(number, text):
    """number: digits with country code (e.g. '919876543210'); without one, WhatsApp asks for a contact."""
    digits = re.sub(r"\D", "", number or "")
    base = f"https://wa.me/{digits}" if digits else "https://wa.me/"
    return f"{base}?text={quote(text, safe='')}"
