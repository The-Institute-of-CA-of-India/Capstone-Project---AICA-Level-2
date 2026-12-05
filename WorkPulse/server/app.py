"""WorkPulse central server (optional).

Receives opt-in daily summaries from registered WorkPulse desktop clients and
serves a consolidated dashboard.

Environment variables
  WORKPULSE_DATABASE_URL       SQLAlchemy URL (default sqlite:///./workpulse_server.db,
                               PostgreSQL: postgresql+psycopg://user:pass@host/db)
  WORKPULSE_REGISTRATION_CODE  code clients must present to register (required)
  WORKPULSE_ADMIN_TOKEN        token for the dashboard / admin API (required)

Run (HTTPS):
  uvicorn server.app:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import (Column, Float, Integer, MetaData, String, Table, Text, UniqueConstraint, create_engine, func,
                        select)
from sqlalchemy.dialects import postgresql, sqlite

DB_URL = os.environ.get("WORKPULSE_DATABASE_URL", "sqlite:///./workpulse_server.db")
REG_CODE = os.environ.get("WORKPULSE_REGISTRATION_CODE", "")
ADMIN_TOKEN = os.environ.get("WORKPULSE_ADMIN_TOKEN", "")

engine = create_engine(DB_URL, future=True, pool_pre_ping=True)
meta = MetaData()

devices = Table(
    "devices", meta,
    Column("device_id", String(64), primary_key=True),
    Column("device_name", String(120), nullable=False),
    Column("hostname", String(120)),
    Column("os", String(120)),
    Column("app_version", String(20)),
    Column("token_hash", String(64), nullable=False),
    Column("registered_ts", Float, nullable=False),
    Column("last_sync_ts", Float),
    Column("active", Integer, nullable=False, default=1),
)
summaries = Table(
    "daily_summaries", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("device_id", String(64), nullable=False, index=True),
    Column("day", String(10), nullable=False, index=True),
    Column("active_seconds", Float, default=0), Column("idle_seconds", Float, default=0),
    Column("productive_seconds", Float, default=0), Column("neutral_seconds", Float, default=0),
    Column("entertainment_seconds", Float, default=0), Column("sessions", Integer, default=0),
    Column("switches", Integer, default=0), Column("score", Float, default=0),
    Column("focus_minutes", Float, default=0), Column("top_app", String(120)),
    Column("apps_json", Text), Column("received_ts", Float, nullable=False),
    UniqueConstraint("device_id", "day", name="uq_device_day"),
)
sync_events = Table(
    "sync_events", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("device_id", String(64), nullable=False, index=True),
    Column("ts", Float, nullable=False), Column("records", Integer, default=0),
)
meta.create_all(engine)

app = FastAPI(title="WorkPulse Central", version="2.0.0")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_admin(x_admin_token: str = Header(default="")) -> None:
    if not ADMIN_TOKEN or not hmac.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(401, "admin token required")


def require_device(authorization: str = Header(default="")) -> str:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    h = _hash(authorization[7:])
    with engine.connect() as c:
        row = c.execute(select(devices.c.device_id).where(devices.c.token_hash == h,
                                                          devices.c.active == 1)).first()
    if not row:
        raise HTTPException(401, "unknown or revoked device")
    return row[0]


class RegisterIn(BaseModel):
    registration_code: str
    device_id: str = Field(min_length=8, max_length=64)
    device_name: str = Field(max_length=120)
    hostname: str = ""
    os: str = ""
    app_version: str = ""


class AppIn(BaseModel):
    app: str = Field(max_length=120)
    seconds: float = Field(ge=0)
    sessions: int = Field(ge=0)
    category: str = Field(default="", max_length=60)


class SummaryIn(BaseModel):
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    active_seconds: float = Field(ge=0, le=86400)
    idle_seconds: float = Field(ge=0, le=86400)
    productive_seconds: float = Field(ge=0, le=86400)
    neutral_seconds: float = Field(ge=0, le=86400)
    entertainment_seconds: float = Field(ge=0, le=86400)
    sessions: int = Field(ge=0)
    switches: int = Field(ge=0)
    score: float = Field(ge=0, le=100)
    focus_minutes: float = Field(ge=0)
    top_app: Optional[str] = None
    apps: list[AppIn] = []


class SyncIn(BaseModel):
    device_id: str
    summaries: list[SummaryIn] = Field(max_length=400)


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "time": time.time()}


@app.post("/api/v1/devices/register")
def register(body: RegisterIn):
    if not REG_CODE or not hmac.compare_digest(body.registration_code, REG_CODE):
        raise HTTPException(403, "invalid registration code")
    token = secrets.token_urlsafe(32)
    now = time.time()
    with engine.begin() as c:
        exists = c.execute(select(devices.c.device_id).where(devices.c.device_id == body.device_id)).first()
        values = dict(device_name=body.device_name or body.hostname or body.device_id[:8], hostname=body.hostname,
                      os=body.os, app_version=body.app_version, token_hash=_hash(token), active=1)
        if exists:
            c.execute(devices.update().where(devices.c.device_id == body.device_id).values(**values))
        else:
            c.execute(devices.insert().values(device_id=body.device_id, registered_ts=now, **values))
    return {"device_token": token}


def _upsert(conn, row: dict):
    dialect = engine.dialect.name
    ins = (postgresql.insert(summaries) if dialect == "postgresql" else sqlite.insert(summaries)).values(**row)
    upd = {k: getattr(ins.excluded, k) for k in row if k not in ("device_id", "day")}
    conn.execute(ins.on_conflict_do_update(index_elements=["device_id", "day"], set_=upd))


@app.post("/api/v1/sync")
def sync(body: SyncIn, device_id: str = Depends(require_device)):
    if body.device_id != device_id:
        raise HTTPException(403, "token does not belong to this device")
    now = time.time()
    with engine.begin() as c:
        for s in body.summaries:
            _upsert(c, dict(device_id=device_id, day=s.day, active_seconds=s.active_seconds,
                            idle_seconds=s.idle_seconds, productive_seconds=s.productive_seconds,
                            neutral_seconds=s.neutral_seconds, entertainment_seconds=s.entertainment_seconds,
                            sessions=s.sessions, switches=s.switches, score=s.score, focus_minutes=s.focus_minutes,
                            top_app=s.top_app, apps_json=json.dumps([a.model_dump() for a in s.apps]),
                            received_ts=now))
        c.execute(devices.update().where(devices.c.device_id == device_id).values(last_sync_ts=now))
        c.execute(sync_events.insert().values(device_id=device_id, ts=now, records=len(body.summaries)))
    return {"ok": True, "received": len(body.summaries)}


def _status(last: Optional[float]) -> str:
    if not last:
        return "never"
    age = time.time() - last
    return "ok" if age < 24 * 3600 else "delayed" if age < 72 * 3600 else "missing"


@app.get("/api/v1/devices", dependencies=[Depends(require_admin)])
def list_devices():
    with engine.connect() as c:
        rows = c.execute(select(devices)).mappings().all()
    return [{"device_id": r["device_id"], "device_name": r["device_name"], "hostname": r["hostname"], "os": r["os"],
             "app_version": r["app_version"], "registered_ts": r["registered_ts"], "last_sync_ts": r["last_sync_ts"],
             "active": bool(r["active"]), "sync_status": _status(r["last_sync_ts"])} for r in rows]


@app.post("/api/v1/devices/{device_id}/revoke", dependencies=[Depends(require_admin)])
def revoke(device_id: str):
    with engine.begin() as c:
        n = c.execute(devices.update().where(devices.c.device_id == device_id).values(active=0)).rowcount
    if not n:
        raise HTTPException(404, "device not found")
    return {"ok": True}


@app.get("/api/v1/report", dependencies=[Depends(require_admin)])
def report(start: str = Query(default=None), end: str = Query(default=None)):
    end = end or date.today().isoformat()
    start = start or (date.fromisoformat(end) - timedelta(days=6)).isoformat()
    with engine.connect() as c:
        per_device = c.execute(
            select(summaries.c.device_id, func.sum(summaries.c.active_seconds), func.sum(summaries.c.productive_seconds),
                   func.sum(summaries.c.entertainment_seconds), func.sum(summaries.c.idle_seconds),
                   func.avg(summaries.c.score), func.count())
            .where(summaries.c.day.between(start, end)).group_by(summaries.c.device_id)).all()
        names = {r[0]: r[1] for r in c.execute(select(devices.c.device_id, devices.c.device_name)).all()}
        app_rows = c.execute(select(summaries.c.apps_json).where(summaries.c.day.between(start, end))).all()
        daily = c.execute(select(summaries.c.day, func.sum(summaries.c.active_seconds),
                                 func.sum(summaries.c.productive_seconds))
                          .where(summaries.c.day.between(start, end)).group_by(summaries.c.day)
                          .order_by(summaries.c.day)).all()
    apps: dict[str, dict] = {}
    for (js,) in app_rows:
        for a in json.loads(js or "[]"):
            d = apps.setdefault(a["app"], {"app": a["app"], "seconds": 0.0, "sessions": 0, "category": a.get("category")})
            d["seconds"] += a["seconds"]
            d["sessions"] += a["sessions"]
    return {
        "start": start, "end": end,
        "devices": [{"device_id": r[0], "device_name": names.get(r[0], r[0][:8]), "active": r[1] or 0,
                     "productive": r[2] or 0, "entertainment": r[3] or 0, "idle": r[4] or 0,
                     "avg_score": round(r[5] or 0, 1), "days": r[6]} for r in per_device],
        "apps": sorted(apps.values(), key=lambda a: -a["seconds"])[:25],
        "daily": [{"day": r[0], "active": r[1] or 0, "productive": r[2] or 0} for r in daily],
    }


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return (Path(__file__).with_name("dashboard.html")).read_text(encoding="utf-8")
