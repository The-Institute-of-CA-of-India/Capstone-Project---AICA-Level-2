import json
import os
import time
from datetime import datetime
from typing import Dict, Any

from google import genai
from google.genai import types

from .tools import GoogleCalendarTool, GmailTool
from .approval import HumanApprovalGate

# Change the model here (or set a GEMINI_MODEL environment variable)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

SYSTEM_PROMPT = """You are the decision engine of a personal assistant agent.
Read the user's request and reply with ONE JSON object only, in this format:
{
  "action": "check_calendar" | "create_event" | "draft_email" | "send_email" | "unknown",
  "summary": "event title (create_event only)",
  "start": "YYYY-MM-DDTHH:MM:SS (create_event only)",
  "end": "YYYY-MM-DDTHH:MM:SS (create_event only, default 1 hour after start)",
  "description": "short event description (create_event only)",
  "to": "recipient email address, only if the user gave one (emails only)",
  "subject": "email subject (draft_email and send_email only)",
  "body": "full email body (draft_email and send_email only)"
}
Use the current date and time given in the message to resolve words like
'tomorrow' or 'next Monday'. Leave out fields that do not apply.
Never invent an email address. Use "unknown" if the request is not about
the calendar or email."""


class AIEngine:
    """AI agent that uses an LLM (Google Gemini) to make decisions.
    The LLM only proposes an action; risky actions still need human approval."""

    def __init__(self):
        self.calendar_tool = GoogleCalendarTool()
        self.gmail_tool = GmailTool()
        self.approval_gate = HumanApprovalGate()
        try:
            # Reads the GEMINI_API_KEY environment variable
            self.client = genai.Client()
        except Exception as e:
            self.client = None
            print(f"Warning: could not start Gemini client: {e}")

    def _decide(self, request: str) -> Dict[str, Any]:
        """Ask Gemini what action the request needs (retries if overloaded)."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        last_error = None
        for attempt in range(4):
            try:
                response = self.client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=f"Current date and time: {now}\nUser request: {request}",
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        temperature=0,
                    ),
                )
                decision = json.loads(response.text)
                if isinstance(decision, list) and decision:
                    decision = decision[0]
                return decision
            except Exception as e:
                last_error = e
                busy = any(c in str(e) for c in ("503", "UNAVAILABLE", "429"))
                if busy and attempt < 3:
                    wait = 2 * (attempt + 1)
                    print(f"Gemini is busy, retrying in {wait}s...")
                    time.sleep(wait)
                    continue
                raise
        raise last_error

    def process_request(self, request: str) -> Dict[str, Any]:
        """Process user request through AI decision-making"""
        print(f"\nAI Agent processing request: {request}")

        if self.client is None:
            return {"error": "Gemini client not available. Check GEMINI_API_KEY.",
                    "status": "failed"}

        try:
            decision = self._decide(request)
        except Exception as e:
            return {"error": f"Gemini request failed: {e}", "status": "failed"}

        action = decision.get("action", "unknown")
        print(f"AI decided: {action}")

        try:
            return self._run_action(action, decision)
        except Exception as e:
            return {"error": f"Action failed: {e}", "status": "failed"}

    def _run_action(self, action: str, decision: Dict[str, Any]) -> Dict[str, Any]:
        if action == "check_calendar":
            return self.calendar_tool.check_calendar()

        elif action == "create_event":
            event_data = {
                "summary": decision.get("summary", "AI-scheduled Meeting"),
                "start": decision.get("start", ""),
                "end": decision.get("end", ""),
                "description": decision.get("description", "Created by AI agent"),
            }
            if not event_data["start"] or not event_data["end"]:
                return {"error": "Could not work out the event time. "
                                 "Please include a date and time.",
                        "status": "failed"}

            approved = self.approval_gate.request_approval(
                "create_calendar_event", event_data
            )
            if approved:
                return self.calendar_tool.create_event(event_data)
            return {"error": "Action denied by human", "status": "rejected"}

        elif action == "draft_email":
            draft_result = self.gmail_tool.draft_email(
                decision.get("subject", "AI Drafted Email"),
                decision.get("body", "This email was drafted by the AI agent."),
                decision.get("to"),
            )
            # Saving a draft to Gmail does not send anything
            return self.gmail_tool.save_draft(draft_result["draft"])

        elif action == "send_email":
            draft_result = self.gmail_tool.draft_email(
                decision.get("subject", "AI Sent Email"),
                decision.get("body", "This email was sent by the AI agent."),
                decision.get("to"),
            )
            draft = draft_result["draft"]
            if not draft.get("to"):
                return {"error": "No recipient. Say who to send it to, or set "
                                 "EMAIL_TO in config.py.", "status": "failed"}

            approved = self.approval_gate.request_approval("send_email", draft)
            if approved:
                return self.gmail_tool.send_email(draft)
            return {"error": "Email sending denied by human", "status": "rejected"}

        return {"error": "Unknown request", "status": "failed"}