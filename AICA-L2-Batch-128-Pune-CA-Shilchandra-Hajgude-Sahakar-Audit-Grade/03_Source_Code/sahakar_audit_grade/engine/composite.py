"""Composite rating: weighted average of component marks and A/B/C/D grade."""
from __future__ import annotations
from typing import Dict, List, Optional

def composite_rating(framework: dict, comp_rows: List[dict], weights: Optional[Dict[str, float]] = None) -> dict:
    weights = weights or {c["code"]: c["weight"] for c in framework["components"]}
    rows = []; total = 0.0; wsum = 0.0
    for r in comp_rows:
        w = float(weights.get(r["code"], r["weight"]))
        wa = r["total"] * w
        rows.append({**r, "weight_used": w, "weighted": round(wa, 4)})
        total += wa; wsum += w
    rounded = int(round(total + 1e-9))
    grade = None; label = None
    for gb in framework["composite"]["grade_bands"]:
        if rounded >= gb["min"]:
            grade, label = gb["grade"], gb["label"]; break
    complete = all(r["complete"] for r in comp_rows)
    return {"rows": rows, "weighted_average": round(total, 2), "weighted_average_rounded": rounded, "grade": grade,
            "grade_label": label, "weights_sum": round(wsum, 4), "complete": complete,
            "pending_count": sum(len(r["pending"]) for r in comp_rows),
            "note": "Provisional - pending parameters are counted as nil marks." if not complete else "All parameters scored."}

def what_if(framework: dict, comp_rows: List[dict], code: str, new_total: float) -> dict:
    rows = [dict(r) for r in comp_rows]
    for r in rows:
        if r["code"] == code:
            r["total"] = new_total
    return composite_rating(framework, rows)
