"""HTTP layer: routes, session checks, CSRF protection and security headers."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from urllib.parse import quote, urlsplit

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import __version__, domain
from .auth import Auth, AuthError, Throttle
from .config import Settings
from .db import Database
from .models import COLLECTIONS
from .store import Invalid, NotFound, Store, StoreError

log = logging.getLogger("caoffice")
STATIC = Path(__file__).parent / "static"
COOKIE = "caoffice_session"
CSRF_HEADER = "x-caoffice"
LOOPBACK = {"127.0.0.1", "::1"}

SECURITY_HEADERS = [
    (b"content-security-policy",
     b"default-src 'self'; script-src 'self'; "
     b"style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
     b"font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; "
     b"object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
]


class SecurityHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", [])) + SECURITY_HEADERS
                if not scope["path"].startswith("/static/"):
                    headers.append((b"cache-control", b"no-store"))
                else:
                    headers.append((b"cache-control", b"no-cache"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, with_headers)


def error(message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def check_csrf(request: Request) -> None:
    """Cross-site pages cannot set a custom header without CORS, which we never grant."""
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(403, "Missing request header")
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Cross-origin request refused")


async def read_json(request: Request):
    limit = request.app.state.settings.max_body_bytes
    if not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(415, "Send JSON")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise HTTPException(413, "Request is too large")
    try:
        return json.loads(bytes(body))
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid JSON") from None


async def read_object(request: Request) -> dict:
    data = await read_json(request)
    if not isinstance(data, dict):
        raise HTTPException(400, "Expected a JSON object")
    return data


def signed_in(handler):
    """Require a valid session; require the CSRF header on anything that writes."""

    async def wrapper(request: Request):
        user = request.app.state.auth.user_for(request.cookies.get(COOKIE))
        if not user:
            return error("Please sign in", 401)
        if request.method not in ("GET", "HEAD"):
            check_csrf(request)
        request.state.user = user
        return await handler(request)

    return wrapper


def attachment(content: str, filename: str, media_type: str) -> Response:
    ascii_name = re.sub(r"[^A-Za-z0-9 ._-]", "-", filename)
    return Response(content.encode("utf-8"), media_type=media_type, headers={
        "content-disposition":
            f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"})


# ---------- pages and auth ----------

async def index(request: Request):
    if not request.app.state.auth.user_for(request.cookies.get(COOKIE)):
        return RedirectResponse("/login", status_code=303)
    return FileResponse(STATIC / "index.html")


async def login_page(request: Request):
    return FileResponse(STATIC / "login.html")


async def health(request: Request):
    request.app.state.store.revision()  # proves the database is readable
    return JSONResponse({"status": "ok", "version": __version__})


async def auth_status(request: Request):
    auth = request.app.state.auth
    return JSONResponse({"setupRequired": not auth.has_users(),
                         "user": auth.user_for(request.cookies.get(COOKIE))})


def _credentials(data: dict) -> tuple[str, str]:
    username, password = data.get("username"), data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        raise HTTPException(400, "Username and password are required")
    return username.strip(), password


async def _start_session(request: Request, username: str, password: str):
    state = request.app.state
    token = await run_in_threadpool(state.auth.login, username, password)
    if token is None:
        return None
    response = JSONResponse({"user": username})
    response.set_cookie(COOKIE, token, max_age=state.auth.session_seconds, httponly=True,
                        samesite="strict", secure=state.settings.cookie_secure, path="/")
    return response


async def setup(request: Request):
    """Create the first account. Only from the machine the server runs on."""
    check_csrf(request)
    host = request.client.host if request.client else ""
    if host not in request.app.state.setup_hosts:
        return error("Create the first account on the server computer", 403)
    username, password = _credentials(await read_object(request))
    try:
        await run_in_threadpool(request.app.state.auth.create_user, username, password,
                                only_if_first=True)
    except AuthError as exc:
        return error(str(exc), 400)
    log.info("first account created: %s", username)
    return await _start_session(request, username, password)


async def login(request: Request):
    check_csrf(request)
    username, password = _credentials(await read_object(request))
    throttle: Throttle = request.app.state.throttle
    address = request.client.host if request.client else "?"
    key = f"{address}|{username.lower()[:64]}"
    if throttle.blocked(key):
        return error("Too many attempts. Try again in 15 minutes", 429)
    response = await _start_session(request, username, password)
    if response is None:
        throttle.fail(key)
        log.warning("failed sign-in from %s", address)
        return error("Wrong username or password", 401)
    throttle.clear(key)
    return response


async def logout(request: Request):
    check_csrf(request)
    request.app.state.auth.logout(request.cookies.get(COOKIE))
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE, path="/")
    return response


# ---------- data ----------

@signed_in
async def get_state(request: Request):
    return JSONResponse({**request.app.state.store.state(), "user": request.state.user})


@signed_in
async def get_revision(request: Request):
    return JSONResponse({"revision": request.app.state.store.revision()})


@signed_in
async def record(request: Request):
    store: Store = request.app.state.store
    collection, record_id = request.path_params["collection"], request.path_params["record_id"]
    if collection not in COLLECTIONS:
        raise NotFound("Unknown collection")
    if request.method == "GET":
        return JSONResponse(store.get(collection, record_id))
    if request.method == "DELETE":
        store.delete(collection, record_id, request.state.user)
        return JSONResponse({"ok": True})
    data = await read_object(request)
    return JSONResponse(store.save(collection, record_id, data, request.state.user))


@signed_in
async def firm(request: Request):
    data = await read_object(request)
    return JSONResponse(request.app.state.store.save_firm(data, request.state.user))


@signed_in
async def plan(request: Request):
    month = (await read_object(request)).get("month")
    if not isinstance(month, str) or not re.fullmatch(r"(19|20|21)\d\d-(0[1-9]|1[0-2])", month):
        raise Invalid("Month must be YYYY-MM")
    return JSONResponse({"created": request.app.state.store.plan(month, request.state.user)})


@signed_in
async def sample(request: Request):
    store: Store = request.app.state.store
    if request.method == "DELETE":
        return JSONResponse({"removed": store.remove_sample(request.state.user)})
    today = request.app.state.settings.today()
    return JSONResponse({"added": store.add_sample(today, request.state.user)})


@signed_in
async def restore(request: Request):
    data = await read_json(request)
    result = await run_in_threadpool(request.app.state.store.restore, data, request.state.user)
    return JSONResponse(result)


@signed_in
async def backup(request: Request):
    state = request.app.state.store.state()
    state.pop("revision")
    today = request.app.state.settings.today().isoformat()
    payload = {"app": "ca-office", "v": 1, "at": today, **state}
    return attachment(json.dumps(payload, indent=1, ensure_ascii=False),
                      f"ca-office-backup-{today}.json", "application/json")


@signed_in
async def export_csv(request: Request):
    collection = request.path_params["collection"]
    if collection not in COLLECTIONS:
        raise NotFound("Unknown collection")
    today = request.app.state.settings.today()
    text = domain.to_csv(collection, request.app.state.store.state(), today)
    return attachment(text, f"{collection}-{today.isoformat()}.csv", "text/csv; charset=utf-8")


@signed_in
async def invoice_download(request: Request):
    store: Store = request.app.state.store
    invoice = store.get("invoices", request.path_params["record_id"])
    state = store.state()
    client = next((c for c in state["clients"] if c["id"] == invoice["client"]), None)
    name = "Invoice " + re.sub(r"[^A-Za-z0-9_-]+", "-", invoice["no"]) + ".html"
    return attachment(domain.invoice_page(invoice, client, state["firm"]), name,
                      "text/html; charset=utf-8")


# ---------- application ----------

async def on_store_error(request: Request, exc: StoreError):
    return error(str(exc), exc.status)


async def on_http_error(request: Request, exc: HTTPException):
    return error(exc.detail, exc.status_code)


async def on_unexpected_error(request: Request, exc: Exception):
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return error("Something went wrong on the server", 500)


def create_app(settings: Settings | None = None) -> Starlette:
    settings = settings or Settings.from_env()
    database = Database(settings.db_path)
    database.init()
    routes = [
        Route("/", index),
        Route("/login", login_page),
        Route("/healthz", health),
        Route("/api/auth/status", auth_status),
        Route("/api/auth/setup", setup, methods=["POST"]),
        Route("/api/auth/login", login, methods=["POST"]),
        Route("/api/auth/logout", logout, methods=["POST"]),
        Route("/api/state", get_state),
        Route("/api/revision", get_revision),
        Route("/api/firm", firm, methods=["PUT"]),
        Route("/api/plan", plan, methods=["POST"]),
        Route("/api/sample", sample, methods=["POST", "DELETE"]),
        Route("/api/restore", restore, methods=["POST"]),
        Route("/api/backup", backup),
        Route("/api/export/{collection}.csv", export_csv),
        Route("/api/invoices/{record_id}/download", invoice_download),
        Route("/api/records/{collection}/{record_id}", record, methods=["GET", "PUT", "DELETE"]),
        Mount("/static", StaticFiles(directory=STATIC), name="static"),
    ]
    app = Starlette(
        routes=routes,
        middleware=[Middleware(SecurityHeaders),
                    Middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts),
                               www_redirect=False)],
        exception_handlers={StoreError: on_store_error, HTTPException: on_http_error,
                            Exception: on_unexpected_error},
    )
    app.state.settings = settings
    app.state.database = database
    app.state.store = Store(database)
    app.state.auth = Auth(database, settings.session_hours)
    app.state.throttle = Throttle()
    app.state.setup_hosts = set(LOOPBACK)
    return app
