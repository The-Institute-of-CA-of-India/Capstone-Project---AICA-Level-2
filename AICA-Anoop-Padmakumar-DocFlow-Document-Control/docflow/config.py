"""Settings. Database, file storage and scan-folder paths are settings, never fixed in code,
so the same build runs on a local computer and on a company server (spec section 10)."""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

DEFAULTS = {
    "db_path": "data/dms.db",
    "storage_path": "data/files",
    "scan_folder": "data/scan_inbox",
    "timezone": "Asia/Muscat",
    "host": "127.0.0.1",
    "port": 8080,
    "company_name": "Demo Company LLC",
    "retention_years": 10,
    "min_password_length": 10,
    "max_upload_mb": 50,
    "base_url": "",          # e.g. http://192.168.1.20:8080 - the address phones and other PCs use; goes into the QR code
}


@dataclass
class Config:
    home: Path
    db_path: Path
    storage_path: Path
    scan_folder: Path
    timezone: str
    host: str
    port: int
    company_name: str
    retention_years: int
    min_password_length: int
    max_upload_mb: int
    secret_key: str
    base_url: str = ""

    @classmethod
    def load(cls, home: str | os.PathLike | None = None) -> "Config":
        """Read <home>/settings.json (created with defaults if missing).
        Relative paths in the file are relative to <home>."""
        home = Path(home or os.environ.get("DOCFLOW_HOME") or ".").resolve()
        home.mkdir(parents=True, exist_ok=True)
        sfile = home / "settings.json"
        data = dict(DEFAULTS)
        if sfile.exists():
            data.update(json.loads(sfile.read_text(encoding="utf-8")))
        else:
            sfile.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")

        def p(v: str) -> Path:
            pp = Path(v)
            return pp if pp.is_absolute() else (home / pp)

        keyfile = home / "secret.key"
        if not keyfile.exists():
            keyfile.write_text(secrets.token_hex(32))
        cfg = cls(
            home=home,
            db_path=p(data["db_path"]),
            storage_path=p(data["storage_path"]),
            scan_folder=p(data["scan_folder"]),
            timezone=data["timezone"],
            host=data["host"],
            port=int(data["port"]),
            company_name=data["company_name"],
            retention_years=int(data["retention_years"]),
            min_password_length=int(data["min_password_length"]),
            max_upload_mb=int(data["max_upload_mb"]),
            secret_key=keyfile.read_text().strip(),
            base_url=str(data.get("base_url", "")).strip(),
        )
        for d in (cfg.db_path.parent, cfg.storage_path, cfg.scan_folder):
            d.mkdir(parents=True, exist_ok=True)
        return cfg
