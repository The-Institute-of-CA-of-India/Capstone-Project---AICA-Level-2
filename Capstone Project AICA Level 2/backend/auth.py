"""Authentication, password hashing, and session management."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from backend import config
from backend.database import get_connection


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_iso(dt: datetime | None = None) -> str:
    return (dt or utc_now()).isoformat()


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Derive PBKDF2-HMAC-SHA256 hash and hex salt."""
    used_salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        used_salt.encode("utf-8"),
        200_000,
    )
    return dk.hex(), used_salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    """Verify password in constant time."""
    candidate_hash, _ = hash_password(password, salt=salt)
    return hmac.compare_digest(candidate_hash, stored_hash)


def create_session_token(conn: Any, user_id: str) -> tuple[str, str]:
    """Create and persist a new session token."""
    token = secrets.token_urlsafe(36)
    now = utc_now()
    expires_at = (now + timedelta(days=config.SESSION_TTL_DAYS)).isoformat()
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (token, user_id, expires_at, now.isoformat()),
    )
    return token, expires_at


def set_session_cookie(response: Response, token: str) -> None:
    """Attach HTTP-only session cookie to response."""
    response.set_cookie(
        key=config.SESSION_COOKIE_NAME,
        value=token,
        max_age=config.SESSION_TTL_DAYS * 86400,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Clear session cookie from client."""
    response.delete_cookie(key=config.SESSION_COOKIE_NAME, path="/")


def extract_token(request: Request) -> str | None:
    """Extract session token from Authorization header or HTTP-only cookie."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return request.cookies.get(config.SESSION_COOKIE_NAME)


def get_current_user(request: Request) -> dict[str, Any] | None:
    """Resolve authenticated user from request, or return None."""
    token = extract_token(request)
    if not token:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, u.created_at, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            return None
        expires_at = datetime.fromisoformat(row["expires_at"])
        if expires_at < utc_now():
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "fullName": row["full_name"],
            "role": row["role"],
            "createdAt": row["created_at"],
        }


def require_user(request: Request) -> dict[str, Any]:
    """Enforce authentication for protected routes."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user
