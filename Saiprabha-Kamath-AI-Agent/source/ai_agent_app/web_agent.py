from typing import Dict, Any

from .ai_engine import AIEngine


class WebAgent(AIEngine):
    """Same AI engine, but split into two steps for a web interface:
    propose() decides what to do; execute() runs it after the human clicks Approve."""

    def propose(self, request: str) -> Dict[str, Any]:
        if self.client is None:
            return self._error("Gemini client not available. Check GEMINI_API_KEY.")

        try:
            decision = self._decide(request)
        except Exception as e:
            return self._error(f"Gemini request failed: {e}")

        action = decision.get("action", "unknown")

        try:
            if action == "check_calendar":
                return {"kind": "done", "action": action,
                        "result": self.calendar_tool.check_calendar()}

            if action == "create_event":
                event = {
                    "summary": decision.get("summary", "AI-scheduled Meeting"),
                    "start": decision.get("start", ""),
                    "end": decision.get("end", ""),
                    "description": decision.get("description", "Created by AI agent"),
                }
                if not event["start"] or not event["end"]:
                    return self._error(
                        "I couldn't work out the time. Please include a date and time."
                    )
                return {"kind": "approval", "action": action,
                        "label": "Create this calendar event?", "details": event}

            if action == "draft_email":
                draft = self.gmail_tool.draft_email(
                    decision.get("subject", "AI Drafted Email"),
                    decision.get("body", "This email was drafted by the AI agent."),
                    decision.get("to"),
                )["draft"]
                # Saving a draft does not send anything, so no approval is needed
                return {"kind": "done", "action": action,
                        "result": self.gmail_tool.save_draft(draft)}

            if action == "send_email":
                draft = self.gmail_tool.draft_email(
                    decision.get("subject", "AI Sent Email"),
                    decision.get("body", "This email was sent by the AI agent."),
                    decision.get("to"),
                )["draft"]
                if not draft.get("to"):
                    return self._error(
                        "Who should I send it to? Include an email address."
                    )
                return {"kind": "approval", "action": action,
                        "label": "Send this email?", "details": draft}
        except Exception as e:
            return self._error(f"Action failed: {e}")

        return self._error("I can only help with your calendar and email.")

    def execute(self, proposal: Dict[str, Any]) -> Dict[str, Any]:
        """Run an action that the human has approved."""
        try:
            if proposal["action"] == "create_event":
                return self.calendar_tool.create_event(proposal["details"])
            if proposal["action"] == "send_email":
                return self.gmail_tool.send_email(proposal["details"])
        except Exception as e:
            return {"error": f"Action failed: {e}", "status": "failed"}
        return {"error": "Unknown action", "status": "failed"}

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {"kind": "error", "result": {"error": message, "status": "failed"}}