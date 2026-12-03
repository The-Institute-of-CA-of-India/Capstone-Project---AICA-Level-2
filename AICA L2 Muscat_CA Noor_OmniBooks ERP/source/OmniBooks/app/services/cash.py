"""Bank statement import and matching, daily cash count & reconciliation, manual journals."""
import csv
import io
from datetime import date, timedelta

from ..db import get_user, tx
from ..ledger import L, PostingError, now, post, setting_int
from ..money import parse
from .purchases import input_line, input_lines_to_journal
from .sales import parse_dt


def _find(headers, *names):
    low = {h.lower().strip(): h for h in headers}
    for n in names:
        for k, h in low.items():
            if n in k:
                return h
    return None


def import_bank_csv(conn, bank_account_id, content: bytes, batch_name):
    """Accepts columns Date, Description/Narration/Details, and Amount OR Debit+Credit (any order)."""
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    h = reader.fieldnames or []
    c_date = _find(h, "date")
    c_desc = _find(h, "description", "narration", "details", "particulars", "remarks")
    c_amt = _find(h, "amount")
    c_dr = _find(h, "debit", "withdrawal")
    c_cr = _find(h, "credit", "deposit")
    if not c_date or not (c_amt or (c_dr and c_cr)):
        raise PostingError("Could not find Date and Amount (or Debit/Credit) columns in the bank file")
    added = skipped = 0
    with tx(conn):
        for row in reader:
            if not (row.get(c_date) or "").strip():
                continue
            d = parse_dt(row[c_date]).date().isoformat()
            amt = parse(row[c_amt]) if c_amt else parse(row.get(c_cr)) - parse(row.get(c_dr))
            desc = (row.get(c_desc) or "").strip() if c_desc else ""
            try:
                conn.execute("""INSERT INTO bank_statement_lines(bank_account_id, date, description, amount,
                    import_batch) VALUES (?,?,?,?,?)""", (bank_account_id, d, desc, amt, batch_name))
                added += 1
            except Exception:
                skipped += 1     # already imported (same date, description, amount)
    return added, skipped


def match_candidates(conn, line_id, days=5):
    bl = conn.execute("""SELECT b.*, a.gl_account FROM bank_statement_lines b JOIN bank_accounts a
        ON a.id=b.bank_account_id WHERE b.id=?""", (line_id,)).fetchone()
    d = date.fromisoformat(bl["date"])
    lo, hi = (d - timedelta(days=days)).isoformat(), (d + timedelta(days=days)).isoformat()
    col = "jl.debit" if bl["amount"] > 0 else "jl.credit"
    return bl, conn.execute(f"""SELECT jl.id, je.date, je.je_no, je.narrative, jl.debit, jl.credit
        FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
        WHERE jl.account=? AND {col}=? AND je.date BETWEEN ? AND ?
          AND jl.id NOT IN (SELECT matched_je_line FROM bank_statement_lines WHERE matched_je_line IS NOT NULL)
        ORDER BY ABS(julianday(je.date) - julianday(?))""",
                                (bl["gl_account"], abs(bl["amount"]), lo, hi, bl["date"])).fetchall()


def match_line(conn, line_id, je_line_id):
    with tx(conn):
        conn.execute("UPDATE bank_statement_lines SET matched_je_line=?, matched_by=?, matched_at=? WHERE id=?",
                     (je_line_id, get_user(conn), now(), line_id))


def post_from_bank_line(conn, line_id, contra_account, vat_code="OS", description="", supplier_vatin=""):
    """Create the ledger entry for a bank line (bank charges, aggregator payout, deposit...) and match it."""
    bl, _ = match_candidates(conn, line_id)
    if bl["matched_je_line"]:
        raise PostingError("This bank line is already matched")
    amt = bl["amount"]
    desc = description or bl["description"]
    with tx(conn):
        if amt < 0:     # money out: expense-like with optional VAT
            gross = -amt
            code, vat, rec = input_line(conn, bl["date"], vat_code, gross, None, supplier_vatin)
            if vat:     # gross includes VAT: back it out
                from ..money import vat_from_gross
                vat = vat_from_gross(gross, 500)
            net = gross - vat
            jl, total = input_lines_to_journal(conn, [dict(account=contra_account, description=desc, net=net,
                                                           vat_code=code, vat=vat, vat_recoverable=rec)], None)
            jl.append(L(bl["gl_account"], 0, gross, desc))
        else:
            jl = [L(bl["gl_account"], amt, 0, desc), L(contra_account, 0, amt, desc)]
        je = post(conn, bl["date"], "bank_line", line_id, f"Bank: {desc}", jl)
        jl_id = conn.execute("SELECT id FROM journal_lines WHERE je_id=? AND account=?",
                             (je, bl["gl_account"])).fetchone()[0]
        conn.execute("UPDATE bank_statement_lines SET matched_je_line=?, matched_by=?, matched_at=? WHERE id=?",
                     (jl_id, get_user(conn), now(), line_id))
    return je


def pos_cash_for_day(conn, d):
    pos = conn.execute("""SELECT COALESCE(SUM(p.amount),0) FROM pos_receipt_payments p JOIN pos_receipts r
        ON r.id=p.receipt_id WHERE r.date=? AND p.method='CASH' AND r.status='POSTED'""", (d,)).fetchone()[0]
    man = conn.execute("""SELECT COALESCE(SUM(l.gross - l.discount - l.refunds),0) FROM daily_sales_lines l
        JOIN daily_sales s ON s.id=l.daily_sales_id WHERE s.date=? AND s.status='POSTED' AND l.payment_method='CASH'""",
                       (d,)).fetchone()[0]
    return pos + man


def till_payouts_for_day(conn, d):
    """Cash paid out of the till that day: vouchers paid from the till + supplier payments in cash."""
    v = conn.execute("""SELECT COALESCE(SUM(net+vat),0) FROM petty_cash_vouchers WHERE date=? AND paid_from='1100'
        AND status='POSTED'""", (d,)).fetchone()[0]
    s = conn.execute("""SELECT COALESCE(SUM(amount),0) FROM supplier_payments WHERE date=? AND method='CASH'
        AND status='POSTED'""", (d,)).fetchone()[0]
    return v + s


def cash_count(conn, d, deposited, cash_left_in_till=0, counted_by="", note="", deposit_account="1000"):
    """Variance = cash left in till - (POS cash sales - till payouts - deposited). Negative = short."""
    if conn.execute("SELECT 1 FROM cash_counts WHERE date=?", (d,)).fetchone():
        raise PostingError(f"Cash count for {d} already recorded")
    pos_cash = pos_cash_for_day(conn, d)
    payouts = till_payouts_for_day(conn, d)
    expected = pos_cash - payouts - deposited
    variance = cash_left_in_till - expected
    with tx(conn):
        cur = conn.execute("""INSERT INTO cash_counts(date, counted_by, pos_cash_sales, till_payouts, deposited,
            cash_counted, variance, note) VALUES (?,?,?,?,?,?,?,?)""",
                           (d, counted_by or get_user(conn), pos_cash, payouts, deposited, cash_left_in_till,
                            variance, note))
        cid = cur.lastrowid
        jl = []
        if deposited:
            jl += [L(deposit_account, deposited, 0, f"Cash deposit {d}"), L("1100", 0, deposited, f"Cash deposit {d}")]
        if variance:
            jl += [L("1100", variance, 0, f"Cash over/short {d}"), L("6160", 0, variance, f"Cash over/short {d}")]
        if jl:
            je = post(conn, d, "cash_count", cid, f"Cash count & deposit {d}", jl)
            conn.execute("UPDATE cash_counts SET deposit_je=? WHERE id=?", (je, cid))
    return cid, variance


def manual_journal(conn, d, narrative, lines):
    """Accountant-only. lines: dict(account, debit, credit, description)."""
    if not (narrative or "").strip():
        raise PostingError("Narrative is required")
    return post(conn, d, "manual_journal", None, narrative,
                [L(l["account"], l["debit"], l["credit"], l.get("description")) for l in lines])
