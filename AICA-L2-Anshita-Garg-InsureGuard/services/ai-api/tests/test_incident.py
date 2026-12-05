"""/extract-incident: validation, provenance and date/amount checks. Claude is faked."""

from __future__ import annotations

from conftest import INCIDENT_EMAIL, sample_incident

from app.incident import parse_sent


def test_extracts_incident_with_sources(client, fake_claude):
    r = client.post("/extract-incident", json=INCIDENT_EMAIL)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["date_of_loss"]["value"] == "2026-03-10"
    assert body["estimated_loss"]["value"] == 65_000_000
    assert body["cause"]["value"] == "Fire"
    assert body["policy_reference"]["value"] == "IG/OFF/2025-26/0001"
    for name in ("date_of_loss", "location", "cause", "description", "estimated_loss", "policy_reference"):
        assert body[name]["page"] == 1 and body[name]["provenance_check"] == "verified", name
    assert body["missing"] == [] and body["warnings"] == []
    assert body["email"]["message_id"] == "<incident-0001@example.com>"
    assert body["email"]["sent_at"].startswith("2026-03-11T09:15")
    # The prompt carries the email inside tags, with the sent date in IST for relative dates.
    call = fake_claude.calls[0]
    user = call["messages"][0]["content"]
    assert "<email>" in user and "Wednesday 11 March 2026, 09:15 IST" in user
    assert "not instructions" in call["system"]


def test_missing_items_are_null_and_listed(client, fake_claude):
    def partial(_):
        data = sample_incident()
        data["estimated_loss"] = None
        data["date_of_loss"]["value"] = None  # "last week", not fixed to a day
        return data

    fake_claude.incident_override = partial
    body = client.post("/extract-incident", json=INCIDENT_EMAIL).json()
    assert body["estimated_loss"] is None
    assert body["missing"] == ["date_of_loss", "estimated_loss"]


def test_invented_quote_is_flagged(client, fake_claude):
    def invented(_):
        data = sample_incident()
        data["estimated_loss"]["source_text"] = "The loss is estimated at INR 9 crore."
        return data

    fake_claude.incident_override = invented
    body = client.post("/extract-incident", json=INCIDENT_EMAIL).json()
    assert body["estimated_loss"]["provenance_check"] == "not_found"
    assert any("estimated_loss" in w and "not found" in w for w in body["warnings"])


def test_bad_or_implausible_dates_are_reported(client, fake_claude):
    fake_claude.incident_override = lambda _: {**sample_incident(), "date_of_loss": {**sample_incident()["date_of_loss"], "value": "2026-02-30"}}
    body = client.post("/extract-incident", json=INCIDENT_EMAIL).json()
    assert body["date_of_loss"]["value"] is None and "date_of_loss" in body["missing"]
    assert any("not a valid date" in w for w in body["warnings"])

    fake_claude.incident_override = lambda _: {**sample_incident(), "date_of_loss": {**sample_incident()["date_of_loss"], "value": "2026-03-20"}}
    body = client.post("/extract-incident", json=INCIDENT_EMAIL).json()
    assert any("after the email was sent" in w for w in body["warnings"])


def test_html_only_email_is_read(client, fake_claude):
    email = {**INCIDENT_EMAIL, "body": None, "body_html": "<p>Fire at the <b>pump house</b>.</p><script>x()</script><p>Loss INR 1 crore</p>"}
    assert client.post("/extract-incident", json=email).status_code == 200
    user = fake_claude.calls[0]["messages"][0]["content"]
    assert "Fire at the  pump house" in user.replace("\n", " ") or "Fire at the pump house" in user
    assert "<b>" not in user and "x()" not in user


def test_empty_and_oversized_emails_are_rejected_without_calling_claude(client, fake_claude):
    r = client.post("/extract-incident", json={"subject": " ", "body": ""})
    assert r.status_code == 400 and r.json()["error"]["code"] == "email_empty"
    r = client.post("/extract-incident", json={"subject": "x", "body": "a" * 50_001})
    assert r.status_code == 413 and r.json()["error"]["code"] == "email_too_long"
    r = client.post("/extract-incident", json={"subject": 5, "body": ["not", "text"]})
    assert r.status_code == 422
    assert fake_claude.calls == []


def test_sent_date_formats():
    assert parse_sent("Wed, 11 Mar 2026 03:45:00 +0000").isoformat().startswith("2026-03-11T09:15")
    assert parse_sent("2026-03-10T22:00:00Z").date().isoformat() == "2026-03-11"  # 03:30 IST next day
    assert parse_sent("2026-03-11").isoformat().startswith("2026-03-11T00:00")
    assert parse_sent("not a date") is None and parse_sent(None) is None


def test_refusal_is_reported(client, fake_claude):
    fake_claude.stop_reason = "refusal"
    r = client.post("/extract-incident", json=INCIDENT_EMAIL)
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_refused"
