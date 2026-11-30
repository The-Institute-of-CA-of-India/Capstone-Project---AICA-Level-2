"""Stage 4 - AI-assisted interpretation (Google Gemini or OpenAI) with a clearly labelled offline fallback.

The model only *interprets* a masked, Python-computed exception register. It never calculates.
A post-response guard flags any finding IDs or figures in the output that were not in the input.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .config import CATEGORIES
from .utils import format_inr

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
DEFAULT_MODEL = "gemini-2.5-flash"          # Gemini default (override with GEMINI_MODEL)
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"       # economical OpenAI default (override with OPENAI_MODEL)
SOURCE_GEMINI = "gemini"
SOURCE_OPENAI = "openai"
SOURCE_OFFLINE = "offline_template"
PROVIDER_GEMINI, PROVIDER_OPENAI, PROVIDER_OFFLINE = "Gemini", "OpenAI", "Offline Mode"
PROVIDERS = [PROVIDER_GEMINI, PROVIDER_OPENAI, PROVIDER_OFFLINE]
PROVIDER_LABELS = {SOURCE_GEMINI: "Google Gemini", SOURCE_OPENAI: "OpenAI"}

# Limited automatic retries for temporary errors (rate limit / server overload / network)
MAX_ATTEMPTS = 3
RETRY_BASE_DELAY = 2.0                      # seconds: 2s, then 4s
TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}
TRANSIENT_NAMES = {"APIConnectionError", "APITimeoutError", "RateLimitError", "InternalServerError",
                   "ServerError", "ConnectionError", "TimeoutError", "ReadTimeout", "ConnectTimeout"}
REQUIRED_KEYS = ["executive_summary", "observations", "accounting_implications",
                 "verification_procedures", "client_queries", "corrective_actions"]


@dataclass
class AIResult:
    source: str                      # "gemini" or "offline_template"
    content: dict
    model: str = ""
    generated_at: str = field(default_factory=lambda: datetime.now().strftime("%d-%b-%Y %H:%M"))
    guard_warnings: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        if self.is_ai:
            return f"AI-generated interpretation ({PROVIDER_LABELS[self.source]} - {self.model})"
        return "OFFLINE MODE - deterministic template observations (NOT AI-generated)"

    @property
    def is_ai(self) -> bool:
        return self.source in PROVIDER_LABELS


class AIServiceError(Exception):
    """Raised for any failure calling or parsing the AI provider's response."""


def get_api_key(provider: str = PROVIDER_GEMINI) -> str | None:
    if provider == PROVIDER_OPENAI:
        key = os.getenv("OPENAI_API_KEY")
    else:
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    return key.strip() if key and key.strip() else None


def get_model_name(provider: str = PROVIDER_GEMINI) -> str:
    if provider == PROVIDER_OPENAI:
        return os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL).strip() or DEFAULT_OPENAI_MODEL
    return os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def is_transient_error(exc: Exception) -> bool:
    """True for temporary failures worth retrying (429, 5xx such as 503 UNAVAILABLE, timeouts, network)."""
    for attr in ("status_code", "code", "status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and value in TRANSIENT_STATUS:
            return True
    if type(exc).__name__ in TRANSIENT_NAMES:
        return True
    text = str(exc)
    return any(tok in text for tok in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "overloaded"))


def call_with_retries(fn, max_attempts: int = MAX_ATTEMPTS, base_delay: float = RETRY_BASE_DELAY,
                      sleep=time.sleep):
    """Call fn(); retry only transient errors, with exponential back-off. Returns (result, attempts)."""
    for attempt in range(1, max_attempts + 1):
        try:
            return fn(), attempt
        except Exception as exc:  # noqa: BLE001
            if attempt >= max_attempts or not is_transient_error(exc):
                exc.attempts = attempt  # type: ignore[attr-defined]
                raise
            sleep(base_delay * 2 ** (attempt - 1))


def load_prompts() -> tuple[str, str]:
    system = (PROMPT_DIR / "system_prompt.md").read_text(encoding="utf-8")
    template = (PROMPT_DIR / "analysis_prompt.md").read_text(encoding="utf-8")
    return system, template


def build_user_prompt(payload: dict) -> str:
    _, template = load_prompts()
    return template.replace("{payload_json}", json.dumps(payload, indent=2, ensure_ascii=False))


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise AIServiceError("The AI response did not contain a JSON object.")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise AIServiceError(f"The AI response was not valid JSON: {exc}") from exc
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise AIServiceError("The AI response is missing section(s): " + ", ".join(missing))
    # normalise shapes
    for key in REQUIRED_KEYS[1:]:
        if isinstance(data[key], str):
            data[key] = [data[key]]
    data["client_queries"] = [q if isinstance(q, dict) else {"finding_ids": [], "query": str(q)}
                              for q in data["client_queries"]]
    return data


def hallucination_guard(content: dict, payload: dict) -> list[str]:
    """Flag finding IDs and large figures in the AI output that do not appear in the transmitted payload."""
    text = json.dumps(content, ensure_ascii=False)
    payload_text = json.dumps(payload, ensure_ascii=False)
    warnings = []
    known_ids = {f["finding_id"] for f in payload.get("findings", [])}
    unknown_ids = sorted(set(re.findall(r"EXC-\d{4}", text)) - known_ids)
    if unknown_ids:
        warnings.append("Finding IDs not present in the input: " + ", ".join(unknown_ids))

    known_numbers = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", payload_text.replace(",", ""))}
    unverified = []
    scan = re.sub(r"EXC-\d{4}|Party-\d{3}|\d{4}-\d{2}-\d{2}", " ", text)
    for raw in re.findall(r"\d[\d,]*(?:\.\d+)?", scan):
        raw = raw.rstrip(",")
        if "," not in raw and len(raw.split(".")[0]) < 4:
            continue  # ignore small numbers such as counts or years-in-text
        value = float(raw.replace(",", ""))
        if value not in known_numbers and not (1900 <= value <= 2100):
            unverified.append(raw)
    if unverified:
        warnings.append("Figures not found in the computed input (verify before use): "
                        + ", ".join(sorted(set(unverified))[:10]))
    if re.search(r"\b(section|sec\.|ind as|as-\d|sa \d{3}|rule \d)", text, re.IGNORECASE):
        warnings.append("Output appears to reference a statutory provision or standard - verify or remove.")
    return warnings


def generate_ai_analysis(payload: dict, api_key: str | None = None, model: str | None = None,
                         client=None, provider: str = PROVIDER_GEMINI, sleep=time.sleep) -> AIResult:
    """Send the masked payload to the selected provider. Raises AIServiceError on any failure
    (after limited retries for temporary errors) - it never fabricates output."""
    if provider not in (PROVIDER_GEMINI, PROVIDER_OPENAI):
        raise AIServiceError(f"'{provider}' is not an AI provider. Use offline observations instead.")
    model = model or get_model_name(provider)
    name = "OpenAI" if provider == PROVIDER_OPENAI else "Gemini"
    system_prompt, _ = load_prompts()
    user_prompt = build_user_prompt(payload)

    if client is None:
        api_key = api_key or get_api_key(provider)
        if not api_key:
            raise AIServiceError(f"No {name} API key configured.")
        try:
            if provider == PROVIDER_OPENAI:
                from openai import OpenAI  # lazy import: offline mode works without the SDK
                client = OpenAI(api_key=api_key, max_retries=0, timeout=90)  # retries handled below
            else:
                from google import genai
                client = genai.Client(api_key=api_key)
        except Exception as exc:  # noqa: BLE001
            raise AIServiceError(f"Could not initialise the {name} client: {exc}") from exc

    if provider == PROVIDER_OPENAI:
        def call():
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system_prompt},
                          {"role": "user", "content": user_prompt}],
                response_format={"type": "json_object"},  # structured JSON output
            )
            return response.choices[0].message.content
        source = SOURCE_OPENAI
    else:
        from google.genai import types

        def call():
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                    response_mime_type="application/json",
                ),
            )
            return getattr(response, "text", None)
        source = SOURCE_GEMINI

    try:
        text, _attempts = call_with_retries(call, sleep=sleep)
    except Exception as exc:  # noqa: BLE001 - network, auth, quota, SDK errors
        attempts = getattr(exc, "attempts", 1)
        hint = " (temporary error persisted after retries - try again later or switch provider)" \
            if is_transient_error(exc) else ""
        raise AIServiceError(f"{name} API call failed after {attempts} attempt(s): "
                             f"{type(exc).__name__}: {exc}{hint}") from exc
    if not text:
        raise AIServiceError(f"{name} returned an empty response (it may have been blocked by safety filters).")
    content = _extract_json(text)
    return AIResult(source, content, model=model, guard_warnings=hallucination_guard(content, payload))


def generate_offline_observations(findings, summary: dict) -> AIResult:
    """Deterministic, template-based observations. Always labelled as NOT AI-generated."""
    s = summary
    cats = s["by_category"]
    top_cats = ", ".join(f"{c['category_label'].lower()} ({c['findings']})" for c in cats[:3]) or "none"
    exec_summary = (
        f"Automated scrutiny of {s['total_transactions']} transactions with a gross value of "
        f"INR {format_inr(s['total_value'])} produced {s['total_exceptions']} exception indicator(s) across "
        f"{s['flagged_transactions']} unique transaction(s) ({s['flagged_pct']:.1f}% of entries). "
        f"{s['high_risk_exceptions']} indicator(s) are classified High risk. The unique financial exposure, "
        f"counting each flagged transaction once, is INR {format_inr(s['unique_exposure'])}. The most frequent "
        f"categories are {top_cats}. All items are indicators requiring professional verification."
    )
    observations = [
        f"{c['category_label']}: {c['findings']} finding(s) with a gross amount of INR {format_inr(c['amount'])}."
        for c in cats
    ]
    if s["multi_exception_transactions"]:
        observations.append(f"{s['multi_exception_transactions']} transaction(s) carry more than one indicator; "
                            "exposure has been counted once per transaction.")
    present = list(dict.fromkeys(findings["category"]))
    procedures = [f"{CATEGORIES[c]['label']}: {CATEGORIES[c]['procedure']}" for c in present]
    queries = []
    for _, f in findings[findings["risk"] == "High"].head(8).iterrows():
        queries.append({
            "finding_ids": [f["finding_id"]],
            "query": f"Please provide the supporting document and explanation for the entry dated "
                     f"{f['date']:%d-%b-%Y} in '{f['ledger']}' for INR {format_inr(f['amount'])} "
                     f"({f['category_label'].lower()}).",
        })
    implications = [
        "Entries flagged as potential duplicates or negative amounts may affect the accuracy of ledger balances "
        "if confirmed.",
        "Expenses flagged as potentially personal may require reclassification if found not to be for business.",
        "Out-of-period entries may affect period cut-off if confirmed.",
    ]
    actions = [
        "Subject to verification, pass rectification entries for confirmed duplicates and negative postings.",
        "Subject to verification, reclassify confirmed personal expenses to the appropriate capital/drawings account.",
        "Strengthen data-entry controls: mandatory narration and voucher number fields.",
    ]
    content = {
        "executive_summary": exec_summary,
        "observations": observations,
        "accounting_implications": implications,
        "verification_procedures": procedures,
        "client_queries": queries,
        "corrective_actions": actions,
    }
    return AIResult(SOURCE_OFFLINE, content, model="")
