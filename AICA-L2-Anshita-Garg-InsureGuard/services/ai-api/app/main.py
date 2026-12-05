"""InsureGuard AI API.

    POST /analyse-policy    one PDF  -> extracted terms, each with source clause and page
    POST /compare-policies  two PDFs -> changes from old to new, rated for the insured
    POST /extract-incident  incident report email -> date of loss, location, cause, description, estimate
    GET  /health            configuration check (no secrets)
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import prompts
from .claude import get_claude, structured_call
from .config import Settings, get_settings
from .errors import ApiError
from .security import BodySizeLimit, OriginGuard
from .pdf import PdfDocument, extract_pages, read_pdf_upload
from .provenance import check_changes, check_extraction
from .extraction import group_clauses
from pydantic import BaseModel, ValidationError

from .incident import IncidentEmail, finish, prepare
from .schemas import ClauseList, Comparison, IncidentExtraction, PolicyExtraction
from .storage import SaveResult, save_analysis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("insureguard.ai")

settings = get_settings()
app = FastAPI(
    title="InsureGuard AI API",
    version="0.1.0",
    description="Extracts policy terms with source clause and page, and compares policy wordings. All data is synthetic.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    allow_credentials=False,
)
# Added last, so they run first: refuse posts from other sites, then oversized bodies.
# Two PDFs plus form fields: 2 x the upload limit + 1 MB.
app.add_middleware(BodySizeLimit, max_bytes=settings.max_upload_bytes * 2 + 1024 * 1024)
app.add_middleware(OriginGuard, allowed_origins=settings.cors_origins)


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError):
    return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    fields = sorted({".".join(str(p) for p in err["loc"] if p != "body") for err in exc.errors()})
    return JSONResponse(
        {"error": {"code": "invalid_request", "message": f"Missing or invalid form fields: {', '.join(fields)}."}},
        status_code=422,
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse({"error": {"code": "internal_error", "message": "Something went wrong. Try again."}}, status_code=500)


def claude_factory():
    """Returns a function that gives the Claude client. Called only after the
    upload is validated, so a bad file is reported even when no key is set.
    Tests override this dependency with a fake."""
    return get_claude


def app_settings() -> Settings:
    return settings


def saver():
    """Indirection so tests can replace the database write."""
    return save_analysis


# -----------------------------------------------------------------------------
# Core steps
# -----------------------------------------------------------------------------


async def load_pdf(upload: UploadFile | None, field: str, cfg: Settings) -> PdfDocument:
    data = await read_pdf_upload(upload, field, cfg.max_upload_bytes)
    return await run_in_threadpool(extract_pages, data, upload.filename, cfg.max_pages)


async def analyse_document(doc: PdfDocument, client, cfg: Settings) -> dict:
    result = await structured_call(
        client,
        cfg,
        system=prompts.EXTRACT_SYSTEM,
        user=prompts.EXTRACT_USER.format(filename=doc.filename, text=doc.as_prompt()),
        output=ClauseList,
        label=f"analyse {doc.filename}",
    )
    analysis, warnings = group_clauses(result.output.clauses)
    warnings += check_extraction(analysis, doc.pages)
    return {
        "document": doc.meta(),
        "analysis": analysis,
        "warnings": warnings,
        "model": result.model,
        "request_id": result.request_id,
        "usage": result.usage,
    }


async def maybe_save(result: dict, policy_id: str | None, save: bool, cfg: Settings, save_fn) -> dict:
    if not save:
        return SaveResult(False, reason="Saving was turned off for this request (save=false).").to_dict()
    outcome = await run_in_threadpool(save_fn, cfg, result["analysis"], policy_id or None)
    return outcome.to_dict()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# -----------------------------------------------------------------------------
# Routes
# -----------------------------------------------------------------------------


@app.get("/health")
async def health(cfg: Settings = Depends(app_settings)):
    return {
        "status": "ok",
        "model": cfg.model,
        "effort": cfg.effort,
        "anthropic_key_set": cfg.anthropic_key_present,
        "supabase_configured": cfg.supabase_configured,
        "max_upload_mb": cfg.max_upload_bytes // (1024 * 1024),
    }


@app.post("/analyse-policy")
async def analyse_policy(
    file: Annotated[UploadFile | None, File(description="Policy wording PDF, up to 10 MB")] = None,
    policy_id: Annotated[str | None, Form(description="policies.id to save against; matched by policy number if omitted")] = None,
    save: Annotated[bool, Form(description="Save to policy_analyses")] = True,
    make_client=Depends(claude_factory),
    cfg: Settings = Depends(app_settings),
    save_fn=Depends(saver),
):
    doc = await load_pdf(file, "file", cfg)
    result = await analyse_document(doc, make_client(), cfg)
    result["saved"] = await maybe_save(result, policy_id, save, cfg, save_fn)
    result["analysed_at"] = _now()
    return result


class SaveAnalysisBody(BaseModel):
    analysis: dict
    policy_id: str


@app.post("/save-analysis")
async def save_existing_analysis(
    body: SaveAnalysisBody,
    cfg: Settings = Depends(app_settings),
    save_fn=Depends(saver),
):
    """Save an analysis returned earlier (for example one that matched no policy) against a chosen policy.

    No Claude call. The analysis must have the /analyse-policy response shape.
    """
    try:
        PolicyExtraction.model_validate(body.analysis)
    except ValidationError:
        raise ApiError(422, "invalid_analysis", "analysis does not have the shape returned by /analyse-policy.")
    outcome = await run_in_threadpool(save_fn, cfg, body.analysis, body.policy_id)
    if not outcome.saved:
        raise ApiError(400 if outcome.reason and "policy" in outcome.reason.lower() else 503, "not_saved", outcome.reason or "Not saved.")
    return {"saved": outcome.to_dict()}


@app.post("/compare-policies")
async def compare_policies(
    old_file: Annotated[UploadFile | None, File(description="Current or expiring policy PDF")] = None,
    new_file: Annotated[UploadFile | None, File(description="Renewal or proposed policy PDF")] = None,
    old_policy_id: Annotated[str | None, Form()] = None,
    new_policy_id: Annotated[str | None, Form()] = None,
    save: Annotated[bool, Form(description="Save both analyses to policy_analyses")] = True,
    make_client=Depends(claude_factory),
    cfg: Settings = Depends(app_settings),
    save_fn=Depends(saver),
):
    old_doc = await load_pdf(old_file, "old_file", cfg)
    new_doc = await load_pdf(new_file, "new_file", cfg)
    if old_doc.sha256 == new_doc.sha256:
        raise ApiError(400, "same_file", "old_file and new_file are the same document.")
    client = make_client()

    old, new = await asyncio.gather(analyse_document(old_doc, client, cfg), analyse_document(new_doc, client, cfg))

    comparison = await structured_call(
        client,
        cfg,
        system=prompts.COMPARE_SYSTEM,
        user=prompts.COMPARE_USER.format(
            old_name=old_doc.filename,
            old_text=old_doc.as_prompt(),
            new_name=new_doc.filename,
            new_text=new_doc.as_prompt(),
            old_json=json.dumps(old["analysis"], ensure_ascii=False),
            new_json=json.dumps(new["analysis"], ensure_ascii=False),
        ),
        output=Comparison,
        label=f"compare {old_doc.filename} -> {new_doc.filename}",
    )
    order = {"High": 0, "Medium": 1, "Low": 2}
    changes = sorted((c.model_dump() for c in comparison.output.changes), key=lambda c: order[c["rating"]])
    warnings = check_changes(changes, old_doc.pages, new_doc.pages)

    old["saved"], new["saved"] = await asyncio.gather(
        maybe_save(old, old_policy_id, save, cfg, save_fn),
        maybe_save(new, new_policy_id, save, cfg, save_fn),
    )
    return {
        "old": old,
        "new": new,
        "changes": changes,
        "summary": {
            "total": len(changes),
            "high": sum(c["rating"] == "High" for c in changes),
            "medium": sum(c["rating"] == "Medium" for c in changes),
            "low": sum(c["rating"] == "Low" for c in changes),
            "narrower": sum(c["direction"] == "narrower" for c in changes),
            "broader": sum(c["direction"] == "broader" for c in changes),
        },
        "warnings": warnings,
        "model": comparison.model,
        "request_id": comparison.request_id,
        "usage": comparison.usage,
        "compared_at": _now(),
    }


@app.post("/extract-incident")
async def extract_incident(
    email: IncidentEmail,
    make_client=Depends(claude_factory),
    cfg: Settings = Depends(app_settings),
):
    """Read an incident report email. Nothing is saved: the caller (the n8n
    workflow) matches the policy and writes the draft claim.

    Every item is {value, source_text, page: 1, provenance_check, ...} or null
    when the email does not state it.
    """
    subject, body, sent = prepare(email)
    result = await structured_call(
        make_client(),
        cfg,
        system=prompts.INCIDENT_SYSTEM,
        user=prompts.INCIDENT_USER.format(
            sender=email.sender or "(not given)",
            sent=sent.strftime("%A %d %B %Y, %H:%M IST") if sent else "(not given)",
            subject=subject or "(no subject)",
            body=body or "(no body)",
        ),
        output=IncidentExtraction,
        label="extract incident",
    )
    incident, missing, warnings = finish(result.output, subject, body, sent)
    return {
        **incident,
        "missing": missing,
        "warnings": warnings,
        "email": {
            "subject": subject,
            "sender": email.sender,
            "sent_at": sent.isoformat(timespec="minutes") if sent else None,
            "message_id": email.message_id,
        },
        "model": result.model,
        "request_id": result.request_id,
        "usage": result.usage,
        "extracted_at": _now(),
    }
