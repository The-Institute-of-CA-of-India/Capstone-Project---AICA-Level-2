import base64
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, Any, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from . import config

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.compose",
]
TIMEZONE = "Asia/Kolkata"
SECRETS_DIR = Path.home() / ".ai_agent"
CREDENTIALS_FILE = SECRETS_DIR / "credentials.json"
TOKEN_FILE = SECRETS_DIR / "token.json"


def get_credentials() -> Credentials:
    """Log in to Google (opens a browser the first time)."""
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None
        if not creds or not creds.valid:
            if not CREDENTIALS_FILE.exists():
                raise FileNotFoundError(
                    f"credentials.json not found in {SECRETS_DIR}"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_FILE), SCOPES
            )
            creds = flow.run_local_server(port=0)
        SECRETS_DIR.mkdir(exist_ok=True)
        TOKEN_FILE.write_text(creds.to_json())
    return creds


class GoogleCalendarTool:
    """Real Google Calendar access"""

    def __init__(self):
        self.calendar_id = "primary"
        self._service = None

    def _svc(self):
        if self._service is None:
            self._service = build("calendar", "v3", credentials=get_credentials())
        return self._service

    def check_calendar(self, days: int = 7) -> Dict[str, Any]:
        """List upcoming events for the next N days"""
        now = datetime.now(timezone.utc)
        result = self._svc().events().list(
            calendarId=self.calendar_id,
            timeMin=now.isoformat(),
            timeMax=(now + timedelta(days=days)).isoformat(),
            singleEvents=True,
            orderBy="startTime",
            maxResults=20,
        ).execute()
        events = []
        for e in result.get("items", []):
            events.append({
                "summary": e.get("summary", "(no title)"),
                "start": e["start"].get("dateTime", e["start"].get("date")),
                "end": e["end"].get("dateTime", e["end"].get("date")),
            })
        return {
            "events": events,
            "message": f"Found {len(events)} event(s) in the next {days} days",
        }

    def create_event(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a real calendar event (call only after human approval)"""
        body = {
            "summary": event_data["summary"],
            "description": event_data.get("description", ""),
            "start": {"dateTime": event_data["start"], "timeZone": TIMEZONE},
            "end": {"dateTime": event_data["end"], "timeZone": TIMEZONE},
        }
        created = self._svc().events().insert(
            calendarId=self.calendar_id, body=body
        ).execute()
        return {
            "event": event_data,
            "status": "created",
            "message": "Event created in Google Calendar",
            "link": created.get("htmlLink"),
        }


class GmailTool:
    """Real Gmail access"""

    def __init__(self):
        self.from_email = "me"
        self.default_to = getattr(config, "EMAIL_TO", "")
        self._service = None

    def _svc(self):
        if self._service is None:
            self._service = build("gmail", "v1", credentials=get_credentials())
        return self._service

    @staticmethod
    def _raw(draft: Dict[str, Any]) -> str:
        msg = EmailMessage()
        msg["To"] = draft["to"]
        msg["Subject"] = draft["subject"]
        msg.set_content(draft["body"])
        return base64.urlsafe_b64encode(msg.as_bytes()).decode()

    def draft_email(self, subject: str, body: str,
                    to: Optional[str] = None) -> Dict[str, Any]:
        """Build an email draft in memory (nothing is sent or saved)"""
        return {
            "draft": {
                "to": to or self.default_to,
                "from": self.from_email,
                "subject": subject,
                "body": body,
            },
            "message": "Email drafted successfully",
        }

    def save_draft(self, draft: Dict[str, Any]) -> Dict[str, Any]:
        """Save the draft into the Gmail Drafts folder (not sent)"""
        if not draft.get("to"):
            return {"error": "No recipient address", "status": "failed"}
        saved = self._svc().users().drafts().create(
            userId="me", body={"message": {"raw": self._raw(draft)}}
        ).execute()
        return {
            "draft": draft,
            "status": "saved",
            "message": "Draft saved in your Gmail Drafts folder",
            "draft_id": saved.get("id"),
        }

    def send_email(self, draft: Dict[str, Any]) -> Dict[str, Any]:
        """Send a real email (call only after human approval)"""
        if not draft.get("to"):
            return {"error": "No recipient address", "status": "failed"}
        sent = self._svc().users().messages().send(
            userId="me", body={"raw": self._raw(draft)}
        ).execute()
        return {
            "email": draft,
            "status": "sent",
            "message": "Email sent via Gmail",
            "message_id": sent.get("id"),
        }