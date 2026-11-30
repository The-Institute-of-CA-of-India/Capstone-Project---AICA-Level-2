"""Start DocFlow: `python launcher.py`, `python -m docflow run`, or the packaged DocFlow.exe.

Opens the Streamlit app in the default browser. Data lives in a DocFlow_Data folder next to the program
(override with the DOCFLOW_HOME environment variable); the first start creates sample users and documents."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Imported here so the packager (PyInstaller) bundles the whole docflow package that app.py uses.
from docflow import (auth, backup, compliance, config, db, demo, documents, engine, pdfs, reports, scans,  # noqa: F401
                     storage, workflow)


def resource(name: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base / name)


def data_home() -> str:
    if os.environ.get("DOCFLOW_HOME"):
        return os.environ["DOCFLOW_HOME"]
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()
    return str(root / "DocFlow_Data")


def main() -> int:
    os.environ.setdefault("DOCFLOW_HOME", data_home())
    cred = Path.home() / ".streamlit" / "credentials.toml"      # stops Streamlit asking for an e-mail address
    if not cred.exists():
        cred.parent.mkdir(parents=True, exist_ok=True)
        cred.write_text('[general]\nemail = ""\n')
    from streamlit.web import cli as stcli
    sys.argv = [
        "streamlit", "run", resource("app.py"),
        "--server.port", os.environ.get("DOCFLOW_PORT", "8501"),
        "--server.fileWatcherType", "none",
        "--global.developmentMode", "false",
        "--browser.gatherUsageStats", "false",
        "--client.toolbarMode", "minimal",
        "--theme.base", "dark", "--theme.primaryColor", "#2ec4b6",
        "--theme.backgroundColor", "#0b1116", "--theme.secondaryBackgroundColor", "#121b22",
        "--theme.textColor", "#e6edf3",
    ]
    print(f"\n  DocFlow is starting...  Data folder: {os.environ['DOCFLOW_HOME']}\n"
          f"  Your browser opens automatically. Close this window to stop.\n")
    return stcli.main()


if __name__ == "__main__":
    sys.exit(main())
