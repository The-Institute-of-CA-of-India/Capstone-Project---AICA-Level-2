"""Acceptance tests 1-8 (+1a, 1b) from the build prompt, plus control tests."""
import sqlite3

import pytest

from app.db import connect, init_db, set_user, verify_audit_chain
from app.seed import apply_setup
from app.ledger import PostingError, balance
from app.money import parse, vat_from_gross
from app.services import purchases as P
from app.services import reports as R
from app.services import sales as S
from app.services import vat as V

HEADER = ("Receipt No,Order No,Date,Order Type,Table,Waiter,Guest,Prepared By,Item,Qty,Amount,Total Discount,Total,"
          "Paid,Change Due,Payment Method,Payment Amount\n")


@pytest.fixture
def conn(tmp_path):
    c = connect(str(tmp_path / "t.db"))
    init_db(c)
    set_user(c, "tester")
    apply_setup(c, dict(legal_name="TEST CO SPC", trading_name="Test Restaurant", vatin="OM1100553810"), "RESTAURANT",
                "2026-09-01", "2026-09-01", "QUARTERLY", 2028)
    c.execute("INSERT INTO suppliers(name, vatin, default_account, default_vat_code) VALUES "
              "('Registered Supplier','OM1100000001','5040','SR')")
    c.execute("INSERT INTO suppliers(name, vatin, default_account, default_vat_code) VALUES "
              "('Rice Co','OM1100000002','5010','ZR')")
    c.execute("INSERT INTO suppliers(name, vatin, default_account, default_vat_code) VALUES "
              "('Landlord VAT','OM1100000003','6000','SR')")
    c.execute("INSERT INTO suppliers(name, vatin, default_account, default_vat_code) VALUES "
              "('Landlord NoVAT',NULL,'6000','SR')")
    yield c
    c.close()


def sid(c, name):
    return c.execute("SELECT id FROM suppliers WHERE name=?", (name,)).fetchone()[0]


def q4(c):
    p = c.execute("SELECT * FROM vat_periods WHERE start_date='2026-10-01'").fetchone()
    return p, V.compute_return(c, p["start_date"], p["end_date"])


# 1 ---------------------------------------------------------------------------
def test_1_daily_sales_vat_inclusive(conn):
    S.manual_daily_sales(conn, "2026-10-10", [dict(channel="DINE_IN", payment_method="CASH", revenue_account="4000",
                                                   gross=parse("1050.000"), vat_code="SR")])
    r = conn.execute("SELECT * FROM daily_sales_lines").fetchone()
    assert r["net"] == 1_000_000 and r["vat"] == 50_000


# 1a --------------------------------------------------------------------------
def test_1a_real_receipt_and_pre_registration(conn):
    csv = (HEADER +
           "REC-18999,ORD-25,2026-10-25 03:53:47 PM,Dine in,Table5,N/A,,Junaid,Mutton Dum Biryani (Fresh Mutton),1,"
           "1.800,0.000,1.800,1.800,0.000,Cash,1.800\n"
           "REC-18000,ORD-1,2026-08-31 01:00:00 PM,Dine in,Table1,N/A,,Junaid,Chicken Dum Biryani,1,"
           "1.800,0.000,1.800,1.800,0.000,Cash,1.800\n").encode()
    pv = S.parse_pos_csv(conn, csv)
    assert pv["ok"], pv["errors"]
    S.import_pos(conn, pv, "t.csv")
    r = conn.execute("SELECT * FROM pos_receipts WHERE rec_no='REC-18999'").fetchone()
    assert (r["net"], r["vat"]) == (1714, 86)
    r = conn.execute("SELECT * FROM pos_receipts WHERE rec_no='REC-18000'").fetchone()
    assert r["vat"] == 0 and r["vat_code"] == "OS"


# 1b --------------------------------------------------------------------------
def test_1b_receipt_gap_flagged(conn):
    from app.services.controls import find_exceptions
    csv = HEADER + "".join(
        f"REC-{n},O,2026-10-20 12:00:00,Dine in,T1,,,A,Tea,1,0.200,0,0.200,0.200,0,Cash,0.200\n"
        for n in (18999, 19001))
    pv = S.parse_pos_csv(conn, csv.encode())
    assert any("gap" in w.lower() for w in pv["warnings"])
    S.import_pos(conn, pv, "g.csv")
    assert any(e["code"] == "E04" and "18999" in e["message"] for e in find_exceptions(conn))


def test_duplicate_pos_file_and_receipt_blocked(conn):
    csv = (HEADER + "REC-5,O,2026-10-20 12:00:00,Dine in,T1,,,A,Tea,1,0.200,0,0.200,0.200,0,Cash,0.200\n").encode()
    pv = S.parse_pos_csv(conn, csv)
    S.import_pos(conn, pv, "a.csv")
    pv2 = S.parse_pos_csv(conn, csv)
    assert not pv2["ok"]
    with pytest.raises(PostingError):
        S.import_pos(conn, pv2, "a.csv")


# 2 ---------------------------------------------------------------------------
def test_2_zero_rated_rice(conn):
    P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Rice Co"), "R1", "2026-10-05",
                              [dict(account="5010", description="rice", net=200_000, vat_code="ZR", vat=None)])
    line = conn.execute("SELECT * FROM purchase_invoice_lines").fetchone()
    assert line["vat"] == 0
    pnl = R.pnl_figures(conn, "2026-10-01", "2026-10-31")
    assert pnl["cogs"]["5010"] == 200_000
    assert balance(conn, "1300") == 0


# 3 ---------------------------------------------------------------------------
def test_3_rent_with_and_without_landlord_vatin(conn):
    P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Landlord VAT"), "RENT-10", "2026-10-01",
                              [dict(account="6000", description="rent", net=1_000_000, vat_code="SR", vat=None)])
    assert balance(conn, "1300") == 50_000
    P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Landlord NoVAT"), "RENT-10", "2026-10-01",
                              [dict(account="6000", description="rent", net=1_000_000, vat_code="SR", vat=50_000)])
    assert balance(conn, "1300") == 50_000          # second one not claimable
    from app.services.controls import find_exceptions
    assert any(e["code"] == "E03" and "no VATIN" in e["message"] for e in find_exceptions(conn))
    _, r = q4(conn)
    assert r["totals"]["S6_PUR_VAT"] == 50_000 and r["totals"]["MEMO_IN_BLOCKED_VAT"] == 50_000


# 4 ---------------------------------------------------------------------------
def test_4_aggregator(conn):
    S.aggregator_statement(conn, "Talabat", "2026-10-01", "2026-10-15", "2026-10-16", parse("525.000"),
                           parse("60.000"), parse("3.000"), platform_vatin="OM1100999999")
    _, r = q4(conn)
    assert r["totals"]["S1_SR_VAT"] == 25_000
    assert r["totals"]["S6_TOTAL"] == 3_000
    assert R.pnl_figures(conn, "2026-10-01", "2026-10-31")["exp"]["6060"] == 60_000
    assert R.pnl_figures(conn, "2026-10-01", "2026-10-31")["rev"]["4000"] == 500_000


# 5 ---------------------------------------------------------------------------
def test_5_duplicate_supplier_invoice_blocked(conn):
    args = [dict(account="5040", description="x", net=10_000, vat_code="SR", vat=None)]
    P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Registered Supplier"), "INV-1", "2026-10-05", args)
    with pytest.raises(PostingError, match="duplicate"):
        P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Registered Supplier"), "INV-1", "2026-10-06", args)


# 6 ---------------------------------------------------------------------------
def test_6_filed_period_locked_and_adjustment_logged(conn, monkeypatch):
    sep = conn.execute("SELECT * FROM vat_periods WHERE start_date='2026-09-01'").fetchone()
    iid = P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Registered Supplier"), "S1", "2026-09-10",
                                    [dict(account="5040", description="x", net=100_000, vat_code="SR", vat=None)])
    V.file_period(conn, sep["id"], "OTA-TEST-1")
    # new entry dated in the filed period -> refused
    with pytest.raises(PostingError, match="filed"):
        P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Registered Supplier"), "S2", "2026-09-12",
                                  [dict(account="5040", description="x", net=1_000, vat_code="SR", vat=None)])
    # database trigger also refuses a direct insert
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO journal_entries(date, source_type) VALUES ('2026-09-15','hack')")
    # voiding the September invoice posts the reversal in the current open period as an adjustment
    import app.ledger as ledger
    monkeypatch.setattr(ledger, "today", lambda: "2026-10-26")
    P.void_document(conn, "purchase_invoice", iid, "Wrong supplier")
    rev = conn.execute("SELECT * FROM journal_entries WHERE status='REVERSAL'").fetchone()
    assert rev["date"] == "2026-10-26" and rev["adjusts_period_id"] == sep["id"]
    assert conn.execute("""SELECT 1 FROM audit_log WHERE table_name='journal_entries' AND row_id=? AND
                           action='INSERT'""", (rev["id"],)).fetchone()
    _, r = q4(conn)
    assert r["totals"]["S6_PUR_VAT"] == -5_000 and len(r["adjustments"]) == 1


# 7 ---------------------------------------------------------------------------
def test_7_vat_return_reconciles_to_ledger(conn):
    S.manual_daily_sales(conn, "2026-10-10", [dict(channel="DINE_IN", payment_method="CASH", revenue_account="4000",
                                                   gross=parse("1050.000"), vat_code="SR")])
    P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Registered Supplier"), "X", "2026-10-11",
                              [dict(account="5040", description="x", net=200_000, vat_code="SR", vat=None),
                               dict(account="6080", description="svc", net=40_000, vat_code="RC", vat=None),
                               dict(account="1500", description="oven", net=300_000, vat_code="SR", vat=None)])
    p, r = q4(conn)
    t = r["totals"]
    assert r["recon"]["ok"]
    assert t["S7_NET"] == t["S5_DUE"] - t["S6_TOTAL"]
    assert t["S5_DUE"] == 50_000 + 2_000 and t["S6_TOTAL"] == 10_000 + 2_000 + 15_000 and t["S6_CAP_VAT"] == 15_000
    movement = -balance(conn, "2200", p["start_date"], p["end_date"]) - balance(conn, "1300", p["start_date"],
                                                                                p["end_date"])
    assert movement == t["S7_NET"]
    V.file_period(conn, p["id"], "OTA-Q4")
    assert balance(conn, "2210") == -t["S7_NET"]


# 8 ---------------------------------------------------------------------------
def test_8_pnl_equals_trial_balance(conn):
    S.manual_daily_sales(conn, "2026-10-10", [dict(channel="DINE_IN", payment_method="CARD", revenue_account="4000",
                                                   gross=parse("315.000"), vat_code="SR")])
    P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Rice Co"), "R", "2026-10-11",
                              [dict(account="5010", description="rice", net=80_000, vat_code="ZR", vat=None)])
    P.payroll_journal(conn, "2026-10", 50_000)
    pnl = R.pnl_figures(conn, "2026-10-01", "2026-10-31")
    tb = R.trial_balance(conn, "2026-10-31", "2026-10-01")
    inc = sum(r[4] - r[3] for r in tb["rows"][:-1] if r[2] == "Revenue")
    exp = sum(r[3] - r[4] for r in tb["rows"][:-1] if r[2] in ("COGS", "Expense"))
    assert pnl["net"] == inc - exp == 300_000 - 80_000 - 50_000
    assert tb["rows"][-1][3] == tb["rows"][-1][4]


# controls --------------------------------------------------------------------
def test_audit_log_is_append_only_and_chained(conn):
    P.create_purchase_invoice(conn, "ACCOUNTANT", sid(conn, "Rice Co"), "A", "2026-10-11",
                              [dict(account="5010", description="rice", net=1_000, vat_code="ZR", vat=None)])
    assert verify_audit_chain(conn)[0]
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE audit_log SET username='x' WHERE id=1")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM purchase_invoices")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE journal_lines SET debit=1 WHERE id=1")


def test_maker_checker_approval(conn):
    set_user(conn, "cashier")
    iid = P.create_purchase_invoice(conn, "ENTRY", sid(conn, "Registered Supplier"), "BIG", "2026-10-11",
                                    [dict(account="5040", description="x", net=500_000, vat_code="SR", vat=None)])
    assert conn.execute("SELECT status FROM purchase_invoices WHERE id=?", (iid,)).fetchone()[0] == "PENDING"
    assert not conn.execute("SELECT 1 FROM journal_entries WHERE source_id=?", (iid,)).fetchone()
    ap = conn.execute("SELECT id FROM approvals").fetchone()[0]
    with pytest.raises(PostingError):
        P.decide_approval(conn, ap, True)          # cannot approve own entry
    set_user(conn, "manager")
    P.decide_approval(conn, ap, True)
    assert balance(conn, "1300") == 25_000


def test_credit_note_and_gapless_invoices(conn):
    conn.execute("INSERT INTO customers(name, vatin) VALUES ('Cust','OM1')")
    i1 = S.create_sales_invoice(conn, 1, "2026-10-12", [dict(description="meals", qty="10", unit_price=2_000,
                                                             revenue_account="4030", vat_code="SR")])
    S.create_credit_note(conn, i1, "2026-10-13", "5 meals not delivered", 10_000)
    _, r = q4(conn)
    assert r["totals"]["S1_SR_VAL"] == 10_000 and r["totals"]["S1_SR_VAT"] == 500 and r["recon"]["ok"]
    with pytest.raises(PostingError):
        S.create_credit_note(conn, i1, "2026-10-13", "", None)


def test_vat_maths():
    assert vat_from_gross(1800, 500) == 86
    assert vat_from_gross(1_050_000, 500) == 50_000
    assert parse("1,050.000") == 1_050_000
