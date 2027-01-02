"""MSME Compliance Desk - locking a finalised year, and the few figures typed in for the reports.

You do not need to open this file. Run app.py.

When a year is locked, the figures of every bill and the rules used are kept. After that, a change
(a new Tally file, a vendor's category, a payment matched by hand) is accepted only if the figures of the
locked year stay exactly the same. Otherwise the change is undone and the bill is named.
"""
import json

import md_calc as calc
import md_db as db
from md_checks import data_date
from md_db import DeskError, fy_end, fy_label, now, rupees, show_date
from md_import import paise

FIELDS = ("opening", "added", "allowed", "closing", "interest", "unpaid", "late45")
NAMES = {"opening": "brought forward", "added": "disallowed", "allowed": "allowed on payment", "closing": "carried forward",
         "interest": "interest", "unpaid": "unpaid at 31 March", "late45": "unpaid beyond 45 days"}
NEAR = 10       # paise: a later part payment can move a rounding paisa from one part to another

# Figures the app cannot see in Tally. key: (title, help)
INPUTS = {
    "interest_booked": ("Interest on MSME dues debited to profit and loss", "As in the books for the year. Zero if nothing was booked."),
    "interest_paid": ("Interest actually paid to MSME suppliers in the year", "Under section 16 of the MSMED Act."),
    "unbilled_msme": ("Unbilled dues to micro and small suppliers at 31 March", "Goods or services received, bill not received. For the ageing."),
    "unbilled_other": ("Unbilled dues to other suppliers at 31 March", "For the ageing."),
}


# ------------------------------------------------------------------ typed figures
def inputs(client, fy):
    have = {r["key"]: r["value"] for r in client.q("SELECT key,value FROM year_inputs WHERE fy=?", (fy,))}
    return {k: int(have[k]) if k in have else None for k in INPUTS}


def save_inputs(client, fy, typed, preparer, user):
    _open(client, fy)
    client.use_year(fy)
    old = inputs(client, fy)
    for k, text in typed.items():
        new = paise(text) if str(text).strip() else None
        if new is not None and new < 0:
            raise DeskError(f"{INPUTS[k][0]} cannot be negative.")
        if new == old[k]:
            continue
        if new is None:
            client.con.execute("DELETE FROM year_inputs WHERE fy=? AND key=?", (fy, k))
        else:
            client.con.execute("INSERT OR REPLACE INTO year_inputs VALUES(?,?,?,?,?)", (fy, k, str(new), user, now()))
        client.log(user, f"{fy}: {INPUTS[k][0]} changed from {rupees(old[k]) or 'blank'} to {rupees(new) or 'blank'}")
    was = client.one("SELECT preparer FROM years WHERE fy=?", (fy,))[0]
    if (was or "") != preparer.strip():
        client.con.execute("UPDATE years SET preparer=? WHERE fy=?", (preparer.strip() or None, fy))
        client.log(user, f"{fy}: preparer set to {preparer.strip() or 'blank'}")
    client.con.commit()


def mark_reviewed(client, fy, user, yes=True):
    _open(client, fy)
    client.use_year(fy)
    client.con.execute("UPDATE years SET reviewer=? WHERE fy=?", (user if yes else None, fy))
    client.log(user, f"{fy}: {'marked as reviewed' if yes else 'review mark removed'}")
    client.con.commit()


def _open(client, fy):
    if year(client, fy)["locked"]:
        raise DeskError(f"{fy_label(fy)} is locked. A Reviewer can unlock it on the Reports page.")


def year(client, fy):
    r = client.one("SELECT * FROM years WHERE fy=?", (fy,))
    return dict(r) if r else dict(fy=fy, locked=0, preparer=None, reviewer=None, locked_by=None, locked_at=None, data_date=None, frozen=None)


# ------------------------------------------------------------------ the lock
def figures(book, rules, fy):
    """{bill key: [label, figures]} for every bill that matters to the year."""
    end, out = fy_end(fy), {}
    for r in calc.year_result(book, rules, fy)["rows"]:
        b = r["b"]
        if b["book_date"] > end:
            continue
        unpaid = b["gross"] - sum(p["amount"] for p in r["parts"] if p["booked"] and p["booked"] <= end)
        late = sum(p["amount"] for p in r["parts"] if r["mse"] and r["mca_due"] and r["mca_due"] < end and not (p["on"] and p["on"] <= end))
        v = [r[k] for k in FIELDS[:5]] + [unpaid, late]
        if any(v):
            out[b["bill_key"]] = [f"{b['vendor']}, bill {b['bill_no']}", v]
    return out


def not_ready(client, book, rules, fy):
    """Why the year cannot be locked yet, in plain words. Empty if it can."""
    y, why = year(client, fy), []
    if not book.upto or book.upto < fy_end(fy):
        return [f"Tally data must be complete up to {show_date(fy_end(fy))}. It is up to {show_date(book.upto) or 'no date'}."]
    wait = [r for r in calc.year_result(book, rules, fy)["rows"] if r["b"]["year"] == fy and r["cls"] == calc.COUNTED and any(p["result"] == "Not yet due" for p in r["parts"])]
    if wait:
        last = max(r["due"] for r in wait)
        why.append(f"{len(wait)} bill(s) fall due after 31 March. Whether they are disallowed depends on payment by the due date, so add the Day Book up to {show_date(calc.add_days(last, 1))} first.")
    if not y["preparer"]:
        why.append("Enter the preparer's name under 'Year details'.")
    if not y["reviewer"]:
        why.append("A Reviewer must press 'Mark as reviewed' under 'Year details'.")
    return why


def lock(client, common, fy, user, role):
    if role != "Reviewer":
        raise DeskError("Only a user with the Reviewer role can lock a year.")
    _open(client, fy)
    rules, book = calc.load_rules(common, client), calc.Book(client)
    why = not_ready(client, book, rules, fy)
    if why:
        raise DeskError("The year cannot be locked yet.\n\n" + "\n".join(f"- {x}" for x in why))
    rows = figures(book, rules, fy)
    keep = dict(rules=[[c, d, v, ""] for c, x in rules.dated.items() for d, v in x], switch=rules.switch, rows=rows)
    client.con.execute("UPDATE years SET locked=1, locked_by=?, locked_at=?, data_date=?, frozen=? WHERE fy=?", (user, now(), book.upto, json.dumps(keep), fy))
    client.log(user, f"{fy} locked with {len(rows)} bills, disallowed {rupees(sum(x[1][1] for x in rows.values()))}")
    client.con.commit()


def unlock(client, fy, reason, user, role):
    if role != "Reviewer":
        raise DeskError("Only a user with the Reviewer role can unlock a year.")
    if not year(client, fy)["locked"]:
        raise DeskError("This year is not locked.")
    if not reason.strip():
        raise DeskError("Please write the reason for unlocking.")
    client.con.execute("UPDATE years SET locked=0, locked_by=NULL, locked_at=NULL, frozen=NULL, reviewer=NULL WHERE fy=?", (fy,))
    client.con.execute("INSERT INTO overrides(record,field,old,new,reason,user,at) VALUES(?,?,?,?,?,?,?)", (fy_label(fy), "lock", "locked", "open", reason.strip(), user, now()))
    client.log(user, f"{fy} unlocked: {reason.strip()}")
    client.con.commit()


def differences(client, book, fy, rules=None):
    """[(bill, what, locked figure, figure now)] for a locked year."""
    frozen = year(client, fy)["frozen"]
    if not frozen:
        return []
    old = json.loads(frozen)["rows"]
    new = figures(book, rules or calc.load_rules(None, client, fy), fy)
    out = []
    for k in sorted(set(old) | set(new)):
        a, b = (x.get(k, [None, [0] * len(FIELDS)]) for x in (old, new))
        for f, x, y in zip(FIELDS, a[1], b[1]):
            if abs(x - y) > NEAR:
                out.append((a[0] or b[0], NAMES[f], x, y))
    return out


def lock_test(client):
    """Called after a change, before it is accepted. Returns what it would alter in a locked year."""
    book = calc.Book(client)
    for r in client.q("SELECT fy FROM years WHERE locked=1 ORDER BY fy"):
        if not book.upto or book.upto < fy_end(r["fy"]):
            return f"{fy_label(r['fy'])} is locked, and this would remove its Tally data. Nothing was changed."
        bad = differences(client, book, r["fy"])
        if bad:
            lines = [f"- {n}: {what} {rupees(x)} would become {rupees(y)}" for n, what, x, y in bad[:5]]
            more = f"\n- and {len(bad) - 5} more" if len(bad) > 5 else ""
            return (f"{fy_label(r['fy'])} is locked, and this would change its figures. Nothing was changed.\n\n" + "\n".join(lines) + more
                    + "\n\nIf the change is right, a Reviewer can unlock the year on the Reports page.")
    return None


db.LOCK_TEST = lock_test


# ------------------------------------------------------------------ MSME-1: reasons and TReDS
def half_years(fy):
    """[(key, first day, last day, due date of the form, label)]"""
    y = int(fy[:4])
    return [(f"{fy}/1", f"{y}-04-01", f"{y}-09-30", f"{y}-10-31", f"April to September {y}"),
            (f"{fy}/2", f"{y}-10-01", f"{y + 1}-03-31", f"{y + 1}-04-30", f"October {y} to March {y + 1}")]


REASONS = ["Bill or supply under dispute", "Quality or quantity difference under reconciliation", "Delay in receipt of the supplier's bill", "Supplier's bank details awaited",
           "Cash flow constraints", "Payment held at the supplier's request"]


def save_reason(client, half, vids, reason, user):
    _open(client, half[:7])
    if not vids:
        raise DeskError("Select one or more suppliers first.")
    reason = " ".join(reason.split())
    if len(reason) > 2000:
        raise DeskError("MCA allows up to 2,000 letters for the reason.")
    for v in vids:
        if reason:
            client.con.execute("INSERT OR REPLACE INTO delay_reasons VALUES(?,?,?,?,?)", (half, v, reason, user, now()))
        else:
            client.con.execute("DELETE FROM delay_reasons WHERE half=? AND vendor_id=?", (half, v))
    client.log(user, f"MSME-1 {half}: reason for {len(vids)} supplier(s) set to '{reason}'")
    client.con.commit()


def save_treds(client, sid, yes, user):
    s = client.one("SELECT skey, voucher_date FROM settlements WHERE id=?", (sid,))
    if not s:
        raise DeskError("This payment has changed. Please open the page again.")
    _open(client, db.fy_of(s["voucher_date"]))
    client.con.execute("INSERT OR REPLACE INTO treds VALUES(?,?,?,?)", (s["skey"], 1 if yes else 0, user, now()))
    client.log(user, f"Payment of {show_date(s['voucher_date'])} marked as {'paid through TReDS' if yes else 'not through TReDS'}")
    client.con.commit()


def is_treds(client, sid):
    r = client.one("SELECT COALESCE(t.yes, " + calc.TREDS_SQL + ") FROM settlements s LEFT JOIN vouchers v ON v.id=s.voucher_id LEFT JOIN treds t ON t.skey=s.skey WHERE s.id=?", (sid,))
    return bool(r and r[0])
