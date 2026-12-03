"""Backup and restore of the database plus attachments. Used by the Backup screen and by the desktop launcher
(automatic backup when the program closes)."""
import os
import shutil
import sqlite3
import zipfile
from datetime import datetime

DB_ENTRY = "books.db"
LEGACY_ENTRIES = ("books.db", "adaab.db")


def make_backup(db_path, data_dir, backup_dir, copy_dir=None, prefix="books"):
    """Consistent copy of the live database (SQLite backup API) + attachments, zipped. Returns the zip path.
    If copy_dir is given (e.g. a OneDrive / Google Drive folder or USB drive) the zip is copied there too."""
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = os.path.join(backup_dir, f"{prefix}_{stamp}.zip")
    tmp = os.path.join(backup_dir, f"{prefix}_{stamp}.db")
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    try:
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(tmp, DB_ENTRY)
            adir = os.path.join(data_dir, "attachments")
            if os.path.isdir(adir):
                for fn in os.listdir(adir):
                    z.write(os.path.join(adir, fn), f"attachments/{fn}")
            logo = os.path.join(data_dir, "logo.png")
            if os.path.isfile(logo):
                z.write(logo, "logo.png")
    finally:
        os.remove(tmp)
    if copy_dir:
        try:
            os.makedirs(copy_dir, exist_ok=True)
            shutil.copy2(dest, os.path.join(copy_dir, os.path.basename(dest)))
        except OSError:
            pass                      # the extra copy is best-effort (drive unplugged, cloud folder offline)
    return dest


def validate_zip(path):
    """True if the zip holds a database we can restore."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            entry = next((e for e in LEGACY_ENTRIES if e in names), None)
            if not entry:
                return False
            with z.open(entry) as f:
                return f.read(16) == b"SQLite format 3\x00"
    except (OSError, zipfile.BadZipFile):
        return False


def restore_backup(zip_path, db_path, data_dir, backup_dir):
    """Replace the live database with the one in the zip. A safety copy of the current database is written
    first. The caller must have closed every connection."""
    if not validate_zip(zip_path):
        raise ValueError("This file is not a valid backup")
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if os.path.exists(db_path):
        safety = sqlite3.connect(os.path.join(backup_dir, f"before_restore_{stamp}.db"))
        cur = sqlite3.connect(db_path)
        try:
            cur.backup(safety)
        finally:
            safety.close()
            cur.close()
    for ext in ("-wal", "-shm"):
        p = db_path + ext
        if os.path.exists(p):
            os.remove(p)
    with zipfile.ZipFile(zip_path) as z:
        entry = next(e for e in LEGACY_ENTRIES if e in z.namelist())
        with z.open(entry) as src, open(db_path, "wb") as out:
            shutil.copyfileobj(src, out)
        for n in z.namelist():
            if n.startswith("attachments/") and not n.endswith("/"):
                z.extract(n, data_dir)
            if n == "logo.png":
                z.extract(n, data_dir)
