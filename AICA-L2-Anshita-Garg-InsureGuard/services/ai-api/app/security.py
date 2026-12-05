"""Request guards for the AI API (plain ASGI middleware, so they run before any parsing).

BodySizeLimit
    Rejects a request whose body is larger than the limit with 413, before the
    multipart parser writes it to a temporary file. Checks Content-Length up
    front and also counts the bytes of a chunked upload as they arrive.

OriginGuard
    CORS only decides whether a browser may *read* a response; it does not
    stop a page on another site from *sending* a form POST (a multipart upload
    is such a "simple" request). This guard rejects any POST that carries an
    Origin header not in the allowed list, with 403. Requests without an
    Origin header (curl, n8n, server-to-server) are allowed, as are the
    allowed browser origins (the web app).
"""

from __future__ import annotations

import json
import re
from typing import Any, Awaitable, Callable

Scope = dict[str, Any]
Receive = Callable[[], Awaitable[dict[str, Any]]]
Send = Callable[[dict[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

ORIGIN_RE = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d{1,5})?$")


def parse_origins(text: str) -> tuple[str, ...]:
    """Comma-separated origins from AI_API_CORS_ORIGINS. A wildcard or a value
    that is not scheme://host[:port] is refused, so a typo cannot open the API
    to every site."""
    origins = tuple(o.strip().rstrip("/") for o in text.split(",") if o.strip())
    bad = [o for o in origins if not ORIGIN_RE.match(o)]
    if bad:
        raise ValueError(
            f"AI_API_CORS_ORIGINS must list origins like http://localhost:3000 (no '*', paths or spaces); invalid: {', '.join(bad)}"
        )
    return origins


async def _reject(send: Send, status: int, code: str, message: str) -> None:
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})




class BodySizeLimit:
    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        length = headers.get(b"content-length")
        if length is not None:
            try:
                too_big = int(length) > self.max_bytes
            except ValueError:
                await _reject(send, 400, "invalid_request", "Invalid Content-Length header.")
                return
            if too_big:
                await _reject(send, 413, "request_too_large", f"The request is larger than {self.max_bytes // (1024 * 1024)} MB.")
                return

        # No (or a false) Content-Length: count the bytes as they arrive. Past the
        # limit, answer 413 ourselves, tell the app the client went away, and drop
        # anything the app still tries to send (frameworks catch exceptions raised
        # while reading the body, so raising would not stop them).
        seen = 0
        started = False
        rejected = False

        async def counted_receive() -> dict[str, Any]:
            nonlocal seen, rejected
            if rejected:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.max_bytes:
                    rejected = True
                    if not started:
                        await _reject(send, 413, "request_too_large", f"The request is larger than {self.max_bytes // (1024 * 1024)} MB.")
                    return {"type": "http.disconnect"}
            return message

        async def tracked_send(message: dict[str, Any]) -> None:
            nonlocal started
            if rejected:
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        await self.app(scope, counted_receive, tracked_send)


class OriginGuard:
    def __init__(self, app: ASGIApp, allowed_origins: tuple[str, ...]):
        self.app = app
        self.allowed = {o.lower() for o in allowed_origins}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("method") not in ("GET", "HEAD", "OPTIONS"):
            origin = dict(scope.get("headers") or []).get(b"origin")
            if origin is not None and origin.decode("latin-1").rstrip("/").lower() not in self.allowed:
                await _reject(send, 403, "origin_not_allowed", "Requests from this site are not allowed.")
                return
        await self.app(scope, receive, send)
