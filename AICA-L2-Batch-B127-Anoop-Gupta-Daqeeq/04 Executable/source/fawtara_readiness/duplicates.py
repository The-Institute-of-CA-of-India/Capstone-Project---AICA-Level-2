"""Duplicate and identity-conflict detection.

Runs on party codes across the whole group (v3.2, CR-33), in three passes:
  1. exact keys     - same cleaned name on different codes
  2. shared keys    - same VAT or CR number (exact), same phone or Arabic name (probable)
  3. fuzzy names    - token-sort similarity inside small blocks (first name token)
Clusters are built with union-find so A~B and B~C become one cluster.
"""

import re
from collections import defaultdict

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

from . import config


class _UnionFind:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _finding(row, code, field, value, cluster=""):
    return {
        "record_id": row["record_id"], "entity": row["entity"], "customer_code": row["customer_code"],
        "code": code, "field": field, "current_value": value, "proposed_value": cluster,
    }


_DIGITS = re.compile(r"\d+")


def _name_sim(a: str, b: str) -> float:
    """Best of word-order-insensitive and subset similarity (handles a dropped word)."""
    return max(fuzz.token_sort_ratio(a, b), fuzz.token_set_ratio(a, b) - 5)


def _differ_only_by_number(a: str, b: str) -> bool:
    """'MINISTRY OF HEALTH OFFICE 301' vs '... OFFICE 307' are different branches."""
    return _DIGITS.sub("#", a) == _DIGITS.sub("#", b) and a != b


def _completeness(row) -> int:
    fields = ("name_en", "name_ar", "_vatin", "cr_number", "address", "city", "_gov", "email", "_phone")
    return sum(bool(row[f]) for f in fields)


def _cr_norm(v) -> str:
    """CR number reduced to its digits (leading zeros dropped); too short to identify a party -> ''."""
    d = _DIGITS_ONLY.sub("", str(v or "")).lstrip("0")
    return d if len(d) >= 5 else ""


_DIGITS_ONLY = re.compile(r"\D")


def find_duplicates(p: pd.DataFrame, main_entity: str = ""):
    """Return (findings, clusters DataFrame).

    Group policy (v3.2, CR-33): one customer record for the whole group.
      - The same party code in several entities is one record extended to each entity: not a duplicate.
      - Different codes with the same name, VAT number or CR number are duplicates, within or across entities.
      - Same name but different CR numbers: possible duplicate, check CR (DUP-04).
    Matching therefore runs on party codes, not on entity rows.
    """
    findings = []
    main_entity = main_entity or getattr(config, "MAIN_ENTITY", "")
    usable = p[(p["_key"] != "") & ~p["name_en"].str.match(config.PLACEHOLDER_NAMES, na=False)].copy()
    by_id = p.set_index("record_id")
    usable["_code"] = [str(c).strip() or rid for c, rid in zip(usable["customer_code"].fillna(""), usable["record_id"])]
    usable["_crn"] = usable["cr_number"].map(_cr_norm)
    rows_of = usable.groupby("_code", sort=False)["record_id"].agg(list).to_dict()
    ents_of = usable.groupby("_code", sort=False)["entity"].agg(lambda s: ", ".join(sorted(set(map(str, s))))).to_dict()
    party = usable.drop_duplicates("_code", keep="first")
    exact_uf, prob_uf, check_uf = _UnionFind(), _UnionFind(), _UnionFind()
    reason = defaultdict(set)

    # ---- Pass 1: same cleaned name on different codes (anywhere in the group)
    d1 = party[party.duplicated("_key", keep=False)]
    for _, (ids, vats, crs) in d1.groupby("_key").agg(
            ids=("_code", list), vats=("_vatin", list), crs=("_crn", list)).iterrows():
        if len(set(vats) - {""}) > 1:
            continue                       # different registered businesses (DUP-03 reports conflicts)
        if len(set(crs) - {""}) > 1:
            for other in ids[1:]:
                check_uf.union(ids[0], other)
            reason[ids[0]].add("same name, different CR")
            continue
        for other in ids[1:]:
            exact_uf.union(ids[0], other)
        reason[ids[0]].add("same name")

    # ---- Pass 2: shared identifiers on different codes
    #  VAT or CR number: the same customer even if the name is spelled differently (exact)
    #  phone or Arabic name: probable
    for col, label, uf, min_sim in (("_vatin", "same VATIN", exact_uf, 60), ("_crn", "same CR", exact_uf, 60),
                                    ("_phone", "same phone", prob_uf, 70), ("_key_ar", "same Arabic name", prob_uf, 85)):
        sub = party[party[col] != ""]
        sub = sub[sub.duplicated(col, keep=False)]
        cols = ["_code", "_key", "city", "_ptype", "_phone", "_vatin", "_crn"]
        for _, idx in sub.groupby(col).indices.items():
            g = sub.iloc[idx]
            rows = [dict(zip(cols, v)) for v in zip(*(g[c].tolist() for c in cols))]
            for i in range(1, len(rows)):
                a, b = rows[0], rows[i]
                if exact_uf.find(a["_code"]) == exact_uf.find(b["_code"]):
                    continue
                if _differ_only_by_number(a["_key"], b["_key"]):
                    continue
                sim = _name_sim(a["_key"], b["_key"])
                # Clearly different names on one VAT number is an identity conflict (VAT-05), not a duplicate.
                if sim < min_sim:
                    continue
                if col in ("_phone", "_key_ar"):
                    # different VAT or CR numbers mean different registered businesses
                    if (a["_vatin"] and b["_vatin"] and a["_vatin"] != b["_vatin"]) or \
                            (a["_crn"] and b["_crn"] and a["_crn"] != b["_crn"]):
                        continue
                if col == "_key_ar":
                    if a["city"] and b["city"] and a["city"].lower() != b["city"].lower():
                        continue
                    # individuals often share a family name: they also need the same phone
                    if "B2C" in (a["_ptype"], b["_ptype"]) and not (a["_phone"] and a["_phone"] == b["_phone"]):
                        continue
                uf.union(a["_code"], b["_code"])
                reason[a["_code"]].add(label)

    # ---- Pass 3: fuzzy names in blocks (whole group)
    blk_all = party.assign(_block=party["_key"].str.split().str[0].str[:4])
    blocked = blk_all[blk_all.duplicated("_block", keep=False)]
    for _, grp in blocked.groupby("_block"):
        if len(grp) > config.FUZZY_MAX_BLOCK:
            grp = grp.assign(_b2=grp["_key"].str[:8])
            blocks = [g for _, g in grp.groupby("_b2")]
        else:
            blocks = [grp]
        for blk in blocks:
            if len(blk) < 2:
                continue
            keys = blk["_key"].tolist()
            ids = blk["_code"].tolist()
            cities = blk["city"].str.lower().tolist()
            vats = blk["_vatin"].tolist()
            crs = blk["_crn"].tolist()
            ptypes = blk["_ptype"].tolist()
            phones = blk["_phone"].tolist()
            matrix = process.cdist(keys, keys, scorer=fuzz.token_sort_ratio,
                                   score_cutoff=config.FUZZY_NAME_THRESHOLD, workers=-1)
            hits_i, hits_j = np.nonzero(np.triu(matrix, k=1))
            for i, j in zip(hits_i.tolist(), hits_j.tolist()):
                if keys[i] == keys[j]:
                    continue   # handled by pass 1
                if _differ_only_by_number(keys[i], keys[j]):
                    continue   # numbered branches of one body
                if "B2C" in (ptypes[i], ptypes[j]) and not (phones[i] and phones[i] == phones[j]):
                    continue   # individuals: similar names are common, need a shared phone
                if vats[i] and vats[j] and vats[i] != vats[j]:
                    continue   # different registered businesses
                if crs[i] and crs[j] and crs[i] != crs[j]:
                    continue   # different commercial registrations
                if cities[i] and cities[j] and cities[i] != cities[j]:
                    continue
                if exact_uf.find(ids[i]) != exact_uf.find(ids[j]):
                    prob_uf.union(ids[i], ids[j])
                    reason[ids[i]].add("similar name")

    # ---- Build clusters (one row per party code; entities lists every entity that uses the code)
    clusters = []
    cluster_of, survivor_of = {}, {}
    need = ["record_id", "entity", "customer_code", "name_en", "name_ar", "_vatin", "city", "_phone", "_last_txn",
            "cr_number", "address", "_gov", "email"]
    members_all = set(exact_uf.parent) | set(prob_uf.parent) | set(check_uf.parent)
    rec = party.set_index("_code").loc[sorted(members_all), need].to_dict("index") if members_all else {}
    fields = ("name_en", "name_ar", "_vatin", "cr_number", "address", "city", "_gov", "email", "_phone")

    def _score(code):
        # survivor without balances: most complete, then most recent activity, then the main entity's code
        r = rec[code]
        ts = r["_last_txn"]
        main = 1 if main_entity and main_entity in ents_of.get(code, "").split(", ") else 0
        return (sum(bool(r[f]) for f in fields), ts.value if pd.notna(ts) else 0, main)

    kinds = ((exact_uf, "DUP-01", "X", "Exact"), (prob_uf, "DUP-02", "P", "Probable"),
             (check_uf, "DUP-04", "C", "Check CR"))
    for uf, code, prefix, label in kinds:
        groups = defaultdict(list)
        for pid in list(uf.parent):
            groups[uf.find(pid)].append(pid)
        for _root, members in groups.items():
            members = sorted(set(members))
            free = [m for m in members if m not in cluster_of]
            ref = None
            if code == "DUP-04" and free and len(free) < len(members):
                # the same name is already in a confirmed cluster: show the new code beside that cluster's survivor
                ref = survivor_of[cluster_of[next(m for m in members if m in cluster_of)]]
            members = free + ([ref] if ref else [])
            if len(members) < 2:
                continue
            cid = f"{prefix}{len(clusters) + 1:05d}"
            scores = [_score(m) for m in members]
            survivor = ref or members[scores.index(max(scores))]
            survivor_of[cid] = survivor
            why = ", ".join(sorted(set().union(*(reason.get(m, set()) for m in members)))) or "same name"
            if ref:
                why = "same name, different CR"
            for m in members:
                r = rec[m]
                if m == ref:                 # reference row only: it keeps its own cluster and findings
                    clusters.append({
                        "cluster_id": cid, "type": label, "match_basis": why, "record_id": r["record_id"],
                        "entity": ents_of[m], "customer_code": r["customer_code"], "name_en": r["name_en"],
                        "name_ar": r["name_ar"], "vatin": r["_vatin"], "city": r["city"],
                        "phone": f"+{r['_phone']}" if r["_phone"] else "",
                        "last_txn_date": r["_last_txn"].date() if pd.notna(r["_last_txn"]) else "",
                        "suggested_survivor": "Yes"})
                    continue
                cluster_of[m] = cid
                for rid in rows_of[m]:
                    rr = by_id.loc[rid]
                    findings.append(_finding({"record_id": rid, "entity": rr["entity"],
                                              "customer_code": rr["customer_code"]},
                                             code, "name_en", rr["name_en"], cid))
                clusters.append({
                    "cluster_id": cid, "type": label,
                    "match_basis": why, "record_id": r["record_id"], "entity": ents_of[m],
                    "customer_code": r["customer_code"], "name_en": r["name_en"], "name_ar": r["name_ar"],
                    "vatin": r["_vatin"], "city": r["city"], "phone": f"+{r['_phone']}" if r["_phone"] else "",
                    "last_txn_date": r["_last_txn"].date() if pd.notna(r["_last_txn"]) else "",
                    "suggested_survivor": "Yes" if m == survivor else "",
                })

    # ---- VATIN shared by different names (any entity) -> VAT-05
    vsub = p[p["_vatin"].str.match(config.VATIN_PATTERN, na=False) & (p["_key"] != "")
             & ~p["_vatin"].str.match(config.VATIN_DUMMY_PATTERN, na=False)
             & p["_key"].str.contains(r"[A-Z]", regex=True)]
    vsub = vsub[vsub["_vatin"].duplicated(keep=False)]
    for vat, grp in vsub.groupby("_vatin"):
        keys = grp["_key"].unique().tolist()
        if len(keys) < 2:
            continue
        base = grp["_key"].value_counts().index[0]
        if any(_name_sim(base, k) < 80 for k in keys if k != base):
            for _, r in grp.iterrows():
                findings.append(_finding(r, "VAT-05", "vatin", r["_vatin"], f"{len(keys)} names share this VATIN"))

    # ---- Same party across entities with conflicting identity -> DUP-03
    multi = usable.groupby("_key")["entity"].transform("nunique")
    for key, grp in usable[multi > 1].groupby("_key"):
        vats = set(grp["_vatin"]) - {""}
        blanks = (grp["_vatin"] == "").sum()
        if len(vats) > 1 or (len(vats) == 1 and blanks > 0):
            for _, r in grp.iterrows():
                findings.append(_finding(r, "DUP-03", "vatin", r["_vatin"],
                                         f"{grp['entity'].nunique()} entities, VATINs: {', '.join(sorted(vats)) or 'none'}"))

    return findings, pd.DataFrame(clusters)
