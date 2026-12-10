"""Family tax plan CRUD, snapshots, optimization, and import/export routes (/api/plans/*)."""

from copy import deepcopy
import json
from typing import Any
import uuid

from pydantic import ValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from backend.auth import require_user, utc_iso
from backend.database import get_connection
from backend.routes_tax import build_comparison_csv
from backend.schemas import (
    AssesseePayload,
    PlanCreateRequest,
    PlanImportRequest,
    PlanUpdateRequest,
    SnapshotCreateRequest,
)
from backend.seed import BLANK_FAMILY, SAMPLE_FAMILY, create_plan_with_assessees, save_plan_assessees
from backend.tax_engine import FINANCIAL_YEARS, calculate_family_summary


def _load_plan_for_user(conn: Any, plan_id: str, user_id: str) -> dict[str, Any]:
    plan_row = conn.execute(
        "SELECT * FROM family_plans WHERE id = ? AND user_id = ?",
        (plan_id, user_id),
    ).fetchone()
    if not plan_row:
        raise HTTPException(status_code=404, detail="Family tax plan not found.")

    assessee_rows = conn.execute(
        "SELECT data_json FROM assessees WHERE plan_id = ? ORDER BY sort_order ASC",
        (plan_id,),
    ).fetchall()
    assessees = [json.loads(r["data_json"]) for r in assessee_rows]
    summary = calculate_family_summary(assessees, plan_row["fy"])

    return {
        "id": plan_row["id"],
        "title": plan_row["title"],
        "clientCode": plan_row["client_code"],
        "fy": plan_row["fy"],
        "ay": plan_row["ay"],
        "notes": plan_row["notes"],
        "createdAt": plan_row["created_at"],
        "updatedAt": plan_row["updated_at"],
        "assessees": assessees,
        "summary": summary,
    }


async def list_plans_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT p.*, COUNT(a.id) AS member_count
            FROM family_plans p
            LEFT JOIN assessees a ON a.plan_id = p.id
            WHERE p.user_id = ?
            GROUP BY p.id
            ORDER BY p.updated_at DESC
            """,
            (user["id"],),
        ).fetchall()

        plans = []
        for row in rows:
            assessee_rows = conn.execute(
                "SELECT data_json FROM assessees WHERE plan_id = ? ORDER BY sort_order ASC",
                (row["id"],),
            ).fetchall()
            assessees = [json.loads(r["data_json"]) for r in assessee_rows]
            summary = calculate_family_summary(assessees, row["fy"])
            plans.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "clientCode": row["client_code"],
                    "fy": row["fy"],
                    "ay": row["ay"],
                    "notes": row["notes"],
                    "memberCount": row["member_count"],
                    "optimalTax": summary["totalFamilyTaxOptimal"],
                    "potentialSavings": summary["potentialSavings"],
                    "createdAt": row["created_at"],
                    "updatedAt": row["updated_at"],
                }
            )
    return JSONResponse({"plans": plans})


async def create_plan_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    try:
        payload = PlanCreateRequest.model_validate(await request.json())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    if payload.template == "custom" and payload.assessees:
        assessees = [a.model_dump() for a in payload.assessees]
    elif payload.template == "blank":
        assessees = deepcopy(BLANK_FAMILY)
    else:
        assessees = deepcopy(SAMPLE_FAMILY)

    with get_connection() as conn:
        plan_id = create_plan_with_assessees(
            conn=conn,
            user_id=user["id"],
            title=payload.title.strip(),
            client_code=payload.clientCode.strip(),
            fy=payload.fy,
            notes=payload.notes.strip(),
            assessees=assessees,
        )
        plan = _load_plan_for_user(conn, plan_id, user["id"])
    return JSONResponse({"plan": plan}, status_code=201)


async def get_plan_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    with get_connection() as conn:
        plan = _load_plan_for_user(conn, plan_id, user["id"])
    return JSONResponse({"plan": plan})


async def update_plan_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    try:
        payload = PlanUpdateRequest.model_validate(await request.json())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM family_plans WHERE id = ? AND user_id = ?",
            (plan_id, user["id"]),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Family tax plan not found.")

        new_title = payload.title.strip() if payload.title is not None else existing["title"]
        new_code = payload.clientCode.strip() if payload.clientCode is not None else existing["client_code"]
        new_fy = payload.fy if payload.fy in FINANCIAL_YEARS else existing["fy"]
        new_ay = FINANCIAL_YEARS[new_fy]["ay"]
        new_notes = payload.notes.strip() if payload.notes is not None else existing["notes"]
        now = utc_iso()

        conn.execute(
            """
            UPDATE family_plans
            SET title = ?, client_code = ?, fy = ?, ay = ?, notes = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (new_title, new_code, new_fy, new_ay, new_notes, now, plan_id, user["id"]),
        )

        if payload.assessees is not None:
            save_plan_assessees(conn, plan_id, [a.model_dump() for a in payload.assessees])

        plan = _load_plan_for_user(conn, plan_id, user["id"])
    return JSONResponse({"plan": plan})


async def delete_plan_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    with get_connection() as conn:
        res = conn.execute(
            "DELETE FROM family_plans WHERE id = ? AND user_id = ?",
            (plan_id, user["id"]),
        )
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Family tax plan not found.")
    return JSONResponse({"ok": True})


async def optimize_plan_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    with get_connection() as conn:
        plan = _load_plan_for_user(conn, plan_id, user["id"])
        optimized = [{**a, "selectedRegime": "auto"} for a in plan["assessees"]]
        save_plan_assessees(conn, plan_id, optimized)
        conn.execute(
            "UPDATE family_plans SET updated_at = ? WHERE id = ?",
            (utc_iso(), plan_id),
        )
        updated_plan = _load_plan_for_user(conn, plan_id, user["id"])
    return JSONResponse({"plan": updated_plan})


async def list_snapshots_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    with get_connection() as conn:
        _load_plan_for_user(conn, plan_id, user["id"])
        rows = conn.execute(
            """
            SELECT id, plan_id, label, fy, ay, summary_json, created_at
            FROM plan_snapshots
            WHERE plan_id = ?
            ORDER BY created_at DESC
            """,
            (plan_id,),
        ).fetchall()
        snapshots = []
        for r in rows:
            summary = json.loads(r["summary_json"])
            snapshots.append(
                {
                    "id": r["id"],
                    "planId": r["plan_id"],
                    "label": r["label"],
                    "fy": r["fy"],
                    "ay": r["ay"],
                    "memberCount": summary.get("memberCount", 0),
                    "optimalTax": summary.get("totalFamilyTaxOptimal", 0),
                    "potentialSavings": summary.get("potentialSavings", 0),
                    "createdAt": r["created_at"],
                }
            )
    return JSONResponse({"snapshots": snapshots})


async def create_snapshot_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    try:
        payload = SnapshotCreateRequest.model_validate(await request.json())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    with get_connection() as conn:
        plan = _load_plan_for_user(conn, plan_id, user["id"])
        snap_id = f"snap_{uuid.uuid4().hex[:10]}"
        now = utc_iso()
        conn.execute(
            """
            INSERT INTO plan_snapshots (id, plan_id, label, fy, ay, assessees_json, summary_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snap_id,
                plan_id,
                payload.label.strip(),
                plan["fy"],
                plan["ay"],
                json.dumps(plan["assessees"]),
                json.dumps(plan["summary"]),
                now,
            ),
        )
    return JSONResponse(
        {
            "snapshot": {
                "id": snap_id,
                "planId": plan_id,
                "label": payload.label.strip(),
                "fy": plan["fy"],
                "ay": plan["ay"],
                "memberCount": plan["summary"]["memberCount"],
                "optimalTax": plan["summary"]["totalFamilyTaxOptimal"],
                "potentialSavings": plan["summary"]["potentialSavings"],
                "createdAt": now,
            }
        },
        status_code=201,
    )


async def restore_snapshot_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    snap_id = request.path_params["snapshot_id"]
    with get_connection() as conn:
        _load_plan_for_user(conn, plan_id, user["id"])
        snap = conn.execute(
            "SELECT * FROM plan_snapshots WHERE id = ? AND plan_id = ?",
            (snap_id, plan_id),
        ).fetchone()
        if not snap:
            raise HTTPException(status_code=404, detail="Snapshot not found.")

        assessees = json.loads(snap["assessees_json"])
        save_plan_assessees(conn, plan_id, assessees)
        conn.execute(
            "UPDATE family_plans SET fy = ?, ay = ?, updated_at = ? WHERE id = ?",
            (snap["fy"], snap["ay"], utc_iso(), plan_id),
        )
        restored = _load_plan_for_user(conn, plan_id, user["id"])
    return JSONResponse({"plan": restored})


async def export_plan_csv_handler(request: Request) -> Response:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    with get_connection() as conn:
        plan = _load_plan_for_user(conn, plan_id, user["id"])
    csv_text = build_comparison_csv(plan["title"], plan["fy"], plan["summary"])
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in plan["title"]).strip("_") or "tax_plan"
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_AY_{plan["ay"]}.csv"'},
    )


async def export_plan_json_handler(request: Request) -> Response:
    user = require_user(request)
    plan_id = request.path_params["plan_id"]
    with get_connection() as conn:
        plan = _load_plan_for_user(conn, plan_id, user["id"])
    payload = {
        "title": plan["title"],
        "clientCode": plan["clientCode"],
        "fy": plan["fy"],
        "ay": plan["ay"],
        "notes": plan["notes"],
        "assessees": plan["assessees"],
    }
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in plan["title"]).strip("_") or "tax_plan"
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_backup.json"'},
    )


async def import_plan_handler(request: Request) -> JSONResponse:
    user = require_user(request)
    try:
        payload = PlanImportRequest.model_validate(await request.json())
        validated_assessees = [AssesseePayload.model_validate(a).model_dump() for a in payload.assessees]
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    with get_connection() as conn:
        plan_id = create_plan_with_assessees(
            conn=conn,
            user_id=user["id"],
            title=payload.title.strip(),
            client_code=payload.clientCode.strip(),
            fy=payload.fy,
            notes=payload.notes.strip(),
            assessees=validated_assessees,
        )
        plan = _load_plan_for_user(conn, plan_id, user["id"])
    return JSONResponse({"plan": plan}, status_code=201)


plan_routes = [
    Route("/api/plans", list_plans_handler, methods=["GET"]),
    Route("/api/plans", create_plan_handler, methods=["POST"]),
    Route("/api/plans/import", import_plan_handler, methods=["POST"]),
    Route("/api/plans/{plan_id}", get_plan_handler, methods=["GET"]),
    Route("/api/plans/{plan_id}", update_plan_handler, methods=["PUT"]),
    Route("/api/plans/{plan_id}", delete_plan_handler, methods=["DELETE"]),
    Route("/api/plans/{plan_id}/optimize", optimize_plan_handler, methods=["POST"]),
    Route("/api/plans/{plan_id}/snapshots", list_snapshots_handler, methods=["GET"]),
    Route("/api/plans/{plan_id}/snapshots", create_snapshot_handler, methods=["POST"]),
    Route("/api/plans/{plan_id}/snapshots/{snapshot_id}/restore", restore_snapshot_handler, methods=["POST"]),
    Route("/api/plans/{plan_id}/export/csv", export_plan_csv_handler, methods=["GET"]),
    Route("/api/plans/{plan_id}/export/json", export_plan_json_handler, methods=["GET"]),
]
