"""Encrypted backups of the data folder. No Django imports, so that restore works on a damaged installation."""
import base64, io, json, os, shutil, sqlite3, tempfile, zipfile
from datetime import datetime, timedelta
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC, KEEP = b"TUDB1", 14

class BackupError(Exception):
    pass

def derive(password, salt):
    return base64.urlsafe_b64encode(Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode()))

def _locker(data):
    return Fernet(json.loads((data / "secrets.json").read_text())["field_key"])

def setup(data, folder, password):
    data, folder = Path(data), Path(folder)
    if len(password) < 10:
        raise BackupError("Use a backup password of at least 10 characters.")
    if folder.resolve().is_relative_to(data.resolve()):
        raise BackupError("Choose a folder outside the data folder.")
    folder.mkdir(parents=True, exist_ok=True)
    salt = os.urandom(16)
    (data / "backup.json").write_text(json.dumps({"folder": str(folder), "salt": salt.hex(),
        "key": _locker(data).encrypt(derive(password, salt)).decode()}))

def state(data):
    data = Path(data)
    result = {"set_up": (data / "backup.json").exists()}
    try:
        result.update(json.loads((data / "backup-state.json").read_text()))
    except (OSError, ValueError):
        pass
    return result

def make(data):
    data, now = Path(data), datetime.now()
    try:
        cfg = json.loads((data / "backup.json").read_text())
        key = _locker(data).decrypt(cfg["key"].encode())
        folder = Path(cfg["folder"])
        if not folder.is_dir():
            raise BackupError(f"The backup folder is not available: {folder}")
        buf = io.BytesIO()
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            copy = Path(tmp) / "db"
            source, target = sqlite3.connect(data / "taxdesk.sqlite3"), sqlite3.connect(copy)
            try:
                source.backup(target)
            finally:
                source.close()
                target.close()
            z.write(copy, "taxdesk.sqlite3")
            for path in data.glob("*.json"):
                if path.name not in ("backup.json", "backup-state.json"):
                    z.write(path, path.name)
            for path in [*(data / "files").rglob("*"), *(data / "https").rglob("*")]:
                if path.is_file():
                    z.write(path, path.relative_to(data).as_posix())
        out = folder / f"taxdesk-{now:%Y%m%d-%H%M%S}.tudbak"
        partial = out.with_suffix(".part")
        partial.write_bytes(MAGIC + bytes.fromhex(cfg["salt"]) + Fernet(key).encrypt(buf.getvalue()))
        partial.replace(out)
        for old in sorted(folder.glob("taxdesk-*.tudbak"))[:-KEEP]:
            old.unlink()
    except (OSError, ValueError, KeyError, InvalidToken, sqlite3.Error, BackupError) as e:
        previous = state(data)
        (data / "backup-state.json").write_text(json.dumps({"last": previous.get("last"),
            "tried": now.isoformat(), "error": str(e)[:200] or "Backup failed."}))
        raise BackupError(str(e) or "Backup failed.")
    (data / "backup-state.json").write_text(json.dumps({"last": now.isoformat(), "tried": now.isoformat()}))
    return out

def auto(data):
    """One backup a day while the dashboard runs; a failed attempt is retried after an hour."""
    s, now = state(data), datetime.now()
    if not s["set_up"]:
        return
    if s.get("last") and now - datetime.fromisoformat(s["last"]) < timedelta(hours=24):
        return
    if s.get("error") and now - datetime.fromisoformat(s["tried"]) < timedelta(hours=1):
        return
    try:
        make(data)
    except BackupError as e:
        print(f"Backup failed: {e}")

def warning(data):
    s = state(data)
    if not s["set_up"]:
        return "Backups are not set up. Run BACKUP.bat on the dashboard computer."
    if s.get("error"):
        return f"The last backup failed. {s['error']}"
    if not s.get("last") or datetime.now() - datetime.fromisoformat(s["last"]) > timedelta(hours=48):
        return "There is no backup from the last 48 hours. Run BACKUP.bat."

def restore(file, password, data):
    """Replaces the data folder with the backup. The present folder is kept under another name."""
    data, blob = Path(data), Path(file).read_bytes()
    if blob[:5] != MAGIC:
        raise BackupError("This is not a Tax Update Desk backup file.")
    try:
        plain = Fernet(derive(password, blob[5:21])).decrypt(blob[21:])
    except InvalidToken:
        raise BackupError("Wrong password, or the file is damaged.")
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    fresh = data.with_name(f"data-restoring-{stamp}")
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        for name in z.namelist():
            if not (fresh / name).resolve().is_relative_to(fresh.resolve()):
                raise BackupError("The backup holds an unsafe file name.")
        z.extractall(fresh)
    old = None
    try:
        if data.exists():
            old = data.with_name(f"data-before-restore-{stamp}")
            data.rename(old)
        fresh.rename(data)
    except OSError:
        shutil.rmtree(fresh, ignore_errors=True)
        if old and old.exists() and not data.exists():
            old.rename(data)
        raise BackupError("The data folder is in use. Close the dashboard and try again.")
    return old
