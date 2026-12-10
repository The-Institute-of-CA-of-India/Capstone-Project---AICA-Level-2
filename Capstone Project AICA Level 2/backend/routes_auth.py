"""Authentication endpoints (/api/auth/*)."""

from copy import deepcopy
import uuid

from pydantic import ValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.auth import (
    clear_session_cookie,
    create_session_token,
    extract_token,
    get_current_user,
    hash_password,
    set_session_cookie,
    utc_iso,
    verify_password,
)
from backend.database import get_connection
from backend.schemas import LoginRequest, RegisterRequest
from backend.seed import SAMPLE_FAMILY, create_plan_with_assessees


async def register_handler(request: Request) -> JSONResponse:
    try:
        payload = RegisterRequest.model_validate(await request.json())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    email = payload.email.strip().lower()
    with get_connection() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        pw_hash, salt = hash_password(payload.password)
        now = utc_iso()
        conn.execute(
            """
            INSERT INTO users (id, email, full_name, role, password_hash, salt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, email, payload.fullName.strip(), payload.role, pw_hash, salt, now),
        )

        # Seed initial plan (preserving any unsaved guest workspace if provided)
        initial_assessees = (
            [a.model_dump() for a in payload.guestAssessees]
            if payload.guestAssessees
            else deepcopy(SAMPLE_FAMILY)
        )
        create_plan_with_assessees(
            conn=conn,
            user_id=user_id,
            title="My Family Tax Plan",
            client_code="FAM-01",
            fy=payload.guestFy or "2026-27",
            notes="Initial workspace created on signup.",
            assessees=initial_assessees,
        )

        token, _ = create_session_token(conn, user_id)

    user = {
        "id": user_id,
        "email": email,
        "fullName": payload.fullName.strip(),
        "role": payload.role,
        "createdAt": now,
    }
    resp = JSONResponse({"user": user, "token": token}, status_code=201)
    set_session_cookie(resp, token)
    return resp


async def login_handler(request: Request) -> JSONResponse:
    try:
        payload = LoginRequest.model_validate(await request.json())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    email = payload.email.strip().lower()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, email, full_name, role, password_hash, salt, created_at FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"], row["salt"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        token, _ = create_session_token(conn, row["id"])
        user = {
            "id": row["id"],
            "email": row["email"],
            "fullName": row["full_name"],
            "role": row["role"],
            "createdAt": row["created_at"],
        }

    resp = JSONResponse({"user": user, "token": token})
    set_session_cookie(resp, token)
    return resp


async def logout_handler(request: Request) -> JSONResponse:
    token = extract_token(request)
    if token:
        with get_connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    resp = JSONResponse({"ok": True})
    clear_session_cookie(resp)
    return resp


async def me_handler(request: Request) -> JSONResponse:
    user = get_current_user(request)
    return JSONResponse({"user": user})


auth_routes = [
    Route("/api/auth/register", register_handler, methods=["POST"]),
    Route("/api/auth/login", login_handler, methods=["POST"]),
    Route("/api/auth/logout", logout_handler, methods=["POST"]),
    Route("/api/auth/me", me_handler, methods=["GET"]),
]
