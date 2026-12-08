"""Retry, rate-limit and API-key handling. Uses a fake HTTP transport, so the real SDK
retry logic runs without any network calls."""
import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

import db
import extractor
import main

FIELDS = {
    "vendor_name": "Shree Vinayak Traders", "vendor_gstin": "29ABKFS4821L1ZM",
    "buyer_gstin": "29AAFCT6720J1Z0", "invoice_no": "SVT/26-27/0142",
    "invoice_date": "2026-04-18", "taxable_value": 44300.0, "cgst": 3033.0,
    "sgst": 3033.0, "igst": 0, "total": 50366.0, "description": "Stationery",
}
TOOL_RESPONSE = {
    "id": "msg_test", "type": "message", "role": "assistant", "model": extractor.MODEL,
    "content": [{"type": "tool_use", "id": "toolu_test", "name": "record_invoice",
                 "input": FIELDS}],
    "stop_reason": "tool_use", "stop_sequence": None,
    "usage": {"input_tokens": 10, "output_tokens": 10},
}
FAST_RETRY = {"retry-after-ms": "5"}  # keep the SDK's retry delay tiny in tests


def error(status: int, kind: str) -> httpx2.Response:
    return httpx2.Response(status, headers=FAST_RETRY, json={
        "type": "error", "error": {"type": kind, "message": kind}})


def install_fake_api(monkeypatch, responses: list) -> list:
    """Point the extractor at a fake API that returns `responses` in order."""
    calls = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return responses[min(len(calls), len(responses)) - 1]

    client = anthropic.Anthropic(
        api_key="sk-ant-test", max_retries=extractor.MAX_RETRIES,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)))
    monkeypatch.setattr(extractor, "_client", client)
    monkeypatch.setitem(extractor._status_cache, "ok_until", 0.0)
    return calls


PDF = (b"%PDF-1.4 test", "application/pdf")


# Retry ---------------------------------------------------------------------- #
def test_overload_is_retried_then_succeeds(monkeypatch):
    calls = install_fake_api(monkeypatch, [
        error(529, "overloaded_error"), error(529, "overloaded_error"),
        httpx2.Response(200, json=TOOL_RESPONSE)])
    assert extractor.extract_invoice(*PDF) == FIELDS
    assert len(calls) == 3


def test_rate_limit_is_retried_then_succeeds(monkeypatch):
    calls = install_fake_api(monkeypatch, [
        error(429, "rate_limit_error"), httpx2.Response(200, json=TOOL_RESPONSE)])
    assert extractor.extract_invoice(*PDF) == FIELDS
    assert len(calls) == 2


@pytest.mark.parametrize("status, kind, text", [
    (429, "rate_limit_error", "rate limit"),
    (529, "overloaded_error", "overloaded"),
    (500, "api_error", "server error"),
])
def test_persistent_busy_error_gives_up_after_retries(monkeypatch, status, kind, text):
    calls = install_fake_api(monkeypatch, [error(status, kind)])
    with pytest.raises(extractor.ApiBusyError, match=text):
        extractor.extract_invoice(*PDF)
    assert len(calls) == 1 + extractor.MAX_RETRIES


# API key -------------------------------------------------------------------- #
def test_invalid_key_not_retried(monkeypatch):
    calls = install_fake_api(monkeypatch, [error(401, "authentication_error")])
    with pytest.raises(extractor.ApiConfigError) as exc:
        extractor.extract_invoice(*PDF)
    assert exc.value.kind == "invalid_key"
    assert len(calls) == 1


def test_missing_key(monkeypatch):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(extractor, "_client", None)
    with pytest.raises(extractor.ApiConfigError) as exc:
        extractor.extract_invoice(*PDF)
    assert exc.value.kind == "missing_key"
    assert ".env" in str(exc.value)


@pytest.mark.parametrize("status, kind, expected", [
    (401, "authentication_error", "invalid_key"),
    (403, "permission_error", "no_permission"),
])
def test_api_status_reports_key_problems(monkeypatch, status, kind, expected):
    install_fake_api(monkeypatch, [error(status, kind)])
    s = extractor.api_status()
    assert s["ok"] is False and s["kind"] == expected and s["message"]


def test_api_status_ok(monkeypatch):
    calls = install_fake_api(monkeypatch, [httpx2.Response(200, json={
        "data": [], "has_more": False, "first_id": None, "last_id": None})])
    assert extractor.api_status() == {"ok": True}
    assert extractor.api_status() == {"ok": True}
    assert len(calls) == 1  # success is cached


# /upload -------------------------------------------------------------------- #
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "generate_remark", lambda fields, flags: "Remark.")
    with TestClient(main.app) as c:
        yield c


def post(client, *names):
    files = [("files", (f"{n}.pdf", n.encode(), "application/pdf")) for n in names]
    return client.post("/upload", files=files)


def test_upload_stops_with_503_on_key_problem(client, monkeypatch):
    def extract(file_bytes, media_type):
        if file_bytes == b"second":
            raise extractor.ApiConfigError("invalid_key", "The Claude API key was rejected.")
        return dict(FIELDS, invoice_no=file_bytes.decode())
    monkeypatch.setattr(main, "extract_invoice", extract)

    r = post(client, "first", "second", "third")
    assert r.status_code == 503
    body = r.json()
    assert body["error"] == "api_config" and body["kind"] == "invalid_key"
    assert [x["filename"] for x in body["results"]] == ["first.pdf"]
    # The key problem is not saved as a Flagged invoice, and "third" was not attempted
    assert [i["filename"] for i in client.get("/invoices").json()["invoices"]] == ["first.pdf"]


def test_upload_busy_file_not_recorded_and_batch_continues(client, monkeypatch):
    def extract(file_bytes, media_type):
        if file_bytes == b"busy":
            raise extractor.ApiBusyError("Claude API rate limit reached.")
        return dict(FIELDS, invoice_no=file_bytes.decode())
    monkeypatch.setattr(main, "extract_invoice", extract)

    body = post(client, "busy", "ok").json()
    assert (body["extracted"], body["failed"], body["not_processed"]) == (1, 0, 1)
    assert body["results"][0]["status"] == "not_processed"
    assert "rate limit" in body["results"][0]["error"]
    assert [i["filename"] for i in client.get("/invoices").json()["invoices"]] == ["ok.pdf"]


def test_api_status_endpoint(client, monkeypatch):
    monkeypatch.setattr(main, "api_status",
                        lambda: {"ok": False, "kind": "missing_key", "message": "No key."})
    assert client.get("/api-status").json()["kind"] == "missing_key"
