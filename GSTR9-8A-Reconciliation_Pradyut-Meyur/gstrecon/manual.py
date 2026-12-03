"""Manual work: links, unmatches (blocked pairs), confirmations, reviews, remarks, RCM marks, audit trail.

Same rules as the browser tool. Records are identified by their ids ('T15' = Tally Excel row 15,
'G23' = GSTR-8A Excel row 23), so saved work re-applies to the same files. Saved per client + FY.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from . import classic as C
from .db import Database

SCHEMA = """CREATE TABLE IF NOT EXISTS manual_work_v2 (
    client_id INTEGER NOT NULL, fy TEXT NOT NULL, data TEXT NOT NULL, updated_at TEXT NOT NULL,
    PRIMARY KEY (client_id, fy))"""


def now() -> str:
    return datetime.now().strftime("%d-%m-%Y %H:%M:%S")


def new_work() -> dict:
    return {"links": [], "forbidden": [], "meta": {}, "audit": [], "linkSeq": 0,
            "rcmBooks": {"igst": None, "cgst": None, "sgst": None}}


def load(db: Database, client_id: int, fy: str) -> dict:
    db.execute(SCHEMA)
    rows = db.query("SELECT data FROM manual_work_v2 WHERE client_id=? AND fy=?", (client_id, fy))
    work = new_work()
    if rows:
        work.update(json.loads(rows[0]["data"]))
    return work


def save(db: Database, client_id: int, fy: str, work: dict) -> None:
    db.execute(SCHEMA)
    db.execute("INSERT OR REPLACE INTO manual_work_v2(client_id, fy, data, updated_at) VALUES (?,?,?,?)",
               (client_id, fy, json.dumps(work, default=str), datetime.now().isoformat(timespec="seconds")))


def engine_input(work: dict) -> dict:
    return {"links": work.get("links", []), "forbidden": work.get("forbidden", [])}


def _invs(recs) -> str:
    return ", ".join(r["inv"] or "(blank)" for r in recs)


def audit_entry(work: dict, action: str, row: dict | None, detail: str = "", remark: str = "") -> None:
    t, g = (row["t"], row["g"]) if row else ([], [])
    work["audit"].append({"ts": now(), "action": action, "gstin": row.get("gstin", "") if row else "",
                          "tInv": _invs(t), "tRows": ", ".join(str(r["row"]) for r in t),
                          "gInv": _invs(g), "gRows": ", ".join(str(r["row"]) for r in g),
                          "detail": detail, "remark": remark})


def apply_meta(rows: list[dict], work: dict) -> None:
    """Copy saved review marks / remarks / RCM amounts onto result rows (keyed by row key)."""
    for r in rows:
        m = work["meta"].get(r["key"], {})
        r["reviewed"] = bool(m.get("reviewed"))
        r["remark"] = m.get("remark", "")
        r["rcmPaid"] = m.get("rcmPaid")


def set_review(work: dict, row: dict, reviewed: bool, remark: str, rcm_paid: int | None = None) -> None:
    m = work["meta"].get(row["key"], {})
    if bool(m.get("reviewed")) != reviewed:
        audit_entry(work, "MARKED REVIEWED" if reviewed else "REVIEW REMOVED", row, "Status: " + row["status"], remark)
    if (m.get("remark") or "") != remark:
        audit_entry(work, "REMARK", row, "Status: " + row["status"], remark)
    if rcm_paid is not None and m.get("rcmPaid") != rcm_paid:
        audit_entry(work, "RCM AMOUNT RECORDED", row, f"Tally RCM amount ₹{C.fmt_money(rcm_paid)}", remark)
    new = dict(m, reviewed=reviewed, remark=remark)
    if rcm_paid is not None:
        new["rcmPaid"] = rcm_paid
    work["meta"][row["key"]] = new


def unmatch(work: dict, row: dict, remark: str = "") -> None:
    if row.get("manual"):
        work["links"] = [l for l in work["links"] if l["id"] != row.get("linkId")]
    for t in row["t"]:
        for g in row["g"]:
            k = t["id"] + "|" + g["id"]
            if k not in work["forbidden"]:
                work["forbidden"].append(k)
    audit_entry(work, "UNMATCH", row, ("Manual link removed" if row.get("manual") else
                                       f"Automatic {row['method']} rejected") + f" (was {row['status']})", remark)


def confirm(work: dict, row: dict, remark: str = "") -> None:
    work["linkSeq"] = work.get("linkSeq", 0) + 1
    work["links"].append({"id": f"L{work['linkSeq']}", "t": [r["id"] for r in row["t"]],
                          "g": [r["id"] for r in row["g"]], "remark": remark, "ts": now(), "fromLevel": row["level"]})
    m = work["meta"].get(row["key"], {})
    work["meta"][row["key"]] = dict(m, reviewed=True, remark=remark or m.get("remark", ""))
    audit_entry(work, "CONFIRM MATCH", row, f"Confirmed {row['method']} (was {row['status']})", remark)


def link(work: dict, base: dict, others: list[dict], remark: str, rec_row: dict, action: str = "MANUAL LINK") -> dict:
    """Link base record with counterpart record(s). rec_row: record id -> current result row."""
    t_ids = [base["id"]] if base["src"] == "T" else [o["id"] for o in others]
    g_ids = [base["id"]] if base["src"] == "G" else [o["id"] for o in others]
    all_ids = t_ids + g_ids
    for l in [l for l in work["links"] if any(i in all_ids for i in l["t"] + l["g"])]:
        work["links"].remove(l)
        work["audit"].append({"ts": now(), "action": "MANUAL LINK REPLACED", "gstin": "", "tInv": ", ".join(l["t"]),
                              "tRows": "", "gInv": ", ".join(l["g"]), "gRows": "",
                              "detail": "Replaced by a new manual link", "remark": ""})
    overridden = []
    for i in all_ids:
        r = rec_row.get(i)
        if r and r["kind"] == "MATCH" and not r.get("manual") and r not in overridden:
            overridden.append(r)
    for r in overridden:
        audit_entry(work, "AUTO MATCH OVERRIDDEN", r, f"Automatic {r['method']} ({r['status']}) replaced by manual link",
                    remark)
    work["forbidden"] = [k for k in work["forbidden"]
                         if not (k.split("|")[0] in t_ids and k.split("|")[1] in g_ids)]
    work["linkSeq"] = work.get("linkSeq", 0) + 1
    lk = {"id": f"L{work['linkSeq']}", "t": t_ids, "g": g_ids, "remark": remark, "ts": now()}
    work["links"].append(lk)
    tr = [base] if base["src"] == "T" else others
    gr = [base] if base["src"] == "G" else others
    work["audit"].append({"ts": lk["ts"], "action": action, "gstin": (tr or gr)[0]["gstin"], "tInv": _invs(tr),
                          "gInv": _invs(gr), "tRows": ", ".join(str(r["row"]) for r in tr),
                          "gRows": ", ".join(str(r["row"]) for r in gr),
                          "detail": (f"Split / consolidated ({len(tr)}:{len(gr)}) approved by user. "
                                     if len(tr) > 1 or len(gr) > 1 else "") +
                          ("Different GSTINs linked. " if tr and gr and tr[0]["gstin"] != gr[0]["gstin"] else ""),
                          "remark": remark})
    return lk


def remove_link(work: dict, link_id: str, by_id: dict) -> None:
    lk = next((l for l in work["links"] if l["id"] == link_id), None)
    if not lk:
        return
    work["links"].remove(lk)
    work["audit"].append({"ts": now(), "action": "MANUAL LINK REMOVED",
                          "gstin": by_id.get(lk["t"][0], {}).get("gstin", "") if lk["t"] else "",
                          "tInv": ", ".join(by_id.get(i, {}).get("inv", i) for i in lk["t"]), "tRows": "",
                          "gInv": ", ".join(by_id.get(i, {}).get("inv", i) for i in lk["g"]), "gRows": "",
                          "detail": "Automatic matching re-applied to these records", "remark": ""})


def allow_again(work: dict, key: str, by_id: dict) -> None:
    work["forbidden"] = [k for k in work["forbidden"] if k != key]
    t, g = key.split("|")
    work["audit"].append({"ts": now(), "action": "BLOCK REMOVED", "gstin": by_id.get(t, {}).get("gstin", ""),
                          "tInv": by_id.get(t, {}).get("inv", t), "tRows": "", "gInv": by_id.get(g, {}).get("inv", g),
                          "gRows": "", "detail": "Automatic matching allowed again", "remark": ""})


FIND_TAG = {"text": "text", "normalised": "same no. (format differs)", "numeric": "numeric part =",
            "amount": "amount =", "party": "GSTIN / name", "all": ""}


def smart_find(r: dict, query: str, S: dict) -> str:
    """Why a record matches the typed text ('' = no match). Format-independent, as in the browser tool."""
    qs = (query or "").strip()
    if not qs:
        return "all"
    low = qs.lower()
    if low in (r["inv"] or "").lower():
        return "text"
    nq = C.norm_key(qs, S).replace("|", "")
    if len(nq) >= 2 and nq in (r.get("kNorm") or "").replace("|", ""):
        return "normalised"
    qn = C.numeric_keys(qs, S)
    if qn and r.get("kNum") and any(k in qn for k in r["kNum"]):
        qa = C.alpha_key(qs, S)
        if not qa or not r.get("kAlpha") or qa == r["kAlpha"]:
            return "numeric"
    if re.fullmatch(r"[₹\s\d,.\-]+", qs) and re.search(r"\d", qs):
        a = C.parse_amount(qs.replace("₹", ""))
        if not a["invalid"] and not a["blank"] and a["v"]:
            v = abs(a["v"])
            tt = r["igst"] + r["cgst"] + r["sgst"]
            if any(abs(abs(x) - v) <= 100 for x in (r["taxable"], tt, r["taxable"] + tt)):
                return "amount"
    if low in (r["gstin"] + " " + (r.get("name") or "")).lower():
        return "party"
    return ""
