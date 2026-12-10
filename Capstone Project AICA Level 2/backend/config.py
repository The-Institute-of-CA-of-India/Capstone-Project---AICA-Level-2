"""Application configuration settings for Bharat TaxPlanner."""

from pathlib import Path
import os
import secrets

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

# Store SQLite outside OneDrive-synced project folders on Windows to prevent sync-lock corruption
_local_app_data = os.environ.get("LOCALAPPDATA")
RUNTIME_DATA_DIR = (
    Path(_local_app_data) / "BharatTaxPlanner"
    if _local_app_data
    else BASE_DIR / "data"
)

DB_PATH = Path(os.environ.get("TAXPLANNER_DB_PATH", str(RUNTIME_DATA_DIR / "taxplanner.db")))
SECRET_FILE = RUNTIME_DATA_DIR / ".session_secret"

SESSION_COOKIE_NAME = "btp_session"
SESSION_TTL_DAYS = 14


def get_session_secret() -> str:
    """Return persistent signing secret for session cookies."""
    env_secret = os.environ.get("TAXPLANNER_SECRET_KEY")
    if env_secret:
        return env_secret
    RUNTIME_DATA_DIR.mkdir(parents=True, exist_ok=True)
    if SECRET_FILE.exists():
        return SECRET_FILE.read_text(encoding="utf-8").strip()
    secret = secrets.token_hex(32)
    SECRET_FILE.write_text(secret, encoding="utf-8")
    return secret
