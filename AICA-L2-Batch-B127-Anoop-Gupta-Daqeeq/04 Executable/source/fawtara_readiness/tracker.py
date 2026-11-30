"""Action Tracker and Go-live Checklist storage (v3.0).

Action items are kept per master type in the output folder (actions.json), keyed by
entity | party code | error code so they survive re-runs. When a later analysis of
the same master type no longer shows a finding, its item closes automatically.
Holds codes and statuses only: no names, VATINs or other personal data.
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from .catalogue import CATALOGUE, owner_of

STATUSES = ["Open", "In progress", "Fixed", "Won't fix", "Fixed (auto)"]
DEFAULT_DAYS = {"Critical": 14, "High": 30, "Medium": 60, "Low": 90}


def _file(folder):
    return Path(folder) / "actions.json"


def load_actions(folder) -> dict:
    f = _file(folder)
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {}


def save_actions(folder, data):
    Path(folder).mkdir(parents=True, exist_ok=True)
    _file(folder).write_text(json.dumps(data, indent=1), encoding="utf-8")


def sync_run(folder, master_type, findings: pd.DataFrame, records: pd.DataFrame, today=None):
    """Adds new findings as Open items, auto-closes items no longer found. In-use records only;
    dormant records are blocked, not cleaned, so they are not tracked. Returns counts."""
    today = today or date.today()
    data = load_actions(folder)
    items = data.setdefault(master_type, {})
    action = dict(zip(records["record_id"], records.get("action", pd.Series(dtype=str))))
    code_of = dict(zip(records["record_id"], records["customer_code"]))
    current = set()
    added = 0
    for f in findings.itertuples(index=False):
        if action.get(f.record_id) == "Block (dormant): do not clean":
            continue
        key = f"{f.entity}|{code_of.get(f.record_id, '')}|{f.code}"
        current.add(key)
        it = items.get(key)
        sev = CATALOGUE[f.code].severity if f.code in CATALOGUE else "Low"
        if it is None:
            items[key] = {"entity": f.entity, "party_code": code_of.get(f.record_id, ""), "code": f.code,
                          "severity": sev, "owner": owner_of(f.code), "status": "Open",
                          "due": (today + timedelta(days=DEFAULT_DAYS[sev])).isoformat(),
                          "opened": today.isoformat(), "closed": "", "note": ""}
            added += 1
        elif it["status"] in ("Fixed", "Fixed (auto)"):
            it["status"], it["closed"] = "Open", ""          # came back: reopen
            it["note"] = (it.get("note", "") + " Reopened: finding seen again.").strip()
    closed = 0
    for key, it in items.items():
        if key not in current and it["status"] in ("Open", "In progress"):
            it["status"], it["closed"] = "Fixed (auto)", today.isoformat()
            closed += 1
    data["_last_sync"] = datetime.now().isoformat(timespec="seconds")
    save_actions(folder, data)
    return {"added": added, "auto_closed": closed, "open": sum(1 for i in items.values() if i["status"] in ("Open", "In progress"))}


def actions_frame(folder, master_type) -> pd.DataFrame:
    items = load_actions(folder).get(master_type, {})
    df = pd.DataFrame([{"key": k, **v} for k, v in items.items()])
    if df.empty:
        return pd.DataFrame(columns=["key", "entity", "party_code", "code", "severity", "owner", "status", "due",
                                     "opened", "closed", "note"])
    df["overdue"] = [(s in ("Open", "In progress")) and d and d < date.today().isoformat()
                     for s, d in zip(df["status"], df["due"])]
    return df


def update_items(folder, master_type, keys, **changes):
    data = load_actions(folder)
    items = data.get(master_type, {})
    for k in keys:
        if k in items:
            items[k].update({a: b for a, b in changes.items() if b is not None})
            if changes.get("status") in ("Fixed", "Won't fix") and not items[k].get("closed"):
                items[k]["closed"] = date.today().isoformat()
            if changes.get("status") in ("Open", "In progress"):
                items[k]["closed"] = ""
    save_actions(folder, data)


# ---------------------------------------------------------------- go-live checklist
GOLIVE_DEFAULT = [
    ("Master data", "Customer master readiness above target", "AR task force"),
    ("Master data", "Vendor master readiness above target", "AP task force"),
    ("Master data", "Own-entity (seller) details complete for every company", "Tax team"),
    ("ERP", "ERP fields mapped to PINT OM invoice fields (address lines, zone, identifiers)", "IT / ERP team"),
    ("ERP", "Invoice numbering, credit and debit note rules configured", "IT / ERP team"),
    ("ERP", "Transaction type codes (BTOM-001) set per invoice type", "Tax team"),
    ("Connectivity", "Accredited service provider selected and contracted", "Tax team"),
    ("Connectivity", "Connection to the OTA platform tested", "IT / ERP team"),
    ("Testing", "Sample invoices pass the E-invoice XML check", "Tax team"),
    ("Testing", "User acceptance testing with OTA test invoices passed", "Tax team"),
    ("Process", "Self-billing agreements signed where applicable", "AP task force"),
    ("Process", "New party creation goes through New Party Check", "Master data team"),
    ("People", "AR, AP and sales staff trained on e-invoicing", "Finance"),
    ("Governance", "Steering committee sign-off for go-live", "CFO"),
]
RAG = ["Not started", "Red", "Amber", "Green", "Done"]


def _gfile(folder):
    return Path(folder) / "golive_checklist.json"


def load_golive(folder):
    f = _gfile(folder)
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return [{"area": a, "item": i, "owner": o, "status": "Not started", "due": "", "note": ""}
            for a, i, o in GOLIVE_DEFAULT]


def save_golive(folder, items):
    Path(folder).mkdir(parents=True, exist_ok=True)
    _gfile(folder).write_text(json.dumps(items, indent=1), encoding="utf-8")


def golive_summary(items):
    from collections import Counter
    c = Counter(i["status"] for i in items)
    done = c["Done"] + c["Green"]
    return {"total": len(items), "done": done, "red": c["Red"], "amber": c["Amber"], "not_started": c["Not started"],
            "pct": round(100 * done / len(items), 1) if items else 0.0}
