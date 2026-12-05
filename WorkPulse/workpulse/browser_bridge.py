"""Local receiver for the optional WorkPulse browser extension.

Listens on 127.0.0.1 only. The extension sends the active tab's hostname
(domain only, never the full URL, page content or incognito tabs) together with
a pairing token shown in Settings → Integrations.
"""
from __future__ import annotations

import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from .classifier import normalize_domain
from .logger import get_logger

log = get_logger("bridge")


class BrowserBridge:
    def __init__(self, port: int, token: str):
        self.port = port
        self.token = token
        self._domain: Optional[str] = None
        self._domain_ts = 0.0
        self.last_seen = 0.0
        self.browser = ""
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.error = ""
        # optional callable(domain) -> {"warn": bool, "message": str}; used for the focus guard
        self.advice = None

    def current_domain(self, max_age: float = 12) -> Optional[str]:
        if self._domain and time.time() - self._domain_ts <= max_age:
            return self._domain
        return None

    @property
    def connected(self) -> bool:
        return time.time() - self.last_seen < 60

    def start(self) -> None:
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def _send(self, code: int, payload: dict) -> None:
                body = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _authorised(self) -> bool:
                token = self.headers.get("X-WorkPulse-Token", "")
                return bool(token) and hmac.compare_digest(token, bridge.token)

            def do_GET(self):
                if self.path.startswith("/v1/ping"):
                    ok = self._authorised()
                    if ok:
                        bridge.last_seen = time.time()
                    self._send(200 if ok else 401, {"app": "WorkPulse", "paired": ok})
                else:
                    self._send(404, {"error": "not found"})

            def do_POST(self):
                if not self.path.startswith("/v1/tab"):
                    return self._send(404, {"error": "not found"})
                if not self._authorised():
                    return self._send(401, {"error": "bad token"})
                try:
                    length = min(int(self.headers.get("Content-Length", "0")), 4096)
                    data = json.loads(self.rfile.read(length) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, {"error": "bad json"})
                bridge.last_seen = time.time()
                bridge.browser = str(data.get("browser", ""))[:40]
                domain = data.get("domain")
                reply = {"ok": True}
                if domain and not data.get("incognito"):
                    bridge._domain = normalize_domain(str(domain))[:120]
                    bridge._domain_ts = time.time()
                    if bridge.advice:
                        try:
                            reply.update(bridge.advice(bridge._domain) or {})
                        except Exception:
                            pass
                else:
                    bridge._domain = None
                self._send(200, reply)

        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        except OSError as exc:
            self.error = f"Port {self.port} unavailable: {exc}"
            log.warning(self.error)
            return
        self._thread = threading.Thread(target=self._server.serve_forever, name="BrowserBridge", daemon=True)
        self._thread.start()
        log.info("Browser bridge listening on 127.0.0.1:%s", self.port)

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
