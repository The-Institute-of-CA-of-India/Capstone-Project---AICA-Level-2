"""Claude API calls with structured output and error mapping."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Generic, TypeVar

import anthropic
from pydantic import BaseModel

from .config import Settings
from .errors import ApiError

log = logging.getLogger("insureguard.ai")

T = TypeVar("T", bound=BaseModel)

# Server-side refusal fallback: if the model declines for policy reasons, the
# API re-runs the request on the model's default fallback in the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class ClaudeResult(Generic[T]):
    output: T
    model: str
    request_id: str | None
    usage: dict


_client: anthropic.AsyncAnthropic | None = None


def get_claude() -> anthropic.AsyncAnthropic:
    """Shared async client. Credentials come from ANTHROPIC_API_KEY (or the SDK's other sources)."""
    global _client
    if _client is None:
        try:
            _client = anthropic.AsyncAnthropic(timeout=600.0, max_retries=2)
        except Exception:
            raise ApiError(503, "ai_not_configured", "Claude API credentials are not set. Add ANTHROPIC_API_KEY to the repo-root .env.")
    return _client


async def structured_call(
    client: anthropic.AsyncAnthropic,
    settings: Settings,
    *,
    system: str,
    user: str,
    output: type[T],
    label: str,
) -> ClaudeResult[T]:
    """One streamed request whose final text is parsed into `output`.

    Streaming avoids HTTP timeouts on long outputs; adaptive thinking is on by
    default for this model and effort sets its depth.
    """
    try:
        async with client.beta.messages.stream(
            model=settings.model,
            max_tokens=settings.max_output_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            thinking={"type": "adaptive"},
            output_config={"effort": settings.effort},
            output_format=output,
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            message = await stream.get_final_message()
    except anthropic.AuthenticationError:
        raise ApiError(503, "ai_not_configured", "The Claude API key is missing or invalid. Check ANTHROPIC_API_KEY.")
    except anthropic.PermissionDeniedError:
        raise ApiError(503, "ai_not_configured", "The Claude API key does not have access to this model.")
    except anthropic.RateLimitError as e:
        retry = e.response.headers.get("retry-after", "30")
        raise ApiError(429, "ai_rate_limited", "The Claude API is rate limiting requests. Try again shortly.", {"Retry-After": retry})
    except anthropic.BadRequestError as e:
        log.warning("%s: Claude rejected the request: %s", label, e.message)
        raise ApiError(502, "ai_request_rejected", f"The Claude API rejected the request: {e.message}")
    except anthropic.APIStatusError as e:
        log.warning("%s: Claude API error %s", label, e.status_code)
        raise ApiError(503, "ai_unavailable", f"The Claude API returned an error ({e.status_code}). Try again shortly.")
    except anthropic.APITimeoutError:
        raise ApiError(504, "ai_timeout", "The Claude API took too long to respond. Try again.")
    except anthropic.APIConnectionError:
        raise ApiError(503, "ai_unavailable", "Could not reach the Claude API. Check the network and try again.")
    except TypeError as e:
        # The SDK raises TypeError when it finds no credentials at all (no key, token or profile).
        if "authentication" not in str(e).lower():
            raise
        raise ApiError(503, "ai_not_configured", "Claude API credentials are not set. Add ANTHROPIC_API_KEY to the repo-root .env.")

    request_id = getattr(message, "_request_id", None)
    usage = {
        "input_tokens": message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
        "cache_read_input_tokens": message.usage.cache_read_input_tokens or 0,
    }
    log.info("%s: model=%s stop=%s usage=%s request_id=%s", label, message.model, message.stop_reason, usage, request_id)

    if message.stop_reason == "refusal":
        raise ApiError(422, "ai_refused", "Claude declined to process this document.")
    if message.stop_reason in ("max_tokens", "model_context_window_exceeded"):
        raise ApiError(502, "ai_output_truncated", "The analysis was cut off before it finished. The document may be too long.")
    parsed = message.parsed_output
    if parsed is None:
        raise ApiError(502, "ai_bad_output", "Claude's response could not be read as the expected JSON.")
    return ClaudeResult(output=parsed, model=message.model, request_id=request_id, usage=usage)
