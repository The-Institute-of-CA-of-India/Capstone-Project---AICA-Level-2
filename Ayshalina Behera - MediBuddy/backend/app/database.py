import time
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

logger = logging.getLogger(__name__)

# Handle SQLite vs Postgres connection args
connect_args = {}
db_url = settings.DATABASE_URL
if db_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
elif db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)
elif db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)

engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def cleanup_media_storage():
    """Remove cached audio files from media folders to start with a clean slate."""
    try:
        media_p = settings.media_path
        cleaned_files = 0
        for subfolder in ["reminders", "incoming"]:
            target_dir = media_p / subfolder
            if target_dir.exists():
                for item in target_dir.iterdir():
                    if item.is_file() and not item.name.startswith("."):
                        try:
                            item.unlink(missing_ok=True)
                            cleaned_files += 1
                        except Exception as file_err:
                            logger.warning(f"Could not delete media file {item}: {file_err}")
        logger.info(f"Media storage cleaned up: removed {cleaned_files} audio file(s).")
    except Exception as e:
        logger.warning(f"Error while cleaning media storage: {e}")


def reset_db():
    """Drop all tables in the database to start with a clean slate."""
    from app.models import db_models  # noqa: F401
    from sqlalchemy import MetaData

    logger.warning("Cleaning up database: dropping all tables for a clean slate...")
    try:
        meta = MetaData()
        meta.reflect(bind=engine)
        meta.drop_all(bind=engine)
    except Exception as reflect_err:
        logger.warning(f"Metadata reflection drop failed ({reflect_err}), falling back to Base.metadata...")
        try:
            Base.metadata.drop_all(bind=engine)
        except Exception as drop_err:
            logger.warning(f"Base.metadata.drop_all failed ({drop_err}), dropping tables with direct SQL...")
            is_postgres = engine.dialect.name == "postgresql"
            cascade = " CASCADE" if is_postgres else ""
            with engine.connect() as conn:
                for table in reversed(Base.metadata.sorted_tables):
                    try:
                        conn.execute(text(f"DROP TABLE IF EXISTS {table.name}{cascade}"))
                        conn.commit()
                    except Exception as sql_err:
                        logger.warning(f"Failed to drop table {table.name}: {sql_err}")
    logger.info("All existing database tables dropped successfully.")


def init_db(max_retries: int = 5, retry_delay: float = 2.0, clean_data: bool = None):
    from app.models import db_models  # noqa: F401

    should_clean = settings.should_clean_data if clean_data is None else clean_data
    has_cleaned = False

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Connecting to database (attempt {attempt}/{max_retries})...")

            if should_clean and not has_cleaned:
                logger.warning("CLEAN_DATA_ON_START is enabled: Cleaning up data to start with a clean slate...")
                reset_db()
                cleanup_media_storage()
                has_cleaned = True

            Base.metadata.create_all(bind=engine)

            # Safe incremental column migrations
            with engine.connect() as conn:
                try:
                    conn.execute(text("ALTER TABLE schedules ADD COLUMN frequency_times_per_day INTEGER DEFAULT 1"))
                    conn.commit()
                except Exception:
                    pass
                try:
                    conn.execute(text("ALTER TABLE schedules ADD COLUMN interval_hours INTEGER"))
                    conn.commit()
                except Exception:
                    pass
                try:
                    conn.execute(text("ALTER TABLE patients ADD COLUMN user_id VARCHAR(36)"))
                    conn.commit()
                except Exception:
                    pass

            logger.info("Database initialized and tables verified successfully.")
            return
        except Exception as e:
            if attempt < max_retries:
                logger.warning(f"Database connection not ready yet ({e}). Retrying in {retry_delay}s...")
                time.sleep(retry_delay)
            else:
                logger.error(f"Failed to connect to database after {max_retries} attempts: {e}")
                raise
