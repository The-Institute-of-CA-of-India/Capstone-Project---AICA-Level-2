"""Extract GST invoice fields from a PDF or image using the Claude API.

The model is asked to call the `record_invoice` tool. Claude Sonnet 5.5 rejects a
forced tool_choice ({"type": "tool"}) with HTTP 400, so instead the tool is marked
`strict` (its input must match the schema exactly), tool_choice is "auto" with
parallel calls disabled, and the prompt requires exactly one call. If no call comes
back, extract_invoice raises.
"""
import base64
import time

import anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5-5"

IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
PDF_TYPE = "application/pdf"
SUPPORTED_TYPES = IMAGE_TYPES | {PDF_TYPE}

FIELDS = [
    "vendor_name", "vendor_gstin", "buyer_gstin", "invoice_no", "invoice_date",
    "taxable_value", "cgst", "sgst", "igst", "total", "description",
]

RECORD_INVOICE_TOOL = {
    "name": "record_invoice",
    "description": "Record the fields of one GST tax invoice exactly as printed on it.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": FIELDS,
        "properties": {
            "vendor_name": {"type": "string",
                            "description": "Supplier's legal/trade name."},
            "vendor_gstin": {"type": "string",
                             "description": "Supplier's 15-character GSTIN as printed, "
                                            "or empty string if absent."},
            "buyer_gstin": {"type": "string",
                            "description": "Recipient's 15-character GSTIN as printed, "
                                           "or empty string if absent."},
            "invoice_no": {"type": "string", "description": "Invoice number as printed."},
            "invoice_date": {"type": "string",
                             "description": "Invoice date in YYYY-MM-DD format."},
            "taxable_value": {"type": "number",
                              "description": "Total taxable value before GST, in INR."},
            "cgst": {"type": "number", "description": "Total CGST in INR; 0 if none."},
            "sgst": {"type": "number",
                     "description": "Total SGST/UTGST in INR; 0 if none."},
            "igst": {"type": "number", "description": "Total IGST in INR; 0 if none."},
            "total": {"type": "number",
                      "description": "Grand total / invoice value as printed, in INR."},
            "description": {"type": "string",
                            "description": "One-line summary of the goods/services billed."},
        },
    },
}

PROMPT = (
    "Extract the fields of this GST tax invoice by calling the record_invoice tool "
    "exactly once. Copy values exactly as printed on the document - do not correct, "
    "recompute or validate anything, even if the figures look inconsistent. Amounts "
    "are plain numbers without commas or currency symbols. Use 0 for any tax that is "
    "not charged and an empty string for any text field that is not present."
)

# Rate-limit (429), overload (529), 5xx and connection errors are retried by the SDK
# with exponential backoff (about 0.5 s, 1 s, 2 s plus jitter), honouring the API's
# retry-after header when it sends one.
MAX_RETRIES = 3

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        # Reads ANTHROPIC_API_KEY from the environment (.env is loaded above).
        _client = anthropic.Anthropic(max_retries=MAX_RETRIES)
    return _client


class ExtractionError(Exception):
    """The model did not return a usable record_invoice call (a problem with this file)."""


class ApiConfigError(Exception):
    """The API key is missing, invalid or lacks permission. Every call will fail."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind  # "missing_key" | "invalid_key" | "no_permission"


class ApiBusyError(Exception):
    """Rate limit, overload or connection failure that persisted after the retries."""


def _call_api(**request):
    """Make one Messages API call, turning account/availability errors into our types."""
    try:
        return _get_client().beta.messages.create(**request)
    except TypeError as exc:
        # Raised by the SDK before sending when no API key or other credential is set.
        if "authentication" in str(exc).lower():
            raise ApiConfigError(
                "missing_key",
                "No Claude API key found. Add ANTHROPIC_API_KEY to the .env file and "
                "restart the server.") from exc
        raise
    except anthropic.AuthenticationError as exc:
        raise ApiConfigError(
            "invalid_key",
            "The Claude API key was rejected (invalid or revoked). Update "
            "ANTHROPIC_API_KEY in the .env file and restart the server.") from exc
    except anthropic.PermissionDeniedError as exc:
        raise ApiConfigError(
            "no_permission",
            "The Claude API key does not have permission for this model or "
            "workspace.") from exc
    except anthropic.RateLimitError as exc:
        raise ApiBusyError(
            f"Claude API rate limit reached (still limited after {MAX_RETRIES} retries). "
            f"Wait a minute and upload this file again.") from exc
    except anthropic.OverloadedError as exc:
        raise ApiBusyError(
            f"Claude API is temporarily overloaded (still overloaded after "
            f"{MAX_RETRIES} retries). Upload this file again shortly.") from exc
    except anthropic.InternalServerError as exc:
        raise ApiBusyError(
            f"Claude API server error ({exc.status_code}) after {MAX_RETRIES} retries. "
            f"Upload this file again shortly.") from exc
    except anthropic.APIConnectionError as exc:
        raise ApiBusyError(
            "Could not reach the Claude API (network error or timeout). Check the "
            "internet connection and upload this file again.") from exc


_status_cache: dict = {"ok_until": 0.0}


def api_status() -> dict:
    """Check the API key with a free Models API call. Success is cached for 5 minutes."""
    if time.monotonic() < _status_cache["ok_until"]:
        return {"ok": True}
    try:
        _get_client().with_options(max_retries=1, timeout=15).models.list(limit=1)
    except TypeError as exc:
        if "authentication" not in str(exc).lower():
            raise
        return {"ok": False, "kind": "missing_key",
                "message": "No Claude API key found. Add ANTHROPIC_API_KEY to the .env "
                           "file and restart the server."}
    except anthropic.AuthenticationError:
        return {"ok": False, "kind": "invalid_key",
                "message": "The Claude API key was rejected (invalid or revoked). Update "
                           "ANTHROPIC_API_KEY in the .env file and restart the server."}
    except anthropic.PermissionDeniedError:
        return {"ok": False, "kind": "no_permission",
                "message": "The Claude API key does not have permission to use the API."}
    except (anthropic.APIConnectionError, anthropic.APIStatusError):
        return {"ok": False, "kind": "unreachable",
                "message": "Could not reach the Claude API to check the key. Uploads may "
                           "fail until the connection is restored."}
    _status_cache["ok_until"] = time.monotonic() + 300
    return {"ok": True}


def extract_invoice(file_bytes: bytes, media_type: str) -> dict:
    """Send a PDF or image to Claude and return the invoice fields as a dict."""
    media_type = (media_type or "").lower()
    if media_type == "image/jpg":
        media_type = "image/jpeg"
    if media_type not in SUPPORTED_TYPES:
        raise ValueError(f"Unsupported media type: {media_type!r}. "
                         f"Use PDF, JPEG, PNG, GIF or WebP.")
    if not file_bytes:
        raise ValueError("File is empty.")

    data = base64.standard_b64encode(file_bytes).decode("ascii")
    block_type = "document" if media_type == PDF_TYPE else "image"
    file_block = {"type": block_type,
                  "source": {"type": "base64", "media_type": media_type, "data": data}}

    response = _call_api(
        model=MODEL,
        max_tokens=16000,
        # If a safety classifier declines, the API re-runs the request on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        tools=[RECORD_INVOICE_TOOL],
        tool_choice={"type": "auto", "disable_parallel_tool_use": True},
        messages=[{"role": "user",
                   "content": [file_block, {"type": "text", "text": PROMPT}]}],
    )

    if response.stop_reason == "refusal":
        category = getattr(response.stop_details, "category", None)
        raise ExtractionError(f"Model declined the request (category: {category}).")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("Response was cut off (max_tokens reached).")

    for block in response.content:
        if block.type == "tool_use" and block.name == "record_invoice":
            return {field: block.input.get(field) for field in FIELDS}

    raise ExtractionError(
        f"Model did not call record_invoice (stop_reason={response.stop_reason}).")


REMARK_SYSTEM = (
    "You are an audit senior writing remarks in a vouching working paper for GST "
    "purchase invoices. Write exactly one line of at most 30 words: state the "
    "exception and the follow-up action, in terse working-paper style. Use only the "
    "facts given. No preamble, no quotation marks, no markdown."
)


def generate_remark(fields: dict, flags: list[dict]) -> str:
    """One short Claude call that turns the check results into a one-line audit remark."""
    facts = "\n".join(f"{k}: {fields.get(k)}" for k in FIELDS)
    issues = "\n".join(f"- [{f['code']}] {f['message']}" for f in flags)
    response = _call_api(
        model=MODEL,
        max_tokens=2000,
        # A one-line rewrite of known facts needs no reasoning: thinking off, low effort.
        thinking={"type": "between_tools"},
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=REMARK_SYSTEM,
        messages=[{"role": "user",
                   "content": f"Invoice:\n{facts}\n\nExceptions found:\n{issues}"}],
    )
    if response.stop_reason == "refusal":
        raise ExtractionError("Model declined to write the remark.")
    text = " ".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise ExtractionError(f"Empty remark (stop_reason={response.stop_reason}).")
    return text.splitlines()[0].strip()
