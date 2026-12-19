"""Portal abstraction shared by the live TRACES driver and the simulator."""
from __future__ import annotations

import re

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Protocol

from ..years import PortalForm


class PortalError(Exception):
    """Transient / unexpected portal problem - safe to retry."""


class LoginError(PortalError):
    """Credentials rejected or account locked - do NOT retry automatically."""


class CaptchaError(PortalError):
    """Wrong CAPTCHA - retry login."""


class NoDataError(PortalError):
    """Portal says there is no statement / certificate for the period."""


class ManualAttention(PortalError):
    """A human must do something (KYC, DSC, unexpected page)."""


class UserAbort(Exception):
    """User pressed STOP or chose to abort inside a prompt."""


@dataclass
class RequestOutcome:
    request_no: str
    message: str = ""


@dataclass
class RequestRow:
    request_no: str
    status: str            # raw portal text
    description: str = ""  # form / FY / quarter text as shown
    date: str = ""
    site: str = ""          # "new" / "old" portal


class Interaction(Protocol):
    """Callbacks the engine uses to involve the user (implemented by the GUI)."""

    def ask_captcha(self, image_png: bytes, context: str) -> Optional[str]: ...

    def ask_manual(self, title: str, message: str, buttons: tuple[str, ...] = ("Done", "Skip")) -> str: ...

    def notify(self, message: str) -> None: ...


class Portal(Protocol):
    def open(self) -> None: ...

    def close(self) -> None: ...

    def login(self, user_id: str, password: str, tan: str, ui: Interaction, context: str) -> None: ...

    def logout(self) -> None: ...

    def request_certificate(self, pf: PortalForm, quarter: str, kyc: Optional[dict],
                            ui: Interaction, context: str) -> RequestOutcome: ...

    def list_requests(self) -> list[RequestRow]: ...

    def download(self, request_no: str, dest: Path) -> Path: ...

    def screenshot(self, name: str) -> Optional[Path]: ...


StopCheck = Callable[[], None]


LINK_VALID_DAYS = 7      # TRACES keeps a prepared file downloadable for 7 days


def _parse_date(txt: str):
    import datetime as _dt
    txt = (txt or "").strip()
    if re.fullmatch(r"\d{12,13}", txt):                    # epoch milliseconds
        try:
            return _dt.datetime.fromtimestamp(int(txt) / 1000).date()
        except (ValueError, OSError):
            return None
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d %b %Y", "%d-%B-%Y"):
        try:
            return _dt.datetime.strptime(txt[:11] if fmt != "%Y-%m-%d" else txt[:10], fmt).date()
        except ValueError:
            continue
    return None


def link_expired(raw: str, today=None) -> bool:
    """True when the status text shows that the file's download link is no longer valid:
    'Link Valid till <date in the past>' or 'Downloaded on <date more than 7 days ago>'."""
    import datetime as _dt
    today = today or _dt.date.today()
    s = raw or ""
    m = re.search(r"valid\s+till\s+(\d{1,2}[-/ ][A-Za-z0-9]{2,9}[-/ ]\d{4})", s, re.I)
    if m:
        d = _parse_date(m.group(1))
        return bool(d and d < today)
    m = re.search(r"downloaded\s+on\s+(\d{1,2}[-/ ][A-Za-z0-9]{2,9}[-/ ]\d{4})", s, re.I)
    if m:
        d = _parse_date(m.group(1))
        return bool(d and (today - d).days > LINK_VALID_DAYS)
    return False


def classify_status(raw: str) -> str:
    """Map TRACES 'Requested Downloads' status text to an internal status."""
    s = (raw or "").strip().lower()
    if ("not available" in s or "no data" in s or "invalid" in s or "not filed" in s
            or "no record" in s or "no statement" in s):
        return "NO_DATA"
    if "disabled" in s or "expired" in s or link_expired(raw):
        return "EXPIRED"
    if "downloaded" in s:          # "Downloaded on 09-Dec-2026": fetched recently, link still valid
        return "AVAILABLE"
    if "available" in s or "ready for download" in s or s.startswith("ready") or s.startswith("generated"):
        return "AVAILABLE"
    if "fail" in s or "reject" in s:
        return "FAILED"
    if any(k in s for k in ("submitted", "progress", "process", "queue", "pending", "initiated", "initaited")):
        return "REQUESTED"
    return "REQUESTED"
