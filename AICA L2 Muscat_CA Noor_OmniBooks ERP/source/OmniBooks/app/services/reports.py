"""Financial and management reports. Each returns a 'report' dict rendered by the generic table template
and exported to Excel/PDF: {title, subtitle, columns: [(label, kind)], rows: [[...]], bold: set(row idx)}."""
from collections import defaultdict
from datetime import date

from ..ledger import company
from .refs import doc_ref

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def R(title, subtitle, columns, rows=None, bold=None, links=None, notes=None):
    return dict(title=title, subtitle=subtitle, columns=columns, rows=rows or [], bold=bold or set(),
                links=links or {}, notes=notes or [])


def _sums(conn, d_from, d_to):
    rows = conn.execute("""SELECT a.code, a.name, a.type,
        (SELECT COALESCE(SUM(jl.debit - jl.credit),0) FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
         WHERE jl.account=a.code AND je.date BETWEEN ? AND ?) AS bal
        FROM accounts a WHERE a.type IN ('Revenue','COGS','Expense') ORDER BY a.code""", (d_from, d_to)).fetchall()
    return {r["code"]: r for r in rows}


def pnl_figures(conn, d_from, d_to):
    s = _sums(conn, d_from, d_to)
    rev = {c: -r["bal"] for c, r in s.items() if r["type"] == "Revenue"}
    cogs = {c: r["bal"] for c, r in s.items() if r["type"] == "COGS"}
    exp = {c: r["bal"] for c, r in s.items() if r["type"] == "Expense"}
    names = {c: r["name"] for c, r in s.items()}
    total_rev, total_cogs, total_exp = sum(rev.values()), sum(cogs.values()), sum(exp.values())
    return dict(rev=rev, cogs=cogs, exp=exp, names=names, total_rev=total_rev, total_cogs=total_cogs,
                gross=total_rev - total_cogs, total_exp=total_exp, net=total_rev - total_cogs - total_exp,
                cos_pct=(total_cogs * 100.0 / total_rev) if total_rev else None)


def profit_and_loss(conn, d_from, d_to, c_from=None, c_to=None):
    cur = pnl_figures(conn, d_from, d_to)
    cmp_ = pnl_figures(conn, c_from, c_to) if c_from and c_to else None
    cols = [("Account", "text"), (f"{d_from} to {d_to}", "money")]
    if cmp_:
        cols += [(f"{c_from} to {c_to}", "money"), ("Change", "money")]
    rows, bold = [], set()

    def add(label, a, b=None, is_bold=False, show_zero=True):
        if not show_zero and not a and not (b or 0):
            return
        row = [label, a]
        if cmp_:
            row += [b, (a or 0) - (b or 0)]
        if is_bold:
            bold.add(len(rows))
        rows.append(row)

    def section(title, key, total_key):
        add(title.upper(), None, None, True)
        for code in sorted(cur[key]):
            add(f"  {code} {cur['names'][code]}", cur[key][code], cmp_[key].get(code) if cmp_ else None,
                show_zero=False)
        add(f"Total {title.lower()}", cur[total_key], cmp_[total_key] if cmp_ else None, True)

    section("Revenue", "rev", "total_rev")
    section("Cost of sales", "cogs", "total_cogs")
    add("GROSS PROFIT", cur["gross"], cmp_["gross"] if cmp_ else None, True)
    section("Operating expenses", "exp", "total_exp")
    add("NET PROFIT / (LOSS)", cur["net"], cmp_["net"] if cmp_ else None, True)
    notes = []
    if cur["cos_pct"] is not None:
        notes.append(f"Cost of sales %: {cur['cos_pct']:.1f}%"
                     + (f"  (comparison: {cmp_['cos_pct']:.1f}%)" if cmp_ and cmp_["cos_pct"] else ""))
    if cur["total_rev"]:
        notes.append(f"Gross margin: {cur['gross'] * 100.0 / cur['total_rev']:.1f}%   "
                     f"Net margin: {cur['net'] * 100.0 / cur['total_rev']:.1f}%")
    notes.append("Revenue is shown net of VAT.")
    return R("Profit & Loss", company(conn)["legal_name"], cols, rows, bold, notes=notes)


def trial_balance(conn, d_to, d_from=None):
    q = """SELECT a.code, a.name, a.type, COALESCE(SUM(jl.debit),0) dr, COALESCE(SUM(jl.credit),0) cr
        FROM accounts a LEFT JOIN journal_lines jl ON jl.account=a.code
        LEFT JOIN journal_entries je ON je.id=jl.je_id
        WHERE (je.id IS NULL OR (je.date <= ? AND (? IS NULL OR je.date >= ?)))
        GROUP BY a.code ORDER BY a.code"""
    rows, tdr, tcr = [], 0, 0
    for r in conn.execute(q, (d_to, d_from, d_from)):
        bal = r["dr"] - r["cr"]
        if r["dr"] == 0 and r["cr"] == 0:
            continue
        dr, cr = (bal, 0) if bal >= 0 else (0, -bal)
        tdr += dr
        tcr += cr
        rows.append([r["code"], r["name"], r["type"], dr, cr])
    rows.append(["", "TOTAL", "", tdr, tcr])
    sub = f"{'From ' + d_from + ' ' if d_from else ''}to {d_to}"
    notes = ["Balanced." if tdr == tcr else f"OUT OF BALANCE by {(tdr - tcr) / 1000:.3f}"]
    return R("Trial balance", sub, [("Code", "text"), ("Account", "text"), ("Type", "text"), ("Debit", "money"),
                                    ("Credit", "money")], rows, {len(rows) - 1}, notes=notes)


def general_ledger(conn, account, d_from, d_to):
    acc = conn.execute("SELECT * FROM accounts WHERE code=?", (account,)).fetchone()
    opening = conn.execute("""SELECT COALESCE(SUM(jl.debit-jl.credit),0) FROM journal_lines jl
        JOIN journal_entries je ON je.id=jl.je_id WHERE jl.account=? AND je.date < ?""",
                           (account, d_from)).fetchone()[0]
    rows, links = [["", "", "Opening balance", "", None, None, opening]], {}
    bal = opening
    for r in conn.execute("""SELECT je.id je_id, je.date, je.je_no, je.narrative, je.source_type, je.source_id,
            jl.description, jl.debit, jl.credit, jl.vat_code
            FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
            WHERE jl.account=? AND je.date BETWEEN ? AND ? ORDER BY je.date, je.id, jl.id""",
                          (account, d_from, d_to)):
        bal += r["debit"] - r["credit"]
        links[len(rows)] = f"/journal/{r['je_id']}"
        rows.append([r["date"], r["je_no"], r["description"] or r["narrative"], r["vat_code"] or "", r["debit"],
                     r["credit"], bal])
    return R(f"General ledger - {account} {acc['name'] if acc else ''}", f"{d_from} to {d_to}",
             [("Date", "date"), ("Entry", "text"), ("Description", "text"), ("VAT", "text"), ("Debit", "money"),
              ("Credit", "money"), ("Balance", "money")], rows, {0}, links)


# ---------------------------------------------------------------- party ledgers & ageing
def _party_items(conn, account, party_type, party_id, d_to):
    return conn.execute("""SELECT je.date, je.je_no, je.id je_id, je.source_type, je.source_id, je.narrative,
        jl.debit, jl.credit FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
        WHERE jl.account=? AND jl.party_type=? AND jl.party_id=? AND je.date <= ?
        ORDER BY je.date, je.id""", (account, party_type, party_id, d_to)).fetchall()


def party_ledger(conn, kind, party_id, d_to):
    account, ptype, table = ("2100", "supplier", "suppliers") if kind == "supplier" else ("1200", "customer",
                                                                                         "customers")
    p = conn.execute(f"SELECT * FROM {table} WHERE id=?", (party_id,)).fetchone()
    rows, links, bal = [], {}, 0
    for r in _party_items(conn, account, ptype, party_id, d_to):
        amt = (r["credit"] - r["debit"]) if kind == "supplier" else (r["debit"] - r["credit"])
        bal += amt
        links[len(rows)] = f"/journal/{r['je_id']}"
        rows.append([r["date"], r["je_no"], doc_ref(conn, r["source_type"], r["source_id"])["ref"], r["narrative"],
                     r["debit"], r["credit"], bal])
    return R(f"{kind.title()} ledger - {p['name'] if p else ''}", f"to {d_to}",
             [("Date", "date"), ("Entry", "text"), ("Ref", "text"), ("Narrative", "text"), ("Debit", "money"),
              ("Credit", "money"), ("Balance", "money")], rows, links=links)


def ageing(conn, kind, d_to):
    """FIFO: payments/credits clear the oldest open items first."""
    account, ptype, table = ("2100", "supplier", "suppliers") if kind == "supplier" else ("1200", "customer",
                                                                                         "customers")
    asof = date.fromisoformat(d_to)
    rows, tot = [], [0, 0, 0, 0, 0]
    for p in conn.execute(f"SELECT * FROM {table} ORDER BY name"):
        items, pool = [], 0
        for r in _party_items(conn, account, ptype, p["id"], d_to):
            amt = (r["credit"] - r["debit"]) if kind == "supplier" else (r["debit"] - r["credit"])
            if amt > 0:
                items.append([r["date"], amt])
            else:
                pool += -amt
        for it in items:
            take = min(pool, it[1])
            it[1] -= take
            pool -= take
        buckets = [0, 0, 0, 0]
        for d, amt in items:
            age = (asof - date.fromisoformat(d)).days
            buckets[0 if age <= 30 else 1 if age <= 60 else 2 if age <= 90 else 3] += amt
        total = sum(buckets) - pool
        if total or any(buckets):
            rows.append([p["name"]] + buckets + [total])
            for i, v in enumerate(buckets + [total]):
                tot[i] += v
    rows.append(["TOTAL"] + tot)
    return R(f"{kind.title()} ageing", f"as at {d_to} (days since document date; unapplied credits deducted)",
             [("Name", "text"), ("0-30", "money"), ("31-60", "money"), ("61-90", "money"), ("90+", "money"),
              ("Total", "money")], rows, {len(rows) - 1})


# ---------------------------------------------------------------- analysis
def sales_analysis(conn, d_from, d_to, by):
    if by == "item":
        q = """SELECT l.item k, COUNT(*) n, SUM(l.amount) g FROM pos_receipt_lines l JOIN pos_receipts r
               ON r.id=l.receipt_id WHERE r.date BETWEEN ? AND ? AND r.status='POSTED' GROUP BY l.item ORDER BY g DESC"""
        cols = [("Item", "text"), ("Lines sold", "int"), ("Sales (before discount, incl. VAT)", "money")]
        rows = [[r["k"], r["n"], r["g"]] for r in conn.execute(q, (d_from, d_to))]
        return R("Sales by item", f"{d_from} to {d_to} (POS data)", cols, rows)
    if by == "payment":
        q = """SELECT p.method k, COUNT(DISTINCT r.id) n, SUM(p.amount) g FROM pos_receipt_payments p
               JOIN pos_receipts r ON r.id=p.receipt_id WHERE r.date BETWEEN ? AND ? AND r.status='POSTED'
               GROUP BY p.method
               UNION ALL SELECT l.payment_method||' (manual)', COUNT(*), SUM(l.gross-l.discount-l.refunds)
               FROM daily_sales_lines l JOIN daily_sales s ON s.id=l.daily_sales_id
               WHERE s.date BETWEEN ? AND ? AND s.status='POSTED' GROUP BY l.payment_method"""
        rows = [[r["k"], r["n"], r["g"]] for r in conn.execute(q, (d_from, d_to, d_from, d_to))]
        return R("Sales by payment method", f"{d_from} to {d_to}", [("Method", "text"), ("Receipts", "int"),
                                                                     ("Amount incl. VAT", "money")], rows)
    key = {"channel": "r.order_type", "staff": "COALESCE(NULLIF(r.prepared_by,''),'(blank)')",
           "day": "r.date"}.get(by)
    if by == "weekday":
        agg = defaultdict(lambda: [0, 0, set()])
        for r in conn.execute("""SELECT date, gross FROM pos_receipts WHERE date BETWEEN ? AND ? AND status='POSTED'
                                 UNION ALL SELECT date, gross FROM daily_sales WHERE date BETWEEN ? AND ?
                                 AND status='POSTED'""", (d_from, d_to, d_from, d_to)):
            wd = date.fromisoformat(r["date"]).weekday()
            agg[wd][0] += 1
            agg[wd][1] += r["gross"]
            agg[wd][2].add(r["date"])
        rows = [[WEEKDAYS[k], len(v[2]), v[0], v[1], v[1] // max(len(v[2]), 1)] for k, v in sorted(agg.items())]
        return R("Sales by day of week", f"{d_from} to {d_to}", [("Weekday", "text"), ("Days", "int"),
                                                                  ("Receipts", "int"), ("Sales incl. VAT", "money"),
                                                                  ("Average per day", "money")], rows)
    q = f"""SELECT {key} k, COUNT(*) n, SUM(r.gross) g, SUM(r.vat) v, SUM(r.discount) dsc FROM pos_receipts r
            WHERE r.date BETWEEN ? AND ? AND r.status='POSTED' GROUP BY k ORDER BY k"""
    rows = [[r["k"], r["n"], r["g"], r["v"], r["dsc"], (r["g"] // r["n"]) if r["n"] else 0]
            for r in conn.execute(q, (d_from, d_to))]
    if by == "day":
        for r in conn.execute("SELECT date, gross, vat FROM daily_sales WHERE date BETWEEN ? AND ? AND status='POSTED'",
                              (d_from, d_to)):
            rows.append([r["date"] + " (manual)", None, r["gross"], r["vat"], None, None])
        rows.sort(key=lambda x: x[0])
    rows.append(["TOTAL", sum(r[1] or 0 for r in rows), sum(r[2] or 0 for r in rows),
                 sum(r[3] or 0 for r in rows), sum(r[4] or 0 for r in rows), None])
    title = {"channel": "Sales by order type", "staff": "Sales by staff (Prepared by)", "day": "Sales by day"}[by]
    return R(title, f"{d_from} to {d_to}", [(by.title(), "text"), ("Receipts", "int"), ("Sales incl. VAT", "money"),
                                            ("VAT", "money"), ("Discounts", "money"), ("Avg receipt", "money")],
             rows, {len(rows) - 1})


def expense_analysis(conn, d_from, d_to, by="account"):
    if by == "supplier":
        q = """SELECT COALESCE(s.name, v.payee, '(other)') k, SUM(jl.debit-jl.credit) amt, COUNT(DISTINCT je.id) n
               FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id JOIN accounts a ON a.code=jl.account
               LEFT JOIN purchase_invoices p ON je.source_type='purchase_invoice' AND p.id=je.source_id
               LEFT JOIN suppliers s ON s.id=p.supplier_id
               LEFT JOIN petty_cash_vouchers v ON je.source_type='petty_cash_voucher' AND v.id=je.source_id
               WHERE a.type IN ('COGS','Expense') AND je.date BETWEEN ? AND ? GROUP BY k ORDER BY amt DESC"""
        cols = [("Supplier / payee", "text"), ("Amount (excl. recoverable VAT)", "money"), ("Documents", "int")]
        rows = [[r["k"], r["amt"], r["n"]] for r in conn.execute(q, (d_from, d_to))]
    else:
        q = """SELECT a.code, a.name, a.type, SUM(jl.debit-jl.credit) amt FROM journal_lines jl
               JOIN journal_entries je ON je.id=jl.je_id JOIN accounts a ON a.code=jl.account
               WHERE a.type IN ('COGS','Expense') AND je.date BETWEEN ? AND ? GROUP BY a.code ORDER BY a.code"""
        cols = [("Code", "text"), ("Account", "text"), ("Type", "text"), ("Amount", "money")]
        rows = [[r["code"], r["name"], r["type"], r["amt"]] for r in conn.execute(q, (d_from, d_to))]
    total = sum(r[-2] if by == "supplier" else r[-1] for r in rows)
    rows.append(["TOTAL", total, None] if by == "supplier" else ["", "TOTAL", "", total])
    return R(f"Expense analysis by {by}", f"{d_from} to {d_to}", cols, rows, {len(rows) - 1})


def vat_audit_report(conn, d_from, d_to):
    from .vat import audit_file_rows
    cols = [("Date", "date"), ("Entry", "text"), ("Source", "text"), ("Doc ref", "text"), ("Party", "text"),
            ("Party VATIN", "text"), ("Account", "text"), ("Account name", "text"), ("Dir", "text"),
            ("VAT code", "text"), ("Net", "money"), ("VAT", "money"), ("Recoverable", "text"),
            ("Attachment", "text")]
    return R("VAT audit file", f"{d_from} to {d_to} - one row per VAT-relevant ledger line", cols,
             audit_file_rows(conn, d_from, d_to))


# ---------------------------------------------------------------- balance sheet & cash flow
def balance_sheet(conn, d_to):
    """Assets / liabilities / equity as at d_to. The profit to date is shown as a separate equity line so the
    statement balances without a year-end close."""
    rows, bold = [], set()
    bal = {r["code"]: (r, r["bal"]) for r in conn.execute("""SELECT a.code, a.name, a.type,
        (SELECT COALESCE(SUM(jl.debit - jl.credit),0) FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
         WHERE jl.account=a.code AND je.date <= ?) AS bal FROM accounts a ORDER BY a.code""", (d_to,))}
    pnl = sum(-b for r, b in bal.values() if r["type"] in ("Revenue", "COGS", "Expense"))

    def section(title, typ, sign):
        rows.append([title.upper(), None])
        bold.add(len(rows) - 1)
        total = 0
        for code, (r, b) in bal.items():
            if r["type"] == typ and b:
                rows.append([f"  {code} {r['name']}", sign * b])
                total += sign * b
        return total

    ta = section("Assets", "Asset", 1)
    rows.append(["TOTAL ASSETS", ta]); bold.add(len(rows) - 1)
    tl = section("Liabilities", "Liability", -1)
    rows.append(["TOTAL LIABILITIES", tl]); bold.add(len(rows) - 1)
    te = section("Equity", "Equity", -1)
    rows.append(["  Profit / (loss) for the period to date", pnl])
    te += pnl
    rows.append(["TOTAL EQUITY", te]); bold.add(len(rows) - 1)
    rows.append(["TOTAL LIABILITIES AND EQUITY", tl + te]); bold.add(len(rows) - 1)
    notes = ["Balanced." if ta == tl + te else f"OUT OF BALANCE by {(ta - tl - te) / 1000:.3f}",
             "Accumulated depreciation is shown as a negative asset. Owner drawings / introductions sit in 2400."]
    return R("Balance sheet", f"as at {d_to} - {company(conn)['legal_name']}",
             [("", "text"), ("OMR", "money")], rows, bold, notes=notes)


def cash_flow(conn, d_from, d_to):
    """Direct-method cash flow: movements on cash, bank, petty cash and card clearing, grouped by the kind of
    document that caused them."""
    cash_accts = ("1000", "1100", "1110", "1150")
    opening = conn.execute(f"""SELECT COALESCE(SUM(jl.debit - jl.credit),0) FROM journal_lines jl
        JOIN journal_entries je ON je.id=jl.je_id WHERE jl.account IN {cash_accts} AND je.date < ?""", (d_from,)).fetchone()[0]
    groups = defaultdict(int)
    labels = {"pos_day": "Receipts from sales (POS)", "daily_sales": "Receipts from sales (manual)",
              "sales_invoice": "Receipts from credit customers", "customer_receipt": "Receipts from credit customers",
              "aggregator_statement": "Receipts from online platforms", "purchase_invoice": "Payments to suppliers",
              "supplier_payment": "Payments to suppliers", "petty_cash_voucher": "Petty cash expenses",
              "petty_cash_topup": "Transfers between cash accounts", "payroll": "Salaries & wages paid",
              "vat_settlement": "VAT paid to OTA", "cash_count": "Cash over / short", "bank_line": "Other bank entries",
              "manual_journal": "Other / capital movements", "credit_note": "Refunds to customers"}
    for r in conn.execute(f"""SELECT je.source_type, SUM(jl.debit - jl.credit) mv FROM journal_lines jl
        JOIN journal_entries je ON je.id=jl.je_id WHERE jl.account IN {cash_accts} AND je.date BETWEEN ? AND ?
        GROUP BY je.source_type""", (d_from, d_to)):
        groups[labels.get(r["source_type"], r["source_type"])] += r["mv"]
    inflow = {k: v for k, v in groups.items() if v > 0}
    outflow = {k: v for k, v in groups.items() if v < 0}
    rows, bold = [["Opening cash & bank", opening]], {0}
    rows.append(["CASH IN", None]); bold.add(len(rows) - 1)
    for k, val in sorted(inflow.items(), key=lambda x: -x[1]):
        rows.append([f"  {k}", val])
    rows.append(["Total cash in", sum(inflow.values())]); bold.add(len(rows) - 1)
    rows.append(["CASH OUT", None]); bold.add(len(rows) - 1)
    for k, val in sorted(outflow.items(), key=lambda x: x[1]):
        rows.append([f"  {k}", val])
    rows.append(["Total cash out", sum(outflow.values())]); bold.add(len(rows) - 1)
    net = sum(groups.values())
    rows.append(["Net movement", net]); bold.add(len(rows) - 1)
    rows.append(["Closing cash & bank", opening + net]); bold.add(len(rows) - 1)
    return R("Cash flow statement", f"{d_from} to {d_to} - direct method, accounts 1000/1100/1110/1150",
             [("", "text"), ("OMR", "money")], rows, bold,
             notes=["Transfers between the cash accounts themselves net to zero within the group."])


def general_ledger_all(conn, d_from, d_to):
    rows, bold = [], set()
    for a in conn.execute("SELECT code, name FROM accounts ORDER BY code"):
        rep = general_ledger(conn, a["code"], d_from, d_to)
        if len(rep["rows"]) <= 1 and not rep["rows"][0][6]:
            continue
        rows.append([a["code"], a["name"], "", "", None, None, None]); bold.add(len(rows) - 1)
        for r in rep["rows"]:
            rows.append(list(r))
    return R("General ledger - all accounts", f"{d_from} to {d_to}",
             [("Date", "date"), ("Entry", "text"), ("Description", "text"), ("VAT", "text"), ("Debit", "money"),
              ("Credit", "money"), ("Balance", "money")], rows, bold)
