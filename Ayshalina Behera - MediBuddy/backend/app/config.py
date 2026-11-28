import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App
    PROJECT_NAME: str = "MediBuddy Backend Service"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    BACKEND_BASE_URL: str = os.getenv("RENDER_EXTERNAL_URL") or "http://localhost:8000"

    # Sarvam AI
    SARVAM_API_KEY: str = ""
    SARVAM_TTS_URL: str = "https://api.sarvam.ai/text-to-speech"
    SARVAM_STT_URL: str = "https://api.sarvam.ai/speech-to-text"
    SARVAM_TTS_MODEL: str = "bulbul:v3"
    SARVAM_STT_MODEL: str = "saaras:v4"
    SARVAM_DEFAULT_SPEAKER: str = "meera"

    # WhatsApp API (WAHA)
    WAHA_URL: str = "http://localhost:3000"
    WAHA_API_KEY: str = ""

    # Database
    DATABASE_URL: str = "sqlite:///./medibuddy.db"

    # Data cleanup / clean slate on start
    CLEAN_DATA_ON_START: bool = False
    CLEAN_SLATE: bool = False
    RESET_DATA_ON_START: bool = False

    # Media storage directory
    MEDIA_DIR: str = "./media"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def should_clean_data(self) -> bool:
        return bool(self.CLEAN_DATA_ON_START or self.CLEAN_SLATE or self.RESET_DATA_ON_START)

    @property
    def has_valid_sarvam_key(self) -> bool:
        return bool(self.SARVAM_API_KEY and self.SARVAM_API_KEY.strip() and self.SARVAM_API_KEY != "your_sarvam_api_key_here")

    @property
    def media_path(self) -> Path:
        p = Path(self.MEDIA_DIR)
        p.mkdir(parents=True, exist_ok=True)
        (p / "reminders").mkdir(parents=True, exist_ok=True)
        (p / "incoming").mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
