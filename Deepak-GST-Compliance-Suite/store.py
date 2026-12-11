"""Local, client-wise storage. Everything stays on this computer, in one folder:
    ~/GST-Compliance-Suite-Data/<client>/{client.json, books.csv, gstr2b.csv, runs.json}
Override the location with the GST_SUITE_DATA environment variable.
"""
import datetime as dt
import json
import os
import re
import shutil
from pathlib import Path

import pandas as pd

import scope

ROOT = Path(os.environ.get("GST_SUITE_DATA", Path.home() / "GST-Compliance-Suite-Data"))
DATE_COL = "Invoice Date"


def slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9 _.-]", "", name).strip().replace(" ", "_")
    return s[:80] or "client"


def _dir(name: str) -> Path:
    return ROOT / slug(name)


def list_clients() -> list[str]:
    out = []
    for p in sorted(ROOT.glob("*/client.json")) if ROOT.exists() else []:
        try: out.append(json.loads(p.read_text(encoding="utf-8"))["name"])
        except Exception: pass
    return sorted(out, key=str.lower)


def load_client(name: str) -> dict | None:
    f = _dir(name) / "client.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def save_client(name: str, gstins: list[str], notes: str = "") -> None:
    d = _dir(name); d.mkdir(parents=True, exist_ok=True)
    old = load_client(name) or {}
    (d / "client.json").write_text(json.dumps({"name": name, "gstins": gstins, "notes": notes,
                                               "created": old.get("created", dt.datetime.now().isoformat(timespec="seconds"))}, indent=2), encoding="utf-8")


def delete_client(name: str) -> None:
    d = _dir(name)
    if d.exists() and ROOT in d.parents:
        shutil.rmtree(d)


def parse_gstins(text: str) -> list[str]:
    return list(dict.fromkeys(t.strip().upper() for t in re.split(r"[,\n;\s]+", text or "") if t.strip()))


# ------------------------------------------------------------------ ledger (saved data)
def _read(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, parse_dates=[DATE_COL], dtype={"GSTIN": str, "Invoice No": str, scope.RG: str})


def load_ledger(name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = _dir(name)
    return _read(d / "books.csv"), _read(d / "gstr2b.csv")


def append_ledger(name: str, books: pd.DataFrame | None, g2b: pd.DataFrame | None) -> dict:
    """Add prepared frames to the client's saved data (same invoice = replaced by the new copy)."""
    d = _dir(name); d.mkdir(parents=True, exist_ok=True)
    stats = {}
    for label, new, fn in (("books", books, "books.csv"), ("gstr2b", g2b, "gstr2b.csv")):
        if new is None or not len(new):
            continue
        old = _read(d / fn)
        before = len(old)
        merged = scope.merge_data(old, new)
        merged.to_csv(d / fn, index=False)
        stats[label] = {"uploaded": len(new), "total_saved": len(merged), "new": len(merged) - before}
    return stats


def clear_ledger(name: str, which: str = "both") -> None:
    d = _dir(name)
    for fn in (["books.csv", "gstr2b.csv"] if which == "both" else [which]):
        (d / fn).unlink(missing_ok=True)


# ------------------------------------------------------------------ run history
def load_runs(name: str) -> list[dict]:
    f = _dir(name) / "runs.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def save_run(name: str, run: dict) -> None:
    d = _dir(name); d.mkdir(parents=True, exist_ok=True)
    runs = load_runs(name)
    runs.append({"saved_at": dt.datetime.now().isoformat(timespec="seconds"), **run})
    (d / "runs.json").write_text(json.dumps(runs, indent=2, default=str), encoding="utf-8")
