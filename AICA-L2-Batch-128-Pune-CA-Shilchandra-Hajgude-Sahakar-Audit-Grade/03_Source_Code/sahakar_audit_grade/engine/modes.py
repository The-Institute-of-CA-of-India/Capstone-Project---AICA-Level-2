"""Demonstration vs professional-use mode."""
from __future__ import annotations
import json, os, re
from typing import Dict, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
STATUS_PATH = os.path.join(os.path.dirname(HERE), "config", "validation_status.json")
DEMO = "demonstration"; PRO = "professional"
DEMO_BANNER = "DEMONSTRATION ONLY - NOT FOR STATUTORY USE"

def load_validation_status(path: str = STATUS_PATH) -> Dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"parameters_in_master": 0, "parameters_verified": -1, "validated_by": "", "membership_no": "", "validation_date": ""}

def professional_allowed(status: Dict) -> Tuple[bool, str]:
    """Professional-use mode is enabled by the firm's sign-off record: all parameters confirmed, a named CA with a 6-digit membership number, and a date."""
    n, k = status.get("parameters_in_master", 0), status.get("parameters_verified", 0)
    if not n or k is None or k < n:
        return False, f"firm sign-off record: {k if k is not None else 0} of {n} parameters confirmed in config/validation_status.json"
    if not str(status.get("validated_by", "")).strip() or not re.search(r"\b\d{6}\b", str(status.get("membership_no", ""))):
        return False, "sign-off record needs the signing CA's name and 6-digit membership number"
    if not str(status.get("validation_date", "")).strip():
        return False, "validation date missing"
    return True, ""

def effective_mode(session: Dict, status: Dict) -> str:
    """A session may ask for professional mode, but it is granted only if the validation status allows it."""
    requested = (session.get("settings") or {}).get("mode", DEMO)
    if requested == PRO and professional_allowed(status)[0]:
        return PRO
    return DEMO

def banner(mode: str) -> str:
    return DEMO_BANNER if mode != PRO else ""
