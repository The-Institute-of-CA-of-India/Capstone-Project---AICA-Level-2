"""SQLite database initialization and connection helpers."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator

from backend import config


def get_db_path() -> Path:
    """Resolve current database path dynamically (supports test overrides)."""
    import os
    override = os.environ.get("TAXPLANNER_DB_PATH")
    return Path(override) if override else config.DB_PATH


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection and commit/close cleanly."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create database schema if it does not already exist."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'family',
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS family_plans (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                client_code TEXT NOT NULL DEFAULT '',
                fy TEXT NOT NULL,
                ay TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS assessees (
                id TEXT NOT NULL,
                plan_id TEXT NOT NULL REFERENCES family_plans(id) ON DELETE CASCADE,
                sort_order INTEGER NOT NULL DEFAULT 0,
                name TEXT NOT NULL,
                type TEXT NOT NULL DEFAULT 'individual',
                age INTEGER NOT NULL DEFAULT 30,
                selected_regime TEXT NOT NULL DEFAULT 'auto',
                data_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (plan_id, id)
            );

            CREATE TABLE IF NOT EXISTS plan_snapshots (
                id TEXT PRIMARY KEY,
                plan_id TEXT NOT NULL REFERENCES family_plans(id) ON DELETE CASCADE,
                label TEXT NOT NULL,
                fy TEXT NOT NULL,
                ay TEXT NOT NULL,
                assessees_json TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
            CREATE INDEX IF NOT EXISTS idx_plans_user ON family_plans(user_id);
            CREATE INDEX IF NOT EXISTS idx_assessees_plan ON assessees(plan_id, sort_order);
            CREATE INDEX IF NOT EXISTS idx_snapshots_plan ON plan_snapshots(plan_id, created_at);
            """
        )
