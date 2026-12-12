"""Approval readiness: the checklist that must be green before the classification can be approved and locked."""
from __future__ import annotations
from typing import Dict, List
from .inputs import validate, zero_confirmations
from .session_store import snapshot_hash
from .regulatory import parse_date

BLOCKING_SEVERITIES = ("high", "medium")

def readiness(framework: dict, session: dict, comp_rows: List[dict], composite: dict, flags: List[dict], pidx: Dict[str, dict], ai_unverified: int = 0, validation: dict = None) -> dict:
    dec = session["decisions"]
    missing = validate(session["inputs"])
    validation = validation or {"errors": [], "warnings": []}
    v_err = validation.get("errors", []); v_warn = validation.get("warnings", [])
    from .validation import fingerprint as vfp
    warn_ack = session.get("settings", {}).get("warnings_ack_sig") == vfp({"warnings": v_warn}) if v_warn else True
    pending = [pid for r in comp_rows for pid in r["pending"]]
    proposed = [pid for r in comp_rows for pid in r["proposed"]]
    no_rat = [pid for pid, p in pidx.items() if p["tier"] == "judgement" and (dec.get(pid) or {}).get("final") is not None and not ((dec.get(pid) or {}).get("rationale") or "").strip()]
    res = session.get("flag_resolutions", {})
    def resolved(f):
        r = res.get(f["key"], {})
        return r.get("status") == "explained" and r.get("fingerprint") == f.get("fingerprint") and (r.get("note") or "").strip()
    unresolved = [f for f in flags if f["severity"] in BLOCKING_SEVERITIES and not resolved(f)]
    # AI-based marks: citation must be verified AND the auditor must have confirmed evidence adequacy
    ai_unconfirmed = [pid for pid, d in dec.items() if pid in pidx and d.get("proposed_by") == "ai" and d.get("final") is not None and not d.get("adequacy_confirmed")]
    narr = session.get("narrative", {})
    narrative_ok = bool((narr.get("text") or "").strip()) and narr.get("confirmed_sig") == current_sig(session, composite)
    zeros = zero_confirmations(session["inputs"])
    zeros_ok = session.get("settings", {}).get("zeros_confirmed_sig") == _zeros_sig(zeros)
    as_on_ok = parse_date(session.get("bank", {}).get("as_on", "")) is not None
    items = [
        {"key": "identity", "label": "Bank name, financial year and a valid balance-sheet date (dd-mm-yyyy) recorded", "ok": bool(session["bank"].get("name", "").strip()) and bool(session["bank"].get("fy", "").strip()) and as_on_ok,
         "detail": "complete" if as_on_ok and session["bank"].get("name") and session["bank"].get("fy") else "incomplete or invalid date"},
        {"key": "inputs", "label": "All required financial inputs provided", "ok": not missing, "detail": f"{len(missing)} missing" if missing else "complete"},
        {"key": "relationships", "label": "No financial-relationship validation errors", "ok": not v_err, "detail": f"{len(v_err)} error(s)" if v_err else "none"},
        {"key": "warnings", "label": "Validation warnings acknowledged", "ok": warn_ack, "detail": f"{len(v_warn)} warning(s) awaiting acknowledgement" if not warn_ack else ("acknowledged" if v_warn else "none")},
        {"key": "zeros", "label": "Zero values confirmed as verified nil (not placeholders)", "ok": zeros_ok or not zeros, "detail": f"{len(zeros)} field(s) at zero awaiting confirmation" if (zeros and not zeros_ok) else "confirmed"},
        {"key": "pending", "label": "Every parameter scored", "ok": not pending, "detail": f"{len(pending)} pending" if pending else "all scored"},
        {"key": "proposed", "label": "Every computed proposal acknowledged (accepted or overridden with reason)", "ok": not proposed, "detail": f"{len(proposed)} unacknowledged" if proposed else "acknowledged"},
        {"key": "rationale", "label": "Every judgement mark carries a written rationale", "ok": not no_rat, "detail": f"{len(no_rat)} without rationale" if no_rat else "complete"},
        {"key": "flags", "label": "High / medium consistency flags explained (with note) against the current facts", "ok": not unresolved, "detail": f"{len(unresolved)} unresolved" if unresolved else "resolved"},
        {"key": "ai", "label": "AI-proposed marks: citation verified by the tool AND evidence adequacy confirmed by the auditor", "ok": ai_unverified == 0 and not ai_unconfirmed,
         "detail": (f"{ai_unverified} unverified citation(s) in use; " if ai_unverified else "") + (f"{len(ai_unconfirmed)} adequacy confirmation(s) missing" if ai_unconfirmed else ("ok" if not ai_unverified else ""))},
        {"key": "narrative", "label": "Basis of Classification confirmed against the current marks", "ok": narrative_ok, "detail": "confirmed" if narrative_ok else "stale or unconfirmed"},
    ]
    return {"items": items, "ready": all(i["ok"] for i in items), "missing_inputs": missing, "unresolved_flags": unresolved, "zeros": zeros,
            "validation_errors": v_err, "validation_warnings": v_warn}

def current_sig(session: dict, composite: dict) -> str:
    return f"{composite['weighted_average']}|{composite['pending_count']}|{snapshot_hash({'inputs': session['inputs'], 'decisions': session['decisions'], 'narrative': {}})[:16]}"

def _zeros_sig(zeros: List[str]) -> str:
    return "|".join(sorted(zeros))
