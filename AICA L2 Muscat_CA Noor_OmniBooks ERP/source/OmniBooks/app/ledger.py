"""Posting engine: the only code that writes journal entries."""
from datetime import date, datetime

from .db import get_user, tx


class PostingError(Exception):
    pass


def today():
    return date.today().isoformat()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def setting(conn, key, default=None):
    r = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def setting_int(conn, key, default=0):
    try:
        return int(setting(conn, key, default))
    except (TypeError, ValueError):
        return default


def company(conn):
    return conn.execute("SELECT * FROM company WHERE id=1").fetchone()


def vat_effective(conn):
    return company(conn)["vat_effective_date"] or "9999-12-31"


def is_vat_registered_on(conn, d):
    return d >= vat_effective(conn)


def period_for(conn, d):
    return conn.execute("SELECT * FROM vat_periods WHERE ? BETWEEN start_date AND end_date", (d,)).fetchone()


def is_locked(conn, d):
    p = period_for(conn, d)
    return bool(p and p["status"] == "FILED")


def check_open(conn, d, what="This document"):
    if is_locked(conn, d):
        raise PostingError(f"{what} is dated {d}, which is in a VAT period that has been filed and locked. "
                           "Enter it in the current open period as an adjustment instead.")


def vat_code(conn, code):
    r = conn.execute("SELECT * FROM vat_codes WHERE code=?", (code,)).fetchone()
    if not r:
        raise PostingError(f"Unknown VAT code {code}")
    return r


def account_exists(conn, code):
    if not conn.execute("SELECT 1 FROM accounts WHERE code=? AND active=1", (code,)).fetchone():
        raise PostingError(f"Account {code} does not exist or is inactive")


def L(account, debit=0, credit=0, description=None, vat_code=None, vat_dir=None, vat_base=0, vat_amount=0,
      vat_recoverable=0, party_type=None, party_id=None):
    """Build a journal line dict."""
    return dict(account=account, debit=int(debit), credit=int(credit), description=description, vat_code=vat_code,
                vat_dir=vat_dir, vat_base=int(vat_base), vat_amount=int(vat_amount),
                vat_recoverable=int(vat_recoverable), party_type=party_type, party_id=party_id)


def _norm(line):
    """Turn negative debits/credits into the opposite side."""
    d, c = line["debit"], line["credit"]
    if d < 0:
        c, d = c - d, 0
    if c < 0:
        d, c = d - c, 0
    line["debit"], line["credit"] = d, c
    return line


def post(conn, d, source_type, source_id, narrative, lines, adjusts_period_id=None):
    lines = [_norm(dict(l)) for l in lines if l["debit"] or l["credit"] or l.get("vat_base") or l.get("vat_amount")]
    if not lines:
        raise PostingError("Nothing to post")
    dr = sum(l["debit"] for l in lines)
    cr = sum(l["credit"] for l in lines)
    if dr != cr:
        raise PostingError(f"Entry does not balance: debit {dr} vs credit {cr} baisa")
    for l in lines:
        account_exists(conn, l["account"])
    check_open(conn, d, "This entry")
    p = period_for(conn, d)
    with tx(conn):
        cur = conn.execute("""INSERT INTO journal_entries(date, period_id, source_type, source_id, narrative,
            status, adjusts_period_id, created_by, created_at) VALUES (?,?,?,?,?,'POSTED',?,?,?)""",
                           (d, p["id"] if p else None, source_type, source_id, narrative, adjusts_period_id,
                            get_user(conn), now()))
        je_id = cur.lastrowid
        conn.execute("UPDATE journal_entries SET je_no=? WHERE id=?", (f"JE{je_id:06d}", je_id))
        for l in lines:
            conn.execute("""INSERT INTO journal_lines(je_id, account, debit, credit, description, vat_code, vat_dir,
                vat_base, vat_amount, vat_recoverable, party_type, party_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                         (je_id, l["account"], l["debit"], l["credit"], l["description"], l["vat_code"],
                          l["vat_dir"], l["vat_base"], l["vat_amount"], l["vat_recoverable"], l["party_type"],
                          l["party_id"]))
    return je_id


def reverse_source(conn, source_type, source_id, reason):
    """Reverse every posted entry of a document. Same date if its period is open, else today as an adjustment."""
    jes = conn.execute("SELECT * FROM journal_entries WHERE source_type=? AND source_id=? AND status='POSTED'",
                       (source_type, source_id)).fetchall()
    out = []
    with tx(conn):
        for je in jes:
            if is_locked(conn, je["date"]):
                d = today()
                check_open(conn, d, "Today's date")
                adj = je["period_id"]
            else:
                d, adj = je["date"], None
            lines = []
            for l in conn.execute("SELECT * FROM journal_lines WHERE je_id=?", (je["id"],)):
                lines.append(L(l["account"], l["credit"], l["debit"], l["description"], l["vat_code"], l["vat_dir"],
                               -l["vat_base"], -l["vat_amount"], l["vat_recoverable"], l["party_type"],
                               l["party_id"]))
            p = period_for(conn, d)
            cur = conn.execute("""INSERT INTO journal_entries(date, period_id, source_type, source_id, narrative,
                status, reversal_of, adjusts_period_id, created_by, created_at) VALUES (?,?,?,?,?,'REVERSAL',?,?,?,?)""",
                               (d, p["id"] if p else None, source_type, source_id,
                                f"Reversal of {je['je_no']}: {reason}", je["id"], adj, get_user(conn), now()))
            rid = cur.lastrowid
            conn.execute("UPDATE journal_entries SET je_no=? WHERE id=?", (f"JE{rid:06d}", rid))
            for l in lines:
                conn.execute("""INSERT INTO journal_lines(je_id, account, debit, credit, description, vat_code,
                    vat_dir, vat_base, vat_amount, vat_recoverable, party_type, party_id)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                             (rid, l["account"], l["debit"], l["credit"], l["description"], l["vat_code"],
                              l["vat_dir"], l["vat_base"], l["vat_amount"], l["vat_recoverable"], l["party_type"],
                              l["party_id"]))
            conn.execute("UPDATE journal_entries SET status='REVERSED' WHERE id=?", (je["id"],))
            out.append(rid)
    return out


def balance(conn, account, d_from=None, d_to=None, exclude_sources=()):
    q = """SELECT COALESCE(SUM(jl.debit - jl.credit),0) FROM journal_lines jl JOIN journal_entries je
           ON je.id = jl.je_id WHERE jl.account = ?"""
    args = [account]
    if d_from:
        q += " AND je.date >= ?"
        args.append(d_from)
    if d_to:
        q += " AND je.date <= ?"
        args.append(d_to)
    for s in exclude_sources:
        q += " AND je.source_type <> ?"
        args.append(s)
    return conn.execute(q, args).fetchone()[0]
