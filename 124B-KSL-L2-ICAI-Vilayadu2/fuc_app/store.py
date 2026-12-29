"""Project files (JSON), audit trail and issue/lock."""
import copy
import datetime as dt
import getpass
import hashlib
import json
import os

from .calc import compute
from .outputs import generate
from .schema import blank_project, ensure_shape


def _user():
    try:
        return getpass.getuser()
    except Exception:
        return "user"


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        p = ensure_shape(json.load(f))
    p["_snapshot"] = copy.deepcopy({k: v for k, v in p.items() if k not in ("audit", "issues")})
    return p


def _flatten(x, prefix=""):
    out = {}
    if isinstance(x, dict):
        for k, v in x.items():
            out.update(_flatten(v, f"{prefix}.{k}" if prefix else k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            out.update(_flatten(v, f"{prefix}[{i + 1}]"))
        out[f"{prefix}.__count"] = len(x)
    else:
        out[prefix] = x
    return out


def diff(old, new, cap=2000):
    a, b = _flatten(old), _flatten(new)
    ch = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            ch.append({"path": k, "old": a.get(k), "new": b.get(k)})
            if len(ch) >= cap:
                break
    return ch


def save(p, path):
    body = {k: v for k, v in p.items() if k != "_snapshot"}
    cur = {k: v for k, v in body.items() if k not in ("audit", "issues")}
    changes = diff(p.get("_snapshot", {}), cur)
    if changes:
        body["audit"].append({"when": dt.datetime.now().isoformat(timespec="seconds"), "who": _user(),
                              "changes": changes})
        p["audit"] = body["audit"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(body, f, indent=1, ensure_ascii=False, default=str)
    p["_snapshot"] = copy.deepcopy(cur)
    return len(changes)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def issue(p, outdir):
    """Lock a version: only when no check fails. Writes final files + a hash manifest."""
    r = compute(p)
    if r["fails"]:
        raise ValueError("Cannot issue: %d check(s) failing." % len(r["fails"]))
    n = p["meta"].get("issue_no", 0) + 1
    folder = os.path.join(outdir, f"issued_v{n}")
    if os.path.exists(folder):
        raise ValueError(f"{folder} already exists.")
    files = generate(p, r, folder, tag=f"v{n}")
    manifest = {"version": n, "issued_at": dt.datetime.now().isoformat(timespec="seconds"), "issued_by": _user(),
                "closing_balance": str(r["closing"]),
                "files": [{"file": os.path.basename(f), "sha256": sha256(f)} for f in files]}
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    p["meta"]["issue_no"] = n
    p["issues"].append(manifest)
    return folder, manifest
