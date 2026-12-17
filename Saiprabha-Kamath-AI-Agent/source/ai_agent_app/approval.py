from datetime import datetime
from typing import Dict, Any, List


class HumanApprovalGate:
    """Human approval gate for sensitive actions.

    - Every approval is single-use: it is consumed when checked,
      so approving one action never pre-approves a later one.
    - Every decision (approved or rejected) is kept in an audit log.
    """

    def __init__(self):
        self._unused_approvals = set()
        self.audit_log: List[Dict[str, Any]] = []

    def request_approval(self, action: str, details: Dict[str, Any]) -> bool:
        """Ask the human to approve one specific action."""
        print("\n--- HUMAN APPROVAL REQUEST ---")
        print(f"Action: {action}")
        print(f"Details: {details}")
        print("--------------------------------")

        user_input = input("Approve? (y/n): ").strip().lower()
        approved = user_input in ("y", "yes")

        self.audit_log.append({
            "time": datetime.now().isoformat(timespec="seconds"),
            "action": action,
            "details": details,
            "approved": approved,
        })

        if approved:
            self._unused_approvals.add(action)
        else:
            self._unused_approvals.discard(action)
        return approved

    def is_approved(self, action: str) -> bool:
        """Return True once for a fresh approval, then reset it (single use)."""
        if action in self._unused_approvals:
            self._unused_approvals.discard(action)
            return True
        return False

    def show_log(self) -> None:
        """Print every approval decision made in this session."""
        if not self.audit_log:
            print("No approval decisions yet.")
            return
        for entry in self.audit_log:
            result = "APPROVED" if entry["approved"] else "REJECTED"
            print(f"{entry['time']}  {result}  {entry['action']}")