"""Local folder structure management.

GST_Reconciliation/
  Clients/<Client_Name>/FY_2025_26/{Table_8A, Purchase_Register, Extracted_Files,
                                    Reconciliation_Reports, Logs}
  Logs/                       (application logs)
"""
from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path

from .config import data_root

SUBFOLDERS = ("Table_8A", "Purchase_Register", "Journal_Register", "Debit_Note_Register", "Credit_Note_Register",
              "Extracted_Files",
              "Reconciliation_Reports", "Logs")


def safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _.-]+", "", str(name)).strip().replace(" ", "_")
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    return cleaned[:80] or "Client"


def client_folder_name(name: str, gstin: str) -> str:
    return f"{safe_name(name)}_{gstin}" if gstin else safe_name(name)


def fy_folder(fy: str) -> str:
    """'2025-26' -> 'FY_2025_26'."""
    return "FY_" + fy.replace("-", "_")


def fy_range(fy: str) -> tuple[date, date]:
    start = int(fy[:4])
    return date(start, 4, 1), date(start + 1, 3, 31)


def financial_years(count: int = 8, today: date | None = None) -> list[str]:
    today = today or date.today()
    current_start = today.year if today.month >= 4 else today.year - 1
    # GSTR-9 is filed for completed years, so list the latest completed year first.
    years = []
    for start in range(current_start, current_start - count, -1):
        years.append(f"{start}-{str(start + 1)[-2:]}")
    return years


def clients_root() -> Path:
    p = data_root() / "Clients"
    p.mkdir(parents=True, exist_ok=True)
    return p


def client_root(name: str, gstin: str) -> Path:
    return clients_root() / client_folder_name(name, gstin)


def ensure_structure(name: str, gstin: str, fy: str) -> dict[str, Path]:
    base = client_root(name, gstin) / fy_folder(fy)
    paths = {"base": base}
    for sub in SUBFOLDERS:
        p = base / sub
        p.mkdir(parents=True, exist_ok=True)
        paths[sub] = p
    return paths


def unique_path(path: Path) -> Path:
    """Return path, or path with _v2/_v3... suffix if it already exists."""
    if not path.exists():
        return path
    n = 2
    while True:
        candidate = path.with_name(f"{path.stem}_v{n}{path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def remove_client_data(name: str, gstin: str) -> bool:
    root = client_root(name, gstin)
    base = clients_root().resolve()
    if root.exists() and base in root.resolve().parents:
        shutil.rmtree(root)
        return True
    return False
