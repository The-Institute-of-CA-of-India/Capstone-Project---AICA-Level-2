import json
import os
from pathlib import Path

import streamlit as st

HOME = Path.home() / ".ai_agent"
SETTINGS = HOME / "settings.json"
CREDS = HOME / "credentials.json"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def _load() -> dict:
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def apply_saved_settings() -> None:
    data = _load()
    if data.get("gemini_api_key") and not os.environ.get("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = data["gemini_api_key"]
    os.environ.setdefault("GEMINI_MODEL", data.get("model") or DEFAULT_MODEL)


def ensure_setup() -> None:
    """Shows a first-time setup form until the key and credentials file exist."""
    apply_saved_settings()
    need_key = not os.environ.get("GEMINI_API_KEY")
    need_creds = not CREDS.exists()
    if not (need_key or need_creds):
        return

    st.title("First-time setup")
    st.write("Two quick things are needed once. They are saved on this computer only.")

    with st.form("setup_form"):
        key = None
        upload = None
        if need_key:
            key = st.text_input("Your Gemini API key", type="password")
        if need_creds:
            upload = st.file_uploader(
                "Google credentials file (credentials.json) given to you", type=["json"]
            )
        saved = st.form_submit_button("Save and start")

    if saved:
        errors = []
        if need_key and not (key or "").strip():
            errors.append("Please paste your Gemini API key.")
        creds_text = None
        if need_creds:
            if upload is None:
                errors.append("Please choose the credentials.json file.")
            else:
                creds_text = upload.getvalue().decode("utf-8", errors="ignore")
                try:
                    if "installed" not in json.loads(creds_text):
                        errors.append("That file does not look like a Google credentials file.")
                except Exception:
                    errors.append("That file could not be read. Please choose credentials.json.")
        if errors:
            for e in errors:
                st.error(e)
        else:
            HOME.mkdir(parents=True, exist_ok=True)
            if need_key:
                data = _load()
                data["gemini_api_key"] = key.strip()
                SETTINGS.write_text(json.dumps(data), encoding="utf-8")
            if need_creds:
                CREDS.write_text(creds_text, encoding="utf-8")
            st.rerun()

    st.stop()