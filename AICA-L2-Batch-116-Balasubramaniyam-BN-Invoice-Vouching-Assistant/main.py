"""Invoice Vouching Assistant - FastAPI entry point.

Run with:  uvicorn main:app --reload
"""
import mimetypes
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables (e.g. ANTHROPIC_API_KEY) from .env before other imports use them.
load_dotenv()

from fastapi import FastAPI, File, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import db  # noqa: E402
from checks import FLAGGED, check_results, invoice_status, run_checks  # noqa: E402
from export import build_workbook  # noqa: E402
from extractor import (  # noqa: E402
    ApiBusyError,
    ApiConfigError,
    api_status,
    extract_invoice,
    generate_remark,
)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Invoice Vouching Assistant", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "anthropic_key_loaded": bool(os.getenv("ANTHROPIC_API_KEY")),
    }


# --------------------------------------------------------------------------- #
# Upload
# --------------------------------------------------------------------------- #
def _media_type(upload: UploadFile) -> str:
    """Use the browser's content type, or guess from the extension if it is generic."""
    ct = (upload.content_type or "").split(";")[0].strip().lower()
    if ct and ct != "application/octet-stream":
        return ct
    guessed, _ = mimetypes.guess_type(upload.filename or "")
    return guessed or ct or "application/octet-stream"


def _check_and_remark(row_id: int, fields: dict) -> dict:
    """Run the vouching checks, store the flags, and for flagged invoices get a remark.

    The duplicate check compares against every invoice saved before this one,
    including earlier files in the same upload. A failed remark call is recorded but
    does not fail the invoice.
    """
    flags = [f.to_dict() for f in run_checks(fields, db.earlier_invoices(row_id))]
    db.save_flags(row_id, flags)
    out = {"flags": flags, "audit_remark": None}
    if flags:
        try:
            out["audit_remark"] = generate_remark(fields, flags)
            db.save_remark(row_id, remark=out["audit_remark"])
        except Exception as exc:
            out["remark_error"] = f"{type(exc).__name__}: {exc}"
            db.save_remark(row_id, error=out["remark_error"])
    return out


@app.get("/api-status")
def get_api_status() -> dict:
    """Whether the Claude API key is present and accepted (shown as a banner in the UI)."""
    return api_status()


@app.post("/upload", response_model=None)
def upload(files: list[UploadFile] = File(...)) -> dict | JSONResponse:
    """Extract each uploaded invoice and store the result.

    - A problem with a file (unreadable, unsupported type) is recorded in the
      database as an error row, and the remaining files are still processed.
    - If the Claude API stays rate-limited or overloaded after the retries, that file
      is not recorded (nothing is wrong with it) and is reported as "not_processed",
      so it can simply be uploaded again.
    - If the API key is missing or invalid, processing stops with HTTP 503, since
      every remaining file would fail the same way.

    Defined as a sync endpoint so the blocking Claude API calls run in FastAPI's
    threadpool.
    """
    results = []
    for upload_file in files:
        name = upload_file.filename or "unnamed"
        media_type = _media_type(upload_file)
        try:
            fields = extract_invoice(upload_file.file.read(), media_type)
        except ApiConfigError as exc:
            return JSONResponse(status_code=503, content={
                "error": "api_config", "kind": exc.kind, "message": str(exc),
                "results": results})
        except ApiBusyError as exc:
            results.append({"id": None, "filename": name, "status": "not_processed",
                            "error": str(exc)})
            continue
        except Exception as exc:  # record any failure and move on to the next file
            error = f"{type(exc).__name__}: {exc}"
            row_id = db.save_result(name, media_type, error=error)
            results.append({"id": row_id, "filename": name, "status": "error",
                            "error": error})
            continue
        row_id = db.save_result(name, media_type, fields=fields)
        result = {"id": row_id, "filename": name, "status": "extracted", "data": fields}
        result.update(_check_and_remark(row_id, fields))
        results.append(result)

    count = {s: sum(r["status"] == s for r in results)
             for s in ("extracted", "error", "not_processed")}
    return {"processed": len(results), "extracted": count["extracted"],
            "failed": count["error"], "not_processed": count["not_processed"],
            "results": results}


# --------------------------------------------------------------------------- #
# Read, export, reset
# --------------------------------------------------------------------------- #
def _invoice_view(row: dict) -> dict:
    """Add the overall status and per-check results to a stored invoice row."""
    if row["status"] == "error":
        # Extraction failed, so no checks ran; it needs the auditor's attention.
        status, detail = FLAGGED, "extraction_error"
        checks = [dict(c, result="Not run", messages=[]) for c in check_results([])]
    else:
        status, detail = invoice_status(row["flags"]), "checked"
        checks = check_results(row["flags"])
    return dict(row, status=status, status_detail=detail, checks=checks,
                extraction_error=row.get("error"))


def _all_invoices() -> list[dict]:
    return [_invoice_view(r) for r in db.list_invoices()]


@app.get("/invoices")
def invoices() -> dict:
    items = _all_invoices()
    counts = {s: sum(i["status"] == s for i in items) for s in ("Passed", "Review", "Flagged")}
    value = sum(i.get("total") or 0 for i in items if i["status_detail"] == "checked")
    return {"summary": {"total": len(items), **counts, "total_value": round(value, 2)},
            "invoices": items}


@app.get("/export")
def export() -> Response:
    content = build_workbook(_all_invoices())
    filename = f"vouching_sheet_{datetime.now():%Y%m%d_%H%M}.xlsx"
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/reset")
def reset() -> dict:
    db.reset()
    return {"status": "ok"}
