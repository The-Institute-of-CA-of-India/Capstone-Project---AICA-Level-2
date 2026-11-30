"""Privacy masking, payload minimisation, AI response handling and API failure handling."""
import json
from types import SimpleNamespace

import pytest

from modules.ai_engine import (SOURCE_GEMINI, SOURCE_OFFLINE, AIServiceError, generate_ai_analysis,
                               generate_offline_observations, hallucination_guard)
from modules.privacy import PartyMasker, build_ai_payload, scrub_identifiers


def test_scrub_identifiers():
    text = ("PAN ABCDE1234F GSTIN 27ABCDE1234F1Z5 mail a.b@x.com phone +91 9876543210 "
            "a/c 123456789012 IFSC ABCD0123456")
    out = scrub_identifiers(text)
    for secret in ["ABCDE1234F", "27ABCDE1234F1Z5", "a.b@x.com", "9876543210", "123456789012", "ABCD0123456"]:
        assert secret not in out
    for token in ["[PAN]", "[GSTIN]", "[EMAIL]", "[PHONE]", "[ACCOUNT_NO]", "[IFSC]"]:
        assert token in out


def test_party_masker_consistent_and_reversible():
    m = PartyMasker()
    assert m.mask("Alpha Traders") == "Party-001"
    assert m.mask("alpha traders ") == "Party-001"
    assert m.mask("Beta Co") == "Party-002"
    assert m.mask_text("Paid to Alpha Traders") == "Paid to Party-001"
    assert m.unmask_text("Query for Party-002") == "Query for Beta Co"


def test_payload_masks_parties_and_excludes_narrations(demo_result, cfg):
    _, f, s, _ = demo_result
    payload, masker = build_ai_payload(f, s, (cfg.period_start, cfg.period_end))
    text = json.dumps(payload)
    for party in f["party"].unique():
        assert party not in text, party
    for narration in f["narration"].unique():
        if len(narration) > 3:
            assert narration not in text
    for vch in f["voucher_no"].unique():
        if vch:
            assert vch not in text
    assert payload["narrations_included"] is False
    assert all("narration" not in item for item in payload["findings"])
    assert len(payload["findings"]) == 40


def test_payload_with_authorised_narrations_is_scrubbed(demo_result, cfg):
    _, f, s, _ = demo_result
    f = f.copy()
    f.loc[0, "narration"] = f"Paid to {f.loc[0, 'party']} PAN ABCDE1234F"
    payload, _ = build_ai_payload(f, s, (cfg.period_start, cfg.period_end), include_narrations=True)
    first = payload["findings"][0]["narration"]
    assert "ABCDE1234F" not in first and "Party-" in first


VALID_RESPONSE = {
    "executive_summary": "57 exceptions were identified.",
    "observations": ["EXC-0001 requires verification."],
    "accounting_implications": ["May affect balances."],
    "verification_procedures": ["Vouch documents."],
    "client_queries": [{"finding_ids": ["EXC-0001"], "query": "Please explain."}],
    "corrective_actions": ["Subject to verification, rectify."],
}


class FakeClient:
    def __init__(self, text=None, error=None):
        self.models = SimpleNamespace(generate_content=self._gen)
        self.text, self.error, self.calls = text, error, []

    def _gen(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.text)


def _payload(demo_result, cfg):
    _, f, s, _ = demo_result
    return build_ai_payload(f, s, (cfg.period_start, cfg.period_end))[0]


def test_successful_ai_call_with_mock(demo_result, cfg):
    payload = _payload(demo_result, cfg)
    client = FakeClient(text=json.dumps(VALID_RESPONSE))
    result = generate_ai_analysis(payload, model="test-model", client=client)
    assert result.source == SOURCE_GEMINI and result.is_ai
    assert "Gemini" in result.label
    sent = client.calls[0]
    assert sent["config"].system_instruction and "Do NOT invent" in sent["config"].system_instruction
    assert sent["config"].response_mime_type == "application/json"


@pytest.mark.parametrize("error", [ConnectionError("network down"), PermissionError("API key invalid"),
                                   RuntimeError("429 quota exceeded")])
def test_api_failure_raises_and_never_fabricates(demo_result, cfg, error):
    with pytest.raises(AIServiceError, match="Gemini API call failed"):
        generate_ai_analysis(_payload(demo_result, cfg), client=FakeClient(error=error), sleep=lambda s: None)


@pytest.mark.parametrize("text", ["", "not json at all", json.dumps({"executive_summary": "only one key"})])
def test_malformed_ai_response_rejected(demo_result, cfg, text):
    with pytest.raises(AIServiceError):
        generate_ai_analysis(_payload(demo_result, cfg), client=FakeClient(text=text))


def test_missing_api_key(monkeypatch, demo_result, cfg):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(AIServiceError, match="No Gemini API key"):
        generate_ai_analysis(_payload(demo_result, cfg))


def test_hallucination_guard(demo_result, cfg):
    payload = _payload(demo_result, cfg)
    real = payload["findings"][0]
    ok = dict(VALID_RESPONSE, executive_summary=f"{real['finding_id']} for INR {real['amount_inr']:,.2f}.")
    assert hallucination_guard(ok, payload) == []
    bad = dict(VALID_RESPONSE, executive_summary="EXC-9999 involved INR 9,87,654.32 under Section 40A(3).")
    warnings = " ".join(hallucination_guard(bad, payload))
    assert "EXC-9999" in warnings and "9,87,654.32" in warnings and "statutory" in warnings


def test_offline_mode_clearly_labelled(demo_result):
    _, f, s, _ = demo_result
    r = generate_offline_observations(f, s)
    assert r.source == SOURCE_OFFLINE and not r.is_ai
    assert "NOT AI-generated" in r.label
    assert str(s["total_exceptions"]) in r.content["executive_summary"]
    assert r.content["client_queries"]
