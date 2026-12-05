"""Origin guard, request size limit and CORS settings. No network: Claude is faked."""

from __future__ import annotations

import pytest
from conftest import BASE, INCIDENT_EMAIL
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.security import BodySizeLimit, OriginGuard, parse_origins

ALLOWED = "http://localhost:3000"


# --- Origin guard ---------------------------------------------------------------


def test_post_from_another_site_is_refused_before_any_work(client, fake_claude, recorder):
    files = {"file": (BASE.name, BASE.read_bytes(), "application/pdf")}
    r = client.post("/analyse-policy", files=files, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "origin_not_allowed"
    r = client.post("/extract-incident", json=INCIDENT_EMAIL, headers={"Origin": "http://localhost:3001"})
    assert r.status_code == 403
    assert fake_claude.calls == [] and recorder.calls == []


def test_post_from_the_web_app_or_without_origin_is_allowed(client):
    assert client.post("/extract-incident", json=INCIDENT_EMAIL, headers={"Origin": ALLOWED}).status_code == 200
    assert client.post("/extract-incident", json=INCIDENT_EMAIL).status_code == 200  # curl, n8n


def test_get_is_not_blocked_by_origin(client):
    assert client.get("/health", headers={"Origin": "https://evil.example"}).status_code == 200


# --- CORS -------------------------------------------------------------------------


def test_cors_preflight_allows_only_content_type(client):
    ok = client.options("/extract-incident", headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == ALLOWED
    bad = client.options("/extract-incident", headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "x-api-key"})
    assert bad.status_code == 400
    assert "access-control-allow-credentials" not in ok.headers


@pytest.mark.parametrize("value", ["*", "http://localhost:3000,*", "localhost:3000", "http://localhost:3000/path", "http://a b"])
def test_cors_origin_setting_refuses_wildcards_and_junk(value):
    with pytest.raises(ValueError):
        parse_origins(value)


def test_cors_origin_setting_accepts_origins():
    assert parse_origins(" http://localhost:3000 , https://risk.example.com:8443/ ") == ("http://localhost:3000", "https://risk.example.com:8443")


# --- Request size limit -----------------------------------------------------------


def test_oversized_request_is_refused_from_its_content_length(client, fake_claude):
    big = b"%PDF-1.4\n" + b"0" * (21 * 1024 * 1024 + 10)
    r = client.post("/analyse-policy", files={"file": ("big.pdf", big, "application/pdf")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "request_too_large"
    assert fake_claude.calls == []


def _echo_app() -> FastAPI:
    app = FastAPI()

    @app.post("/echo")
    async def echo(payload: dict):
        return {"n": len(str(payload))}

    return app


def test_chunked_body_over_the_limit_is_refused():
    client = TestClient(BodySizeLimit(_echo_app(), max_bytes=1000))

    def chunks():
        yield b'{"a": "'
        for _ in range(20):
            yield b"x" * 100
        yield b'"}'

    r = client.post("/echo", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert client.post("/echo", json={"a": "small"}).status_code == 200


def test_bad_content_length_is_refused():
    client = TestClient(BodySizeLimit(_echo_app(), max_bytes=1000))
    assert client.post("/echo", content=b"{}", headers={"Content-Length": "abc", "Content-Type": "application/json"}).status_code == 400


def test_origin_guard_alone():
    client = TestClient(OriginGuard(_echo_app(), (ALLOWED,)))
    assert client.post("/echo", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/echo", json={}, headers={"Origin": ALLOWED + "/"}).status_code == 200
