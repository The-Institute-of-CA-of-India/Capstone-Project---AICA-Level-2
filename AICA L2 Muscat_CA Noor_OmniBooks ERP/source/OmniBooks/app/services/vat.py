"""VAT return working, reconciliation to the ledger, period filing/locking, VAT audit file."""
from collections import defaultdict

from ..db import get_user, tx
from ..ledger import L, PostingError, balance, now, post

SETTLEMENT = "vat_settlement"


def period(conn, pid):
    p = conn.execute("SELECT * FROM vat_periods WHERE id=?", (pid,)).fetchone()
    if not p:
        raise PostingError("VAT period not found")
    return p


def vat_lines(conn, d_from, d_to):
    return conn.execute("""SELECT jl.*, je.date, je.je_no, je.source_type, je.source_id, je.narrative,
        je.adjusts_period_id, a.is_capital, a.name AS account_name
        FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id JOIN accounts a ON a.code=jl.account
        WHERE jl.vat_code IS NOT NULL AND je.date BETWEEN ? AND ? AND je.source_type <> ?
        ORDER BY je.date, je.id""", (d_from, d_to, SETTLEMENT)).fetchall()


def classify(l):
    """Return the return-line keys a journal line contributes to: list of (key, amount)."""
    code, base, vat = l["vat_code"], l["vat_base"], l["vat_amount"]
    out = []
    if l["vat_dir"] == "OUT":
        if code == "SR":
            out += [("S1_SR_VAL", base), ("S1_SR_VAT", vat)]
        elif code == "ZR":
            out.append(("S1_ZR_VAL", base))
        elif code == "EX":
            out.append(("S1_EX_VAL", base))
        elif code == "OS":
            out.append(("MEMO_OUT_OS", base))
    elif l["vat_dir"] == "IN":
        if code == "RC":
            out += [("S2_RC_VAL", base), ("S2_RC_VAT", vat), ("S6_PUR_VAT", vat)]
        elif code == "IM":
            out += [("S4_IM_VAL", base), ("S4_IM_VAT", vat), ("S6_IM_VAT", vat)]
        elif code == "SR" and l["vat_recoverable"]:
            if l["is_capital"]:
                out += [("S6_CAP_VAL", base), ("S6_CAP_VAT", vat)]
            else:
                out += [("S6_PUR_VAL", base), ("S6_PUR_VAT", vat)]
        elif code in ("SR", "BL"):
            out += [("MEMO_IN_BLOCKED_VAL", base), ("MEMO_IN_BLOCKED_VAT", vat)]
        elif code in ("ZR", "EX"):
            out.append(("MEMO_IN_ZR_EX_VAL", base))
        else:
            out.append(("MEMO_IN_OS_VAL", base))
    return out


def compute_return(conn, d_from, d_to):
    totals = defaultdict(int)
    drill = defaultdict(list)
    for l in vat_lines(conn, d_from, d_to):
        for key, amt in classify(l):
            totals[key] += amt
            drill[key].append(l)
    totals["S5_DUE"] = totals["S1_SR_VAT"] + totals["S2_RC_VAT"] + totals["S4_IM_VAT"]
    drill["S5_DUE"] = drill["S1_SR_VAT"] + drill["S2_RC_VAT"] + drill["S4_IM_VAT"]
    totals["S6_TOTAL"] = totals["S6_PUR_VAT"] + totals["S6_IM_VAT"] + totals["S6_CAP_VAT"]
    drill["S6_TOTAL"] = drill["S6_PUR_VAT"] + drill["S6_IM_VAT"] + drill["S6_CAP_VAT"]
    totals["S7_NET"] = totals["S5_DUE"] - totals["S6_TOTAL"]
    # Reconciliation to the ledger (VAT control accounts, excluding settlement entries)
    out_ledger = -balance(conn, "2200", d_from, d_to, exclude_sources=(SETTLEMENT,))
    in_ledger = balance(conn, "1300", d_from, d_to, exclude_sources=(SETTLEMENT,))
    recon = dict(output_return=totals["S5_DUE"], output_ledger=out_ledger,
                 input_return=totals["S6_TOTAL"], input_ledger=in_ledger,
                 ok=(totals["S5_DUE"] == out_ledger and totals["S6_TOTAL"] == in_ledger))
    adjustments = conn.execute("""SELECT je.*, p.name AS adj_period FROM journal_entries je
        JOIN vat_periods p ON p.id=je.adjusts_period_id WHERE je.date BETWEEN ? AND ?""", (d_from, d_to)).fetchall()
    return dict(totals=totals, drill=drill, recon=recon, adjustments=adjustments)


def file_period(conn, pid, ota_reference=""):
    p = period(conn, pid)
    if p["status"] == "FILED":
        raise PostingError("Already filed")
    r = compute_return(conn, p["start_date"], p["end_date"])
    if not r["recon"]["ok"]:
        raise PostingError("The VAT working does not reconcile to the ledger - fix this before filing")
    t = r["totals"]
    with tx(conn):
        out_v, in_v, net = t["S5_DUE"], t["S6_TOTAL"], t["S7_NET"]
        if out_v or in_v:
            post(conn, p["end_date"], SETTLEMENT, pid, f"VAT settlement {p['name']} (return filed)", [
                L("2200", out_v, 0, "Clear output VAT"), L("1300", 0, in_v, "Clear input VAT"),
                L("2210", 0, net, f"Net VAT payable {p['name']}")])
        conn.execute("UPDATE vat_periods SET status='FILED', filed_on=?, filed_by=?, ota_reference=? WHERE id=?",
                     (now(), get_user(conn), ota_reference, pid))


def audit_file_rows(conn, d_from, d_to):
    from .refs import doc_ref
    rows = []
    for l in vat_lines(conn, d_from, d_to):
        ref = doc_ref(conn, l["source_type"], l["source_id"])
        rows.append([l["date"], l["je_no"], l["source_type"], ref["ref"], ref["party"], ref["vatin"], l["account"],
                     l["account_name"], l["vat_dir"], l["vat_code"], l["vat_base"], l["vat_amount"],
                     "Yes" if l["vat_recoverable"] else ("" if l["vat_dir"] == "OUT" else "No"),
                     ref["attachment"]])
    return rows
