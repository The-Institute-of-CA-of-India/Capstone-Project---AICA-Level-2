"""Exception rules (E01-E12), dashboard figures, month-end checklist, expiry warnings."""
from datetime import date, timedelta

from ..ledger import company, setting_int, today
from ..money import vat_on_net
from .vat import compute_return

RULES = {
    "E01": "Possible duplicate supplier invoice",
    "E02": "VAT does not equal 5% of net",
    "E03": "Input VAT problem: missing VATIN or missing invoice copy",
    "E04": "Gap in receipt / invoice numbering",
    "E05": "Day with no sales recorded",
    "E06": "Cash variance above tolerance / no cash count",
    "E07": "Large Miscellaneous expense",
    "E08": "Document dated in the future",
    "E09": "POS item not mapped to a revenue account",
    "E10": "VAT on a document dated before VAT registration",
    "E11": "Bank line unmatched for more than 30 days",
    "E12": "VAT working does not reconcile to the ledger",
}


def _x(code, ref, d, msg, link=None):
    return dict(code=code, rule=RULES[code], ref=str(ref), date=d, message=msg, link=link)


def find_exceptions(conn):
    out = []
    q = conn.execute
    tol = setting_int(conn, "vat_tolerance", 5)
    # E01 duplicates by supplier + amount + date (exact supplier+number is blocked at entry)
    for r in q("""SELECT a.id, a.supplier_inv_no, b.supplier_inv_no other, a.inv_date, a.total, s.name
                  FROM purchase_invoices a JOIN purchase_invoices b ON a.supplier_id=b.supplier_id AND a.id<b.id
                  AND a.total=b.total AND a.inv_date=b.inv_date JOIN suppliers s ON s.id=a.supplier_id
                  WHERE a.status IN ('POSTED','PENDING') AND b.status IN ('POSTED','PENDING')"""):
        out.append(_x("E01", f"PI{r['id']}", r["inv_date"],
                      f"{r['name']}: invoices {r['supplier_inv_no']} and {r['other']} have the same date and total "
                      f"{r['total']/1000:,.3f}", f"/doc/purchase_invoice/{r['id']}"))
    # E02 VAT vs 5% of net
    for r in q("""SELECT l.*, p.inv_date, p.supplier_inv_no, p.id pid FROM purchase_invoice_lines l
                  JOIN purchase_invoices p ON p.id=l.invoice_id
                  WHERE l.vat_code IN ('SR','RC','IM','BL') AND p.status IN ('POSTED','PENDING')"""):
        if abs(r["vat"] - vat_on_net(r["net"], 500)) > tol:
            out.append(_x("E02", f"PIL{r['id']}", r["inv_date"],
                          f"Invoice {r['supplier_inv_no']}: VAT {r['vat']/1000:.3f} vs 5% of {r['net']/1000:.3f} = "
                          f"{vat_on_net(r['net'], 500)/1000:.3f}", f"/doc/purchase_invoice/{r['pid']}"))
    for r in q("""SELECT * FROM petty_cash_vouchers WHERE vat_code IN ('SR','BL') AND status='POSTED'"""):
        if abs(r["vat"] - vat_on_net(r["net"], 500)) > tol:
            out.append(_x("E02", r["voucher_no"], r["date"], f"Voucher VAT {r['vat']/1000:.3f} vs 5% of net",
                          f"/doc/petty_cash_voucher/{r['id']}"))
    # E03 input VAT issues
    for r in q("""SELECT p.id, p.supplier_inv_no, p.inv_date, s.name, s.vatin, p.attachment_id,
                  SUM(CASE WHEN l.vat_recoverable=1 THEN l.vat ELSE 0 END) rec,
                  SUM(CASE WHEN l.vat_code='SR' AND l.vat_recoverable=0 THEN l.vat ELSE 0 END) lost
                  FROM purchase_invoices p JOIN suppliers s ON s.id=p.supplier_id
                  JOIN purchase_invoice_lines l ON l.invoice_id=p.id WHERE p.status='POSTED'
                  GROUP BY p.id"""):
        if r["rec"] and not r["attachment_id"]:
            out.append(_x("E03", f"PI{r['id']}", r["inv_date"],
                          f"{r['name']} {r['supplier_inv_no']}: input VAT {r['rec']/1000:.3f} claimed but no copy of "
                          "the tax invoice is attached", f"/doc/purchase_invoice/{r['id']}"))
        if r["lost"]:
            out.append(_x("E03", f"PIV{r['id']}", r["inv_date"],
                          f"{r['name']} {r['supplier_inv_no']}: VAT {r['lost']/1000:.3f} charged but supplier has no "
                          "VATIN - not recoverable. Obtain a valid tax invoice or update the supplier's VATIN.",
                          f"/doc/purchase_invoice/{r['id']}"))
    for r in q("""SELECT * FROM petty_cash_vouchers WHERE status='POSTED' AND vat>0 AND
                  (vat_recoverable=0 AND vat_code='SR' OR (vat_recoverable=1 AND attachment_id IS NULL))"""):
        out.append(_x("E03", r["voucher_no"], r["date"],
                      "Voucher VAT not recoverable (no VATIN)" if not r["vat_recoverable"]
                      else "Voucher input VAT claimed without receipt attached", f"/doc/petty_cash_voucher/{r['id']}"))
    # E04 numbering gaps
    seqs = [r[0] for r in q("SELECT rec_seq FROM pos_receipts WHERE rec_seq IS NOT NULL ORDER BY rec_seq")]
    for a, b in zip(seqs, seqs[1:]):
        if b - a > 1:
            out.append(_x("E04", f"REC{a}-{b}", None, f"POS receipts missing between {a} and {b} "
                                                      f"({b - a - 1} number(s))", "/sales/receipts"))
    seqs = [r[0] for r in q("SELECT seq FROM sales_invoices ORDER BY seq")]
    for a, b in zip([0] + seqs, seqs):
        if b - a > 1:
            out.append(_x("E04", f"INV{a}-{b}", None, f"Tax invoice numbers missing between {a} and {b}"))
    # E05 days with no sales (from first sales day to yesterday)
    first = q("""SELECT MIN(d) FROM (SELECT MIN(date) d FROM pos_receipts UNION ALL SELECT MIN(date) FROM daily_sales)
              """).fetchone()[0]
    if first:
        have = {r[0] for r in q("SELECT DISTINCT date FROM pos_receipts UNION SELECT date FROM daily_sales "
                                "WHERE status='POSTED'")}
        d, end = date.fromisoformat(first), date.today() - timedelta(days=1)
        while d <= end:
            if d.isoformat() not in have:
                out.append(_x("E05", f"D{d}", d.isoformat(), "No POS import or manual sales for this day",
                              "/sales/pos-import"))
            d += timedelta(days=1)
        # E06 no cash count on a day with cash sales
        counted = {r[0] for r in q("SELECT date FROM cash_counts")}
        for r in q("""SELECT r.date, SUM(p.amount) c FROM pos_receipt_payments p JOIN pos_receipts r
                      ON r.id=p.receipt_id WHERE p.method='CASH' GROUP BY r.date"""):
            if r["date"] not in counted and r["date"] < today():
                out.append(_x("E06", f"NC{r['date']}", r["date"], f"Cash sales {r['c']/1000:,.3f} but no cash count "
                                                                  "recorded", "/cash/count"))
    ctol = setting_int(conn, "cash_tolerance", 1000)
    for r in q("SELECT * FROM cash_counts WHERE ABS(variance) > ?", (ctol,)):
        out.append(_x("E06", f"CC{r['date']}", r["date"],
                      f"Cash {'short' if r['variance'] < 0 else 'over'} by {abs(r['variance'])/1000:,.3f}",
                      "/cash/counts"))
    # E07 Miscellaneous
    lim = setting_int(conn, "misc_limit", 20000)
    for r in q("""SELECT je.id, je.date, je.je_no, jl.debit FROM journal_lines jl JOIN journal_entries je
                  ON je.id=jl.je_id WHERE jl.account='6900' AND jl.debit > ? AND je.status='POSTED'""", (lim,)):
        out.append(_x("E07", r["je_no"], r["date"], f"Miscellaneous {r['debit']/1000:,.3f} - reclassify if possible",
                      f"/journal/{r['id']}"))
    # E08 future dates
    for r in q("SELECT id, je_no, date, narrative FROM journal_entries WHERE date > ?", (today(),)):
        out.append(_x("E08", r["je_no"], r["date"], r["narrative"], f"/journal/{r['id']}"))
    # E09 unmapped items
    for r in q("""SELECT l.item, COUNT(*) n, MIN(r.date) d FROM pos_receipt_lines l JOIN pos_receipts r
                  ON r.id=l.receipt_id WHERE l.item NOT IN (SELECT pos_item_name FROM pos_item_map)
                  GROUP BY l.item"""):
        out.append(_x("E09", f"ITEM:{r['item']}", r["d"], f"'{r['item']}' ({r['n']} lines) posted to the default "
                                                         "sales account 4000", "/admin/pos_item_map"))
    # E10 VAT before registration
    eff = company(conn)["vat_effective_date"]
    for r in q("""SELECT je.id, je.je_no, je.date FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
                  WHERE je.date < ? AND jl.vat_amount <> 0 GROUP BY je.id""", (eff,)):
        out.append(_x("E10", r["je_no"], r["date"], "Carries VAT but is dated before VAT registration",
                      f"/journal/{r['id']}"))
    # E11 unmatched bank lines
    old = (date.today() - timedelta(days=30)).isoformat()
    for r in q("SELECT * FROM bank_statement_lines WHERE matched_je_line IS NULL AND date < ?", (old,)):
        out.append(_x("E11", f"BL{r['id']}", r["date"], f"{r['description']} {r['amount']/1000:,.3f}",
                      f"/bank/match/{r['id']}"))
    # E12 VAT reconciliation for every period with activity
    for p in q("SELECT * FROM vat_periods WHERE start_date <= ?", (today(),)):
        rr = compute_return(conn, p["start_date"], p["end_date"])["recon"]
        if not rr["ok"]:
            out.append(_x("E12", f"VAT{p['id']}", p["end_date"], f"{p['name']}: return and ledger differ",
                          f"/vat/return/{p['id']}"))
    reviewed = {(r["rule_code"], r["ref"]): r for r in q("SELECT * FROM exception_reviews")}
    for e in out:
        rv = reviewed.get((e["code"], e["ref"]))
        e["reviewed"] = dict(rv) if rv else None
    return out


def compliance_score(exceptions, pending_approvals=0, overdue_periods=()):
    """0-100 health score shown on the dashboard: starts at 100, loses points per open exception by severity."""
    weight = {"E01": 4, "E02": 3, "E03": 4, "E04": 3, "E05": 2, "E06": 3, "E07": 1, "E08": 4, "E09": 1, "E10": 6,
              "E11": 2, "E12": 10}
    counts = {}
    for e in exceptions:
        counts[e["code"]] = counts.get(e["code"], 0) + 1
    score = 100
    for code, n in counts.items():                     # many instances of one rule = one problem, capped at 5
        score -= weight.get(code, 2) * min(n, 5)
    score -= 2 * min(int(pending_approvals or 0), 5)
    score -= 15 * len(list(overdue_periods))
    return max(0, score)


def expiry_warnings(conn):
    c = company(conn)
    days = setting_int(conn, "expiry_warning_days", 30)
    limit = (date.today() + timedelta(days=days)).isoformat()
    out = []
    for label, d in (("VAT certificate", c["vat_cert_expiry"]), ("Trade / municipality licence", c["licence_expiry"]),
                     ("Lease contract", c["lease_expiry"])):
        if d and d <= limit:
            out.append(f"{label} {'expired' if d < today() else 'expires'} on {d}")
    return out


CHECKLIST = [
    ("SALES", "All days' sales imported / entered (no E05)"),
    ("CASH", "Daily cash counts done and variances explained"),
    ("PETTY", "Petty cash counted and vouchers entered"),
    ("BANK", "Bank statement imported and reconciled"),
    ("RECURRING", "Recurring entries (rent etc.) posted"),
    ("PAYROLL", "Payroll journal posted"),
    ("DEPRECIATION", "Depreciation run"),
    ("EXCEPTIONS", "Exceptions reviewed and cleared"),
    ("SIGNOFF", "Accountant sign-off"),
]
