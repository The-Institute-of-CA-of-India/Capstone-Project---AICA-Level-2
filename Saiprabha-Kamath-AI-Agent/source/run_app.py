import os
import sys

# These imports make sure the packaging tool includes the assistant's code.
import ai_agent_app.web_agent  # noqa: F401
import ai_agent_app.setup_gate  # noqa: F401

def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


if __name__ == "__main__":
    base = app_dir()
    os.chdir(base)
    from streamlit.web import cli as stcli

    sys.argv = [
        "streamlit", "run", os.path.join(base, "web_app.py"),
        "--global.developmentMode=false",
        "--browser.gatherUsageStats=false",
        "--server.headless=false",
        "--server.address=localhost",
    ]
    sys.exit(stcli.main())