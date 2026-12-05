"""Smoke test for a deployed InsureGuard (or a local one). Standard library only.

    python scripts/smoke_test.py --web https://insureguard.vercel.app --api https://insureguard-ai-api.onrender.com
    python scripts/smoke_test.py --web http://localhost:3000 --api http://127.0.0.1:8000

If the site has a password (SITE_PASSWORD on Vercel), set SITE_USERNAME and
SITE_PASSWORD in the shell first; they are only sent to --web.

No check calls Claude, so the run costs nothing. The checklist in
docs/deployment.md adds two manual checks that do (one question, one upload).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request

PAGES = ["/dashboard", "/policies", "/premium", "/claims", "/renewals", "/analyser", "/assistant"]
EVIL = "https://smoke-test.invalid"


class Result:
    def __init__(self) -> None:
        self.passed = 0
        self.failed: list[str] = []

    def check(self, ok: bool, label: str, detail: str = "") -> None:
        if ok:
            self.passed += 1
            print(f"  PASS  {label}")
        else:
            self.failed.append(label)
            print(f"  FAIL  {label}{f'  ({detail})' if detail else ''}")


def request(url: str, method: str = "GET", body: bytes | None = None, headers: dict[str, str] | None = None, timeout: int = 60):
    """(status, headers, body text). Never raises for an HTTP error status."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            text = e.read().decode("utf-8", "replace")
        except OSError:  # the server may close the connection after refusing (e.g. 413)
            text = ""
        return e.code, dict(e.headers), text
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        return 0, {}, str(getattr(e, "reason", e))


def head(h: dict[str, str], name: str) -> str:
    return next((v for k, v in h.items() if k.lower() == name.lower()), "")


def check_api(api: str, web: str, res: Result) -> None:
    print(f"\nAI API  {api}")
    status, _, text = request(f"{api}/health", timeout=90)  # a free Render service may take a minute to wake
    res.check(status == 200, "GET /health answers 200", f"status {status}: {text[:120]}")
    if status == 200:
        h = json.loads(text)
        res.check(h.get("anthropic_key_set") is True, "Claude API key is set on the server")
        res.check(h.get("supabase_configured") is True, "Supabase is configured on the server")

    status, hdrs, _ = request(f"{api}/extract-incident", "OPTIONS", headers={"Origin": web, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    res.check(head(hdrs, "access-control-allow-origin") == web, f"CORS allows the web app ({web})", f"status {status}, allow-origin '{head(hdrs, 'access-control-allow-origin')}'")
    status, hdrs, _ = request(f"{api}/extract-incident", "OPTIONS", headers={"Origin": EVIL, "Access-Control-Request-Method": "POST"})
    res.check(not head(hdrs, "access-control-allow-origin"), "CORS does not allow another site")

    empty = json.dumps({"subject": "", "body": ""}).encode()
    status, _, text = request(f"{api}/extract-incident", "POST", empty, {"Content-Type": "application/json", "Origin": EVIL})
    res.check(status == 403, "POST from another site is refused (403)", f"status {status}")
    status, _, text = request(f"{api}/extract-incident", "POST", empty, {"Content-Type": "application/json", "Origin": web})
    res.check(status == 400 and "email_empty" in text, "POST from the web app reaches validation (400 email_empty, no Claude call)", f"status {status}: {text[:120]}")
    status, _, _ = request(f"{api}/extract-incident", "POST", b"x", {"Content-Type": "application/json", "Content-Length": str(50 * 1024 * 1024)})
    res.check(status in (413, 0), "a declared 50 MB body is refused (413)", f"status {status}")


def check_web(web: str, res: Result) -> None:
    print(f"\nWeb app  {web}")
    user, password = os.environ.get("SITE_USERNAME", "insureguard"), os.environ.get("SITE_PASSWORD")
    auth = {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()} if password else {}

    status, _, _ = request(f"{web}/dashboard")
    if password:
        res.check(status == 401, "pages ask for the site password when none is sent (401)", f"status {status}")
    else:
        print("  note  SITE_PASSWORD not set in this shell: the password check is skipped")

    for page in PAGES:
        status, _, text = request(f"{web}{page}", headers=auth, timeout=90)
        res.check(status == 200 and "InsureGuard" in text, f"GET {page} answers 200", f"status {status}")
        if page == "/assistant" and status == 200:
            res.check("is not set" not in text and "not configured" not in text, "/assistant has its Claude key and Supabase settings")

    status, hdrs, text = request(f"{web}/claims/export", headers=auth, timeout=90)
    res.check(status == 200 and "text/csv" in head(hdrs, "content-type") and "claim" in text[:400].lower(), "claims CSV export downloads", f"status {status}")

    body = json.dumps({"messages": []}).encode()
    status, _, _ = request(f"{web}/api/assistant", "POST", body, {**auth, "Content-Type": "application/json", "Origin": EVIL, "Sec-Fetch-Site": "cross-site"})
    res.check(status == 403, "/api/assistant refuses another site (403)", f"status {status}")
    status, _, _ = request(f"{web}/api/assistant", "POST", body, {**auth, "Content-Type": "text/plain"})
    res.check(status == 415, "/api/assistant refuses a non-JSON body (415)", f"status {status}")
    status, _, text = request(f"{web}/api/assistant", "POST", body, {**auth, "Content-Type": "application/json"})
    res.check(status == 400, "/api/assistant validates the request (400 for an empty chat, no Claude call)", f"status {status}: {text[:120]}")

    status, hdrs, _ = request(f"{web}/dashboard", headers=auth)
    res.check(head(hdrs, "x-frame-options").upper() == "DENY" or web.startswith("http://localhost"), "security headers are sent (X-Frame-Options: DENY)", "only from vercel.json on Vercel")


def main() -> int:
    ap = argparse.ArgumentParser(description="InsureGuard deployment smoke test (no Claude calls).")
    ap.add_argument("--web", required=True, help="web app URL, e.g. https://insureguard.vercel.app")
    ap.add_argument("--api", required=True, help="AI API URL, e.g. https://insureguard-ai-api.onrender.com")
    args = ap.parse_args()
    web, api = args.web.rstrip("/"), args.api.rstrip("/")
    res = Result()
    check_api(api, web, res)
    check_web(web, res)
    print(f"\n{res.passed} passed, {len(res.failed)} failed")
    for f in res.failed:
        print(f"  - {f}")
    return 1 if res.failed else 0


if __name__ == "__main__":
    sys.exit(main())
