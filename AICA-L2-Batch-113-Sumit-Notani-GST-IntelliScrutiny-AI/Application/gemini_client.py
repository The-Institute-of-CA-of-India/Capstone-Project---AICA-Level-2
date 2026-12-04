"""
GST IntelliScrutiny AI - Google Gemini API client
==================================================
Uses the public Gemini REST endpoint (generateContent) through `requests`,
so no additional SDK is needed. The API key is supplied at runtime by the
user (password field / environment variable) and is never stored on disk.

All failure modes are converted to a GeminiResult with a friendly message;
the application never crashes because the AI service is unavailable.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

import requests

DEFAULT_MODEL = "gemini-3.5-flash-lite"
# Selectable models (Dec 2026). Google restricts gemini-2.5-* to accounts that used them earlier;
# new keys should use the 3.x models.
MODEL_CHOICES = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-2.5-flash"]
API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
API_KEY_HELP = (
    "Get a free API key at https://aistudio.google.com/apikey (sign in with a Google "
    "account -> 'Create API key'). Paste it in the API Settings page. The key is kept "
    "only in memory for this session and is never saved to disk."
)


@dataclass
class GeminiResult:
    ok: bool
    text: str = ""
    data: object = None
    error_code: str = ""
    message: str = ""
    model: str = ""
    raw: dict = field(default_factory=dict)


def _friendly_error(status: int, body: dict | str) -> tuple[str, str]:
    msg = ""
    status_text = ""
    if isinstance(body, dict):
        err = body.get("error", {})
        msg = err.get("message", "")
        status_text = err.get("status", "")
    low = (msg or str(body)).lower()
    if status in (400, 401, 403) and ("api key" in low or "api_key" in low or status_text in
                                       ("UNAUTHENTICATED", "PERMISSION_DENIED")):
        return "INVALID_KEY", "The Gemini API key is invalid, expired or not permitted. Please check it in API Settings."
    if status == 404 or "not found" in low:
        return "MODEL_UNAVAILABLE", "The selected model is not available for this key. New API keys cannot use the older gemini-2.5 models - choose 'gemini-3.5-flash-lite' or 'gemini-3.8-flash' in API Settings."
    if status == 429 or status_text == "RESOURCE_EXHAUSTED":
        return "QUOTA", "Gemini API quota or rate limit exhausted. Wait a minute and retry, or use the offline mode."
    if status >= 500:
        return "SERVER", f"Gemini service error (HTTP {status}). Please retry later."
    return "API_ERROR", f"Gemini API error (HTTP {status}): {msg[:300] or 'unknown error'}"


def parse_json_text(text: str):
    """Parse JSON returned by the model, tolerating ```json fences."""
    t = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.DOTALL)
    if m:
        t = m.group(1).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        start, end = t.find("{"), t.rfind("}")
        if start != -1 and end > start:
            return json.loads(t[start:end + 1])
        raise


class GeminiClient:
    def __init__(self, api_key: str | None, model: str = DEFAULT_MODEL, timeout: int = 90,
                 session: requests.Session | None = None):
        self.api_key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
        self.model = (model or DEFAULT_MODEL).strip()
        self.timeout = timeout
        self.session = session or requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def generate(self, system: str, user: str, json_mode: bool = False,
                 temperature: float = 0.2, max_tokens: int = 8192) -> GeminiResult:
        if not self.configured:
            return GeminiResult(False, error_code="NO_KEY",
                                message="No Gemini API key configured. " + API_KEY_HELP, model=self.model)
        url = f"{API_ROOT}/models/{self.model}:generateContent"
        gen_cfg = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": gen_cfg,
        }
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.api_key}
        try:
            resp = self.session.post(url, headers=headers, data=json.dumps(payload), timeout=self.timeout)
        except requests.exceptions.Timeout:
            return GeminiResult(False, error_code="TIMEOUT",
                                message="The Gemini request timed out. Please retry.", model=self.model)
        except requests.exceptions.ConnectionError:
            return GeminiResult(False, error_code="NETWORK",
                                message="Could not connect to Gemini. Check your internet connection.",
                                model=self.model)
        except requests.exceptions.RequestException as e:
            return GeminiResult(False, error_code="NETWORK", message=f"Network error: {e}", model=self.model)

        try:
            body = resp.json()
        except ValueError:
            body = resp.text
        if resp.status_code != 200:
            code, msg = _friendly_error(resp.status_code, body)
            return GeminiResult(False, error_code=code, message=msg, model=self.model)
        if not isinstance(body, dict):
            return GeminiResult(False, error_code="BAD_RESPONSE",
                                message="Unexpected (non-JSON) response from Gemini.", model=self.model)

        cands = body.get("candidates") or []
        if not cands:
            reason = (body.get("promptFeedback") or {}).get("blockReason", "")
            return GeminiResult(False, error_code="EMPTY",
                                message="Gemini returned no answer" + (f" (blocked: {reason})." if reason else "."),
                                model=self.model, raw=body)
        parts = ((cands[0].get("content") or {}).get("parts")) or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            fr = cands[0].get("finishReason", "")
            return GeminiResult(False, error_code="EMPTY",
                                message=f"Gemini returned an empty response (finish reason: {fr or 'unknown'}).",
                                model=self.model, raw=body)
        result = GeminiResult(True, text=text, model=self.model, raw=body)
        if json_mode:
            try:
                result.data = parse_json_text(text)
            except (json.JSONDecodeError, ValueError):
                return GeminiResult(False, text=text, error_code="BAD_JSON",
                                    message="Gemini's response was not valid structured JSON. Please retry.",
                                    model=self.model, raw=body)
        return result

    def test_connection(self) -> GeminiResult:
        return self.generate("You are a connectivity check.", "Reply with the single word: OK",
                             temperature=0.0, max_tokens=2048)
