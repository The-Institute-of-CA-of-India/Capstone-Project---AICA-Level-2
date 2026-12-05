"""
Local persistence layer — SQLite by default (zero setup, stdlib only), with an OPTIONAL
Supabase backend that only activates if SUPABASE_URL/SUPABASE_KEY are set AND the `supabase`
package is importable. This follows the brief's own risk-mitigation instruction directly:
"Do not make Supabase integration a blocker for a functional MVP."

Stores: uploaded-file metadata and analysis run summaries (NOT raw financial data — the
Excel files themselves stay on disk/in the session; we only log what was analysed and when,
which is enough for an audit trail without duplicating potentially sensitive data into a
second store).
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "..", "data", "control_tower.db")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

try:
    from supabase import create_client as _supabase_create_client
    _SUPABASE_SDK_AVAILABLE = True
except Exception:
    _SUPABASE_SDK_AVAILABLE = False

_SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    source_filename TEXT,
    run_at TEXT NOT NULL,
    summary_json TEXT
);
"""


def backend_status() -> dict:
    if SUPABASE_URL and SUPABASE_KEY and _SUPABASE_SDK_AVAILABLE:
        return {"backend": "supabase", "detail": SUPABASE_URL}
    if SUPABASE_URL and SUPABASE_KEY and not _SUPABASE_SDK_AVAILABLE:
        return {"backend": "sqlite",
                "detail": "SUPABASE_URL/KEY set but the 'supabase' package isn't installed — "
                          "falling back to local SQLite."}
    return {"backend": "sqlite", "detail": DB_PATH}


def _get_sqlite_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(_SCHEMA)
    conn.commit()
    return conn


_supabase_client = None


def _get_supabase_client():
    global _supabase_client
    if _supabase_client is None:
        _supabase_client = _supabase_create_client(SUPABASE_URL, SUPABASE_KEY)
    return _supabase_client


def log_analysis_run(module: str, source_filename: Optional[str], summary: dict) -> dict:
    """Best-effort logging — NEVER raises. Returns a status dict the UI can ignore or show."""
    run_at = datetime.now(timezone.utc).isoformat()
    status = backend_status()
    try:
        if status["backend"] == "supabase":
            client = _get_supabase_client()
            client.table("analysis_runs").insert({
                "module": module, "source_filename": source_filename,
                "run_at": run_at, "summary_json": json.dumps(summary, default=str),
            }).execute()
            return {"ok": True, "backend": "supabase"}
        else:
            conn = _get_sqlite_conn()
            conn.execute(
                "INSERT INTO analysis_runs (module, source_filename, run_at, summary_json) "
                "VALUES (?, ?, ?, ?)",
                (module, source_filename, run_at, json.dumps(summary, default=str)),
            )
            conn.commit()
            conn.close()
            return {"ok": True, "backend": "sqlite"}
    except Exception as exc:
        return {"ok": False, "backend": status["backend"], "error": str(exc)}


def recent_runs(limit: int = 10) -> list[dict]:
    status = backend_status()
    try:
        if status["backend"] == "supabase":
            client = _get_supabase_client()
            res = client.table("analysis_runs").select("*").order(
                "run_at", desc=True).limit(limit).execute()
            return res.data or []
        else:
            conn = _get_sqlite_conn()
            cur = conn.execute(
                "SELECT module, source_filename, run_at, summary_json FROM analysis_runs "
                "ORDER BY run_at DESC LIMIT ?", (limit,),
            )
            rows = [{"module": m, "source_filename": f, "run_at": r, "summary_json": s}
                    for m, f, r, s in cur.fetchall()]
            conn.close()
            return rows
    except Exception:
        return []
