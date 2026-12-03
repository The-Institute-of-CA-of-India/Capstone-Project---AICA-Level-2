"""Runs the reconciliation and shapes results for screens and the Excel report."""
from __future__ import annotations

from datetime import date

import pandas as pd

from . import classic as C
from . import manual as M

ST = C.STATUS
CODE = {v: k for k, v in ST.items()}
TAB_ORDER = [
    ("All Reconciled Invoices", None), ("Exact Matches", ST["EXACT"]), ("Invoice Format Matches", ST["FORMAT"]),
    ("Tax Differences", ST["TAXDIFF"]), ("Partially Matched", ST["PARTIAL"]), ("Only in Tally", ST["ONLY_T"]),
    ("Only in GSTR-8A", ST["ONLY_G"]), ("Duplicate Invoices", ST["DUP"]), ("Ambiguous Matches", ST["AMB"]),
]
STATUS_COLOR = {ST["EXACT"]: "E3F5EA", ST["FORMAT"]: "DDF3F1", ST["TAXDIFF"]: "FDE7E5", ST["PARTIAL"]: "FFF3D6",
                ST["ONLY_T"]: "FDEAD7", ST["ONLY_G"]: "FBE4EF", ST["DUP"]: "EEE8FD", ST["AMB"]: "ECEFF3"}

# user-facing defaults (tolerances in rupees) -> engine settings (paise)
DEFAULT_UI = {"tol_taxable": 1.0, "tol_igst": 1.0, "tol_cgst": 1.0, "tol_sgst": 1.0, "dateTolDays": 0,
              "validationWindowDays": 7, "separators": C.DEFAULT_SETTINGS["separators"], "ignoreCase": True,
              "stripLeadingZeros": True, "stripFY": True, "enableL3": True, "enableL4": True, "enableL5": True,
              "enableL6": True, "fuzzyThreshold": 80, "rcmSeparate": True, "absAmounts": False}


def engine_settings(ui: dict | None) -> dict:
    u = {**DEFAULT_UI, **(ui or {})}
    s = {k: u[k] for k in ("dateTolDays", "validationWindowDays", "separators", "ignoreCase", "stripLeadingZeros",
                           "stripFY", "enableL3", "enableL4", "enableL5", "enableL6", "fuzzyThreshold", "rcmSeparate",
                           "absAmounts")}
    s["dateTolDays"], s["validationWindowDays"], s["fuzzyThreshold"] = \
        int(s["dateTolDays"]), int(s["validationWindowDays"]), int(s["fuzzyThreshold"])
    s["tol"] = {f: int(round(float(u["tol_" + f]) * 100)) for f in C.AMOUNT_FIELDS}
    return C.full_settings(s)


def run(T: list[dict], G: list[dict], ui_settings: dict | None, work: dict) -> dict:
    S = engine_settings(ui_settings)
    res = C.reconcile(T, G, S, M.engine_input(work))
    M.apply_meta(res["rows"], work)
    res["T"], res["G"] = T, G
    res["byId"] = {r["id"]: r for r in list(T) + list(G)}
    res["recRow"] = {}
    for row in res["rows"]:
        for r in row["t"] + row["g"]:
            res["recRow"][r["id"]] = row
    res["summary"] = C.summarize(res["rows"])
    return res


# ---- RCM ---------------------------------------------------------------------------------------
def _sum(recs, f):
    return sum(r[f] for r in recs)


def rcm_paid_heads(r: dict) -> dict:
    g = {"igst": _sum(r["g"], "igst"), "cgst": _sum(r["g"], "cgst"), "sgst": _sum(r["g"], "sgst")}
    g8 = g["igst"] + g["cgst"] + g["sgst"]
    paid = r.get("rcmPaid")
    if paid is None or paid == g8:
        return g
    if not g8:
        half = C.js_round(paid / 2)
        return {"igst": 0, "cgst": half, "sgst": paid - half}
    igst, cgst = C.js_round(paid * g["igst"] / g8), C.js_round(paid * g["cgst"] / g8)
    return {"igst": igst, "cgst": cgst, "sgst": paid - igst - cgst}


def rcm_summary(rows: list[dict]) -> dict:
    lst = [r for r in rows if r["rcm"] or any(x["rcmTax"] for x in r["t"])]
    tot = {"n": 0, "taxable8A": 0, "taxableT": 0, "igst": 0, "cgst": 0, "sgst": 0, "bookedT": 0, "rcmTaxT": 0,
           "notInTally": 0, "notInTallyTax": 0, "noTaxable": 0}
    for r in lst:
        tot["n"] += 1
        for f in ("igst", "cgst", "sgst"):
            tot[f] += _sum(r["g"], f)
        tot["taxable8A"] += _sum(r["g"], "taxable")
        tot["taxableT"] += _sum(r["t"], "taxable")
        tot["bookedT"] += _sum(r["t"], "igst") + _sum(r["t"], "cgst") + _sum(r["t"], "sgst")
        tot["rcmTaxT"] += _sum(r["t"], "rcmTax")
        g8 = _sum(r["g"], "igst") + _sum(r["g"], "cgst") + _sum(r["g"], "sgst")
        if not r["t"]:
            tot["notInTally"] += 1
            tot["notInTallyTax"] += g8
        elif r["g"] and not _sum(r["t"], "taxable"):
            tot["noTaxable"] += 1
    tot["tax8A"] = tot["igst"] + tot["cgst"] + tot["sgst"]
    conf = {"n": 0, "igst": 0, "cgst": 0, "sgst": 0}
    tot["withRcm8A"] = 0
    for r in lst:
        if not any(x["rcm"] for x in r["g"]):
            continue
        tot["withRcm8A"] += 1
        if not r.get("reviewed"):
            continue
        h = rcm_paid_heads(r)
        conf["n"] += 1
        for f in ("igst", "cgst", "sgst"):
            conf[f] += h[f]
    conf["total"] = conf["igst"] + conf["cgst"] + conf["sgst"]
    tot["conf"] = conf
    return {"list": lst, "tot": tot}


def rcm_assessment(r: dict, S: dict) -> str:
    tol = S["tol"]
    t_tax = sum(x["igst"] + x["cgst"] + x["sgst"] for x in r["t"])
    t_taxable, g_taxable = _sum(r["t"], "taxable"), _sum(r["g"], "taxable")
    if not r["g"]:
        return "RCM tax booked in Tally, but GSTR-8A does not show this invoice as reverse charge"
    if not r["t"]:
        return "Not found in Tally purchase register – check whether the expense / RCM liability is booked (journal?)"
    out = []
    if not any(x["rcm"] for x in r["g"]):
        out.append("Supplier reported FORWARD charge in GSTR-8A, but RCM tax is booked in Tally")
    if not t_taxable:
        out.append("Tally voucher has no taxable value (e.g. TDS-only voucher) – expense may be booked by journal")
    elif abs(t_taxable - g_taxable) > tol["taxable"]:
        out.append(f"Taxable value differs by ₹{C.fmt_money(t_taxable - g_taxable)}")
    if t_tax:
        out.append(f"Input GST ₹{C.fmt_money(t_tax)} booked in purchase voucher – check (RCM supply)")
    return "; ".join(out) if out else "Taxable value agrees"


# ---- row shaping ---------------------------------------------------------------------------------
def _date_of(recs):
    if len(recs) == 1 and recs[0]["date"]:
        d = recs[0]["date"]
        return date(d["y"], d["m"], d["d"])
    return ", ".join(C.fmt_date(r["date"]) if r["date"] else (r.get("dateRaw") or "") for r in recs
                     if r["date"] or r.get("dateRaw")) or None


ROW_COLUMNS = ["Sr. No.", "GSTIN", "Supplier Name", "Tally Invoice Number", "GSTR-8A Invoice Number",
               "Tally Invoice Date", "GSTR-8A Invoice Date", "Matching Method", "Match Confidence (%)",
               "Tally Taxable Value", "GSTR-8A Taxable Value", "Taxable Difference", "Tally IGST", "GSTR-8A IGST",
               "IGST Difference", "Tally CGST", "GSTR-8A CGST", "CGST Difference", "Tally SGST", "GSTR-8A SGST",
               "SGST Difference", "Final Reconciliation Status", "Manual", "Reviewed", "Remarks", "Tally Excel Row(s)",
               "GSTR-8A Excel Row(s)", "Matching Explanation / Audit Note"]
SUM_COLUMNS = {c for c in ROW_COLUMNS if any(k in c for k in ("Value", "IGST", "CGST", "SGST", "Difference"))}


def row_record(r: dict, i: int) -> dict:
    out = {"Sr. No.": i + 1, "GSTIN": r["gstin"], "Supplier Name": r["name"],
           "Tally Invoice Number": ", ".join(x["inv"] for x in r["t"]) or None,
           "GSTR-8A Invoice Number": ", ".join(x["inv"] for x in r["g"]) or None,
           "Tally Invoice Date": _date_of(r["t"]), "GSTR-8A Invoice Date": _date_of(r["g"]),
           "Matching Method": r["method"], "Match Confidence (%)": r["confidence"]}
    for f, lab in (("taxable", "Taxable Value"), ("igst", "IGST"), ("cgst", "CGST"), ("sgst", "SGST")):
        out[f"Tally {lab}"] = r["totals"]["t_" + f] / 100 if r["t"] else None
        out[f"GSTR-8A {lab}"] = r["totals"]["g_" + f] / 100 if r["g"] else None
        out[f"{'Taxable' if f == 'taxable' else lab} Difference"] = r["diffs"][f] / 100
    out.update({"Final Reconciliation Status": r["status"], "Manual": "Yes" if r.get("manual") else "",
                "Reviewed": "Yes" if r.get("reviewed") else "", "Remarks": r.get("remark", ""),
                "Tally Excel Row(s)": ", ".join(str(x["row"]) for x in r["t"]),
                "GSTR-8A Excel Row(s)": ", ".join(str(x["row"]) for x in r["g"]),
                "Matching Explanation / Audit Note": ("[Tally Journal voucher] " if any(x.get("journal") for x in r["t"])
                                                      else "") + r["explanation"] +
                (" | " + "; ".join(r["notes"]) if r["notes"] else "")})
    return out


def rows_frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([row_record(r, i) for i, r in enumerate(rows)], columns=ROW_COLUMNS)


def record_frame(recs: list[dict], status_of: dict | None = None) -> pd.DataFrame:
    data = []
    for r in recs:
        row = status_of.get(r["id"]) if status_of else None
        data.append({"Status": row["status"] if row else "", "Invoice No": r["inv"],
                     "Date": C.fmt_date(r["date"]) or r.get("dateRaw", ""), "Supplier": r["name"], "GSTIN": r["gstin"],
                     "Taxable": r["taxable"] / 100, "IGST": r["igst"] / 100, "CGST": r["cgst"] / 100,
                     "SGST": r["sgst"] / 100, "Row": r["row"], "id": r["id"]})
    return pd.DataFrame(data, columns=["Status", "Invoice No", "Date", "Supplier", "GSTIN", "Taxable", "IGST", "CGST",
                                       "SGST", "Row", "id"])


# ---- revised difference after the user's confirmations ------------------------------------------------------
HEADS = ("taxable", "igst", "cgst", "sgst")


def is_accepted(r: dict) -> bool:
    """A matched line (Tally + GSTR-8A) whose difference the user has accepted: confirmed match, manual link or
    marked as reviewed (also via the RCM tab)."""
    return bool(r["t"] and r["g"] and (r.get("reviewed") or r.get("manual")))


def revised_differences(rows: list[dict]) -> dict:
    """Split the total difference (Tally − GSTR-8A) into what the user accepted and what is still open.

    Every amount is in paise, per head, with 'tax' = IGST + CGST + SGST. Lines:
      total     – difference over all reconciliation lines (same as the financial summary)
      accepted  – differences on matched lines confirmed / linked / reviewed by the user
      open_*    – what is left, by reason; revised = total − accepted = sum of open_* lines
    """
    def acc(lst):
        d = {h: sum(r["diffs"][h] for r in lst) for h in HEADS}
        d["tax"] = d["igst"] + d["cgst"] + d["sgst"]
        d["n"] = len(lst)
        d["n_diff"] = sum(1 for r in lst if any(r["diffs"][h] for h in HEADS))
        return d
    accepted = [r for r in rows if is_accepted(r)]
    rest = [r for r in rows if not is_accepted(r)]
    groups = {
        "accepted": accepted,
        "open_matched": [r for r in rest if r["t"] and r["g"]],
        "open_only_t": [r for r in rest if r["t"] and not r["g"] and r["status"] == ST["ONLY_T"]],
        "open_only_g": [r for r in rest if r["g"] and not r["t"] and r["status"] == ST["ONLY_G"]],
    }
    used = {id(r) for lst in groups.values() for r in lst}
    groups["open_other"] = [r for r in rest if id(r) not in used]
    out = {k: acc(v) for k, v in groups.items()}
    out["total"] = acc(rows)
    out["revised"] = acc(rest)
    by_status = {}
    for r in accepted:
        by_status.setdefault(r["status"], []).append(r)
    out["accepted_by_status"] = {k: acc(v) for k, v in by_status.items()}
    out["accepted_rows"] = accepted
    return out


REVISED_LINES = [
    ("total", "A. Total difference (all lines)"),
    ("accepted", "B. Less: accepted by you (confirmed / reviewed)"),
    ("revised", "C. Revised difference to explain (A − B)"),
    ("open_matched", "    of which: matched lines not yet confirmed"),
    ("open_only_t", "    of which: only in Tally"),
    ("open_only_g", "    of which: only in GSTR-8A"),
    ("open_other", "    of which: duplicates / ambiguous / other"),
]
