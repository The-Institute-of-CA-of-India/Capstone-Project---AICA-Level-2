"""
AI commentary layer — wraps the Gemini API (via Google's current `google-genai` SDK).

Design rules, enforced throughout this module:
1. Python/pandas computes every number FIRST (see journal_auditor.py, mis_variance.py,
   cashflow.py). Gemini is only ever given already-computed facts and asked to explain/narrate
   them — never asked to compute or invent a figure.
2. Every prompt instructs the model to separate FACTS (from the data) from ASSUMPTIONS/
   RECOMMENDATIONS, to say plainly when something can't be answered from the given data, and to
   never call an anomaly "fraud" — only a risk signal for review.
3. This module NEVER raises on missing package / missing key / no network: every public
   function returns an AIResult(text=..., source='gemini'|'offline', error=...) so the UI can
   always render something, and always show the user which mode produced it.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Anchor the .env lookup explicitly to the project root (one level up from this core/ folder),
# rather than relying on python-dotenv's default behaviour of searching upward from the current
# working directory. That default silently finds nothing — with no error — if the app is ever
# launched from a different working directory than the project root, which is an easy mistake
# to make from a terminal on Windows. Being explicit here removes that failure mode entirely.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")  # no-op if the file isn't there

try:
    from google import genai
    from google.genai import types as genai_types
    _SDK_AVAILABLE = True
except Exception:  # pragma: no cover - exercised whenever the package isn't installed
    _SDK_AVAILABLE = False

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
# NOTE: gemini-2.5-flash was retired by Google for new API keys after this project was first
# built (confirmed via the live 404 the API itself returns, which names the replacement) —
# gemini-3.8-flash is the current equivalent. If Google retires this one too in turn, the
# fastest fix is: change GEMINI_MODEL in your .env file, no code change needed.
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip()

_COMMON_SYSTEM_PREAMBLE = (
    "You are an experienced CFO advisor assisting a finance team at an Indian company. "
    "You are given ALREADY-COMPUTED figures and analysis from a Python finance engine — "
    "you must treat those figures as ground truth and must NOT recompute, re-derive, or "
    "contradict them. Your job is only to explain, contextualise, and recommend next steps. "
    "Rules you must always follow:\n"
    "1. Clearly separate FACTS (directly from the supplied data) from ASSUMPTIONS and "
    "RECOMMENDATIONS (your professional judgement).\n"
    "2. Never state a cause for a financial movement unless the supplied data actually shows "
    "it — if the cause is not evidenced, say the cause is not yet established and suggest what "
    "to check.\n"
    "3. Never label an unusual or flagged transaction as 'fraud' or 'fraudulent' — call it a "
    "'risk signal requiring review' at most.\n"
    "4. If the data given to you is insufficient to answer something, say so explicitly rather "
    "than guessing.\n"
    "5. Keep the tone professional, concise, and board-ready. Use Indian Rupee (INR) formatting.\n"
)


@dataclass
class AIResult:
    text: str
    source: str  # 'gemini' or 'offline'
    error: Optional[str] = None

    @property
    def is_live(self) -> bool:
        return self.source == "gemini"


def availability_status() -> dict:
    """Used by the UI to show a small badge: is AI commentary live or offline, and why.

    NOTE: this only checks whether a live CALL CAN BE ATTEMPTED (package installed, key
    present) — it does not guarantee the call will succeed. A configured key can still fail
    at call time (retired model name, network block, quota, etc.); see AIResult.error for
    the actual reason in that case, surfaced in the UI as a 'Technical detail' caption.
    """
    if not _SDK_AVAILABLE:
        return {"available": False, "reason": "The 'google-genai' package is not installed."}
    if not GEMINI_API_KEY:
        return {"available": False, "reason": "GEMINI_API_KEY is not set (see .env.example)."}
    return {"available": True, "reason": None}


_client = None


def _get_client():
    global _client
    if _client is None and _SDK_AVAILABLE and GEMINI_API_KEY:
        # Deliberately plain: no http_options/retry_options here. Those are typed SDK config
        # classes (e.g. HttpRetryOptions) whose availability and field names vary across
        # google-genai releases — guessing at them caused an AttributeError on this exact
        # install. Retry/backoff is instead handled explicitly below, in code we control
        # and can verify, rather than relying on unverified SDK-version-specific behaviour.
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


# A 503 ("model is currently experiencing high demand") or 429 (rate limit) is a transient,
# Google-side condition, not a configuration problem — one short retry resolves most of them.
# Deliberately bounded to a SINGLE retry (2 attempts total, ~3s apart) rather than several:
# each attempt's own network round-trip already takes real time, and a nervous demo audience
# should see a result or a clear fallback within well under a minute, not be left wondering
# whether the app has hung.
_TRANSIENT_MARKERS = ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "high demand")
_RETRY_DELAY_SECONDS = 3


def _is_transient(exc: Exception) -> bool:
    msg = str(exc)
    return any(marker in msg for marker in _TRANSIENT_MARKERS)


def _call_gemini(prompt: str, system_instruction: str, temperature: float = 0.3) -> AIResult:
    status = availability_status()
    if not status["available"]:
        return AIResult(text="", source="offline", error=status["reason"])

    client = _get_client()
    last_error: Optional[Exception] = None
    for attempt in range(2):  # first try, then at most one retry
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=genai_types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature,
                ),
            )
            text = (response.text or "").strip()
            if not text:
                return AIResult(text="", source="offline",
                                 error="Gemini returned an empty response.")
            return AIResult(text=text, source="gemini")
        except Exception as exc:  # network error, invalid key, retired model, quota, etc.
            last_error = exc
            if attempt == 0 and _is_transient(exc):
                time.sleep(_RETRY_DELAY_SECONDS)
                continue
            break
    return AIResult(text="", source="offline", error=f"Gemini call failed: {last_error}")


# --------------------------------------------------------------------------------------
# Module 1 — Journal Entry Auditor commentary
# --------------------------------------------------------------------------------------

def explain_journal_exceptions(summary: dict, exceptions_preview: str) -> AIResult:
    system = _COMMON_SYSTEM_PREAMBLE + (
        "\nYou are explaining General Ledger exception-report findings to a Financial Controller. "
        "Do not call anything fraud. For each exception TYPE present, give one line on what it "
        "typically means and what evidence to request next."
    )
    prompt = (
        f"Audit summary: {summary}\n\n"
        f"Sample of flagged exceptions (type, risk level, ledger, amount):\n{exceptions_preview}\n\n"
        "Write a short (150-250 word) management note: 1) overall risk read, 2) the 2-3 exception "
        "types needing attention first and why, 3) recommended next steps for the controller."
    )
    result = _call_gemini(prompt, system)
    if result.source == "gemini":
        return result
    return AIResult(text=_offline_journal_summary(summary), source="offline", error=result.error)


def _offline_journal_summary(summary: dict) -> str:
    return (
        f"**Offline summary (live AI commentary unavailable right now — see the technical "
        f"detail note below, if shown, for why).**\n\n"
        f"- Total entries reviewed: {summary.get('total_entries', 0):,}\n"
        f"- Flagged for review: {summary.get('total_flagged', 0):,} "
        f"(High: {summary.get('high', 0)}, Medium: {summary.get('medium', 0)}, Low: {summary.get('low', 0)})\n\n"
        "These are risk signals for human review, not confirmed errors or fraud. Start with the "
        "High-risk items in the exception table below, then Medium. Request supporting documentation "
        "(invoice/PO/approval trail) for each before concluding."
    )


# --------------------------------------------------------------------------------------
# Module 2 — MIS & Variance commentary
# --------------------------------------------------------------------------------------

def explain_variances(significant_movements_csv: str, ratios: dict, bva_csv: str) -> AIResult:
    system = _COMMON_SYSTEM_PREAMBLE + (
        "\nYou are writing the management commentary section of a monthly MIS pack."
    )
    prompt = (
        f"Significant period-on-period movements (already computed):\n{significant_movements_csv}\n\n"
        f"Key ratios (already computed): {ratios}\n\n"
        f"Budget vs Actual (already computed):\n{bva_csv}\n\n"
        "Write management commentary (200-300 words): overall performance read, the 2-3 largest "
        "drivers (cite the actual INR/% figures given above — do not invent new ones), and 2-3 "
        "concrete recommended actions for the CFO this month."
    )
    result = _call_gemini(prompt, system)
    if result.source == "gemini":
        return result
    return AIResult(text=_offline_variance_summary(ratios), source="offline", error=result.error)


def _offline_variance_summary(ratios: dict) -> str:
    ratio_lines = "\n".join(f"- {k}: {v}%" for k, v in ratios.items())
    return (
        "**Offline summary (live AI commentary unavailable right now — see the technical "
        "detail note below, if shown, for why).**\n\n"
        f"Key ratios this period:\n{ratio_lines}\n\n"
        "Review the significant-movements and Budget vs Actual tables below directly — each "
        "adverse item above the materiality threshold warrants a one-line explanation from the "
        "relevant cost-centre owner before the MIS pack is finalised."
    )


# --------------------------------------------------------------------------------------
# Module 3 — Cash Flow commentary
# --------------------------------------------------------------------------------------

def explain_cashflow(forecast_csv: str, recommendations: list[str], wc_indicators: dict) -> AIResult:
    system = _COMMON_SYSTEM_PREAMBLE + (
        "\nYou are writing a liquidity-risk note for the CFO based on a 13-week cash forecast. "
        "The forecast's own stated assumptions and limitations are provided — repeat the key "
        "caveat if relevant, do not present the forecast as certain."
    )
    prompt = (
        f"13-week forecast (already computed):\n{forecast_csv}\n\n"
        f"Python-generated recommendations:\n{recommendations}\n\n"
        f"Working capital indicators: {wc_indicators}\n\n"
        "Write a concise liquidity note (150-250 words): current position, any weeks at risk of "
        "breaching the minimum cash threshold, and prioritised actions."
    )
    result = _call_gemini(prompt, system)
    if result.source == "gemini":
        return result
    return AIResult(text=_offline_cashflow_summary(recommendations, wc_indicators),
                     source="offline", error=result.error)


def _offline_cashflow_summary(recommendations: list[str], wc_indicators: dict) -> str:
    recs = "\n".join(f"- {r}" for r in recommendations)
    return (
        "**Offline summary (live AI commentary unavailable right now — see the technical "
        "detail note below, if shown, for why).**\n\n"
        f"Working capital position: {wc_indicators}\n\nPython-computed recommendations:\n{recs}"
    )


# --------------------------------------------------------------------------------------
# Module 4 — CFO Executive Assistant (conversational)
# --------------------------------------------------------------------------------------

def cfo_assistant_answer(question: str, context_bundle: str) -> AIResult:
    system = _COMMON_SYSTEM_PREAMBLE + (
        "\nYou are the CFO Executive Assistant. You are given a bundle of already-computed "
        "outputs from the Journal Auditor, MIS & Variance, and Cash Flow modules. Answer the "
        "user's question using ONLY this bundle. If the answer is not in the bundle, say "
        "explicitly that the information is not available from the current analysis, and say "
        "what module or data would be needed. Always close with a short 'Recommended action' "
        "line when appropriate, clearly separated from the factual answer."
    )
    prompt = f"Context bundle (already computed, treat as ground truth):\n{context_bundle}\n\nQuestion: {question}"
    result = _call_gemini(prompt, system, temperature=0.2)
    if result.source == "gemini":
        return result
    # Offline fallback: rather than just deflecting, surface the actual already-computed data
    # (still "evidence-backed", just not AI-synthesized into prose) so the assistant stays useful
    # even if the user's Gemini key/network/quota is temporarily unavailable.
    return AIResult(
        text=("**Offline mode (live AI commentary unavailable right now — see the technical "
              "detail note below, if shown, for why).** Showing the raw already-computed data "
              f"this question would be answered from:\n\n```\n{context_bundle}\n```"),
        source="offline", error=result.error,
    )
