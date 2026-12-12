"""
Band selection, interpolation and score resolution.

Decisions dict (one entry per parameter id):
{
  "proposed": float | None,        # tool / AI proposal
  "proposed_band": str,            # band label proposed
  "proposed_by": "computed" | "ai" | "none",
  "final": float | None,           # auditor's final mark (None = not yet decided)
  "choice_index": int | None,      # for kind == "choice"
  "rationale": str,                # mandatory for judgement; recommended for overrides
  "evidence_ref": str,             # document / page / ledger reference
  "status": "pending" | "accepted" | "overridden" | "entered",
  "updated_at": iso timestamp
}
"""
from __future__ import annotations
import datetime as _dt
import json
import math
from typing import Dict, Optional, Tuple, Any, List

from .ratios import Metric

def load_framework(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def iter_parameters(framework: dict):
    for comp in framework["components"]:
        for grp in comp["groups"]:
            for p in grp["parameters"]:
                yield comp, grp, p

def parameter_index(framework: dict) -> Dict[str, dict]:
    return {p["id"]: p for _, _, p in iter_parameters(framework)}

# ------------------------------------------------------------------ bounds
def _resolve_bound(expr, metrics: Dict[str, Metric]) -> Optional[float]:
    """Bounds may be numbers, None, or small expressions on 'mrl' (e.g. 'mrl+3', 'mrl*0.75')."""
    if expr is None:
        return None
    if isinstance(expr, (int, float)):
        return float(expr)
    s = str(expr).strip().lower()
    mrl = (metrics.get("mrl_pct").value if metrics.get("mrl_pct") else None) or 9.0
    if s == "mrl":
        return mrl
    for op in ("+", "-", "*", "/"):
        if s.startswith("mrl" + op):
            k = float(s[4:])
            return {"+": mrl + k, "-": mrl - k, "*": mrl * k, "/": mrl / k}[op]
    return float(s)

def _in_band(value: float, lo: Optional[float], hi: Optional[float], min_incl: bool = False, max_incl: bool = True) -> bool:
    """Boundary rule per band: default 'Above lo and upto hi' (lo exclusive, hi inclusive); each band may override."""
    if lo is not None and (value < lo or (value == lo and not min_incl)):
        return False
    if hi is not None and (value > hi or (value == hi and not max_incl)):
        return False
    return True

def pick_band(param: dict, value: Optional[float], metrics: Dict[str, Metric]) -> Tuple[Optional[dict], Optional[float], str]:
    """Return (band, marks, explanation). Range marks are interpolated linearly inside the band."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None, None, "Metric could not be computed - inputs missing."
    bands = param.get("bands", [])
    better = param.get("better", "higher")
    for b in bands:
        lo, hi = _resolve_bound(b.get("min"), metrics), _resolve_bound(b.get("max"), metrics)
        v = float("inf") if value == float("inf") else float(value)
        if _in_band(v, lo, hi, b.get("min_incl", False), b.get("max_incl", True)):
            m_lo, m_hi = b["marks"]
            if m_lo == m_hi or lo is None or hi is None or v == float("inf"):
                # fixed-mark band, or an open-ended band (no interpolation possible -> better end of the range)
                marks = float(m_lo) if m_lo == m_hi else float(max(m_lo, m_hi))
                expl = f"{param.get('metric_label', param['title'])} = {_fmt(value)} -> band '{b['label']}' -> {marks:g} marks"
                return b, round(marks, 2), expl
            # linear interpolation inside closed band
            span = hi - lo
            pos = (v - lo) / span if span else 1.0
            pos = min(max(pos, 0.0), 1.0)
            if better == "lower":
                pos = 1.0 - pos
            lo_m, hi_m = min(m_lo, m_hi), max(m_lo, m_hi)
            marks = lo_m + pos * (hi_m - lo_m)
            expl = (f"{param.get('metric_label', param['title'])} = {_fmt(value)} -> band '{b['label']}' (marks {lo_m:g}-{hi_m:g}); "
                    f"position {pos:.0%} inside band -> {marks:.2f} marks (linear interpolation; auditor may fix any mark inside the band)")
            return b, round(marks, 2), expl
    return None, None, f"Value {_fmt(value)} did not fall in any band."

def _fmt(v) -> str:
    if v == float("inf"):
        return "infinite"
    try:
        return f"{float(v):,.2f}"
    except (TypeError, ValueError):
        return str(v)

# ------------------------------------------------------------------ proposals
def propose_computed(framework: dict, metrics: Dict[str, Metric]) -> Dict[str, dict]:
    """Tool proposals for every computed parameter."""
    out: Dict[str, dict] = {}
    for _, _, p in iter_parameters(framework):
        if p["tier"] != "computed":
            continue
        met = metrics.get(p["metric"])
        value = met.value if met else None
        band, marks, expl = pick_band(p, value, metrics)
        out[p["id"]] = {
            "metric_key": p["metric"], "metric_value": value, "metric_unit": met.unit if met else None,
            "proposed": marks, "proposed_band": band["label"] if band else None, "proposed_by": "computed",
            "explanation": expl, "formula": met.formula if met else "", "working": met.working if met else {},
        }
    return out

def new_decision() -> dict:
    return {"proposed": None, "proposed_band": None, "proposed_by": "none", "final": None, "choice_index": None,
            "rationale": "", "evidence_ref": "", "status": "pending", "updated_at": None, "adequacy_confirmed": False}

def merge_proposals(decisions: Dict[str, dict], proposals: Dict[str, dict], overwrite_final_if_accepted: bool = True) -> Dict[str, dict]:
    """Write computed proposals into decisions.
    - a new or 'proposed' decision takes the proposal as a PROVISIONAL final (status 'proposed': not yet acknowledged by the auditor);
    - an 'accepted' decision whose proposal changed reverts to 'proposed' so the auditor re-acknowledges it;
    - an override is preserved."""
    for pid, prop in proposals.items():
        d = decisions.setdefault(pid, new_decision())
        changed = d.get("proposed") != prop["proposed"]
        d.update({k: prop[k] for k in ("proposed", "proposed_band", "proposed_by")})
        d["explanation"] = prop.get("explanation", "")
        d["metric_value"] = prop.get("metric_value")
        if d["status"] in ("pending", "proposed") or (d["status"] == "accepted" and changed):
            d["final"] = prop["proposed"]
            d["status"] = "proposed" if prop["proposed"] is not None else "pending"
            d["updated_at"] = _now()
    return decisions

def accept_proposal(decisions: Dict[str, dict], param: dict, by: str = "auditor") -> Optional[dict]:
    d = decisions.get(param["id"])
    if not d or d.get("proposed") is None:
        return None
    d["final"] = float(d["proposed"]); d["status"] = "accepted"; d["decided_by"] = by; d["updated_at"] = _now()
    return d

class RationaleRequired(ValueError):
    """Raised when a judgement mark (Tier 3) or an override of a computed proposal is recorded without a rationale."""

class InvalidMark(ValueError):
    """Raised when a mark is not a finite number within [0, max] or a choice index is invalid. Marks are never clamped silently."""

def set_decision(decisions: Dict[str, dict], param: dict, final: Optional[float], rationale: str = "", evidence_ref: str = "",
                 choice_index: Optional[int] = None, by: str = "auditor") -> dict:
    d = decisions.setdefault(param["id"], new_decision())
    mx = float(param["max"])
    if final is not None:
        try:
            final = float(final)
        except (TypeError, ValueError):
            raise InvalidMark(f"{param['id']}: mark '{final}' is not a number")
        if math.isnan(final) or math.isinf(final) or final < 0 or final > mx:
            raise InvalidMark(f"{param['id']}: mark {final} is outside the permitted range 0 to {mx:g}")
        if param.get("kind") == "choice":
            if choice_index is None or not isinstance(choice_index, int) or isinstance(choice_index, bool) or not (0 <= choice_index < len(param["options"])):
                raise InvalidMark(f"{param['id']}: a valid option must be selected for a choice parameter")
            if abs(float(param["options"][choice_index]["marks"]) - final) > 1e-9:
                raise InvalidMark(f"{param['id']}: mark {final:g} does not correspond to the selected option ({param['options'][choice_index]['marks']:g})")
        rat = (rationale or d.get("rationale") or "").strip()
        if param.get("tier") == "judgement" and not rat:
            raise RationaleRequired(f"{param['id']}: a written rationale is mandatory for a judgement mark.")
        if param.get("tier") == "computed" and d.get("proposed") is not None and abs(float(d["proposed"]) - final) > 1e-9 and not rat:
            raise RationaleRequired(f"{param['id']}: a reason is mandatory when departing from the computed proposal.")
        if d.get("proposed_by") == "ai" and d.get("proposed") is not None and abs(float(d["proposed"]) - final) > 1e-9 and not rat:
            raise RationaleRequired(f"{param['id']}: a reason is mandatory when departing from an AI proposal.")
    d["final"] = final
    d["rationale"] = rationale or d.get("rationale", "")
    d["evidence_ref"] = evidence_ref or d.get("evidence_ref", "")
    d["choice_index"] = choice_index
    if final is None:
        d["status"] = "pending"
    elif d.get("proposed") is not None and abs(float(d["proposed"]) - final) < 1e-9:
        d["status"] = "accepted"
    elif d.get("proposed") is not None:
        d["status"] = "overridden"
    else:
        d["status"] = "entered"
    d["decided_by"] = by
    d["updated_at"] = _now()
    return d

def _is_num(x) -> bool:
    """A finite int/float (bool excluded)."""
    import math
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))

def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")

# ------------------------------------------------------------------ totals
def component_scores(framework: dict, decisions: Dict[str, dict], metrics: Optional[Dict[str, Metric]] = None) -> List[dict]:
    """Per-component totals with completeness and deduction handling. 'proposed' marks count provisionally and are listed separately."""
    rows = []
    for comp in framework["components"]:
        total = 0.0; max_total = 0.0; pending = []; proposed = []; n = 0
        for grp in comp["groups"]:
            for p in grp["parameters"]:
                n += 1; max_total += float(p["max"])
                d = decisions.get(p["id"]) if isinstance(decisions.get(p["id"]), dict) else {}
                fin = d.get("final")
                if not _is_num(fin):
                    pending.append(p["id"])
                else:
                    total += float(fin)
                    if d.get("status") == "proposed":
                        proposed.append(p["id"])
        deduction = 0.0; ded_notes = []
        for ded in comp.get("deductions", []):
            # Deductions are MANDATORY and COMPUTED: they follow the recomputed metric only. A decision entry keyed by a
            # deduction id (e.g. an imported {"final": false}) is never consulted - it is reported as a structure error.
            met = metrics.get(ded["metric"]) if metrics else None
            flag = met.value if met is not None else None
            if flag:
                deduction += float(ded["marks"]); ded_notes.append(ded["title"])
        rows.append({"code": comp["code"], "name": comp["name"], "weight": comp["weight"], "max": max_total,
                     "raw_total": round(total, 2), "deduction": deduction, "deduction_notes": ded_notes,
                     "total": round(max(0.0, total - deduction), 2), "parameters": n, "pending": pending, "proposed": proposed,
                     "complete": len(pending) == 0 and len(proposed) == 0})
    return rows

def tier_summary(framework: dict, decisions: Dict[str, dict]) -> Dict[str, dict]:
    out = {"computed": {"n": 0, "done": 0}, "evidence": {"n": 0, "done": 0}, "judgement": {"n": 0, "done": 0}}
    for _, _, p in iter_parameters(framework):
        t = out[p["tier"]]; t["n"] += 1
        if (decisions.get(p["id"]) or {}).get("final") is not None:
            t["done"] += 1
    return out
