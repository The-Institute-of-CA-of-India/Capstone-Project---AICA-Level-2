"""
JSON "database" for the app.

Layout of the data folder (default: Documents\\Shaha & Associates Financial Consultants):
    database/     clients.json, products.json, settings.json
    reports_pdf/  generated PDFs, one sub-folder per client
    backups/      timestamped zip backups (last 10 kept)
    logo/         uploaded logo
    error_log.txt

Safety rules:
  * Every save writes a temporary file first, then atomically replaces the old file,
    so a power cut can never leave a half-written database.
  * A corrupted file raises CorruptDataError instead of crashing; the UI then offers
    a restore from backup.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import config

log = logging.getLogger(__name__)

MAX_BACKUPS = 10
DB_FILES: dict[str, str] = {
    "clients": "clients.json",
    "products": "products.json",
    "settings": "settings.json",
}
SUBFOLDERS = ("database", "reports_pdf", "backups", "logo")


class CorruptDataError(Exception):
    """Raised when a JSON database file cannot be read."""

    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path.name} is damaged: {reason}")
        self.path = path
        self.reason = reason


def _default_content(name: str) -> dict[str, Any]:
    """Fresh content for a database file that does not exist yet."""
    if name == "clients":
        return {"clients": [], "last_seq": {}}
    if name == "products":
        return {"products": []}
    if name == "settings":
        return copy.deepcopy(config.DEFAULT_SETTINGS)
    raise KeyError(name)


def _deep_merge(defaults: dict[str, Any], saved: dict[str, Any]) -> dict[str, Any]:
    """Return defaults overlaid with saved values (new default keys get added)."""
    result = copy.deepcopy(defaults)
    for key, value in saved.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def is_writable(folder: Path) -> bool:
    """True if we can create and delete a file inside *folder* (creating it if needed)."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".write_test_", dir=folder)
        os.close(fd)
        os.remove(tmp)
        return True
    except OSError:
        return False


def normalise_data_dir(folder: Path) -> Path:
    """If the user picked the inner 'database' folder, use its parent instead."""
    if folder.name.lower() == "database" and (folder / DB_FILES["clients"]).exists():
        return folder.parent
    return folder


def looks_like_data_dir(folder: Path) -> bool:
    """True if *folder* already contains a Shaha & Associates database."""
    return (normalise_data_dir(folder) / "database" / DB_FILES["clients"]).exists()


class Storage:
    """All file access for the app goes through this class."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)

    # ---------------------------------------------------------------- paths
    @property
    def db_dir(self) -> Path:
        return self.data_dir / "database"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports_pdf"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def logo_dir(self) -> Path:
        return self.data_dir / "logo"

    @property
    def log_file(self) -> Path:
        return self.data_dir / "error_log.txt"

    def file_path(self, name: str) -> Path:
        return self.db_dir / DB_FILES[name]

    # ---------------------------------------------------------------- setup
    def ensure_structure(self) -> None:
        """Create all folders and any missing JSON files."""
        for sub in SUBFOLDERS:
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)
        for name in DB_FILES:
            if not self.file_path(name).exists():
                self.save(name, _default_content(name), backup=False)
                log.info("Created %s", self.file_path(name))

    def find_corrupt_files(self) -> list[str]:
        """Return names ('clients', ...) of database files that cannot be read."""
        bad: list[str] = []
        for name in DB_FILES:
            try:
                self.load(name)
            except CorruptDataError:
                bad.append(name)
        return bad

    # ---------------------------------------------------------------- read / write
    def load(self, name: str) -> dict[str, Any]:
        """Read a database file. Raises CorruptDataError if damaged."""
        path = self.file_path(name)
        if not path.exists():
            return _default_content(name)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except ValueError as exc:
            raise CorruptDataError(path, str(exc)) from exc
        except OSError as exc:
            raise CorruptDataError(path, f"cannot open file ({exc})") from exc
        if not isinstance(data, dict):
            raise CorruptDataError(path, "unexpected content")
        return data

    def save(self, name: str, data: dict[str, Any], backup: bool = False) -> None:
        """Safely save a database file: temp file -> flush to disk -> atomic replace."""
        if backup:
            self.create_backup("auto")
        path = self.file_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=path.stem + "_", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise

    # ---------------------------------------------------------------- settings helpers
    def load_settings(self) -> dict[str, Any]:
        """Settings merged with defaults (so new options always have a value)."""
        return _deep_merge(config.DEFAULT_SETTINGS, self.load("settings"))

    def save_settings(self, settings: dict[str, Any]) -> None:
        self.save("settings", settings)

    def logo_path(self) -> Path:
        """Uploaded logo if present, otherwise the bundled default logo."""
        try:
            name = self.load_settings().get("logo_file", "")
        except CorruptDataError:
            name = ""
        if name and (self.logo_dir / name).exists():
            return self.logo_dir / name
        return config.resource_path("assets/logo.png")

    # ---------------------------------------------------------------- backups
    def create_backup(self, label: str = "auto") -> Path:
        """Zip the database and logo folders into backups/. Keeps the last 10."""
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        target = self.backups_dir / f"backup_{stamp}_{label}.zip"
        n = 1
        while target.exists():  # two backups in the same second
            target = self.backups_dir / f"backup_{stamp}_{label}_{n}.zip"
            n += 1
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for folder in ("database", "logo"):
                src = self.data_dir / folder
                if not src.exists():
                    continue
                for file in src.rglob("*"):
                    if file.is_file() and not file.name.endswith(".tmp"):
                        zf.write(file, file.relative_to(self.data_dir).as_posix())
        log.info("Backup created: %s", target)
        self._prune_backups()
        return target

    def list_backups(self) -> list[Path]:
        """Backups, newest first."""
        if not self.backups_dir.exists():
            return []
        return sorted(self.backups_dir.glob("backup_*.zip"),
                      key=lambda p: p.stat().st_mtime, reverse=True)

    def _prune_backups(self) -> None:
        for old in self.list_backups()[MAX_BACKUPS:]:
            try:
                old.unlink()
            except OSError:
                log.warning("Could not delete old backup %s", old)

    def restore_backup(self, backup_zip: Path) -> None:
        """Replace the current database (and logo) with the contents of a backup.

        The backup is checked first; current data is backed up as 'before-restore'
        whenever it is readable, so a restore can itself be undone.
        """
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            with zipfile.ZipFile(backup_zip) as zf:
                for member in zf.namelist():   # guard against unsafe paths
                    if member.startswith("/") or ".." in Path(member).parts:
                        raise ValueError(f"Unsafe entry in backup: {member}")
                zf.extractall(tmp_dir)
            # Validate every JSON in the backup before touching live data
            for name, fname in DB_FILES.items():
                f = tmp_dir / "database" / fname
                if f.exists():
                    with open(f, "r", encoding="utf-8") as fh:
                        json.load(fh)
            if not self.find_corrupt_files():
                self.create_backup("before-restore")
            for folder in ("database", "logo"):
                src = tmp_dir / folder
                if not src.exists():
                    continue
                for file in src.rglob("*"):
                    if file.is_file():
                        dest = self.data_dir / file.relative_to(tmp_dir)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        tmp_dest = dest.with_suffix(dest.suffix + ".restoring")
                        shutil.copy2(file, tmp_dest)
                        os.replace(tmp_dest, dest)
        log.info("Restored from %s", backup_zip)

    def reset_file(self, name: str) -> Path:
        """Set a damaged file aside (renamed, not deleted) and start it fresh."""
        path = self.file_path(name)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        kept = path.with_name(f"{path.stem}.damaged_{stamp}.json")
        if path.exists():
            os.replace(path, kept)
        self.save(name, _default_content(name))
        log.warning("Reset damaged %s; old copy kept as %s", path.name, kept.name)
        return kept

    # ---------------------------------------------------------------- change location
    def copy_all_to(self, new_dir: Path) -> None:
        """Copy every data sub-folder to *new_dir*. The old folder is left untouched."""
        new_dir.mkdir(parents=True, exist_ok=True)
        for sub in SUBFOLDERS:
            src = self.data_dir / sub
            if src.exists():
                shutil.copytree(src, new_dir / sub, dirs_exist_ok=True)
        if self.log_file.exists():
            shutil.copy2(self.log_file, new_dir / self.log_file.name)
        log.info("Data copied from %s to %s", self.data_dir, new_dir)
