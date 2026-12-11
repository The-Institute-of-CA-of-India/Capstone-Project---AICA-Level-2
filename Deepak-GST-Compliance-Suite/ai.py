"""Optional Gemini features. The app works fully without an API key (except Invoice Reader)."""
import json
import os
from google import genai
from google.genai import errors, types

# Google retires model names from time to time. Override without editing code:
#   set GEMINI_MODEL=<model-name>   (or type it in the app sidebar)
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

INVOICE_PROMPT = (
    "You are an assistant for a Chartered Accountant. Extract fields from this Indian GST tax invoice. "
    "Return ONLY JSON with keys: GSTIN (supplier), Vendor Name, Invoice No, Invoice Date (DD-MM-YYYY), "
    "Taxable Value, IGST, CGST, SGST (numbers, 0 if absent). Do not guess; use null if unreadable."
)


def _candidates(client, preferred: str) -> list[str]:
    """Preferred model first, then any other available 'flash' models (auto-recovery)."""
    names = [preferred]
    try:
        for m in client.models.list():
            n = m.name.split("/")[-1]
            actions = getattr(m, "supported_actions", None) or ["generateContent"]
            if "flash" in n and "generateContent" in actions and n not in names:
                names.append(n)
    except Exception:
        pass
    return names


def _generate(api_key: str, contents, config=None, model: str | None = None):
    client = genai.Client(api_key=api_key)
    last = None
    tried = _candidates(client, model or DEFAULT_MODEL)[:4]
    for name in tried:
        try:
            return client.models.generate_content(model=name, contents=contents, config=config)
        except errors.ClientError as e:
            if getattr(e, "code", None) == 404:  # model retired / unavailable -> try next
                last = e
                continue
            raise
    raise RuntimeError(f"No working Gemini model found (tried: {', '.join(tried)}). Last error: {last}")


def read_invoice(api_key: str, data: bytes, mime: str, model: str | None = None) -> dict:
    r = _generate(
        api_key,
        [types.Part.from_bytes(data=data, mime_type=mime), INVOICE_PROMPT],
        types.GenerateContentConfig(response_mime_type="application/json"),
        model,
    )
    return json.loads(r.text)


def polish_message(api_key: str, draft: str, model: str | None = None) -> str:
    r = _generate(
        api_key,
        "Polish this vendor message for a professional but friendly tone. Keep all invoice numbers and "
        "amounts exactly unchanged. Return only the message.\n\n" + draft,
        None, model,
    )
    return r.text
