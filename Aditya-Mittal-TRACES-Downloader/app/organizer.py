"""Client-wise folder structure and file housekeeping."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import years

_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe(name: str, max_len: int = 80) -> str:
    name = _BAD.sub("_", str(name)).strip(" .")
    name = re.sub(r"\s+", " ", name)
    return name[:max_len] or "_"


def task_folder(settings, client_name: str, tan: str, fy: str, quarter: str, form: str,
                statement: str) -> Path:
    pf = years.portal_form(form, fy, statement, settings.get("new_act_first_tax_year"))
    fy_label = f"{'TY' if pf.new_act else 'FY'} {pf.year}"
    pattern = settings.get("folder_pattern") or "{client_name}_{tan}/{fy_label}/{quarter}/{form_label}"
    rel = pattern.format(client_name=safe(client_name), tan=tan, fy=pf.year, fy_label=fy_label,
                         quarter=quarter, form=form, form_label=safe(pf.folder_label),
                         statement=pf.statement)
    parts = [safe(p) for p in re.split(r"[\\/]+", rel) if p]
    return Path(settings.get("download_root")).joinpath(*parts)


def source_dir(folder: Path) -> Path:
    return folder / "_TRACES_zip"


def pdfs_in(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    return sorted(p for p in folder.glob("*.pdf") if p.is_file())


def collect_pdfs(src: Path, folder: Path) -> int:
    """Move PDFs produced by the converter from src (recursive) into folder."""
    folder.mkdir(parents=True, exist_ok=True)
    moved = 0
    if src.resolve() == folder.resolve():
        return len(pdfs_in(folder))
    for p in src.rglob("*.pdf"):
        target = folder / p.name
        if target.exists():
            target.unlink()
        shutil.move(str(p), str(target))
        moved += 1
    return len(pdfs_in(folder))


def open_folder(path: Path) -> None:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
