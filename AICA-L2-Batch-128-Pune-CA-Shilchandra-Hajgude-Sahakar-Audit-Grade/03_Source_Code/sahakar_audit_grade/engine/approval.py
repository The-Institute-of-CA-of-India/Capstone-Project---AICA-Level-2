"""
Approval service.

Nothing here trusts the caller. assess() recomputes, from the session alone:
  input normalisation and validation -> metrics -> computed proposals (compared with what the session holds)
  -> component scores -> composite -> consistency flags -> readiness.
approve_engagement() approves only on the strength of its own assess().
approved_assessment() is what the report builders use: it re-verifies the approval
(configuration hashes, snapshot, audit-trail chain) and re-assesses the data.
"""
from __future__ import annotations
import datetime as _dt
import hashlib
import math
import os
import re
from typing import Any, Dict, List, Optional

from .inputs import validate, zero_confirmations
from .ratios import compute_metrics
from .scoring import parameter_index, propose_computed, component_scores
from .composite import composite_rating
from .checks import run_checks
from .validation import validate_relationships
from .readiness import readiness
from .regulatory import parse_date
from . import session_store as ss
from . import ai_assist

VALID_STATUS = {"pending", "proposed", "accepted", "overridden", "entered", "stress"}
VALID_PROPOSED_BY = {"none", "computed", "ai"}

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FW_PATH = os.path.join(os.path.dirname(HERE), "config", "framework_camelsc_ucb_2005.json")
DEFAULT_REG_PATH = os.path.join(os.path.dirname(HERE), "config", "regulatory_tables.json")

def file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))

# ------------------------------------------------------------------ engagement identity
_FY_RE = re.compile(r"^\s*(?:F\.?Y\.?\s*)?(20\d{2})\s*[-/\u2013]\s*(?:(20)?(\d{2}))\s*$", re.I)

def normalise_fy(fy: str) -> Optional[str]:
    """'2025-26', 'FY 2025-26', '2025-2026', '2025/26' -> '2025-26'; anything else (including '2025-27') -> None."""
    m = _FY_RE.match(str(fy or ""))
    if not m:
        return None
    a = int(m.group(1)); b = int(m.group(3))
    if b != (a + 1) % 100:
        return None
    return f"{a}-{b:02d}"

def fy_bounds(fy: str):
    """(first day, last day) of the Indian financial year, or None."""
    n = normalise_fy(fy)
    if not n:
        return None
    a = int(n[:4]); return _dt.date(a, 4, 1), _dt.date(a + 1, 3, 31)

def validate_identity(bank: dict) -> List[str]:
    """Bank name, financial-year format and balance-sheet date consistent with the year."""
    errs: List[str] = []
    bank = bank if isinstance(bank, dict) else {}
    if not str(bank.get("name") or "").strip():
        errs.append("bank name missing")
    fy = str(bank.get("fy") or ""); n = normalise_fy(fy)
    if not n:
        errs.append(f"financial year '{fy}' is not in the form YYYY-YY (e.g. 2025-26)")
    d = parse_date(str(bank.get("as_on") or ""))
    if d is None:
        errs.append("balance-sheet date missing or not dd-mm-yyyy")
    elif n:
        lo, hi = fy_bounds(n)
        if not (lo <= d <= hi):
            errs.append(f"balance-sheet date {bank.get('as_on')} does not fall within FY {n} ({lo:%d-%m-%Y} to {hi:%d-%m-%Y})")
    return errs

# ------------------------------------------------------------------ structure validation
def validate_session_structure(framework: dict, session: dict) -> List[str]:
    """Actionable errors about the shape and content of a session: unknown parameters, out-of-range or non-numeric marks,
    inconsistent choices, judgement marks without rationale, invalid statuses, invalid flag resolutions."""
    errs: List[str] = []
    pidx = parameter_index(framework)
    ded_ids = {d["id"] for c in framework["components"] for d in c.get("deductions", [])}
    dec = session.get("decisions")
    if not isinstance(dec, dict):
        return ["decisions must be an object"]
    for pid, d in dec.items():
        if pid in ded_ids:
            errs.append(f"{pid}: deductions are computed from the inputs and cannot be entered or imported"); continue
        if pid not in pidx:
            errs.append(f"{pid}: unknown parameter id"); continue
        if not isinstance(d, dict):
            errs.append(f"{pid}: decision must be an object"); continue
        p = pidx[pid]; mx = float(p["max"])
        fin = d.get("final")
        prop = d.get("proposed")
        if prop is not None and not _num(prop):
            errs.append(f"{pid}: proposed mark is not a finite number"); continue
        if fin is not None:
            if not _num(fin):
                errs.append(f"{pid}: final mark is not a finite number"); continue
            if not (0.0 <= float(fin) <= mx):
                errs.append(f"{pid}: final mark {fin} outside 0-{mx:g}")
            if p["kind"] == "choice":
                ci = d.get("choice_index")
                if not isinstance(ci, int) or isinstance(ci, bool) or not (0 <= ci < len(p["options"])):
                    errs.append(f"{pid}: choice parameter without a valid option index")
                elif abs(float(p["options"][ci]["marks"]) - float(fin)) > 1e-9:
                    errs.append(f"{pid}: final mark {fin} does not match option {ci} ({p['options'][ci]['marks']})")
            if p["tier"] == "judgement" and not str(d.get("rationale") or "").strip():
                errs.append(f"{pid}: judgement mark without rationale")
            if p["tier"] == "computed" and d.get("status") == "overridden" and not str(d.get("rationale") or "").strip():
                errs.append(f"{pid}: computed proposal overridden without reason")
            if d.get("proposed_by") == "ai" and d.get("proposed") is not None and abs(float(d["proposed"]) - float(fin)) > 1e-9 and not str(d.get("rationale") or "").strip():
                errs.append(f"{pid}: departure from AI proposal without reason")
        if d.get("status") not in VALID_STATUS:
            errs.append(f"{pid}: invalid status '{d.get('status')}'")
        if d.get("proposed_by", "none") not in VALID_PROPOSED_BY:
            errs.append(f"{pid}: invalid proposed_by '{d.get('proposed_by')}'")
    for key in ("ai_suggestions", "settings", "bank", "narrative"):
        if session.get(key) is not None and not isinstance(session.get(key), dict):
            errs.append(f"{key} must be an object")
    if session.get("documents") is not None and not isinstance(session.get("documents"), list):
        errs.append("documents must be a list")
    errs.extend(validate_identity(session.get("bank") or {}))
    fr = session.get("flag_resolutions", {})
    if not isinstance(fr, dict):
        errs.append("flag_resolutions must be an object")
    else:
        for k, r in fr.items():
            if not isinstance(r, dict) or r.get("status") != "explained" or not str(r.get("note") or "").strip() or not r.get("fingerprint"):
                errs.append(f"flag resolution '{k}': must be an explanation with note and fingerprint")
    if session.get("stage") not in ss.STAGES:
        errs.append(f"invalid stage '{session.get('stage')}'")
    return errs

# ------------------------------------------------------------------ AI-based decisions must be backed by a live, verified suggestion
def ai_decision_problems(framework: dict, session: dict) -> List[str]:
    """Every decision with proposed_by == 'ai' and a final mark must have a corresponding AI suggestion that is
    verified or auditor-confirmed, whose cited document is still in the registry with the same SHA-256, whose evidence
    period is the engagement year (or was explicitly confirmed by the auditor), whose proposed mark is a valid number in
    range (option-consistent for choice parameters) and equals the mark the decision records as proposed.
    Missing or stale suggestions block approval."""
    probs: List[str] = []
    pidx = parameter_index(framework)
    dec = session.get("decisions") if isinstance(session.get("decisions"), dict) else {}
    sugs = session.get("ai_suggestions") if isinstance(session.get("ai_suggestions"), dict) else {}
    docs = {d.get("id"): d for d in (session.get("documents") or []) if isinstance(d, dict)}
    fy = normalise_fy((session.get("bank") or {}).get("fy", "")) or ""
    for pid, d in dec.items():
        if not isinstance(d, dict) or d.get("proposed_by") != "ai" or d.get("final") is None or pid not in pidx:
            continue
        sg = sugs.get(pid)
        if not isinstance(sg, dict):
            probs.append(f"{pid}: AI-based mark without a corresponding AI suggestion"); continue
        if sg.get("status") not in ("verified", "confirmed"):
            probs.append(f"{pid}: AI suggestion status '{sg.get('status')}' is not verified / confirmed"); continue
        if sg.get("status") == "confirmed" and not str(sg.get("period_confirmed_by") or "").strip():
            probs.append(f"{pid}: period confirmation without the confirming auditor"); continue
        p = pidx[pid]; sp = sg.get("proposed")
        if not _num(sp) or not (0.0 <= float(sp) <= float(p["max"])):
            probs.append(f"{pid}: AI proposed mark {sp!r} is not a valid number within 0-{p['max']:g}"); continue
        if p.get("kind") == "choice":
            oi = sg.get("option_index")
            if not isinstance(oi, int) or isinstance(oi, bool) or not (0 <= oi < len(p["options"])) or abs(float(p["options"][oi]["marks"]) - float(sp)) > 1e-9:
                probs.append(f"{pid}: AI proposed mark does not match a valid option"); continue
        if not _num(d.get("proposed")) or abs(float(d["proposed"]) - float(sp)) > 1e-9:
            probs.append(f"{pid}: decision records proposed {d.get('proposed')!r} but the suggestion proposes {sp}"); continue
        v = sg.get("verification") if isinstance(sg.get("verification"), dict) else {}
        cit = sg.get("citation") if isinstance(sg.get("citation"), dict) else {}
        reg = docs.get(str(cit.get("document_id")))
        if reg is None:
            probs.append(f"{pid}: cited document '{cit.get('document_id')}' is no longer in the document registry"); continue
        if not v.get("doc_sha256") or reg.get("sha256") != v.get("doc_sha256"):
            probs.append(f"{pid}: cited document '{cit.get('document_id')}' has changed since verification (SHA-256 mismatch)"); continue
        ep = ai_assist._norm_fy(str(cit.get("evidence_period") or ""))
        vf = ai_assist._norm_fy(str(sg.get("verified_for_fy") or ""))
        if not fy or ep != fy or (vf and vf != fy):
            probs.append(f"{pid}: evidence period '{cit.get('evidence_period')}' (verified for {sg.get('verified_for_fy') or 'n/a'}) does not match the engagement year {fy or '?'}"); continue
    return probs

def _sanitised_decisions(framework: dict, decisions) -> Dict[str, dict]:
    """Well-formed decisions only (dict entries with finite numeric marks or None, known parameter ids); used so that a
    malformed working paper is assessed gracefully - the structure errors are reported, nothing crashes."""
    pidx = parameter_index(framework)
    out: Dict[str, dict] = {}
    if not isinstance(decisions, dict):
        return out
    for pid, d in decisions.items():
        if pid not in pidx or not isinstance(d, dict):
            continue
        fin, prop = d.get("final"), d.get("proposed")
        if (fin is not None and not _num(fin)) or (prop is not None and not _num(prop)):
            continue
        out[pid] = d
    return out

# ------------------------------------------------------------------ assessment
def assess(framework: dict, session: dict, fw_hash: str = "", reg_hash: str = "") -> Dict[str, Any]:
    """Independent recomputation of everything the readiness checklist depends on. Does not modify the session."""
    pidx = parameter_index(framework)
    as_on = (session.get("bank") or {}).get("as_on", "") if isinstance(session.get("bank"), dict) else ""
    structure_errors = validate_session_structure(framework, session)
    inputs = session.get("inputs") if isinstance(session.get("inputs"), dict) else {}
    metrics = compute_metrics(inputs, as_on)
    vfind = validate_relationships(inputs)
    proposals = propose_computed(framework, metrics)
    dec = _sanitised_decisions(framework, session.get("decisions"))
    ai_problems = ai_decision_problems(framework, session)
    # computed decisions must agree with a fresh proposal unless explicitly overridden with reason
    stale: List[str] = []
    for pid, prop in proposals.items():
        d = dec.get(pid) or {}
        if d.get("status") == "accepted":
            if prop["proposed"] is None or d.get("final") is None or abs(float(prop["proposed"]) - float(d["final"])) > 1e-9:
                stale.append(pid)
        elif d.get("status") == "overridden":
            if prop["proposed"] is None:
                stale.append(pid)           # inputs no longer support any proposal -> override has nothing to depart from
        elif d.get("status") == "proposed":
            pass                            # unacknowledged -> readiness item fails
        elif d.get("final") is not None:
            stale.append(pid)               # computed parameter entered by hand without proposal status
    rows = component_scores(framework, dec, metrics)
    comp = composite_rating(framework, rows)
    flags = run_checks(framework, dec, metrics, pidx)
    ai_unverified = 0
    sugs_view = session.get("ai_suggestions") if isinstance(session.get("ai_suggestions"), dict) else {}
    for pid, sg in sugs_view.items():
        if not isinstance(sg, dict):
            continue
        d = dec.get(pid) or {}
        if d.get("final") is not None and d.get("proposed_by") == "ai" and d.get("status") == "accepted" and sg.get("status") not in ("verified", "confirmed"):
            ai_unverified += 1
    sess_view = dict(session); sess_view["decisions"] = dec; sess_view["inputs"] = inputs
    for key in ("settings", "flag_resolutions", "narrative", "bank"):
        if not isinstance(sess_view.get(key), dict):
            sess_view[key] = {}
    rd = readiness(framework, sess_view, rows, comp, flags, pidx, ai_unverified, vfind)
    items = list(rd["items"])
    items.insert(0, {"key": "structure", "label": "Working-paper structure valid (identity, parameter ids, mark ranges, options, statuses, deductions)", "ok": not structure_errors,
                     "detail": f"{len(structure_errors)} error(s): " + "; ".join(structure_errors[:4]) if structure_errors else "valid"})
    items.append({"key": "computed_fresh", "label": "Accepted computed marks agree with a fresh recomputation from the inputs", "ok": not stale,
                  "detail": f"{len(stale)} stale / inconsistent computed mark(s): {', '.join(stale[:8])}" if stale else "agree"})
    items.append({"key": "ai_linkage", "label": "Every AI-based mark is backed by a verified / confirmed suggestion (same document hash, evidence period, valid proposed mark)",
                  "ok": not ai_problems, "detail": f"{len(ai_problems)} problem(s): " + "; ".join(ai_problems[:3]) if ai_problems else "linked"})
    ready = all(i["ok"] for i in items)
    return {"ready": ready, "items": items, "structure_errors": structure_errors, "stale_computed": stale, "ai_problems": ai_problems, "metrics": metrics,
            "validation": vfind, "rows": rows, "composite": comp, "flags": flags, "readiness": rd, "fw_hash": fw_hash, "reg_hash": reg_hash}

def fresh_assessment(session: dict, framework_path: str = DEFAULT_FW_PATH, regulatory_path: str = DEFAULT_REG_PATH) -> Dict[str, Any]:
    """What the report builders call: loads the framework from its file, hashes both configuration files itself, re-assesses
    and re-verifies the approval, and determines the effective mode from the validation status on disk. Nothing about
    approval or mode can be supplied by the caller."""
    from .scoring import load_framework
    from . import modes
    framework = load_framework(framework_path)
    a = approved_assessment(framework, session, file_sha256(framework_path), file_sha256(regulatory_path))
    a["framework"] = framework
    a["mode"] = modes.effective_mode(session, modes.load_validation_status())
    return a

# ------------------------------------------------------------------ approval
def approve_engagement(framework: dict, session: dict, by: str, designation: str, fw_hash: str, reg_hash: str) -> Dict[str, Any]:
    """The only way to approve. Recomputes everything; refuses unless every item is green."""
    if not isinstance(framework, dict) or "components" not in framework:
        raise ss.ApprovalBlocked("A framework definition is required to assess the engagement")
    if not fw_hash or not reg_hash:
        raise ss.ApprovalBlocked("Framework and regulatory configuration hashes are required")
    a = assess(framework, session, fw_hash, reg_hash)
    if not a["ready"]:
        failed = [i["label"] + (f" ({i['detail']})" if i.get("detail") else "") for i in a["items"] if not i["ok"]]
        raise ss.ApprovalBlocked("Readiness checklist not complete: " + "; ".join(failed))
    ss.record_approval(session, by, designation, {i["key"]: i["ok"] for i in a["items"]}, fw_hash, reg_hash,
                       result={"weighted_average": a["composite"]["weighted_average"], "rounded": a["composite"]["weighted_average_rounded"], "grade": a["composite"]["grade"]})
    return a

def approved_assessment(framework: dict, session: dict, fw_hash: str, reg_hash: str) -> Dict[str, Any]:
    """For exports. Returns the fresh assessment plus 'approved' (bool) and 'reason'. Approval counts only if the stored
    approval is valid against the CURRENT configuration hashes, the snapshot and the chain, AND the fresh assessment is
    ready AND its result equals the result recorded at approval."""
    a = assess(framework, session, fw_hash, reg_hash)
    chk = ss.approval_valid(session, fw_hash, reg_hash)
    approved, reason = chk["valid"], chk["reason"]
    if approved and not a["ready"]:
        approved, reason = False, "fresh assessment is not ready: " + "; ".join(i["label"] for i in a["items"] if not i["ok"])
    if approved:
        rec = (session.get("approval") or {}).get("result") or {}
        if rec and (rec.get("grade") != a["composite"]["grade"] or abs(float(rec.get("weighted_average", -1)) - a["composite"]["weighted_average"]) > 0.005):
            approved, reason = False, "result differs from the result recorded at approval"
    a["approved"] = approved; a["approval_reason"] = reason
    return a
