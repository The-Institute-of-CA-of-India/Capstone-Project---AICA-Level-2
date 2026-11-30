"""v1.0.1: OpenAI provider, provider selection and limited automatic retries."""
import json
from types import SimpleNamespace

import pytest

from modules.ai_engine import (DEFAULT_OPENAI_MODEL, MAX_ATTEMPTS, PROVIDER_GEMINI, PROVIDER_OFFLINE,
                               PROVIDER_OPENAI, SOURCE_OPENAI, AIServiceError, call_with_retries,
                               generate_ai_analysis, get_api_key, get_model_name, is_transient_error)
from modules.privacy import build_ai_payload
from test_privacy_ai import VALID_RESPONSE, FakeClient


class StatusError(Exception):
    def __init__(self, status_code, msg="error"):
        super().__init__(msg)
        self.status_code = status_code


class FakeOpenAI:
    """Mimics openai.OpenAI().chat.completions.create; can fail N times before succeeding."""

    def __init__(self, text=None, errors=()):
        self.errors, self.text, self.calls = list(errors), text, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.errors:
            raise self.errors.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.text))])


class FlakyGemini(FakeClient):
    def __init__(self, text, errors):
        super().__init__(text=text)
        self.errors = list(errors)

    def _gen(self, **kwargs):
        self.calls.append(kwargs)
        if self.errors:
            raise self.errors.pop(0)
        return SimpleNamespace(text=self.text)


@pytest.fixture
def payload(demo_result, cfg):
    _, f, s, _ = demo_result
    return build_ai_payload(f, s, (cfg.period_start, cfg.period_end))[0]


NO_SLEEP = {"sleep": lambda s: None}


# ---------- OpenAI integration
def test_openai_success_structured_output(payload):
    client = FakeOpenAI(text=json.dumps(VALID_RESPONSE))
    r = generate_ai_analysis(payload, provider=PROVIDER_OPENAI, model="test-mini", client=client, **NO_SLEEP)
    assert r.source == SOURCE_OPENAI and r.is_ai
    assert r.label == "AI-generated interpretation (OpenAI - test-mini)"
    sent = client.calls[0]
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["messages"][0]["role"] == "system" and "Do NOT invent" in sent["messages"][0]["content"]
    assert "Party-" in sent["messages"][1]["content"]           # masked payload is what gets sent


def test_openai_payload_contains_no_party_names(payload, demo_result):
    _, f, _, _ = demo_result
    client = FakeOpenAI(text=json.dumps(VALID_RESPONSE))
    generate_ai_analysis(payload, provider=PROVIDER_OPENAI, client=client, **NO_SLEEP)
    sent_text = json.dumps(client.calls[0]["messages"])
    for party in f["party"].unique():
        assert party not in sent_text


@pytest.mark.parametrize("text", ["", "plain text", json.dumps({"observations": []})])
def test_openai_malformed_response_rejected(payload, text):
    with pytest.raises(AIServiceError):
        generate_ai_analysis(payload, provider=PROVIDER_OPENAI, client=FakeOpenAI(text=text), **NO_SLEEP)


def test_openai_auth_error_not_retried(payload):
    client = FakeOpenAI(text=json.dumps(VALID_RESPONSE), errors=[StatusError(401, "invalid api key")])
    with pytest.raises(AIServiceError, match=r"OpenAI API call failed after 1 attempt"):
        generate_ai_analysis(payload, provider=PROVIDER_OPENAI, client=client, **NO_SLEEP)
    assert len(client.calls) == 1


def test_openai_missing_key(monkeypatch, payload):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(AIServiceError, match="No OpenAI API key"):
        generate_ai_analysis(payload, provider=PROVIDER_OPENAI)


def test_offline_provider_never_calls_api(payload):
    with pytest.raises(AIServiceError, match="not an AI provider"):
        generate_ai_analysis(payload, provider=PROVIDER_OFFLINE, client=FakeOpenAI(text="{}"))


def test_env_configuration(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", " sk-test ")
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    assert get_api_key(PROVIDER_OPENAI) == "sk-test"
    assert get_api_key(PROVIDER_GEMINI) == "g-test"
    assert get_model_name(PROVIDER_OPENAI) == DEFAULT_OPENAI_MODEL
    monkeypatch.setenv("OPENAI_MODEL", "my-model")
    assert get_model_name(PROVIDER_OPENAI) == "my-model"


# ---------- Retries
@pytest.mark.parametrize("exc,expected", [
    (StatusError(503, "503 UNAVAILABLE"), True), (StatusError(429), True), (StatusError(500), True),
    (ConnectionError("reset"), True), (TimeoutError(), True), (RuntimeError("503 UNAVAILABLE. overloaded"), True),
    (StatusError(400, "bad request"), False), (StatusError(401), False), (ValueError("bad"), False),
])
def test_transient_classification(exc, expected):
    assert is_transient_error(exc) is expected


def test_retry_recovers_from_503_gemini(payload):
    delays = []
    client = FlakyGemini(json.dumps(VALID_RESPONSE), [StatusError(503, "503 UNAVAILABLE")] * 2)
    r = generate_ai_analysis(payload, provider=PROVIDER_GEMINI, client=client, sleep=delays.append)
    assert r.is_ai and len(client.calls) == 3
    assert delays == [2.0, 4.0]                                   # exponential back-off


def test_retry_recovers_openai_rate_limit(payload):
    client = FakeOpenAI(text=json.dumps(VALID_RESPONSE), errors=[StatusError(429, "rate limit")])
    r = generate_ai_analysis(payload, provider=PROVIDER_OPENAI, client=client, **NO_SLEEP)
    assert r.is_ai and len(client.calls) == 2


def test_retries_are_limited(payload):
    client = FlakyGemini(json.dumps(VALID_RESPONSE), [StatusError(503, "503 UNAVAILABLE")] * 10)
    with pytest.raises(AIServiceError, match=rf"after {MAX_ATTEMPTS} attempt.*temporary error persisted"):
        generate_ai_analysis(payload, provider=PROVIDER_GEMINI, client=client, **NO_SLEEP)
    assert len(client.calls) == MAX_ATTEMPTS


def test_call_with_retries_returns_attempt_count():
    attempts = iter([StatusError(502), "ok"])

    def fn():
        v = next(attempts)
        if isinstance(v, Exception):
            raise v
        return v
    assert call_with_retries(fn, sleep=lambda s: None) == ("ok", 2)
