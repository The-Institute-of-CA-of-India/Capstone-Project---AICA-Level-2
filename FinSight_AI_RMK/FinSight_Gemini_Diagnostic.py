r"""One-time Gemini connectivity diagnostic for FinSight AI.
No client data, no persistent API keys, no extra packages.
Run in the project folder: .venv\Scripts\python.exe FinSight_Gemini_Diagnostic.py
"""
import getpass
import json
import re
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://generativelanguage.googleapis.com/v1beta"
RECOMMENDED = "gemini-helium"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def redact(text, key):
    s = str(text)
    if key:
        s = s.replace(key, "[redacted API key]")
    s = re.sub(r"AIza[A-Za-z0-9_-]{20,}", "[redacted API key]", s)
    s = re.sub(r"(?i)([?&]key=)[^&\s]+", r"\1[redacted]", s)
    s = re.sub(r"(?i)(projects/)[a-z0-9_-]+", r"\1[redacted]", s)
    return s[:1500]

def request(key, path, payload=None):
    headers = {"Accept": "application/json", "x-goog-api-key": key}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, headers=headers, data=body)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read(2_000_000))
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read(300_000)).get("error", {})
            detail = (str(err.get("status", "")) + " " + str(err.get("message", ""))).strip()
        except Exception:
            detail = str(exc.reason)
        print("HTTP status:", exc.code)
        print("Google response:", redact(detail or "(empty error response)", key))
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        print("Network/response error:", redact(str(exc), key))
        return None, None

def main():
    print("FinSight AI - Gemini API diagnostic")
    print("This checks Google model listing and optionally one short generation request.")
    print("No financial data is transmitted. A generation request may count against your quota or incur charges on a billed project.")
    key = getpass.getpass("Enter your Google AI Studio API key (hidden): ").strip()
    if not key:
        print("No API key entered.")
        return
    print("\n1. Testing model-list access...")
    status, reply = request(key, "/models?pageSize=100")
    if status != 200 or not isinstance(reply, dict):
        print("FAIL: Model list access. Share the HTTP status and redacted Google response only.")
        return
    print("PASS: Model listing returned HTTP 200.")
    models = []
    for m in reply.get("models", []):
        name = m.get("name", "").removeprefix("models/")
        if ("generateContent" in m.get("supportedGenerationMethods", []) and name.startswith("gemini")
            and not re.search(r"audio|tts|embedding|image|robotics|live", name, re.I)):
            models.append(name)
    print("Listed text-capable candidates:", ", ".join(models) or "(none on this page)")
    default = RECOMMENDED if RECOMMENDED in models else next(
        (m for m in models if "flash" in m and not re.search(r"preview|experimental|exp-", m)), RECOMMENDED)
    print("\n2. Optional short generation test.")
    selected = input("Enter model ID or press Enter for " + default + ": ").strip().removeprefix("models/") or default
    if not re.fullmatch(r"[A-Za-z0-9._-]+", selected):
        print("Invalid model ID.")
        return
    if input("Send a tiny test request to Google? Type YES to continue: ").strip().upper() != "YES":
        print("Generation test skipped. No generation request made.")
        return
    status, reply = request(key, "/models/" + selected + ":generateContent", {
        "systemInstruction":{"parts":[{"text":"Respond briefly."}]},
        "contents":[{"role":"user","parts":[{"text":"Reply with only the words: Connection OK."}]}],
        "generationConfig":{"temperature":0.2,"maxOutputTokens":256}
    })
    if status == 200 and isinstance(reply, dict):
        output = " ".join(str(p.get("text", "")) for c in reply.get("candidates", [])
                          for p in c.get("content", {}).get("parts", []) if not p.get("thought"))
        print("PASS: Generation returned HTTP 200.")
        print("Model ID:", selected)
        print("Text:", redact(output or "(No visible text; check finish reason.)", key))
        print("Use this model ID in FinSight's Gemini model field and try Ask Gemini.")
    else:
        print("FAIL: Generation request. Share the HTTP status and redacted Google response only.")
    print("\nNo API key has been saved or displayed.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")
