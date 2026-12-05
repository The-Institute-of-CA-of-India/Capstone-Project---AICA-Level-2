"""Endpoint, validation, provenance and storage tests. No network: Claude and Supabase are faked."""

from __future__ import annotations

import io

import anthropic
import httpx2
from conftest import BASE, PRIOR, VARIANT, sample_extraction
from reportlab.pdfgen import canvas

from app.pdf import extract_pages
from app.storage import to_extracted


def pdf_upload(path, field="file"):
    return {field: (path.name, path.read_bytes(), "application/pdf")}


def make_pdf(draw=None, encrypt: str | None = None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, encrypt=encrypt)
    (draw or (lambda cv: cv.drawString(72, 720, "Hello policy")))(c)
    c.showPage()
    c.save()
    return buf.getvalue()


# --- health and CORS ---------------------------------------------------------


def test_health_reports_config_without_secrets(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "claude-opus-5-5" and body["max_upload_mb"] == 10
    assert not any(isinstance(v, str) and v.startswith("sk-") for v in body.values())


def test_cors_allows_localhost_frontend(client):
    r = client.options("/analyse-policy", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"
    r = client.options("/analyse-policy", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


# --- upload validation -------------------------------------------------------


def test_missing_file(client):
    r = client.post("/analyse-policy", data={"save": "false"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "file_missing"


def test_rejects_non_pdf_extension(client):
    r = client.post("/analyse-policy", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_file_type"


def test_rejects_pdf_name_without_pdf_header(client):
    r = client.post("/analyse-policy", files={"file": ("fake.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")})
    assert r.status_code == 415


def test_rejects_wrong_content_type(client):
    r = client.post("/analyse-policy", files={"file": ("a.pdf", BASE.read_bytes(), "image/png")})
    assert r.status_code == 415


def test_rejects_empty_file(client):
    r = client.post("/analyse-policy", files={"file": ("a.pdf", b"", "application/pdf")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "file_empty"


def test_rejects_file_over_10_mb(client, fake_claude):
    big = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024)
    r = client.post("/analyse-policy", files={"file": ("big.pdf", big, "application/pdf")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"
    assert fake_claude.calls == []


def test_accepts_exactly_10_mb_limit_boundary(client):
    # 10 MB exactly is allowed through size checks (then fails as an unreadable PDF).
    data = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 - 9)
    r = client.post("/analyse-policy", files={"file": ("edge.pdf", data, "application/pdf")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "pdf_unreadable"


def test_corrupt_pdf(client):
    r = client.post("/analyse-policy", files={"file": ("bad.pdf", b"%PDF-1.4\ngarbage", "application/pdf")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "pdf_unreadable"


def test_scanned_pdf_without_text(client):
    data = make_pdf(lambda c: c.rect(100, 100, 200, 200, fill=1))
    r = client.post("/analyse-policy", files={"file": ("scan.pdf", data, "application/pdf")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "pdf_no_text"


def test_password_protected_pdf(client):
    r = client.post("/analyse-policy", files={"file": ("locked.pdf", make_pdf(encrypt="secret"), "application/pdf")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "pdf_encrypted"


# --- text extraction ---------------------------------------------------------


def test_extracts_text_per_page_from_sample():
    doc = extract_pages(BASE.read_bytes(), BASE.name, 300)
    assert len(doc.pages) == 5
    assert "1.8" in doc.pages[0] and "Section 4. Exclusions" in doc.pages[2] and "7.1" in doc.pages[4]
    assert doc.as_prompt().startswith("=== PAGE 1 ===")


# --- /analyse-policy ---------------------------------------------------------


def test_analyse_returns_sourced_items_and_saves(client, fake_claude, recorder):
    r = client.post("/analyse-policy", files=pdf_upload(BASE), data={"policy_id": "47378190-96da-4dac-b2ff-5d2a386ecbe0"})
    assert r.status_code == 200, r.text
    body = r.json()
    a = body["analysis"]
    assert body["document"]["pages"] == 5
    assert a["deductibles"][0]["amount_inr"] == 250_000_000
    assert a["insured"] is None  # not stated in the fake -> null, never guessed
    checks = [a["sum_insured"], a["period"], a["deductibles"][0], a["sub_limits"][0], a["exclusions"][0], a["claim_notification_period"]]
    assert all(c["provenance_check"] == "verified" for c in checks), [c["provenance_check"] for c in checks]
    assert body["warnings"] == []
    assert body["saved"]["saved"] is True and recorder.calls[0][1] == "47378190-96da-4dac-b2ff-5d2a386ecbe0"

    call = fake_claude.calls[0]
    assert call["model"] == "claude-opus-5-5" and call["fallbacks"] == "default"
    assert call["thinking"] == {"type": "adaptive"} and call["output_config"] == {"effort": "high"}
    assert "=== PAGE 3 ===" in call["messages"][0]["content"] and "<document" in call["messages"][0]["content"]


def test_analyse_save_false_skips_database(client, recorder):
    r = client.post("/analyse-policy", files=pdf_upload(BASE), data={"save": "false"})
    assert r.status_code == 200 and r.json()["saved"]["saved"] is False and recorder.calls == []


def test_provenance_corrects_page_and_flags_invented_quotes(client, fake_claude):
    def extraction(_user):
        data = sample_extraction()
        data["sub_limits"][0]["page"] = 4  # real quote, wrong page
        data["exclusions"].append(
            {"source_clause": "Loss caused by alien invasion is excluded.", "page": 3, "clause_ref": "4.99", "title": "Aliens", "summary": "x"}
        )
        return data

    fake_claude.extraction_override = extraction
    body = client.post("/analyse-policy", files=pdf_upload(BASE), data={"save": "false"}).json()
    sub = body["analysis"]["sub_limits"][0]
    assert sub["provenance_check"] == "page_corrected" and sub["page"] == 2
    assert body["analysis"]["exclusions"][1]["provenance_check"] == "not_found"
    assert len(body["warnings"]) == 2


def test_refusal_and_truncation_are_reported(client, fake_claude):
    fake_claude.stop_reason = "refusal"
    r = client.post("/analyse-policy", files=pdf_upload(BASE), data={"save": "false"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_refused"
    fake_claude.stop_reason = "max_tokens"
    r = client.post("/analyse-policy", files=pdf_upload(BASE), data={"save": "false"})
    assert r.status_code == 502 and r.json()["error"]["code"] == "ai_output_truncated"


def _api_error(cls, status, headers=None):
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx2.Response(status, request=req, headers=headers or {}), body=None)


def test_claude_errors_map_to_clear_responses(client, fake_claude):
    cases = [
        (_api_error(anthropic.RateLimitError, 429, {"retry-after": "12"}), 429, "ai_rate_limited"),
        (_api_error(anthropic.AuthenticationError, 401), 503, "ai_not_configured"),
        (_api_error(anthropic.InternalServerError, 500), 503, "ai_unavailable"),
        (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com")), 503, "ai_unavailable"),
        (anthropic.APITimeoutError(request=httpx2.Request("POST", "https://api.anthropic.com")), 504, "ai_timeout"),
    ]
    for err, status, code in cases:
        fake_claude.error = err
        r = client.post("/analyse-policy", files=pdf_upload(BASE), data={"save": "false"})
        assert (r.status_code, r.json()["error"]["code"]) == (status, code), (type(err).__name__, r.text)
        if status == 429:
            assert r.headers["retry-after"] == "12"


# --- /compare-policies --------------------------------------------------------


def test_compare_returns_rated_changes(client, fake_claude, recorder):
    files = {**pdf_upload(BASE, "old_file"), **pdf_upload(VARIANT, "new_file")}
    r = client.post("/compare-policies", files=files)
    assert r.status_code == 200, r.text
    body = r.json()
    ch = body["changes"]
    assert [c["rating"] for c in ch] == ["High", "Medium"]  # sorted most severe first
    assert ch[0]["field"] == "deductibles.all_perils" and ch[0]["direction"] == "narrower"
    assert ch[0]["old_provenance_check"] == "verified"
    assert ch[0]["new_provenance_check"] == "page_corrected" and ch[0]["new_page"] == 1
    assert body["summary"] == {"total": 2, "high": 1, "medium": 1, "low": 0, "narrower": 2, "broader": 0}
    assert body["new"]["analysis"]["deductibles"][0]["amount_inr"] == 400_000_000
    assert len(fake_claude.calls) == 3  # two analyses + one comparison
    compare_prompt = fake_claude.calls[2]["messages"][0]["content"]
    assert "<old_document" in compare_prompt and "<new_extraction>" in compare_prompt
    assert len(recorder.calls) == 2


def test_compare_needs_both_files(client):
    r = client.post("/compare-policies", files=pdf_upload(BASE, "old_file"))
    assert r.status_code == 400 and "new_file" in r.json()["error"]["message"]


def test_compare_rejects_same_document_twice(client):
    files = {**pdf_upload(PRIOR, "old_file"), **pdf_upload(PRIOR, "new_file")}
    r = client.post("/compare-policies", files=files)
    assert r.status_code == 400 and r.json()["error"]["code"] == "same_file"


# --- storage mapping ----------------------------------------------------------


def has_value_provenance(j) -> bool:
    """Python copy of public.has_value_provenance in db/schema.sql."""
    if not isinstance(j, dict):
        return False
    for v in j.values():
        if not isinstance(v, dict) or "value" not in v:
            return False
        if not isinstance(v.get("source_clause"), str) or not v["source_clause"].strip():
            return False
        if not isinstance(v.get("page"), int) or isinstance(v.get("page"), bool) or v["page"] < 1:
            return False
    return True


def test_extracted_mapping_meets_database_provenance_rule():
    data = sample_extraction()
    data["sub_limits"].append({**data["sub_limits"][0]})  # duplicate name -> unique key
    data["exclusions"].append({"source_clause": "", "page": 3, "clause_ref": None, "title": "Blank", "summary": "x"})
    ext = to_extracted(data)
    assert has_value_provenance(ext)
    assert ext["deductible"]["value"] == 250_000_000 and ext["claim_notification_period"]["value"] == 30
    assert "sub_limit_earthquake_fire_and_shock" in ext and "sub_limit_earthquake_fire_and_shock_2" in ext
    assert "exclusion_blank" not in ext  # no source clause -> not stored


def test_missing_credentials_is_503_not_500(client, fake_claude):
    fake_claude.error = TypeError('"Could not resolve authentication method. Expected one of api_key, auth_token, or credentials to be set."')
    r = client.post("/analyse-policy", files=pdf_upload(BASE), data={"save": "false"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_not_configured"


def test_grouping_keeps_first_of_a_single_field_and_warns():
    from app.extraction import group_clauses
    from app.schemas import ClauseList
    from conftest import to_clauses

    flat = to_clauses(sample_extraction())["clauses"]
    dup = {**[c for c in flat if c["category"] == "sum_insured"][0], "amount_inr": 1, "page": 2}
    analysis, warnings = group_clauses(ClauseList.model_validate({"clauses": flat + [dup]}).clauses)
    assert analysis["sum_insured"]["amount_inr"] == 125_000_000_000
    assert analysis["insured"] is None and analysis["warranties"] == []
    assert analysis["exclusions"][0]["clause_ref"] == "4.3"
    assert len(warnings) == 1 and "sum_insured" in warnings[0]


def test_save_analysis_endpoint(client, recorder):
    analysis = sample_extraction()
    r = client.post("/save-analysis", json={"analysis": analysis, "policy_id": "47378190-96da-4dac-b2ff-5d2a386ecbe0"})
    assert r.status_code == 200 and r.json()["saved"]["saved"] is True
    assert recorder.calls[-1][1] == "47378190-96da-4dac-b2ff-5d2a386ecbe0"
    r = client.post("/save-analysis", json={"analysis": {"nonsense": 1}, "policy_id": "47378190-96da-4dac-b2ff-5d2a386ecbe0"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_analysis"
    r = client.post("/save-analysis", json={"analysis": analysis})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
