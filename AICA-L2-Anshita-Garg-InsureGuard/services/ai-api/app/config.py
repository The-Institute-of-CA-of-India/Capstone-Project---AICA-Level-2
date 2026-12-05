"""Settings, read from the environment or the repo-root .env (never printed or logged)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .security import parse_origins

# In the repo, services/ai-api/app/config.py -> the repo root is three levels up.
# In a container only services/ai-api is copied, so there may be no such folder:
# then there is no .env file to read and settings come from the environment.
_PARENTS = Path(__file__).resolve().parents
REPO_ROOT: Path | None = _PARENTS[3] if len(_PARENTS) > 3 else None


def _load_dotenv() -> None:
    """Copy non-empty KEY=value lines from the repo-root .env into os.environ.

    Variables already set in the environment win, so a shell export overrides
    the file. Empty values are skipped, so "ANTHROPIC_API_KEY=" in .env does not
    mask credentials from elsewhere.
    """
    env = REPO_ROOT / ".env" if REPO_ROOT else None
    if env is None or not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if value and not os.environ.get(key):
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    model: str
    effort: str
    max_upload_bytes: int
    max_pages: int
    max_output_tokens: int
    cors_origins: tuple[str, ...]
    supabase_url: str | None
    supabase_service_key: str | None

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)

    @property
    def anthropic_key_present(self) -> bool:
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


@lru_cache
def get_settings() -> Settings:
    _load_dotenv()
    origins = os.environ.get("AI_API_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return Settings(
        model=os.environ.get("AI_API_MODEL", "claude-opus-5-5"),
        effort=os.environ.get("AI_API_EFFORT", "high"),
        max_upload_bytes=int(os.environ.get("AI_API_MAX_UPLOAD_MB", "10")) * 1024 * 1024,
        max_pages=int(os.environ.get("AI_API_MAX_PAGES", "300")),
        max_output_tokens=int(os.environ.get("AI_API_MAX_OUTPUT_TOKENS", "32000")),
        cors_origins=parse_origins(origins),
        supabase_url=os.environ.get("SUPABASE_URL") or None,
        supabase_service_key=os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or None,
    )
