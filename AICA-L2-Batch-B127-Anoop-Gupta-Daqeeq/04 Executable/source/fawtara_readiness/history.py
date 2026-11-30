"""Run history: a small snapshot after every analysis, so clean-up progress
can be measured run against run.

Snapshots hold codes only (entity, customer code, error code, severity),
never names, VATINs or contacts.
"""

import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from .catalogue import CATALOGUE, CATEGORIES

SNAP_COLS = ["key", "entity", "customer_code", "code", "category", "severity", "in_use"]


def in_use_ids(records):
    return set(records.loc[records["active"] & ~records["dormant"], "record_id"])


def readiness(records, findings):
    """Share of active, in-use records with no Critical or High finding."""
    use = in_use_ids(records)
    if not use:
        return 0.0
    from .catalogue import PAYMENT_ONLY
    f = findings[~findings["code"].isin(PAYMENT_ONLY)]           # payment controls do not block Fawtara readiness
    bad = set(f.loc[f["severity"].isin(["Critical", "High"]) & f["record_id"].isin(use), "record_id"])
    return round(100 * (len(use) - len(bad)) / len(use), 1)


def save_snapshot(folder, input_name, findings, records, master_type="Customer"):
    folder = Path(folder) / "history"
    folder.mkdir(parents=True, exist_ok=True)
    use = in_use_ids(records)
    code_of = dict(zip(records["record_id"], records["customer_code"]))
    f = findings[["record_id", "entity", "code", "category", "severity"]].copy()
    f["customer_code"] = f["record_id"].map(code_of).fillna("")
    f["customer_code"] = [c if c else rid for c, rid in zip(f["customer_code"], f["record_id"])]
    f["in_use"] = f["record_id"].isin(use).map({True: "Yes", False: "No"})
    f["key"] = f["entity"].astype(str) + "|" + f["customer_code"].astype(str) + "|" + f["code"]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = folder / f"{stamp}_{Path(input_name).stem}.csv"
    f[SNAP_COLS].drop_duplicates("key").to_csv(path, index=False, encoding="utf-8-sig")
    meta = {"when": datetime.now().strftime("%Y-%m-%d %H:%M"), "input": Path(input_name).name,
            "records": int(len(records)), "in_use_records": len(use), "findings": int(len(findings)),
            "readiness": readiness(records, findings), "master_type": master_type}
    path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    return path


def delete_snapshots(paths):
    """Remove run snapshots (the .csv and its .json). Reports and input files are not touched."""
    n = 0
    for pth in paths:
        pth = Path(pth)
        for f in (pth, pth.with_suffix(".json")):
            try:
                f.unlink()
                n += f.suffix == ".csv"
            except FileNotFoundError:
                pass
    return n


_CORRECTED = re.compile(r"(_corrected_\d{8}_\d{6})+$", re.I)


def run_group(meta):
    """Label that keeps runs of one master together in the trend chart. A corrected master exported by
    Auto-Fix ('<file>_corrected_<stamp>') stays with its original so before/after can be compared."""
    stem = _CORRECTED.sub("", Path(meta.get("input", "")).stem)
    return f"{stem}  ({meta.get('master_type', 'Customer')})"


def list_snapshots(folder):
    folder = Path(folder) / "history"
    items = []
    for csv in sorted(folder.glob("*.csv")):
        meta_p = csv.with_suffix(".json")
        if meta_p.exists():
            try:
                items.append((csv, json.loads(meta_p.read_text(encoding="utf-8"))))
            except ValueError:
                continue
    return items


def compare(old_csv, new_csv):
    """Return (detail DataFrame with status Resolved/New/Remaining, category summary)."""
    old = pd.read_csv(old_csv, dtype=str, keep_default_na=False)
    new = pd.read_csv(new_csv, dtype=str, keep_default_na=False)
    o, n = set(old["key"]), set(new["key"])
    det = pd.concat([
        old[old["key"].isin(o - n)].assign(status="Resolved"),
        new[new["key"].isin(n - o)].assign(status="New"),
        new[new["key"].isin(n & o)].assign(status="Remaining"),
    ], ignore_index=True)
    rows = []
    for cat in CATEGORIES.values():
        before = int((old["category"] == cat).sum())
        after = int((new["category"] == cat).sum())
        res = int(((det["category"] == cat) & (det["status"] == "Resolved")).sum())
        nw = int(((det["category"] == cat) & (det["status"] == "New")).sum())
        rows.append({"Error category": cat, "Before": before, "After": after, "Resolved": res, "New": nw,
                     "Change %": round(100 * (after - before) / before, 1) if before else 0.0})
    return det, pd.DataFrame(rows)


def severity_of(code):
    return CATALOGUE[code].severity if code in CATALOGUE else ""
