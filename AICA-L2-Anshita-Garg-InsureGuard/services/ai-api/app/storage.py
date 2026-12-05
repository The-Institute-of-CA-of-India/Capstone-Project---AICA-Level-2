"""Save an analysis to Supabase `policy_analyses`.

`policy_analyses.extracted` must map every key to
    {"value": ..., "source_clause": "<non-empty>", "page": <int >= 1>}
(checked by has_value_provenance in db/schema.sql). Extra keys are allowed, so
each entry also keeps clause_ref, provenance_check and item-specific fields.
Sub-limits use keys starting `sub_limit_`, which /policies/[id] reads.

A row needs a policy_id. It comes from the request, or from matching the
extracted policy number to policies.policy_no; otherwise nothing is saved and
the response says why.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import asdict, dataclass

from .config import Settings

log = logging.getLogger("insureguard.ai")

_client = None


def _supabase(settings: Settings):
    global _client
    if _client is None:
        from supabase import create_client

        _client = create_client(settings.supabase_url, settings.supabase_service_key)
    return _client


@dataclass
class SaveResult:
    saved: bool
    analysis_id: str | None = None
    policy_id: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return s[:60] or "item"


def _entry(item: dict, value, **extra) -> dict | None:
    clause, page = item.get("source_clause"), item.get("page")
    if not isinstance(clause, str) or not clause.strip() or not isinstance(page, int) or page < 1:
        return None
    return {
        "value": value,
        "source_clause": clause,
        "page": page,
        "clause_ref": item.get("clause_ref"),
        "provenance_check": item.get("provenance_check"),
        **extra,
    }


def to_extracted(analysis: dict) -> dict:
    """Flatten an extraction into policy_analyses.extracted (one key per item)."""
    out: dict[str, dict] = {}

    def put(key: str, entry: dict | None):
        if entry is None:
            return
        k, n = key, 2
        while k in out:
            k, n = f"{key}_{n}", n + 1
        out[k] = entry

    for key in ("policy_number", "insured", "insurer"):
        if item := analysis.get(key):
            put(key, _entry(item, item["value"]))
    if item := analysis.get("sum_insured"):
        put("sum_insured", _entry(item, item["amount_inr"] if item["amount_inr"] is not None else item["text"], text=item["text"], basis=item["basis"]))
    if item := analysis.get("period"):
        put("period", _entry(item, item["text"], start_date=item["start_date"], end_date=item["end_date"]))
    for i, item in enumerate(analysis.get("deductibles") or []):
        value = item["amount_inr"] if item["amount_inr"] is not None else item["text"]
        put("deductible" if i == 0 else f"deductible_{slug(item['applies_to'])}", _entry(item, value, applies_to=item["applies_to"], text=item["text"]))
    for item in analysis.get("sub_limits") or []:
        value = item["amount_inr"] if item["amount_inr"] is not None else item["limit_text"]
        put(f"sub_limit_{slug(item['name'])}", _entry(item, value, limit_text=item["limit_text"]))
    for group, prefix in (("exclusions", "exclusion"), ("warranties", "warranty"), ("conditions", "condition")):
        for item in analysis.get(group) or []:
            put(f"{prefix}_{slug(item['title'])}", _entry(item, item["summary"], title=item["title"]))
    if item := analysis.get("claim_notification_period"):
        put("claim_notification_period", _entry(item, item["days"] if item["days"] is not None else item["text"], text=item["text"]))
    return out


def _primary(extracted: dict) -> tuple[str, int] | None:
    """The row-level source: the sum insured clause if present, else the first item."""
    for key in ("sum_insured", "policy_number", "period"):
        if key in extracted:
            return extracted[key]["source_clause"], extracted[key]["page"]
    for entry in extracted.values():
        return entry["source_clause"], entry["page"]
    return None


def _valid_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except (ValueError, TypeError):
        return False


def save_analysis(settings: Settings, analysis: dict, policy_id: str | None) -> SaveResult:
    """Insert one policy_analyses row. Synchronous; call it in a worker thread."""
    if not settings.supabase_configured:
        return SaveResult(False, reason="Supabase is not configured (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY).")

    extracted = to_extracted(analysis)
    primary = _primary(extracted)
    if primary is None:
        return SaveResult(False, reason="Nothing was extracted with a source clause and page, so there is nothing to save.")

    try:
        db = _supabase(settings)
        if policy_id:
            if not _valid_uuid(policy_id):
                return SaveResult(False, reason="policy_id is not a valid UUID.")
            found = db.table("policies").select("id").eq("id", policy_id).limit(1).execute().data
            if not found:
                return SaveResult(False, reason="No policy has that policy_id.")
        else:
            number = (analysis.get("policy_number") or {}).get("value")
            if not number:
                return SaveResult(False, reason="No policy_id was given and no policy number was found in the document.")
            found = db.table("policies").select("id").eq("policy_no", number.strip()).limit(1).execute().data
            if not found:
                return SaveResult(False, reason=f"No policy in the register has policy number {number.strip()}; pass policy_id to save.")
            policy_id = found[0]["id"]

        row = {
            "policy_id": policy_id,
            "extracted": extracted,
            "source_clause": primary[0],
            "page": primary[1],
            "risk_rating": None,
            "verified": False,  # AI output; a person marks it verified after checking
        }
        inserted = db.table("policy_analyses").insert(row).execute().data
        return SaveResult(True, analysis_id=inserted[0]["id"] if inserted else None, policy_id=policy_id)
    except Exception as e:  # keep the analysis result even if saving fails
        log.warning("Saving the analysis failed: %s", type(e).__name__)
        return SaveResult(False, policy_id=policy_id, reason="Saving to Supabase failed. The analysis is still returned.")
