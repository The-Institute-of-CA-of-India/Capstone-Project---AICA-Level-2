"""Group Claude's flat clause list into the response shape (PolicyExtraction)."""

from __future__ import annotations

from .schemas import ExtractedClause, PolicyExtraction

SINGLE = ("policy_number", "insured", "insurer", "sum_insured", "period", "claim_notification_period")


def _src(c: ExtractedClause) -> dict:
    return {"source_clause": c.source_clause, "page": c.page, "clause_ref": c.clause_ref.strip() or None}


def _shape(c: ExtractedClause) -> dict:
    base = _src(c)
    match c.category:
        case "policy_number" | "insured" | "insurer":
            return {**base, "value": c.text}
        case "sum_insured":
            return {**base, "amount_inr": c.amount_inr, "text": c.text, "basis": c.detail}
        case "period":
            return {**base, "start_date": c.start_date, "end_date": c.end_date, "text": c.text}
        case "claim_notification_period":
            return {**base, "days": c.days, "text": c.text}
        case "deductible":
            return {**base, "applies_to": c.name, "amount_inr": c.amount_inr, "text": c.text}
        case "sub_limit":
            return {**base, "name": c.name, "amount_inr": c.amount_inr, "limit_text": c.text}
        case _:  # exclusion, warranty, condition
            return {**base, "title": c.name, "summary": c.text}


def group_clauses(clauses: list[ExtractedClause]) -> tuple[dict, list[str]]:
    """Return (analysis dict in PolicyExtraction shape, warnings)."""
    out: dict = {k: None for k in SINGLE}
    out.update(deductibles=[], sub_limits=[], exclusions=[], warranties=[], conditions=[])
    lists = {"deductible": "deductibles", "sub_limit": "sub_limits", "exclusion": "exclusions", "warranty": "warranties", "condition": "conditions"}
    warnings: list[str] = []
    for c in clauses:
        if c.category in SINGLE:
            if out[c.category] is None:
                out[c.category] = _shape(c)
            else:
                warnings.append(f"{c.category}: more than one was returned; kept the first (page {out[c.category]['page']}).")
        else:
            out[lists[c.category]].append(_shape(c))
    # Validates the grouped result against the documented response schema.
    return PolicyExtraction.model_validate(out).model_dump(), warnings
