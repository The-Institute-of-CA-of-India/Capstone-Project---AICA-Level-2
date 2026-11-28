import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.routes import health, tts, stt, patients, logs, auth

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure media directories exist and database tables are created
    logger.info("Initializing MediBuddy Backend service...")
    media_dir = settings.media_path
    logger.info(f"Media storage initialized at: {media_dir.resolve()}")
    if settings.should_clean_data:
        logger.warning("CLEAN_DATA_ON_START is active: starting with a completely clean slate!")
    try:
        init_db()
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
    yield
    # Shutdown actions if any
    logger.info("Shutting down MediBuddy Backend service.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Multilingual Elderly Medicine & Care Voice Assistant Backend with Sarvam AI Integration",
    lifespan=lifespan
)

# Enable CORS for Next.js frontend and n8n webhooks
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static media directory for WhatsApp audio streaming
app.mount("/media", StaticFiles(directory=str(settings.media_path)), name="media")

# Register routers
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(tts.router)
app.include_router(stt.router)
app.include_router(patients.router)
app.include_router(logs.router)


@app.get("/")
def root():
    return {
        "message": "Welcome to MediBuddy Voice Assistant API",
        "docs_url": "/docs",
        "health_check": "/api/health",
        "version": settings.VERSION
    }
