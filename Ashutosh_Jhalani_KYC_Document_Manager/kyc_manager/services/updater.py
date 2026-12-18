"""Install program updates from a single .kycupdate file (Admin only).

The update is unpacked into <storage folder>\\_KYC_SYSTEM\\APP.  The launcher of every staff PC
loads the code from there at its next start, so one install updates the whole office.
The previous version is kept so the update can be undone.
"""
from __future__ import annotations

import os
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from .. import APP_VERSION
from .context import AppContext

EXTENSION = ".kycupdate"


class UpdateError(Exception):
    pass


def app_dir(ctx: AppContext) -> Path:
    return ctx.db.sys_dir / "APP"


def running_from() -> str:
    src = os.environ.get("KYC_CODE_SOURCE")
    return f"installed update ({src})" if src else "built into the program"


def _version_tuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def read_update(path: str | Path) -> dict:
    """Check an update file and return its version and notes."""
    path = Path(path)
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise UpdateError(f"This is not a valid update file: {exc}")
    with z:
        names = z.namelist()
        if "kyc_manager/__init__.py" not in names or "kyc_manager/app.py" not in names:
            raise UpdateError("This file does not contain the KYC Document Manager program.")
        if any(n.startswith("/") or ".." in n.split("/") for n in names):
            raise UpdateError("The update file contains unsafe paths and was not installed.")
        init = z.read("kyc_manager/__init__.py").decode("utf-8", "ignore")
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', init)
        version = m.group(1) if m else "unknown"
        notes = z.read("UPDATE_NOTES.txt").decode("utf-8", "ignore") if "UPDATE_NOTES.txt" in names else ""
    return {"version": version, "notes": notes, "older": _version_tuple(version) < _version_tuple(APP_VERSION)}


def install(ctx: AppContext, path: str | Path) -> dict:
    ctx.require_admin()
    info = read_update(path)
    target = app_dir(ctx)
    staging = target.with_name("APP_new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.startswith("kyc_manager/") or n == "UPDATE_NOTES.txt":
                z.extract(n, staging)
    # check the new code at least compiles before switching
    for py in (staging / "kyc_manager").rglob("*.py"):
        try:
            compile(py.read_text(encoding="utf-8"), str(py), "exec")
        except (SyntaxError, UnicodeDecodeError) as exc:
            shutil.rmtree(staging, ignore_errors=True)
            raise UpdateError(f"The update file is damaged ({py.name}): {exc}")
    previous = None
    if target.exists():
        previous = target.with_name(f"APP_previous_{datetime.now():%Y%m%d_%H%M%S_%f}")
        target.rename(previous)
    staging.rename(target)
    ctx.audit("program updated", details=f"version {info['version']}")
    return info


def undo(ctx: AppContext) -> str:
    """Go back to the version before the last update (or to the built-in version)."""
    ctx.require_admin()
    target = app_dir(ctx)
    previous = sorted(target.parent.glob("APP_previous_*"))
    removed = target.with_name(f"APP_removed_{datetime.now():%Y%m%d_%H%M%S_%f}")
    if target.exists():
        target.rename(removed)
    if previous:
        previous[-1].rename(target)
        result = "the previous update"
    else:
        result = "the version built into the program"
    ctx.audit("program update undone", details=result)
    return result


def installed_version(ctx: AppContext) -> str:
    init = app_dir(ctx) / "kyc_manager" / "__init__.py"
    if not init.exists():
        return ""
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8", errors="ignore"))
    return m.group(1) if m else "unknown"
