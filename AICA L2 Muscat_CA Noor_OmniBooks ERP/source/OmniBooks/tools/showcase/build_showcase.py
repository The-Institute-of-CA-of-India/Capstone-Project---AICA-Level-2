"""Build the OmniBooks SHOWCASE company - a fictional retail business with three months of realistic books - as a
backup zip that is restored into OmniBooks (Backup / restore > upload > Restore), plus files to import live.

    python tools\\showcase\\build_showcase.py [output_folder]        build everything (default ..\\Showcase_Data)
    python tools\\showcase\\build_showcase.py [output_folder] --today  only regenerate today's POS file

Everything here is fictional: company, suppliers, customers, VATINs, amounts.
"""
import csv
import io
import json
import os
import random
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from app.backup import make_backup                      # noqa: E402
from app.db import connect, init_db, set_user, tx        # noqa: E402
from app.money import parse                              # noqa: E402
from app.seed import apply_setup                         # noqa: E402
from app.services import cash as C                       # noqa: E402
from app.services import purchases as P                  # noqa: E402
from app.services import sales as S                      # noqa: E402
from app.services import vat as V                        # noqa: E402

COMPANY = dict(legal_name="AL NOOR TRADING LLC (fictional)", trading_name="Al Noor Mini Market", cr_no="1456789",
               tin="8765432", vatin="OM1100000002", vat_cert_no="160000002", vat_cert_expiry="2027-12-31",
               licence_no="L9876543", licence_expiry="2027-06-30", lease_no="LC2024001", lease_expiry="2027-03-31",
               fy_end="12-31", address="Shop 5, Building 210, Way 3012, Al Khuwair, Muscat, Sultanate of Oman",
               phone="Tel 2448 0000 / GSM 9900 0000")
VAT_EFFECTIVE = "2026-01-01"

# item, price (baisa), revenue account, VAT code, weight.  ZR = basic food items (zero-rated list) - illustrative.
PRODUCTS = [
    ("Basmati Rice 5 kg", 3200, "4000", "ZR", 14), ("Sunflower Oil 1.8 L", 2100, "4000", "SR", 12),
    ("Fresh Milk 2 L", 1300, "4000", "ZR", 18), ("Eggs tray 30", 1800, "4000", "ZR", 10),
    ("Arabic Bread pack", 300, "4000", "ZR", 20), ("Sugar 2 kg", 900, "4000", "ZR", 8),
    ("Tea 500 g", 1600, "4000", "SR", 7), ("Laundry Detergent 3 kg", 2900, "4000", "SR", 6),
    ("Mineral Water 12 x 500 ml", 1200, "4000", "SR", 16), ("Chicken Whole 1.2 kg", 1900, "4000", "ZR", 12),
    ("Tomatoes 1 kg", 600, "4000", "ZR", 14), ("Onions 2 kg", 700, "4000", "ZR", 10),
    ("Dates 1 kg", 2500, "4000", "SR", 5), ("Shampoo 400 ml", 1700, "4000", "SR", 5),
    ("Dishwash Liquid 1 L", 800, "4000", "SR", 7), ("Chocolate Bar", 350, "4000", "SR", 15),
    ("Soft Drink 1.5 L", 500, "4000", "SR", 13), ("Phone Recharge Card", 1000, "4010", "SR", 6),
    ("Photocopy / Print service", 100, "4010", "SR", 8), ("Cooking Gas Lighter", 400, "4000", "SR", 3),
]
STAFF = ["Fatma", "Ravi", "Hamed"]

SUPPLIERS = [  # name, vatin, default account, default code, terms
    ("Oman Flour Mills Co", "OM1100300001", "5000", "ZR", 30),
    ("Al Jazeera Foods Distribution LLC", "OM1100300002", "5000", "SR", 30),
    ("Muscat Dairy & Fresh Produce", "OM1100300003", "5000", "ZR", 15),
    ("Gulf Packaging Co", "OM1100300004", "5020", "SR", 30),
    ("Nama / Muscat Electricity", "OM1100300005", "6040", "SR", 15),
    ("Omantel", "OM1100300006", "6130", "SR", 15),
    ("Ruwi Cleaning Supplies (cash shop)", None, "6110", "SR", 0),
    ("Al Madina Transport (not registered)", None, "6120", "OS", 0),
    ("Landlord - Mr Said (not registered)", None, "6000", "OS", 0),
]
CUSTOMERS = [("Golden Sands Hotel LLC", "OM1100400001", "Qurum, Muscat", 2000000),
             ("Star Catering Services SPC", "OM1100400002", "Ghala, Muscat", 1000000)]


def pos_rows(days, rnd, seq_start, staff=STAFF, gap_at=None):
    """Generate POS receipt rows (one row per item) for the given dates. Returns (rows, next_seq)."""
    rows, seq = [], seq_start
    for i, d in enumerate(days):
        n = rnd.randint(42, 60) + (18 if d.weekday() in (3, 4) else 0)
        times = sorted(datetime(d.year, d.month, d.day, rnd.randint(8, 22), rnd.randint(0, 59), rnd.randint(0, 59))
                       for _ in range(n))
        for t in times:
            k = rnd.choices([1, 2, 3, 4, 5, 6], [22, 30, 22, 14, 8, 4])[0]
            items = []
            for _ in range(k):
                it = rnd.choices(PRODUCTS, [p[4] for p in PRODUCTS])[0]
                qty = rnd.choice([1, 1, 1, 1, 2, 3])
                items.append((it[0], qty, it[1] * qty))
            disc = 200 if rnd.random() < 0.05 else 0
            total = sum(a for _, _, a in items) - disc
            pay = "Cash" if rnd.random() < 0.6 else "Card"
            if gap_at and seq == gap_at:
                seq += 1                                   # one missing number -> exception E04 in the demo
            for item, qty, amt in items:
                rows.append([f"REC-{seq}", f"ORD-{seq % 1000}", t.strftime("%Y-%m-%d %I:%M:%S %p"), "Counter", "",
                             "N/A", "", rnd.choice(staff), item, qty, f"{amt/1000:.3f}", f"{disc/1000:.3f}",
                             f"{total/1000:.3f}", f"{total/1000:.3f}", "0.000", pay, f"{total/1000:.3f}"])
            seq += 1
    return rows, seq


HEADER = ["Receipt No", "Order No", "Date", "Order Type", "Table", "Waiter", "Guest", "Prepared By", "Item", "Qty",
          "Amount", "Total Discount", "Total", "Paid", "Change Due", "Payment Method", "Payment Amount"]


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)


def build(out_dir, end=None):
    end = end or (date.today() - timedelta(days=1))
    start = date(2026, 9, 1)
    assert end > start + timedelta(days=30), "showcase needs at least a month of data"
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="omnishowcase_")
    data_dir = os.path.join(work, "data")
    os.makedirs(data_dir)
    db = os.path.join(data_dir, "books.db")
    conn = connect(db)
    init_db(conn)
    set_user(conn, "showcase-loader")
    rnd = random.Random(2026)
    q = conn.execute
    with tx(conn):
        apply_setup(conn, COMPANY, "RETAIL", VAT_EFFECTIVE, VAT_EFFECTIVE, "QUARTERLY", 2028)
        q("UPDATE users SET must_change=0")               # showcase convenience: log straight in
        q("UPDATE users SET full_name='Fatma Al Balushi' WHERE username='cashier'")
        q("UPDATE users SET full_name='Ravi Menon' WHERE username='manager'")
        q("UPDATE users SET full_name='Noor (accountant)' WHERE username='accountant'")
        q("UPDATE users SET full_name='Said Al Harthy (owner)' WHERE username='admin'")
        q("UPDATE bank_accounts SET bank='Bank Muscat (fictional)', account_no_masked='****7788' WHERE id=1")
        for item, price, acct, code, w in PRODUCTS:
            q("INSERT INTO pos_item_map(pos_item_name, revenue_account, vat_code) VALUES (?,?,?)", (item, acct, code))
        sup = {}
        for name, vatin, acct, code, terms in SUPPLIERS:
            cur = q("INSERT INTO suppliers(name, vatin, default_account, default_vat_code, payment_terms_days) VALUES (?,?,?,?,?)",
                    (name, vatin, acct, code, terms))
            sup[name] = cur.lastrowid
        cust = {}
        for name, vatin, addr, limit in CUSTOMERS:
            cur = q("INSERT INTO customers(name, vatin, address, credit_limit) VALUES (?,?,?,?)", (name, vatin, addr, limit))
            cust[name] = cur.lastrowid
        q("""INSERT INTO recurring_templates(name, supplier_id, account, description, net, vat_code, day_of_month,
             start_date, end_date) VALUES ('Shop rent LC2024001', ?, '6000', 'Monthly shop rent - lease LC2024001',
             450000, 'OS', 1, '2026-04-01', '2027-03-31')""", (sup["Landlord - Mr Said (not registered)"],))

    # ---- opening position (31 Aug 2026)
    C.manual_journal(conn, "2026-08-31", "Opening balances: capital introduced, shelving & fridges, shop fit-out", [
        dict(account="1000", debit=9000000, credit=0), dict(account="1500", debit=4000000, credit=0),
        dict(account="1520", debit=2000000, credit=0), dict(account="3000", debit=0, credit=15000000)])
    P.add_asset(conn, "EQ-001", "Shelving, chillers and freezer", "1500", 4000000, "2026-09-01", 60)
    P.add_asset(conn, "FO-001", "Shop fit-out and signage", "1520", 2000000, "2026-09-01", 60)
    P.petty_cash_topup(conn, "2026-09-01", 100000, "1000", "Opening petty cash float")

    # ---- POS sales, month by month, through the real importer (one gap on purpose)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    rows, next_seq = pos_rows(days, rnd, 20001, gap_at=20001 + 900)
    months = sorted({d.strftime("%Y-%m") for d in days})
    all_csv = io.StringIO()
    w = csv.writer(all_csv)
    w.writerow(HEADER)
    w.writerows(rows)
    content = all_csv.getvalue().encode()
    for m in months:
        part = [ln for i, ln in enumerate(content.decode().splitlines()) if i == 0 or f",{m}-" in ln]
        if len(part) < 2:
            continue
        pv = S.parse_pos_csv(conn, ("\n".join(part) + "\n").encode())
        assert pv["ok"], pv["errors"]
        S.import_pos(conn, pv, f"pos_export_{m}.csv")

    # ---- purchases (registered suppliers' bills get a generated "photo of the bill" attached, like real use)
    def bill_image(name, no, d, total):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (480, 640), "white")
        dr = ImageDraw.Draw(img)
        y = 30
        for line in (name, "TAX INVOICE", f"Invoice no: {no}", f"Date: {d:%d/%m/%Y}", "", "Goods as per delivery note",
                     f"Total incl. VAT: OMR {total/1000:,.3f}", "", "(fictional sample bill)"):
            dr.text((30, y), line, fill="black")
            y += 34
        dr.rectangle([20, 20, 460, 620], outline="grey")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()

    def pinv(name, no, d, lines, role="ACCOUNTANT"):
        att = None
        if dict(SUPPLIERS_BY_NAME)[name]:
            total = sum(n for _, _, n, _ in lines) + sum(n // 20 for _, _, n, c in lines if c == "SR")
            att = P.save_attachment(conn, data_dir, f"{no}.png", bill_image(name, no, d, total), "image/png")
        return P.create_purchase_invoice(conn, role, sup[name], no, d.isoformat(),
                                         [dict(account=a, description=desc, net=n, vat_code=c, vat=None)
                                          for a, desc, n, c in lines], None, att)
    SUPPLIERS_BY_NAME = [(s[0], s[1]) for s in SUPPLIERS]
    n = 500
    for d in days:
        if d.weekday() == 0:                         # Monday deliveries
            n += 1
            pinv("Al Jazeera Foods Distribution LLC", f"AJF-{n}", d,
                 [("5000", "Grocery, oils, beverages", rnd.randint(380, 520) * 1000, "SR"),
                  ("5000", "Rice, sugar, flour (zero-rated)", rnd.randint(150, 260) * 1000, "ZR")])
        if d.weekday() in (1, 4):                    # Tue/Fri fresh deliveries
            n += 1
            pinv("Muscat Dairy & Fresh Produce", f"MDF-{n}", d,
                 [("5000", "Milk, eggs, chicken, vegetables", rnd.randint(140, 220) * 1000, "ZR")])
        if d.day == 3:
            pinv("Oman Flour Mills Co", f"OFM-{d:%y%m}", d, [("5000", "Flour and bread supplies", 240000, "ZR")])
        if d.day == 5:
            pinv("Gulf Packaging Co", f"GPC-{d:%y%m}", d, [("5020", "Carrier bags, boxes, labels", 85000, "SR")])
        if d.day == 10:
            pinv("Ruwi Cleaning Supplies (cash shop)", f"RCS-{d:%y%m}", d, [("6110", "Cleaning materials", 18000, "SR")])
        if d.day == 20:
            pinv("Nama / Muscat Electricity", f"ELEC-{d:%y%m}", d, [("6040", "Electricity & water", 165000, "SR")])
            pinv("Omantel", f"OT-{d:%y%m}", d, [("6130", "Internet, phone and POS line", 32000, "SR")])
        if d.day == 15:
            pinv("Al Madina Transport (not registered)", f"AMT-{d:%y%m}", d, [("6120", "Weekly stock collection trips", 60000, "OS")])
    # a large order by the cashier, three days ago -> waiting for approval
    set_user(conn, "cashier")
    P.create_purchase_invoice(conn, "ENTRY", sup["Gulf Packaging Co"], f"GPC-{end:%y%m}-BULK", (end - timedelta(days=3)).isoformat(),
                              [dict(account="5020", description="Bulk packaging for Ramadan season", net=240000, vat_code="SR", vat=None)])
    set_user(conn, "showcase-loader")
    for m in months:
        P.run_recurring(conn, m)
    for m in months[:-1]:
        P.payroll_journal(conn, m, 1100000, 60000, 150000, 0, "1000", "Two shop staff + delivery boy")
        P.run_depreciation(conn, m)
    for d, payee, acct, desc, net, code, vin in [
        (start + timedelta(days=4), "Taxi", "6120", "Bank and ministry visits", 4000, "OS", ""),
        (start + timedelta(days=12), "Hardware store", "6080", "Chiller door handle", 9500, "SR", "OM1100300099"),
        (start + timedelta(days=40), "Stationery shop", "6190", "Receipt rolls and pens", 6000, "SR", ""),
        (start + timedelta(days=61), "Carrefour", "6110", "Mops, gloves, bin bags", 12000, "SR", "OM1100300098"),
    ]:
        if d <= end:
            P.petty_cash_voucher(conn, d.isoformat(), payee, acct, desc, net, code, None, "Ravi Menon (manager)", vin)

    # ---- credit customers: bulk supplies on invoice
    m2 = date.fromisoformat(months[1] + "-01")
    inv1 = S.create_sales_invoice(conn, cust["Golden Sands Hotel LLC"], (m2 + timedelta(days=9)).isoformat(),
                                  [dict(description="Mineral water 500 ml (cartons)", qty="40", unit_price=parse("1.100"), discount=0, revenue_account="4000", vat_code="SR"),
                                   dict(description="Basmati rice 5 kg", qty="25", unit_price=parse("3.000"), discount=0, revenue_account="4000", vat_code="ZR")],
                                  notes="Monthly supply - October", channel="CREDIT")
    S.customer_receipt(conn, cust["Golden Sands Hotel LLC"], min(m2 + timedelta(days=24), end).isoformat(), 119000, "BANK", "TRF 55120")
    if len(months) > 2:
        m3 = date.fromisoformat(months[2] + "-01")
        if m3 + timedelta(days=11) <= end:
            S.create_sales_invoice(conn, cust["Golden Sands Hotel LLC"], (m3 + timedelta(days=11)).isoformat(),
                                   [dict(description="Mineral water 500 ml (cartons)", qty="40", unit_price=parse("1.100"), discount=0, revenue_account="4000", vat_code="SR"),
                                    dict(description="Eggs tray 30", qty="30", unit_price=parse("1.700"), discount=0, revenue_account="4000", vat_code="ZR")],
                                   notes="Monthly supply - November", channel="CREDIT")
        if m3 + timedelta(days=19) <= end:
            S.create_sales_invoice(conn, cust["Star Catering Services SPC"], (m3 + timedelta(days=19)).isoformat(),
                                   [dict(description="Sunflower oil 1.8 L", qty="24", unit_price=parse("2.000"), discount=0, revenue_account="4000", vat_code="SR"),
                                    dict(description="Chicken whole 1.2 kg", qty="50", unit_price=parse("1.800"), discount=0, revenue_account="4000", vat_code="ZR")],
                                   notes="Event supplies", channel="CREDIT")
    _ = inv1

    # ---- supplier payments: previous month's balances paid by bank on the 8th; cash shops paid on delivery
    for i, m in enumerate(months[1:], start=1):
        pay_day = date.fromisoformat(m + "-08")
        if pay_day > end:
            break
        prev_end = date.fromisoformat(m + "-01") - timedelta(days=1)
        for name in ("Oman Flour Mills Co", "Al Jazeera Foods Distribution LLC", "Muscat Dairy & Fresh Produce",
                     "Gulf Packaging Co", "Nama / Muscat Electricity", "Omantel"):
            bal = q("""SELECT COALESCE(SUM(credit-debit),0) FROM journal_lines jl JOIN journal_entries je ON je.id=jl.je_id
                       WHERE account='2100' AND party_type='supplier' AND party_id=? AND je.date <= ?""",
                    (sup[name], prev_end.isoformat())).fetchone()[0]
            if bal > 0:
                P.supplier_payment(conn, sup[name], pay_day.isoformat(), bal, "BANK", f"TRF-{sup[name]:03d}{m[-2:]}")
    for name in ("Ruwi Cleaning Supplies (cash shop)", "Al Madina Transport (not registered)"):
        for r in q("SELECT id, inv_date, total FROM purchase_invoices WHERE supplier_id=? AND status='POSTED'", (sup[name],)).fetchall():
            P.supplier_payment(conn, sup[name], r["inv_date"], r["total"], "CASH", "paid from till")

    # ---- daily cash counts and the bank statement (imported up to end-3; the last days are left for a live import)
    bank_rows = []
    for d in days:
        ds = d.isoformat()
        cash_sales = C.pos_cash_for_day(conn, ds)
        payouts = C.till_payouts_for_day(conn, ds)
        dep = max(cash_sales - payouts, 0)
        short = {start + timedelta(days=9): -1500, start + timedelta(days=33): 700, start + timedelta(days=58): -2100}.get(d, 0)
        dep_actual = max(dep + short, 0)
        C.cash_count(conn, ds, dep_actual, 0, rnd.choice(STAFF), "" if not short else "Counted by two staff; variance noted")
        bank_rows.append(((d + timedelta(days=1)).isoformat(), f"CASH DEPOSIT {ds}", dep_actual))
        card = q("""SELECT COALESCE(SUM(p.amount),0) FROM pos_receipt_payments p JOIN pos_receipts r ON r.id=p.receipt_id
                    WHERE r.date=? AND p.method='CARD'""", (ds,)).fetchone()[0]
        if card:
            bank_rows.append(((d + timedelta(days=1)).isoformat(), f"POS SETTLEMENT {ds}", card))
    for p in q("SELECT * FROM supplier_payments WHERE method='BANK'").fetchall():
        bank_rows.append((p["date"], f"OUTWARD TRANSFER {p['reference']}", -p["amount"]))
    for r in q("SELECT * FROM customer_receipts").fetchall():
        bank_rows.append((r["date"], f"INWARD TRF {r['reference']} GOLDEN SANDS HOTEL", r["amount"]))
    for m in months:
        last = P.month_end(m)
        if last <= end.isoformat():
            bank_rows.append((last, f"BANK CHARGES {m}", -6500))
    bank_rows.append(((end - timedelta(days=1)).isoformat(), "CARD TERMINAL RENTAL", -8000))
    bank_rows.sort()
    cutoff = (end - timedelta(days=3)).isoformat()

    def bank_csv(rows):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Date", "Description", "Amount"])
        for d, desc, amt in rows:
            if amt:
                w.writerow([d, desc, f"{amt/1000:.3f}"])
        return buf.getvalue().encode()
    C.import_bank_csv(conn, 1, bank_csv([r for r in bank_rows if r[0] <= cutoff]), "bank_statement_to_date.csv")
    for bl in q("SELECT * FROM bank_statement_lines ORDER BY date").fetchall():
        if bl["description"].startswith("POS SETTLEMENT"):
            C.post_from_bank_line(conn, bl["id"], "1150", "OS", "Card settlement")
        elif bl["description"].startswith("BANK CHARGES"):
            C.post_from_bank_line(conn, bl["id"], "6070", "OS", "Bank charges")
        elif bl["description"].startswith("CARD TERMINAL"):
            pass                                           # left unmatched on purpose (shows in bank rec / E11 later)
        else:
            _, cands = C.match_candidates(conn, bl["id"])
            if cands:
                C.match_line(conn, bl["id"], cands[0]["id"])

    # ---- file & lock Q3 2026 (Jul-Sep) with a fictional OTA acknowledgement
    q3 = q("SELECT id FROM vat_periods WHERE start_date='2026-07-01'").fetchone()[0]
    V.file_period(conn, q3, "OTA-ACK-2026-Q3-0045871")
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()

    # ---- outputs
    zip_path = make_backup(db, data_dir, out_dir, prefix="AlNoorTrading_showcase")
    final = os.path.join(out_dir, "Al_Noor_Trading_showcase_backup.zip")
    if os.path.exists(final):
        os.remove(final)
    os.rename(zip_path, final)
    with open(os.path.join(out_dir, "bank_statement_to_import_live.csv"), "wb") as f:
        f.write(bank_csv([r for r in bank_rows if r[0] > cutoff]))
    write_csv(os.path.join(out_dir, "pos_export_full_history_for_reference.csv"), rows)
    with open(os.path.join(out_dir, "last_receipt_no.txt"), "w") as f:
        f.write(str(next_seq - 1))
    shutil.rmtree(work, ignore_errors=True)
    make_today(out_dir)
    print(f"Showcase built: data {start} to {end}; restore {final}")
    return final


def make_today(out_dir):
    """A POS file for TODAY that imports cleanly on top of the showcase (receipt numbers continue)."""
    state = os.path.join(out_dir, "last_receipt_no.txt")
    last = int(open(state).read().strip()) if os.path.exists(state) else 20000
    today = date.today()
    rows, next_seq = pos_rows([today], random.Random(today.toordinal()), last + 1)
    path = os.path.join(out_dir, f"pos_export_{today:%Y-%m-%d}_import_live.csv")
    write_csv(path, rows)
    with open(state, "w") as f:
        f.write(str(next_seq - 1))
    # remove older "import_live" POS files so only today's is there
    for fn in os.listdir(out_dir):
        if fn.startswith("pos_export_") and fn.endswith("_import_live.csv") and fn != os.path.basename(path):
            os.remove(os.path.join(out_dir, fn))
    print(f"Today's POS file: {path} ({len(rows)} rows, receipts REC-{last + 1} to REC-{next_seq - 1})")
    return path


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = args[0] if args else os.path.join(os.path.dirname(ROOT), "Showcase_Data")
    if "--today" in sys.argv:
        make_today(out)
    else:
        build(out)
