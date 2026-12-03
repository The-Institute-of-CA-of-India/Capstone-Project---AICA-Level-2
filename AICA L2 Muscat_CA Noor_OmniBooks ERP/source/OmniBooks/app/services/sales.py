"""POS import, manual daily sales, tax invoices, credit notes, customer receipts, aggregator statements."""
import csv
import hashlib
import io
import json
import re
from collections import OrderedDict, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

from ..db import get_user, tx
from ..ledger import L, PostingError, check_open, is_vat_registered_on, now, post, setting, vat_code
from ..money import allocate, parse, vat_from_gross, vat_on_net

DATE_FORMATS = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %I:%M:%S %p", "%Y-%m-%d %H:%M", "%Y-%m-%d",
                "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M:%S %p", "%d/%m/%Y", "%d-%m-%Y %H:%M:%S",
                "%d-%m-%Y", "%m/%d/%Y %I:%M:%S %p"]

METHOD_ACCOUNT = {"CASH": "1100", "CARD": "1150", "BANK": "1000", "AGGREGATOR": "1160", "CREDIT": "1200"}


def parse_dt(s):
    s = (s or "").strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date/time: {s!r}")


def normalise_method(s):
    t = (s or "").strip().lower()
    if not t or "cash" in t:
        return "CASH"
    if any(k in t for k in ("card", "visa", "master", "debit", "mada", "pos", "amex")):
        return "CARD"
    if any(k in t for k in ("talabat", "keeta", "careem", "aggregator", "akeed", "noon")):
        return "AGGREGATOR"
    if any(k in t for k in ("bank", "transfer", "online")):
        return "BANK"
    if any(k in t for k in ("credit", "account")):
        return "CREDIT"
    return None


def rec_seq(rec_no):
    m = re.search(r"(\d+)\s*$", rec_no or "")
    return int(m.group(1)) if m else None


def _qty(s):
    try:
        return Decimal(str(s or "1").strip() or "1")
    except InvalidOperation:
        return Decimal(1)


# ---------------------------------------------------------------- POS import
def parse_pos_csv(conn, content: bytes, mapping=None):
    """Parse a POS export (one row per item line). Returns a preview dict; nothing is saved."""
    mapping = mapping or json.loads(setting(conn, "pos_csv_mapping", "{}"))
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames or []
    missing = [f for f in ("rec_no", "datetime", "item", "amount") if mapping.get(f) not in headers]
    if missing:
        return dict(ok=False, headers=headers, errors=[f"Column for '{m}' not found - check the column mapping"
                                                       for m in missing], receipts=[])

    def g(row, field):
        col = mapping.get(field)
        return (row.get(col) or "").strip() if col else ""

    receipts = OrderedDict()
    errors, warnings = [], []
    rows = 0
    for i, row in enumerate(reader, start=2):
        rows += 1
        rn = g(row, "rec_no")
        if not rn:
            errors.append(f"Row {i}: receipt number missing")
            continue
        try:
            if rn not in receipts:
                dt = parse_dt(g(row, "datetime"))
                receipts[rn] = dict(rec_no=rn, rec_seq=rec_seq(rn), order_no=g(row, "order_no"),
                                    receipt_datetime=dt.strftime("%Y-%m-%d %H:%M:%S"), date=dt.date().isoformat(),
                                    order_type=g(row, "order_type") or "Dine in", table_no=g(row, "table_no"),
                                    waiter=g(row, "waiter"), guest=g(row, "guest"),
                                    prepared_by=g(row, "prepared_by"),
                                    discount=parse(g(row, "discount")), total=g(row, "total"),
                                    paid=parse(g(row, "paid")), change_due=parse(g(row, "change_due")),
                                    lines=[], payments=OrderedDict())
            r = receipts[rn]
            item = g(row, "item")
            if item:
                r["lines"].append(dict(item=item, qty=g(row, "qty") or "1", amount=parse(g(row, "amount"))))
            pm, pa = g(row, "payment_method"), g(row, "payment_amount")
            if pm:
                r["payments"][(pm, pa)] = True
        except ValueError as e:
            errors.append(f"Row {i} ({rn}): {e}")

    out = []
    existing = {r["rec_no"] for r in conn.execute("SELECT rec_no FROM pos_receipts")}
    manual_days = {r["date"] for r in conn.execute("SELECT date FROM daily_sales WHERE status='POSTED'")}
    item_map = {r["pos_item_name"]: dict(r) for r in conn.execute("SELECT * FROM pos_item_map")}
    unmapped = set()
    for r in receipts.values():
        lines_total = sum(l["amount"] for l in r["lines"])
        gross = parse(r["total"]) if r["total"] else lines_total - r["discount"]
        r["gross"] = gross
        if r["total"] and lines_total - r["discount"] != gross:
            warnings.append(f"{r['rec_no']}: items {lines_total/1000:.3f} - discount {r['discount']/1000:.3f} "
                            f"<> total {gross/1000:.3f}")
        if r["rec_no"] in existing:
            errors.append(f"{r['rec_no']} is already imported (duplicate)")
        if r["date"] in manual_days:
            errors.append(f"{r['rec_no']}: {r['date']} already has a manual daily sales entry - void it first")
        pays = []
        for (pm, pa) in r["payments"].keys():
            m = normalise_method(pm)
            if not m:
                errors.append(f"{r['rec_no']}: unknown payment method '{pm}'")
                continue
            pays.append(dict(method=m, raw=pm, amount=parse(pa) if pa else None))
        if not pays:
            pays = [dict(method="CASH", raw="(none)", amount=None)]
        r["payments"] = pays
        for l in r["lines"]:
            if l["item"] not in item_map:
                unmapped.add(l["item"])
        out.append(r)
    if unmapped:
        warnings.append(f"{len(unmapped)} item(s) not mapped to a revenue account - they will go to account 4000: "
                        + ", ".join(sorted(unmapped)[:10]) + (" ..." if len(unmapped) > 10 else ""))
    seqs = sorted(r["rec_seq"] for r in out if r["rec_seq"] is not None)
    gaps = [f"{a + 1}-{b - 1}" if b - a > 2 else str(a + 1) for a, b in zip(seqs, seqs[1:]) if b - a > 1]
    if gaps:
        warnings.append("Receipt number gaps in this file: " + ", ".join(gaps[:20]))
    dates = sorted({r["date"] for r in out})
    return dict(ok=not errors, headers=headers, errors=errors, warnings=warnings, receipts=out, rows=rows,
                date_from=dates[0] if dates else None, date_to=dates[-1] if dates else None,
                gross=sum(r["gross"] for r in out), file_sha256=hashlib.sha256(content).hexdigest())


def _receipt_split(conn, r, item_map):
    """Split a receipt into (account, code) -> (net, vat). VAT rounded per receipt."""
    registered = is_vat_registered_on(conn, r["date"])
    lines = r["lines"] or [dict(item="(no items)", qty="1", amount=r["gross"])]
    weights = [l["amount"] for l in lines]
    gross_parts = allocate(r["gross"], weights)
    groups = defaultdict(int)
    for l, gp in zip(lines, gross_parts):
        m = item_map.get(l["item"])
        acct = m["revenue_account"] if m else "4000"
        code = (m["vat_code"] if m else "SR") if registered else "OS"
        l["revenue_account"] = acct
        groups[(acct, code)] += gp
    sr_gross = sum(v for (a, c), v in groups.items() if c == "SR")
    sr_vat = vat_from_gross(sr_gross, 500)
    sr_keys = [k for k in groups if k[1] == "SR"]
    vat_parts = dict(zip(sr_keys, allocate(sr_vat, [groups[k] for k in sr_keys]))) if sr_keys else {}
    split = {k: (g - vat_parts.get(k, 0), vat_parts.get(k, 0)) for k, g in groups.items()}
    return split, sr_vat, ("SR" if sr_keys else ("OS" if not registered else next(iter(groups))[1]))


def _receipt_payments(r):
    pays = r["payments"]
    if len(pays) == 1 or all(p["amount"] is None for p in pays):
        return [(pays[0]["method"], r["gross"])]
    amounts = [(p["method"], p["amount"] or 0) for p in pays]
    diff = r["gross"] - sum(a for _, a in amounts)       # usually change given on cash
    idx = next((i for i, (m, _) in enumerate(amounts) if m == "CASH"), 0)
    m, a = amounts[idx]
    amounts[idx] = (m, a + diff)
    return amounts


def import_pos(conn, preview, file_name):
    if not preview["ok"]:
        raise PostingError("Fix the errors before importing")
    if conn.execute("SELECT 1 FROM pos_import_batches WHERE file_sha256=?", (preview["file_sha256"],)).fetchone():
        raise PostingError("This exact file has already been imported")
    for d in {r["date"] for r in preview["receipts"]}:
        check_open(conn, d, "A receipt")
    item_map = {r["pos_item_name"]: dict(r) for r in conn.execute("SELECT * FROM pos_item_map")}
    with tx(conn):
        cur = conn.execute("""INSERT INTO pos_import_batches(file_name, file_sha256, imported_by, imported_at,
            row_count, receipt_count, date_from, date_to) VALUES (?,?,?,?,?,?,?,?)""",
                           (file_name, preview["file_sha256"], get_user(conn), now(), preview["rows"],
                            len(preview["receipts"]), preview["date_from"], preview["date_to"]))
        batch = cur.lastrowid
        days = defaultdict(lambda: dict(receipts=0, gross=0, vat=0, sr_gross=0, rev=defaultdict(lambda: [0, 0]),
                                        pay=defaultdict(int)))
        for r in preview["receipts"]:
            split, vat, code = _receipt_split(conn, r, item_map)
            net = r["gross"] - vat
            cur = conn.execute("""INSERT INTO pos_receipts(rec_no, rec_seq, order_no, receipt_datetime, date,
                order_type, table_no, waiter, guest, prepared_by, gross, discount, paid, change_due, vat_code, net,
                vat, batch_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                               (r["rec_no"], r["rec_seq"], r["order_no"], r["receipt_datetime"], r["date"],
                                r["order_type"], r["table_no"], r["waiter"], r["guest"], r["prepared_by"], r["gross"],
                                r["discount"], r["paid"], r["change_due"], code, net, vat, batch))
            rid = cur.lastrowid
            for l in r["lines"]:
                conn.execute("""INSERT INTO pos_receipt_lines(receipt_id, item, qty, amount, revenue_account)
                    VALUES (?,?,?,?,?)""", (rid, l["item"], l["qty"], l["amount"], l.get("revenue_account", "4000")))
            pays = _receipt_payments(r)
            for m, a in pays:
                conn.execute("INSERT INTO pos_receipt_payments(receipt_id, method, amount) VALUES (?,?,?)",
                             (rid, m, a))
            day = days[r["date"]]
            day["receipts"] += 1
            day["gross"] += r["gross"]
            day["vat"] += vat
            for (acct, c), (n, v) in split.items():
                day["rev"][(acct, c)][0] += n
                day["rev"][(acct, c)][1] += v
                if c == "SR":
                    day["sr_gross"] += n + v
            for m, a in pays:
                day["pay"][m] += a
        for d, day in sorted(days.items()):
            jl = [L(METHOD_ACCOUNT[m], a, 0, f"POS {m.lower()} sales") for m, a in day["pay"].items()]
            for (acct, c), (n, v) in day["rev"].items():
                jl.append(L(acct, 0, n, f"POS sales {c}", vat_code=c, vat_dir="OUT", vat_base=n, vat_amount=v))
            jl.append(L("2200", 0, day["vat"], "Output VAT on POS sales"))
            cur = conn.execute("""INSERT INTO pos_days(date, batch_id, receipts, gross, vat, vat_on_day_total)
                VALUES (?,?,?,?,?,?)""", (d, batch, day["receipts"], day["gross"], day["vat"],
                                          vat_from_gross(day["sr_gross"], 500)))
            pdid = cur.lastrowid
            je = post(conn, d, "pos_day", pdid, f"POS sales {d} ({day['receipts']} receipts, batch {batch})", jl)
            conn.execute("UPDATE pos_days SET je_id=? WHERE id=?", (je, pdid))
    return batch


# ---------------------------------------------------------------- manual daily sales (fallback)
def manual_daily_sales(conn, d, lines, note=""):
    """lines: dict(channel, payment_method, revenue_account, gross, discount, refunds, vat_code). gross is
    VAT-inclusive before discount/refunds."""
    if conn.execute("SELECT 1 FROM daily_sales WHERE date=? AND status='POSTED'", (d,)).fetchone():
        raise PostingError(f"Daily sales for {d} already entered")
    if conn.execute("SELECT 1 FROM pos_days WHERE date=?", (d,)).fetchone():
        raise PostingError(f"{d} already has POS-imported sales - a day is either imported or manual, not both")
    check_open(conn, d, "This day")
    registered = is_vat_registered_on(conn, d)
    clean = []
    for ln in lines:
        taxable = ln["gross"] - ln.get("discount", 0) - ln.get("refunds", 0)
        code = ln.get("vat_code") or "SR"
        if not registered:
            code = "OS"
        rate = vat_code(conn, code)["rate_bp"]
        vat = vat_from_gross(taxable, rate) if rate else 0
        clean.append(dict(ln, vat_code=code, net=taxable - vat, vat=vat, taxable=taxable))
    gross = sum(c["taxable"] for c in clean)
    vat = sum(c["vat"] for c in clean)
    with tx(conn):
        cur = conn.execute("INSERT INTO daily_sales(date, note, gross, vat, created_by) VALUES (?,?,?,?,?)",
                           (d, note, gross, vat, get_user(conn)))
        did = cur.lastrowid
        jl = []
        for c in clean:
            conn.execute("""INSERT INTO daily_sales_lines(daily_sales_id, channel, payment_method, revenue_account,
                gross, discount, refunds, vat_code, net, vat) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                         (did, c["channel"], c["payment_method"], c["revenue_account"], c["gross"],
                          c.get("discount", 0), c.get("refunds", 0), c["vat_code"], c["net"], c["vat"]))
            jl.append(L(METHOD_ACCOUNT[c["payment_method"]], c["taxable"], 0, f"{c['channel']} {c['payment_method']}"))
            jl.append(L(c["revenue_account"], 0, c["net"], f"Sales {c['channel']}", vat_code=c["vat_code"],
                        vat_dir="OUT", vat_base=c["net"], vat_amount=c["vat"]))
        jl.append(L("2200", 0, vat, "Output VAT"))
        post(conn, d, "daily_sales", did, f"Daily sales {d} (manual)", jl)
    return did


# ---------------------------------------------------------------- tax invoices & credit notes
def create_sales_invoice(conn, customer_id, d, lines, supply_date=None, notes="", channel="CATERING"):
    """lines: dict(description, qty (str), unit_price (baisa), discount (baisa), revenue_account, vat_code)."""
    cust = conn.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    if not cust:
        raise PostingError("Choose a customer")
    if not lines:
        raise PostingError("Add at least one line")
    check_open(conn, d, "This invoice")
    registered = is_vat_registered_on(conn, d)
    clean = []
    for ln in lines:
        q = _qty(ln["qty"])
        net = int((q * ln["unit_price"]).to_integral_value()) - ln.get("discount", 0)
        code = ln.get("vat_code") or "SR"
        if not registered:
            code = "OS"
        vat = vat_on_net(net, vat_code(conn, code)["rate_bp"])
        clean.append(dict(ln, qty=str(q), net=net, vat_code=code, vat=vat))
    net = sum(c["net"] for c in clean)
    vat = sum(c["vat"] for c in clean)
    with tx(conn):
        seq = conn.execute("SELECT COALESCE(MAX(seq),0)+1 FROM sales_invoices").fetchone()[0]
        inv_no = f"INV-{seq:06d}"
        cur = conn.execute("""INSERT INTO sales_invoices(inv_no, seq, date, supply_date, customer_id, channel, net,
            vat, total, notes, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                           (inv_no, seq, d, supply_date or d, customer_id, channel, net, vat, net + vat, notes,
                            get_user(conn)))
        iid = cur.lastrowid
        jl = [L("1200", net + vat, 0, inv_no, party_type="customer", party_id=customer_id)]
        for c in clean:
            conn.execute("""INSERT INTO sales_invoice_lines(invoice_id, description, qty, unit_price, discount,
                revenue_account, net, vat_code, vat) VALUES (?,?,?,?,?,?,?,?,?)""",
                         (iid, c["description"], c["qty"], c["unit_price"], c.get("discount", 0),
                          c["revenue_account"], c["net"], c["vat_code"], c["vat"]))
            jl.append(L(c["revenue_account"], 0, c["net"], c["description"], vat_code=c["vat_code"], vat_dir="OUT",
                        vat_base=c["net"], vat_amount=c["vat"], party_type="customer", party_id=customer_id))
        jl.append(L("2200", 0, vat, f"Output VAT {inv_no}"))
        post(conn, d, "sales_invoice", iid, f"Tax invoice {inv_no} - {cust['name']}", jl)
    return iid


def create_credit_note(conn, invoice_id, d, reason, net=None):
    """Credit all (net=None) or part of an invoice. VAT follows the invoice's VAT mix proportionally."""
    if not (reason or "").strip():
        raise PostingError("A reason is mandatory for a credit note")
    inv = conn.execute("SELECT * FROM sales_invoices WHERE id=?", (invoice_id,)).fetchone()
    if not inv:
        raise PostingError("Invoice not found")
    credited = conn.execute("SELECT COALESCE(SUM(net),0) FROM credit_notes WHERE invoice_id=? AND status='POSTED'",
                            (invoice_id,)).fetchone()[0]
    remaining = inv["net"] - credited
    net = remaining if net is None else net
    if net <= 0 or net > remaining:
        raise PostingError(f"Credit amount must be between 0.001 and {remaining/1000:.3f}")
    check_open(conn, d, "This credit note")
    lines = conn.execute("SELECT * FROM sales_invoice_lines WHERE invoice_id=?", (invoice_id,)).fetchall()
    nets = allocate(net, [l["net"] for l in lines])
    vats = [vat_on_net(n, vat_code(conn, l["vat_code"])["rate_bp"]) for n, l in zip(nets, lines)]
    vat = sum(vats)
    with tx(conn):
        seq = conn.execute("SELECT COALESCE(MAX(seq),0)+1 FROM credit_notes").fetchone()[0]
        cn_no = f"CN-{seq:06d}"
        cur = conn.execute("""INSERT INTO credit_notes(cn_no, seq, date, invoice_id, reason, net, vat, total,
            created_by) VALUES (?,?,?,?,?,?,?,?,?)""",
                           (cn_no, seq, d, invoice_id, reason, net, vat, net + vat, get_user(conn)))
        cid = cur.lastrowid
        jl = [L("1200", 0, net + vat, f"{cn_no} against {inv['inv_no']}", party_type="customer",
                party_id=inv["customer_id"])]
        for l, n, v in zip(lines, nets, vats):
            jl.append(L(l["revenue_account"], n, 0, f"{cn_no}: {reason}", vat_code=l["vat_code"], vat_dir="OUT",
                        vat_base=-n, vat_amount=-v, party_type="customer", party_id=inv["customer_id"]))
        jl.append(L("2200", vat, 0, f"Output VAT reversed {cn_no}"))
        post(conn, d, "credit_note", cid, f"Credit note {cn_no} against {inv['inv_no']}: {reason}", jl)
    return cid


def customer_receipt(conn, customer_id, d, amount, method, reference=""):
    acct = METHOD_ACCOUNT.get(method)
    if not acct or method == "CREDIT":
        raise PostingError("Choose how the money was received")
    with tx(conn):
        cur = conn.execute("""INSERT INTO customer_receipts(customer_id, date, amount, method, reference, created_by)
            VALUES (?,?,?,?,?,?)""", (customer_id, d, amount, method, reference, get_user(conn)))
        rid = cur.lastrowid
        post(conn, d, "customer_receipt", rid, f"Receipt from customer {reference}",
             [L(acct, amount, 0, reference), L("1200", 0, amount, reference, party_type="customer",
                                                party_id=customer_id)])
    return rid


# ---------------------------------------------------------------- aggregator statements
def aggregator_statement(conn, platform, period_from, period_to, statement_date, gross_sales, commission,
                         commission_vat, other_fees=0, other_fees_vat=0, payout=None, platform_vatin="",
                         sales_in_pos=False, attachment_id=None):
    """Gross customer sales are revenue (unless already in POS); commission and fees are expenses."""
    check_open(conn, statement_date, "This statement")
    registered = is_vat_registered_on(conn, statement_date)
    has_vatin = bool((platform_vatin or "").strip())
    with tx(conn):
        cur = conn.execute("""INSERT INTO aggregator_statements(platform, period_from, period_to, statement_date,
            gross_sales, commission, commission_vat, other_fees, other_fees_vat, payout, platform_vatin,
            attachment_id, sales_in_pos, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (platform, period_from, period_to, statement_date, gross_sales, commission,
                            commission_vat, other_fees, other_fees_vat, payout, platform_vatin, attachment_id,
                            1 if sales_in_pos else 0, get_user(conn)))
        sid = cur.lastrowid
        jl = []
        if not sales_in_pos:
            code = "SR" if registered else "OS"
            vat = vat_from_gross(gross_sales, 500) if registered else 0
            jl += [L("1160", gross_sales, 0, f"{platform} gross sales"),
                   L("4000", 0, gross_sales - vat, f"{platform} sales", vat_code=code, vat_dir="OUT",
                     vat_base=gross_sales - vat, vat_amount=vat),
                   L("2200", 0, vat, f"Output VAT {platform}")]
        for amt, v, label in ((commission, commission_vat, "commission"), (other_fees, other_fees_vat, "fees")):
            if not amt and not v:
                continue
            rec = 1 if (registered and has_vatin and v) else 0
            code = "SR" if registered else "OS"
            if rec:
                jl += [L("6060", amt, 0, f"{platform} {label}", vat_code=code, vat_dir="IN", vat_base=amt,
                         vat_amount=v, vat_recoverable=1), L("1300", v, 0, f"Input VAT {platform} {label}")]
            else:
                jl.append(L("6060", amt + v, 0, f"{platform} {label}", vat_code=code, vat_dir="IN", vat_base=amt,
                            vat_amount=v, vat_recoverable=0))
            jl.append(L("1160", 0, amt + v, f"{platform} {label} deducted"))
        post(conn, statement_date, "aggregator_statement", sid, f"{platform} statement {period_from} to {period_to}",
             jl)
    return sid
