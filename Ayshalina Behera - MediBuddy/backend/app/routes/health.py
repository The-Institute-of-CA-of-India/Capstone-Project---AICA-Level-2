from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.config import settings
from app.database import get_db
from app.services.audio import is_ffmpeg_available

router = APIRouter(tags=["Health"])


@router.get("/api/health")
def healthcheck(db: Session = Depends(get_db)):
    # Check DB
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    ffmpeg_ok = is_ffmpeg_available()

    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "database_connected": db_ok,
        "ffmpeg_available": ffmpeg_ok,
        "sarvam_ai_configured": settings.has_valid_sarvam_key,
        "sarvam_models": {
            "tts": settings.SARVAM_TTS_MODEL,
            "stt": settings.SARVAM_STT_MODEL
        },
        "waha_url": settings.WAHA_URL
    }
