"""Settings from the environment or the repo's .env files (values are never printed or logged).

SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY come from the repo-root .env, as
for the AI API. The key stays inside this local server process; the tools only
ever read (select), never write.

INSUREGUARD_AS_OF (YYYY-MM-DD) is the as-at date for "days left" and claim
ages, as in the web app. It is read from the environment, then the repo-root
.env, then apps/web/.env.local; without it, today's date in India is used.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
IST = timezone(timedelta(hours=5, minutes=30))


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            values[key.strip()] = value
    return values


@dataclass(frozen=True)
class Settings:
    supabase_url: str | None
    supabase_key: str | None
    as_of_setting: str | None

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    def as_of(self) -> date:
        """The as-at date: INSUREGUARD_AS_OF if valid, else today in India."""
        if self.as_of_setting and re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.as_of_setting):
            try:
                return date.fromisoformat(self.as_of_setting)
            except ValueError:
                pass
        return datetime.now(IST).date()


@lru_cache
def get_settings() -> Settings:
    root = _read_env_file(REPO_ROOT / ".env")
    web = _read_env_file(REPO_ROOT / "apps" / "web" / ".env.local")

    def pick(key: str, *sources: dict[str, str]) -> str | None:
        if os.environ.get(key):
            return os.environ[key]
        for src in sources:
            if src.get(key):
                return src[key]
        return None

    return Settings(
        supabase_url=pick("SUPABASE_URL", root),
        supabase_key=pick("SUPABASE_SERVICE_ROLE_KEY", root),
        as_of_setting=pick("INSUREGUARD_AS_OF", root, web),
    )
