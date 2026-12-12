"""Engagement session: everything the auditor enters, an append-only hash-chained audit trail, and the approval stage."""
from __future__ import annotations
import datetime as _dt
import hashlib
import json
import re
from typing import Any, Dict, List, Optional

from .inputs import empty_inputs

SCHEMA_VERSION = 2
STAGES = ("draft", "review", "approved")

def new_session(framework_id: str) -> Dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": _now(),
        "framework_id": framework_id,
        "bank": {"name": "", "short_name": "", "fy": "", "as_on": "", "registration_no": "", "rbi_licence": "",
                 "branches": None, "tier": "", "auditor": "", "note": ""},
        "inputs": empty_inputs(),
        "decisions": {},
        "ai_suggestions": {},     # param_id -> latest AI suggestion incl. verification result
        "documents": [],          # names of evidence documents uploaded (text is not persisted)
        "flag_resolutions": {},   # flag_key -> {"status": "explained"|"revised", "note": str, "at": iso}
        "stage": "draft",
        "approval": None,         # {"by":..., "designation":..., "at":..., "checklist": {...}, "snapshot_hash":...}
        "narrative": {"text": "", "source": "template", "confirmed_sig": None, "user_edited": False},
        "log": [],
        "settings": {"weight_preset": "camelsc_7", "interpolate": True},
    }

# ------------------------------------------------------------------ hash-chained log
def _entry_hash(prev_hash: str, entry: Dict[str, Any]) -> str:
    body = json.dumps({k: v for k, v in entry.items() if k != "hash"}, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256((prev_hash + "|" + body).encode("utf-8")).hexdigest()

def log_event(session: Dict[str, Any], kind: str, detail: str, param_id: Optional[str] = None, old: Any = None, new: Any = None, by: str = "auditor") -> None:
    log = session.setdefault("log", [])
    prev = log[-1]["hash"] if log and "hash" in log[-1] else "GENESIS"
    entry = {"seq": len(log) + 1, "at": _now(), "kind": kind, "param": param_id, "old": old, "new": new, "by": by, "detail": detail, "prev_hash": prev}
    entry["hash"] = _entry_hash(prev, entry)
    log.append(entry)

def verify_chain(session: Dict[str, Any]) -> Dict[str, Any]:
    """Recompute the chain. Returns {"ok": bool, "entries": n, "first_bad_seq": int|None}."""
    prev = "GENESIS"
    for i, e in enumerate(session.get("log", []), start=1):
        if "hash" not in e:          # legacy v0.1 entries are unchained
            return {"ok": False, "entries": i, "first_bad_seq": i, "reason": "unchained legacy entry"}
        if e.get("prev_hash") != prev or _entry_hash(prev, e) != e["hash"]:
            return {"ok": False, "entries": i, "first_bad_seq": i, "reason": "hash mismatch"}
        prev = e["hash"]
    return {"ok": True, "entries": len(session.get("log", [])), "first_bad_seq": None}

def snapshot_hash(session: Dict[str, Any], framework_hash: str = "", regulatory_version: str = "") -> str:
    """Hash of every material element of the engagement: bank identity, year, date, framework and regulatory versions,
    inputs, decisions (incl. evidence references), AI suggestions and their verification, flag resolutions, narrative."""
    b = session.get("bank", {})
    body = json.dumps({
        "bank": {k: b.get(k) for k in ("name", "short_name", "fy", "as_on", "registration_no", "rbi_licence", "auditor")},
        "framework_id": session.get("framework_id"), "framework_hash": framework_hash, "regulatory_version": regulatory_version,
        "inputs": session.get("inputs"), "decisions": session.get("decisions"), "ai_suggestions": session.get("ai_suggestions", {}),
        "flag_resolutions": session.get("flag_resolutions", {}), "documents": session.get("documents", []),
        "narrative": session.get("narrative", {}).get("text", ""), "narrative_confirmed_sig": session.get("narrative", {}).get("confirmed_sig"),
        "settings": {k: v for k, v in session.get("settings", {}).items() if k != "mode"}, "mode": session.get("settings", {}).get("mode", "demonstration"),
    }, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()

# ------------------------------------------------------------------ stage control
def is_locked(session: Dict[str, Any]) -> bool:
    return session.get("stage") == "approved"

def set_stage(session: Dict[str, Any], stage: str, by: str = "auditor", detail: str = "") -> None:
    assert stage in STAGES
    old = session.get("stage")
    session["stage"] = stage
    log_event(session, "stage", detail or f"Stage changed {old} -> {stage}", None, old, stage, by)

class ApprovalBlocked(ValueError):
    """Raised when approval is attempted without a fully green readiness checklist or without approver identification."""

MEMBERSHIP_RE = re.compile(r"\b\d{6}\b")

def record_approval(session: Dict[str, Any], by: str, designation: str, checklist: Dict[str, Any], fw_hash: str, reg_hash: str, result: Optional[Dict[str, Any]] = None) -> None:
    """Low-level recording of an approval. Called ONLY by engine.approval.approve_engagement after its own assessment.
    Checks approver identification and audit-trail integrity; the readiness assessment itself is the caller's recomputation."""
    if not (by or "").strip():
        raise ApprovalBlocked("Approver name is mandatory")
    if not MEMBERSHIP_RE.search(designation or ""):
        raise ApprovalBlocked("Approver designation must include the 6-digit ICAI membership number")
    if not fw_hash or not reg_hash:
        raise ApprovalBlocked("Configuration hashes are mandatory")
    vc = verify_chain(session)
    if not vc["ok"]:
        raise ApprovalBlocked(f"Audit-trail integrity check failed at entry {vc.get('first_bad_seq')}")
    if session.get("stage") == "approved":
        raise ApprovalBlocked("Already approved - reopen first")
    session["approval"] = {"by": by.strip(), "designation": designation.strip(), "at": _now(), "checklist": checklist, "result": result or {},
                           "framework_hash": fw_hash, "regulatory_hash": reg_hash, "mode": session.get("settings", {}).get("mode", "demonstration"),
                           "snapshot_hash": snapshot_hash(session, fw_hash, reg_hash)}
    set_stage(session, "approved", by, f"Classification approved and locked by {by} ({designation}) [{session['approval']['mode']} mode]")

def approve(session: Dict[str, Any], by: str, designation: str, framework: Any = None, fw_hash: str = "", reg_hash: str = "") -> Dict[str, Any]:
    """Approve an engagement. Requires the framework definition and the current configuration hashes; recomputes every
    readiness condition independently (engine.approval.assess). Caller-supplied readiness results are not accepted."""
    if not isinstance(framework, dict) or "components" not in framework:
        raise ApprovalBlocked("approve() requires the framework definition; readiness results supplied by the caller are not accepted")
    from .approval import approve_engagement
    return approve_engagement(framework, session, by, designation, fw_hash, reg_hash)

def approval_valid(session: Dict[str, Any], current_fw_hash: str = "", current_reg_hash: str = "") -> Dict[str, Any]:
    """Re-check an approval against the CURRENT configuration: the framework and regulatory-table hashes recorded at approval
    must equal the current ones, the snapshot must match, and the chain must be intact."""
    a = session.get("approval")
    if session.get("stage") != "approved" or not a:
        return {"valid": False, "reason": "not approved"}
    if not a.get("framework_hash") or not a.get("regulatory_hash"):
        return {"valid": False, "reason": "approval record carries no configuration hashes"}
    if current_fw_hash and a.get("framework_hash") != current_fw_hash:
        return {"valid": False, "reason": "framework configuration changed since approval - reassessment required"}
    if current_reg_hash and a.get("regulatory_hash") != current_reg_hash:
        return {"valid": False, "reason": "regulatory tables changed since approval - reassessment required"}
    vc = verify_chain(session)
    if not vc["ok"]:
        return {"valid": False, "reason": f"audit-trail integrity check failed at entry {vc.get('first_bad_seq')}"}
    current = snapshot_hash(session, a["framework_hash"], a["regulatory_hash"])
    if current != a.get("snapshot_hash"):
        return {"valid": False, "reason": "engagement data changed after approval (snapshot hash mismatch)"}
    return {"valid": True, "reason": ""}

def invalidate_approval(session: Dict[str, Any], reason: str) -> None:
    session["approval_history"] = session.get("approval_history", []) + [session.get("approval")]
    session["approval"] = None
    set_stage(session, "review", "system", f"Approval invalidated: {reason}")

def reopen(session: Dict[str, Any], by: str, reason: str) -> None:
    if not (reason or "").strip():
        raise ApprovalBlocked("A reason is mandatory to reopen an approved classification")
    session["approval_history"] = session.get("approval_history", []) + [session.get("approval")]
    session["approval"] = None
    set_stage(session, "review", by, f"Approval withdrawn - reopened for revision: {reason}")

# ------------------------------------------------------------------ persistence
SECRET_KEYS = ("api_key", "anthropic_api_key", "token", "password")

def _scrub(obj):
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items() if not any(sk in str(k).lower() for sk in SECRET_KEYS)}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    return obj

def to_json(session: Dict[str, Any]) -> str:
    """Working paper export. Secrets (API keys, tokens) are never written."""
    return json.dumps(_scrub(session), indent=2, ensure_ascii=False, default=str)

def from_json(text: str, framework_hash: str = "", regulatory_hash: str = "", framework: Optional[dict] = None) -> Dict[str, Any]:
    """Load a session. The structure is validated (unknown parameters, out-of-range marks, invalid options / statuses -> ValueError
    with the list of problems). An imported 'approved' session is NOT trusted: configuration hashes, snapshot and chain are
    re-verified and the approval is invalidated (stage -> review, logged) if any check fails."""
    try:
        s = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Not valid JSON: {e}")
    if not isinstance(s, dict) or "inputs" not in s or "decisions" not in s:
        raise ValueError("Not a Sahakar Audit Grade session file (missing 'inputs' / 'decisions').")
    base = new_session(s.get("framework_id", "camelsc_ucb_mh_2005"))
    base.update(_scrub(s))
    if not isinstance(base.get("inputs"), dict):
        raise ValueError("'inputs' must be an object")
    for k, v in empty_inputs().items():
        base["inputs"].setdefault(k, v)
    base.setdefault("flag_resolutions", {}); base.setdefault("stage", "draft"); base.setdefault("narrative", new_session("x")["narrative"])
    base.setdefault("settings", {}); base["settings"].setdefault("mode", "demonstration")
    if framework is not None:
        from .approval import validate_session_structure
        errs = validate_session_structure(framework, base)
        if errs:
            raise ValueError("Session rejected - " + str(len(errs)) + " structural problem(s): " + "; ".join(errs[:10]) + (" ..." if len(errs) > 10 else ""))
    if base.get("stage") == "approved":
        chk = approval_valid(base, framework_hash, regulatory_hash)
        if not chk["valid"]:
            invalidate_approval(base, "on import - " + chk["reason"])
    return base

def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")
