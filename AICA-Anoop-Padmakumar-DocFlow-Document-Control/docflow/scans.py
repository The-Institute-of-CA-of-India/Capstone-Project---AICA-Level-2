"""The scan inbox. A scan that has been registered or refused is recorded by its fingerprint, so it
leaves the inbox at once - even if another program (a PDF reader) still holds the file open and
Windows refuses to move it. The file is moved later, as soon as it is released."""
from __future__ import annotations

import hashlib
import os
import shutil
import time
from pathlib import Path

from .db import Ctx

_cache: dict[tuple, str] = {}


def sha_of(p: Path) -> str | None:
    try:
        st = p.stat()
        key = (str(p), st.st_size, st.st_mtime_ns)
        if key not in _cache:
            _cache[key] = hashlib.sha256(p.read_bytes()).hexdigest()
        return _cache[key]
    except OSError:
        return None


def _try_move(p: Path, dest_dir: Path, new_name: str) -> bool:
    dest_dir.mkdir(exist_ok=True)
    dest = dest_dir / new_name
    try:
        shutil.move(str(p), str(dest))
        return True
    except OSError:
        pass
    try:                                  # last resort: copy, then remove the original
        shutil.copy2(str(p), str(dest))
        os.remove(p)
        return True
    except OSError:
        return False


def _dir_for(status: str) -> str:
    return "processed" if status == "registered" else "refused"


def mark_handled(ctx: Ctx, folder: Path, name: str, status: str, user, doc: dict | None) -> bool:
    """Record the scan as dealt with, then try to move it. Returns True if it was moved."""
    p = folder / Path(name).name
    sha = sha_of(p)
    if sha is None:
        return False
    serial = doc["serial"] if doc else None
    moved = _try_move(p, folder / _dir_for(status), f"{serial or 'refused'}_{p.name}")
    with ctx.tx():
        ctx.x("INSERT INTO scan_log(file_name,sha256,status,document_id,serial,handled_by,handled_at,moved)"
              " VALUES(?,?,?,?,?,?,?,?)",
              (p.name, sha, status, doc["id"] if doc else None, serial, user.id, ctx.now_iso(), int(moved)))
    return moved


def _retry_moves(ctx: Ctx, folder: Path) -> None:
    for r in ctx.q("SELECT * FROM scan_log WHERE moved=0"):
        p = folder / r["file_name"]
        if not p.exists():
            ctx.x("UPDATE scan_log SET moved=1 WHERE id=?", (r["id"],))
        elif sha_of(p) == r["sha256"] and _try_move(p, folder / _dir_for(r["status"]),
                                                    f"{r['serial'] or 'refused'}_{p.name}"):
            ctx.x("UPDATE scan_log SET moved=1 WHERE id=?", (r["id"],))


def pending(ctx: Ctx, folder: Path) -> list[dict]:
    """PDFs waiting in the folder that have not been registered or refused."""
    _retry_moves(ctx, folder)
    done = {r["sha256"] for r in ctx.q("SELECT sha256 FROM scan_log")}
    out = []
    for p in sorted(folder.glob("*.pdf")):
        if sha_of(p) in done:
            continue
        st = p.stat()
        out.append({"name": p.name, "size_kb": max(1, st.st_size // 1024),
                    "mtime": time.strftime("%d %b %Y %H:%M", time.localtime(st.st_mtime))})
    return out


def handled(ctx: Ctx, limit: int = 30):
    return ctx.q("SELECT s.*, u.full_name FROM scan_log s LEFT JOIN users u ON u.id=s.handled_by "
                 "ORDER BY s.id DESC LIMIT ?", (limit,))


def neighbours(files: list[dict], name: str) -> tuple[str | None, str | None]:
    names = [f["name"] for f in files]
    if name not in names:
        return None, (names[0] if names else None)
    i = names.index(name)
    return (names[i - 1] if i > 0 else None), (names[i + 1] if i + 1 < len(names) else None)
