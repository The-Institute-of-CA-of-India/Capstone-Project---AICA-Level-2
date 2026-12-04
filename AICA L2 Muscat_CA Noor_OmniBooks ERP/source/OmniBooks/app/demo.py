"""Build a DEMO database (separate from the real one) with about ten weeks of sample data ending yesterday, so every screen and
report can be shown. Run:  python -m app.demo  (creates data_demo/demo.db)

VAT codes on demo purchases are ILLUSTRATIVE ONLY - confirm each supplier/item against the Ministerial
Decision list of zero-rated food items before using real data."""
import csv
import io
import os
import random
import sys
from datetime import date, datetime, timedelta

from .db import connect, init_db, set_user, tx
from .money import parse
from .seed import apply_setup
from .services import cash as C
from .services import purchases as P
from .services import sales as S

MENU = [  # item, price (baisa), revenue account, weight
    ("Chicken Dum Biryani", 1500, "4000", 30), ("Mutton Dum Biryani (Fresh Mutton)", 1800, "4000", 22),
    ("Chicken 65", 1200, "4000", 12), ("Hyderabadi Haleem", 1300, "4000", 8), ("Paneer Butter Masala", 1200, "4000", 7),
    ("Mirchi ka Salan", 500, "4000", 6), ("Butter Naan", 150, "4000", 20), ("Tandoori Roti", 100, "4000", 14),
    ("Double ka Meetha", 600, "4000", 6), ("Mango Lassi", 500, "4010", 12), ("Irani Chai", 200, "4010", 15),
    ("Soft Drink", 300, "4010", 14), ("Water", 100, "4010", 10),
]
STAFF = ["Junaid", "Salman", "Imran"]


def build(path, data_dir, end=None):
    """Rolling demo window: from the 1st of the month two months before `end` (default yesterday) to `end`."""
    end = end or (date.today() - timedelta(days=1))
    start = (end.replace(day=1) - timedelta(days=1)).replace(day=1)        # first of the previous month
    start = (start - timedelta(days=1)).replace(day=1)                      # ... and one more month back
    months = sorted({d.strftime("%Y-%m") for d in (start + timedelta(days=i) for i in range((end - start).days + 1))})
    m1_end = (date.fromisoformat(months[1] + "-01") - timedelta(days=1)) if len(months) > 1 else end
    m2 = date.fromisoformat(months[1] + "-01") if len(months) > 1 else start
    fy_year = end.year
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(path + ext):
            os.remove(path + ext)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = connect(path)
    init_db(conn)
    set_user(conn, "demo-loader")
    with tx(conn):
        apply_setup(conn, dict(legal_name="SAMPLE FOODS SPC (demo)", trading_name="Spice Route Restaurant (demo)",
                               cr_no="1234567", tin="9876543", vat_cert_no="160000000", vat_cert_expiry="2027-08-31",
                               licence_no="L0000000", licence_expiry="2027-05-31", fy_end="12-31",
                               address="Shop 12, Way 1234, Al Khuwair, Muscat, Sultanate of Oman (fictional)",
                               phone="Tel 2400 0000"), "RESTAURANT", start.isoformat(), start.isoformat(),
                    "QUARTERLY", fy_year + 2)
        conn.execute("UPDATE company SET vatin='OM1100000000' WHERE id=1")
    rnd = random.Random(786)
    q = conn.execute
    # users: demo passwords stay default but must_change=0 so the demo opens straight away
    q("UPDATE users SET must_change=0")
    for item, price, acct, w in MENU:
        q("INSERT INTO pos_item_map(pos_item_name, revenue_account, vat_code) VALUES (?,?, 'SR')", (item, acct))
    sup = {}
    for name, vatin, acct, code, terms in [
        ("Al Safa Meat & Poultry LLC", "OM1100211001", "5000", "ZR", 15),
        ("Al Mazoon Rice Trading", "OM1100211002", "5010", "ZR", 30),
        ("Muttrah Vegetable Market (cash)", None, "5020", "ZR", 0),
        ("Dhofar Dairy Distribution", "OM1100211004", "5030", "ZR", 15),
        ("Lulu Spices & Grocery", "OM1100211005", "5040", "SR", 30),
        ("Gulf Packaging Co", "OM1100211006", "5060", "SR", 30),
        ("Oman Gas Company", "OM1100211007", "6050", "SR", 15),
        ("Nama Dhofar / Muscat Electricity", "OM1100211008", "6040", "SR", 15),
        ("Omantel", "OM1100211009", "6130", "SR", 15),
        ("Ruwi Cleaning Supplies", None, "6110", "SR", 0),
    ]:
        cur = q("""INSERT INTO suppliers(name, vatin, default_account, default_vat_code, payment_terms_days)
                   VALUES (?,?,?,?,?)""", (name, vatin, acct, code, terms))
        sup[name] = cur.lastrowid
    q("INSERT INTO customers(name, vatin, address, credit_limit) VALUES ('Al Noor Trading LLC','OM1100399001',"
      "'Ruwi, Muscat', 500000)")
    q("UPDATE sales_channels SET active=1 WHERE code='CATERING'")
    q("UPDATE bank_accounts SET bank='Bank Muscat (demo)', account_no_masked='****4411' WHERE id=1")

    # Opening position: the day before the window starts
    C.manual_journal(conn, (start - timedelta(days=1)).isoformat(),
                     "Opening balances (demo): capital introduced, equipment and fit-out", [
        dict(account="1000", debit=8000000, credit=0), dict(account="1500", debit=6000000, credit=0),
        dict(account="1520", debit=6000000, credit=0), dict(account="3000", debit=0, credit=20000000)])
    P.add_asset(conn, "KE-001", "Kitchen equipment (ovens, burners, fridges)", "1500", 6000000, start.isoformat(), 60)
    P.add_asset(conn, "FO-001", "Shop fit-out", "1520", 6000000, start.isoformat(), 60)
    P.petty_cash_topup(conn, start.isoformat(), 100000, "1000", "Opening float")

    # ---------- POS receipts as a CSV, imported through the real importer
    days = []
    d = start
    while d <= end:
        days.append(d)
        d += timedelta(days=1)
    receipts = []
    for d in days:
        n = rnd.randint(55, 80) + (25 if d.weekday() in (3, 4) else 0)   # Thu/Fri busier
        times = sorted(datetime(d.year, d.month, d.day, rnd.randint(11, 23), rnd.randint(0, 59), rnd.randint(0, 59))
                       for _ in range(n))
        for t in times:
            k = rnd.choices([1, 2, 3, 4, 5], [25, 35, 20, 12, 8])[0]
            items = []
            for _ in range(k):
                it = rnd.choices(MENU, [m[3] for m in MENU])[0]
                qty = rnd.choice([1, 1, 1, 2])
                items.append((it[0], qty, it[1] * qty))
            disc = 100 if rnd.random() < 0.04 else 0
            receipts.append(dict(t=t, items=items, disc=disc, otype="Dine in", table=f"Table{rnd.randint(1, 12)}",
                                 by=rnd.choice(STAFF), pay="Cash" if rnd.random() < 0.55 else "Card"))
    special = dict(t=datetime(end.year, end.month, end.day, 15, 53, 47), items=[("Mutton Dum Biryani (Fresh Mutton)", 1, 1800)],
                   disc=0, otype="Dine in", table="Table5", by="Junaid", pay="Cash", special=True)
    receipts.append(special)
    receipts.sort(key=lambda r: r["t"])
    idx = receipts.index(special)
    seq = 18999 - idx
    for i, r in enumerate(receipts):
        r["no"] = seq
        seq += 1
        if i == 1500:          # one cancelled/missing receipt number to show the gap check (E04)
            seq += 1
    if receipts[idx]["no"] != 18999:   # keep the real receipt's number exact
        shift = 18999 - receipts[idx]["no"]
        for r in receipts:
            r["no"] += shift
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Receipt No", "Order No", "Date", "Order Type", "Table", "Waiter", "Guest", "Prepared By", "Item",
                "Qty", "Amount", "Total Discount", "Total", "Paid", "Change Due", "Payment Method", "Payment Amount"])
    for r in receipts:
        total = sum(a for _, _, a in r["items"]) - r["disc"]
        r["total"] = total
        for item, qty, amt in r["items"]:
            w.writerow([f"REC-{r['no']}", f"ORD-{r['no'] % 100}", r["t"].strftime("%Y-%m-%d %I:%M:%S %p"), r["otype"],
                        r["table"], "N/A", "", r["by"], item, qty, f"{amt/1000:.3f}", f"{r['disc']/1000:.3f}",
                        f"{total/1000:.3f}", f"{total/1000:.3f}", "0.000", r["pay"], f"{total/1000:.3f}"])
    content = buf.getvalue().encode("utf-8")
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "sample_pos_export.csv"), "wb") as f:
        f.write(content)
    # import month by month, as the restaurant would
    for month in months:
        rows = [ln for i, ln in enumerate(content.decode().splitlines()) if i == 0 or f",{month}-" in ln]
        if len(rows) < 2:
            continue
        part = ("\n".join(rows) + "\n").encode()
        pv = S.parse_pos_csv(conn, part)
        assert pv["ok"], pv["errors"]
        S.import_pos(conn, pv, f"pos_export_{month}.csv")

    # ---------- purchases
    def pinv(supplier, no, d, lines):
        return P.create_purchase_invoice(conn, "ACCOUNTANT", sup[supplier], no, d.isoformat(),
                                         [dict(account=a, description=desc, net=n, vat_code=c, vat=None)
                                          for a, desc, n, c in lines])
    n = 1000
    for d in days:
        if d.weekday() in (5, 1, 3):    # Sat/Tue/Thu deliveries
            n += 1
            pinv("Al Safa Meat & Poultry LLC", f"ASM-{n}", d, [("5000", "Fresh mutton & chicken", rnd.randint(62, 85) * 1000, "ZR")])
            pinv("Muttrah Vegetable Market (cash)", f"MVM-{n}", d, [("5020", "Vegetables, herbs, lemons", rnd.randint(14, 22) * 1000, "ZR")])
        if d.day in (1, 15):
            pinv("Al Mazoon Rice Trading", f"AMR-{n + d.day}", d, [("5010", "Basmati rice 10 bags", 160000, "ZR")])
            pinv("Lulu Spices & Grocery", f"LSG-{d.month}{d.day}", d, [("5040", "Spices, oil, ghee", 85000, "SR"),
                                                                       ("5050", "Soft drinks & water", 40000, "SR")])
            pinv("Dhofar Dairy Distribution", f"DDD-{d.month}{d.day}", d, [("5030", "Milk, curd, paneer", 45000, "ZR")])
        if d.day == 5:
            pinv("Gulf Packaging Co", f"GPC-{d.month}05", d, [("5060", "Takeaway boxes & bags", 30000, "SR")])
            pinv("Oman Gas Company", f"OGC-{d.month}05", d, [("6050", "LPG cylinders", 55000, "SR")])
        if d.day == 20:
            pinv("Nama Dhofar / Muscat Electricity", f"ELEC-{d.month}", d, [("6040", "Electricity & water", 140000, "SR")])
            pinv("Omantel", f"OT-{d.month}", d, [("6130", "Internet & phone", 25000, "SR")])
        if d.day == 10:
            pinv("Ruwi Cleaning Supplies", f"RCS-{d.month}", d, [("6110", "Cleaning chemicals", 12000, "SR")])
    # A data-entry user posts a large invoice -> needs approval (left pending to show the queue)
    set_user(conn, "cashier")
    P.create_purchase_invoice(conn, "ENTRY", sup["Gulf Packaging Co"], "GPC-1022", (end - timedelta(days=3)).isoformat(),
                              [dict(account="5060", description="Bulk packaging order", net=180000, vat_code="SR",
                                    vat=None)])
    set_user(conn, "demo-loader")
    for m in months:
        P.run_recurring(conn, m)
    for m in months[:-1]:
        P.payroll_journal(conn, m, 2400000, 150000, 300000, 0, "1000", "8 staff")
        P.run_depreciation(conn, m)
    # petty cash
    for d, payee, acct, desc, net, code, vin in [
        (start + timedelta(days=2), "Taxi", "6120", "Market run", 3000, "OS", ""),
        (start + timedelta(days=17), "Hardware shop", "6080", "Tap repair", 7500, "SR", ""),
        (m2 + timedelta(days=6), "Carrefour Qurum", "6110", "Dishwash liquid", 9000, "SR", "OM1100211999"),
        (m2 + timedelta(days=18), "Printing shop", "6100", "Menu cards", 15000, "SR", "OM1100211888"),
    ]:
        P.petty_cash_voucher(conn, d.isoformat(), payee, acct, desc, net, code, None, "Manager - Sami", vin)
    # catering invoice + part payment
    cust = q("SELECT id FROM customers").fetchone()[0]
    inv_d, rcpt_d = m2 + timedelta(days=14), min(m2 + timedelta(days=21), end)
    S.create_sales_invoice(conn, cust, inv_d.isoformat(), [dict(description="Lunch boxes - chicken biryani", qty="45",
                                                           unit_price=parse("1.905"), discount=0, revenue_account="4030",
                                                           vat_code="SR")], notes="Office event 15/10")
    S.customer_receipt(conn, cust, rcpt_d.isoformat(), 50000, "BANK", "TRF 88120")
    # supplier payments (bank) for September purchases
    for name in ("Al Safa Meat & Poultry LLC", "Al Mazoon Rice Trading", "Lulu Spices & Grocery", "Oman Gas Company"):
        bal = q("""SELECT COALESCE(SUM(credit-debit),0) FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
                   WHERE account='2100' AND party_type='supplier' AND party_id=? AND je.date <= ?""",
                (sup[name], m1_end.isoformat())).fetchone()[0]
        if bal > 0:
            P.supplier_payment(conn, sup[name], min(m2 + timedelta(days=7), end).isoformat(), bal, "BANK", f"TRF-{sup[name]}08")
    # vegetable market paid cash from till each delivery day: record as payment from cash
    for r in q("""SELECT p.id, p.inv_date, p.total FROM purchase_invoices p WHERE supplier_id=?""",
               (sup["Muttrah Vegetable Market (cash)"],)).fetchall():
        P.supplier_payment(conn, sup["Muttrah Vegetable Market (cash)"], r["inv_date"], r["total"], "CASH", "cash")

    # ---------- daily cash counts (deposit next morning); a few variances
    bank_rows = []
    for d in days:
        ds = d.isoformat()
        cash = C.pos_cash_for_day(conn, ds)
        payouts = C.till_payouts_for_day(conn, ds)
        dep = cash - payouts
        short = {start + timedelta(days=11): -500, m2 + timedelta(days=2): -2300, m2 + timedelta(days=16): 400}.get(d, 0)
        dep_actual = dep + short
        C.cash_count(conn, ds, max(dep_actual, 0), 0, rnd.choice(STAFF), "")
        bank_rows.append(((d + timedelta(days=1)).isoformat(), f"CASH DEPOSIT {ds}", max(dep_actual, 0)))
        card = q("""SELECT COALESCE(SUM(p.amount),0) FROM pos_receipt_payments p JOIN pos_receipts r ON r.id=p.receipt_id
                    WHERE r.date=? AND p.method='CARD'""", (ds,)).fetchone()[0]
        bank_rows.append(((d + timedelta(days=1)).isoformat(), f"POS SETTLEMENT {ds}", card))
    sp = q("SELECT * FROM supplier_payments WHERE method='BANK'").fetchall()
    for p in sp:
        bank_rows.append((p["date"], f"OUTWARD TRANSFER {p['reference']}", -p["amount"]))
    bank_rows.append((rcpt_d.isoformat(), "INWARD TRF 88120 AL NOOR TRADING", 50000))
    bank_rows.append((m1_end.isoformat(), f"BANK CHARGES {m1_end:%b}".upper(), -5250))
    bank_rows.append(((end - timedelta(days=1)).isoformat(), "ATM CARD FEE", -2100))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Description", "Amount"])
    for d, desc, amt in sorted(bank_rows):
        if d <= end.isoformat() and amt:
            w.writerow([d, desc, f"{amt/1000:.3f}"])
    bank_csv = buf.getvalue().encode()
    with open(os.path.join(data_dir, "sample_bank_statement.csv"), "wb") as f:
        f.write(bank_csv)
    C.import_bank_csv(conn, 1, bank_csv, "sample_bank_statement.csv")
    # reconcile: card settlements -> post (Dr bank, Cr card clearing); everything else match if possible
    for bl in q("SELECT * FROM bank_statement_lines ORDER BY date").fetchall():
        if bl["description"].startswith("POS SETTLEMENT"):
            C.post_from_bank_line(conn, bl["id"], "1150", "OS", "Card settlement")
        elif bl["description"].startswith("BANK CHARGES"):
            C.post_from_bank_line(conn, bl["id"], "6070", "OS", "Bank charges")
        else:
            _, cands = C.match_candidates(conn, bl["id"])
            if cands:
                C.match_line(conn, bl["id"], cands[0]["id"])
    # ATM CARD FEE left unmatched on purpose (shows in bank rec)
    conn.close()
    return path


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dd = os.path.join(root, "data_demo")
    p = build(os.path.join(dd, "demo.db"), dd)
    print("Demo database created:", p)
