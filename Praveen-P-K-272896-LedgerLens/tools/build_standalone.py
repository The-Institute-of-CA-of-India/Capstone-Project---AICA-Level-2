"""
Builds a single-file copy of the dashboard.

A browser will not fetch a local JSON file from the file system, so the ordinary
dashboard needs a small web server running beside it. This script folds the
stylesheet, the script and the scrutiny output into one HTML file that opens by
double-clicking, with nothing else running. Useful for sending the result to a
client or a partner who only wants to look at it.

Run after the engine:  python tools/build_standalone.py
Produces:              LedgerLens Dashboard.html
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUTPUT = ROOT / "LedgerLens Dashboard.html"


def main() -> None:
    findings_path = WEB / "data" / "findings.json"
    if not findings_path.exists():
        raise SystemExit(
            "No findings file yet. Run the engine first:\n"
            "    python -m ledgerlens.cli"
        )

    html = (WEB / "index.html").read_text(encoding="utf-8")
    styles = (WEB / "styles.css").read_text(encoding="utf-8")
    script = (WEB / "app.js").read_text(encoding="utf-8")
    findings = json.loads(findings_path.read_text(encoding="utf-8"))

    # Guard the closing script tag so the JSON cannot end the block early.
    payload = json.dumps(findings, ensure_ascii=False).replace("</", "<\\/")

    html = html.replace(
        '<link rel="stylesheet" href="styles.css">',
        f"<style>\n{styles}\n</style>",
    )
    html = html.replace('<link rel="manifest" href="manifest.webmanifest">', "")
    html = html.replace(
        '<script src="app.js"></script>',
        f"<script>\nwindow.__LEDGERLENS_DATA__ = {payload};\n</script>\n"
        f"<script>\n{script}\n</script>",
    )

    # The service worker needs a server, so it has no place in a single file.
    start = html.find('<script>\n  if ("serviceWorker"')
    if start != -1:
        end = html.find("</script>", start) + len("</script>")
        html = html[:start] + html[end:]

    OUTPUT.write_text(html, encoding="utf-8")
    size = OUTPUT.stat().st_size / 1024
    print(f"Wrote {OUTPUT.name} ({size:.0f} KB). Double-click it to open.")


if __name__ == "__main__":
    main()
