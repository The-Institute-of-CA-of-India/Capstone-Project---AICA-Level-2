"""Due-date engine tests (CLAUDE.md section 7): month-end, quarter mapping, the March TDS case,
QRMP by state, advance-tax instalments, yearly dates, wording, task creation and overrides.
FY 2026-27 = 1 April 2026 to 31 March 2027."""
from datetime import date

import pytest

from app import duedates as dd
from app.db import get_db
from tests.conftest import add_user, run_sql

FY = 2026


def due(code, period_key, start_year=FY, gstin=None, income_tax=False):
    """The due date of one period, e.g. due("monthly:20", "2026-11") -> date(2026, 12, 20)."""
    for p in dd.periods_for(code, start_year, gstin, income_tax):
        if p.key == period_key:
            return p.due
    raise KeyError(period_key)


# ---------------------------------------------------------------- monthly and month-end

def test_monthly_is_next_month_including_year_end():
    periods = dd.periods_for("monthly:20", FY)
    assert len(periods) == 12
    assert periods[0] == dd.Period("2026-04", "Apr 2026", date(2026, 5, 20), None)
    assert due("monthly:20", "2026-11") == date(2026, 12, 20)
    assert due("monthly:20", "2026-12") == date(2027, 1, 20)     # December's return is due in January
    assert due("monthly:11", "2027-03") == date(2027, 4, 11)     # March falls in the next FY's April


def test_month_end_days_are_moved_back_in_short_months():
    assert due("monthly:31", "2027-01") == date(2027, 2, 28)    # no 31 Feb
    assert due("monthly:31", "2028-01", start_year=2027) == date(2028, 2, 29)   # leap year
    assert due("monthly:31", "2026-08") == date(2026, 9, 30)    # no 31 Sep


def test_march_tds_special_case():
    code = "monthly:7;march:04-30"
    assert due(code, "2027-02") == date(2027, 3, 7)
    assert due(code, "2027-03") == date(2027, 4, 30)             # March deductions: 30 April
    assert due(code, "2026-04") == date(2026, 5, 7)


# ---------------------------------------------------------------- quarters

def test_quarter_mapping():
    periods = dd.periods_for("quarterly:13", FY)
    assert [p.key for p in periods] == ["2026-27-Q1", "2026-27-Q2", "2026-27-Q3", "2026-27-Q4"]
    assert [p.due for p in periods] == [date(2026, 7, 13), date(2026, 10, 13), date(2027, 1, 13), date(2027, 4, 13)]
    assert periods[2].label == "Q3 2026-27 (Oct–Dec)"


def test_iff_only_in_months_1_and_2_of_each_quarter():
    keys = [p.key for p in dd.periods_for("qrmp_months_1_2:13", FY)]
    assert keys == ["2026-04", "2026-05", "2026-07", "2026-08", "2026-10", "2026-11", "2027-01", "2027-02"]
    assert due("qrmp_months_1_2:13", "2026-11") == date(2026, 12, 13)


def test_gstr3b_qrmp_22nd_or_24th_by_state():
    code = "quarterly_by_state:22/24"
    assert due(code, "2026-27-Q3", gstin="27ZZZPA1234B1Z5") == date(2027, 1, 22)   # Maharashtra
    assert due(code, "2026-27-Q3", gstin="07ZZZPA1234B1Z5") == date(2027, 1, 24)   # Delhi
    unknown = dd.periods_for(code, FY, gstin=None)[0]
    assert unknown.due == date(2026, 7, 22) and "earlier date" in unknown.note    # safer, earlier date


def test_fixed_dates_fall_after_each_quarter():
    tds = "fixed:07-31,10-31,01-31,05-31"
    assert [p.due for p in dd.periods_for(tds, FY)] == [
        date(2026, 7, 31), date(2026, 10, 31), date(2027, 1, 31), date(2027, 5, 31)]
    tcs = "fixed:07-15,10-15,01-15,05-15"
    assert due(tcs, "2026-27-Q3") == date(2027, 1, 15)


def test_advance_tax_instalments_fall_inside_the_year():
    periods = dd.periods_for("instalments:06-15,09-15,12-15,03-15", FY, income_tax=True)
    assert [p.due for p in periods] == [date(2026, 6, 15), date(2026, 9, 15), date(2026, 12, 15), date(2027, 3, 15)]
    assert periods[3].label == "4th instalment, Tax year 2026-27"


# ---------------------------------------------------------------- yearly and wording

def test_after_year_dates_and_tax_year_wording():
    itr = dd.periods_for("after_fy:07-31", FY, income_tax=True)[0]
    assert (itr.key, itr.label, itr.due) == ("2026-27", "Tax year 2026-27", date(2027, 7, 31))
    old = dd.periods_for("after_fy:07-31", 2025, income_tax=True)[0]
    assert (old.label, old.due) == ("AY 2026-27", date(2026, 7, 31))        # older years say AY
    gstr9 = dd.periods_for("after_fy:12-31", FY)[0]
    assert (gstr9.label, gstr9.due) == ("FY 2026-27", date(2027, 12, 31))
    assert due("after_fy:03-31+1", "2026-27") == date(2028, 3, 31)          # revised return


def test_every_seeded_rule_works_for_several_years():
    for rule in dd.DEFAULT_RULES:
        for start_year in (2025, 2026, 2027):
            periods = dd.periods_for(rule["due_rule"], start_year, "27ZZZPA1234B1Z5")
            assert periods and all(p.due.year >= start_year for p in periods), rule["name"]


def test_unknown_rule_code_is_refused():
    with pytest.raises(ValueError):
        dd.periods_for("weekly:3", FY)


def test_plain_words():
    assert dd.describe("monthly:7;march:04-30") == "7th of next month (March: 30 Apr)"
    assert dd.describe("quarterly_by_state:22/24") == "22nd or 24th of the month after the quarter (by state)"
    assert dd.describe("after_fy:03-31+1") == "31 Mar a further year after the year ends"


# ---------------------------------------------------------------- tasks in the database

@pytest.fixture
def fixed_today(monkeypatch):
    """Pretend today is 5 December 2026."""
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 5))


def make_client(app, rule_names, name="Demo Alpha Traders", gstin=None, staff=None):
    run_sql(app, "INSERT INTO clients (name, type, gstin, assigned_user_id) VALUES (?, 'firm', ?, ?)",
            (name, gstin, staff))
    client_id = run_sql(app, "SELECT id FROM clients WHERE name = ?", (name,))[0]["id"]
    for rule_name in rule_names:
        run_sql(app, "INSERT INTO client_compliances (client_id, rule_id) "
                     "SELECT ?, id FROM compliance_rules WHERE name = ?", (client_id, rule_name))
    return client_id


def tasks(app, client_id=None):
    sql = "SELECT * FROM tasks" + (" WHERE client_id = ?" if client_id else "") + " ORDER BY original_due"
    return run_sql(app, sql, (client_id,) if client_id else ())


def test_creating_tasks_twice_adds_nothing(app):
    make_client(app, ["GSTR-3B (monthly)"])
    with app.app_context():
        db = get_db()
        assert dd.create_tasks(db, dd.plan_tasks(db, FY)) == 12
        assert dd.plan_tasks(db, FY) == []
        assert dd.create_tasks(db, dd.plan_tasks(db, FY)) == 0
        db.commit()
    first = tasks(app)[0]
    assert (first["title"], first["original_due"], first["status"]) == \
        ("GSTR-3B (monthly) – Apr 2026", "2026-05-20", "Pending")


def test_passed_deadlines_skipped_unless_asked(app):
    make_client(app, ["GSTR-3B (monthly)"])
    with app.app_context():
        db = get_db()
        from_today = dd.plan_tasks(db, FY, from_date=date(2026, 12, 5))
        assert [t["period"] for t in from_today] == ["2026-11", "2026-12", "2027-01", "2027-02", "2027-03"]
        assert len(dd.plan_tasks(db, FY, from_date=None)) == 12


def test_sync_creates_this_and_last_years_upcoming_deadlines(app, fixed_today):
    staff = add_user(app, "staff")
    cid = make_client(app, ["GSTR-9 annual return", "Advance tax"], staff=staff)
    with app.app_context():
        db = get_db()
        created, removed = dd.sync_client_tasks(db, cid)
        db.commit()
    titles = [t["title"] for t in tasks(app, cid)]
    # GSTR-9 for last year (due 31 Dec 2026) and this year; only the advance-tax instalments still ahead.
    assert titles == ["Advance tax – 3rd instalment, Tax year 2026-27", "GSTR-9 annual return – FY 2025-26",
                      "Advance tax – 4th instalment, Tax year 2026-27", "GSTR-9 annual return – FY 2026-27"]
    assert created == 4 and removed == 0
    assert all(t["assigned_to"] == staff for t in tasks(app, cid))


def test_unticking_removes_only_pending_tasks(app, fixed_today):
    cid = make_client(app, ["GSTR-3B (monthly)"])
    with app.app_context():
        db = get_db()
        dd.sync_client_tasks(db, cid)
        db.commit()
    run_sql(app, "UPDATE tasks SET status = 'In progress' WHERE period = '2026-11'")
    run_sql(app, "DELETE FROM client_compliances")                     # compliance unticked
    with app.app_context():
        db = get_db()
        _created, removed = dd.sync_client_tasks(db, cid)
        db.commit()
    assert removed == 4
    assert [t["status"] for t in tasks(app, cid)] == ["In progress"]    # started work is kept


def test_revised_date_moves_open_tasks_only(app):
    rule_id = run_sql(app, "SELECT id FROM compliance_rules WHERE name = 'GSTR-1 (monthly)'")[0]["id"]
    for name in ("Demo A", "Demo B", "Demo C"):
        make_client(app, ["GSTR-1 (monthly)"], name=name)
    with app.app_context():
        db = get_db()
        dd.create_tasks(db, dd.plan_tasks(db, FY))
        db.commit()
    run_sql(app, "UPDATE tasks SET status = 'Filed' WHERE period = '2026-11' AND client_id = "
                 "(SELECT id FROM clients WHERE name = 'Demo C')")

    with app.app_context():
        db = get_db()
        updated = dd.set_override(db, rule_id, "2026-11", "2026-12-11", "2026-12-14", "N/12/2026", None)
        db.commit()
    assert updated == 2                                                  # Demo A and B; C is already filed
    nov = {t["client_id"]: t for t in run_sql(app, "SELECT * FROM tasks WHERE period = '2026-11'")}
    assert sorted((t["status"], t["original_due"], t["revised_due"] or "") for t in nov.values()) == [
        ("Filed", "2026-12-11", ""), ("Pending", "2026-12-11", "2026-12-14"), ("Pending", "2026-12-11", "2026-12-14")]

    # A client added later gets the revised date straight away.
    make_client(app, ["GSTR-1 (monthly)"], name="Demo D")
    with app.app_context():
        db = get_db()
        dd.create_tasks(db, dd.plan_tasks(db, FY))
        db.commit()
    later = run_sql(app, "SELECT t.revised_due FROM tasks t JOIN clients c ON c.id = t.client_id "
                         "WHERE c.name = 'Demo D' AND t.period = '2026-11'")[0]
    assert later["revised_due"] == "2026-12-14"

    # Removing the extension puts open tasks back to the standard date.
    with app.app_context():
        db = get_db()
        override = db.execute("SELECT * FROM due_date_overrides").fetchone()
        assert dd.remove_override(db, override) == 3
        db.commit()
    assert {t["revised_due"] for t in run_sql(app, "SELECT revised_due FROM tasks WHERE period = '2026-11'")} == {None}


def test_reassign_moves_open_tasks(app, fixed_today):
    old, new = add_user(app, "staff"), add_user(app, "staff")
    cid = make_client(app, ["GSTR-3B (monthly)"], staff=old)
    with app.app_context():
        db = get_db()
        dd.sync_client_tasks(db, cid)
        db.execute("UPDATE tasks SET status = 'Filed' WHERE period = '2026-11'")
        moved = dd.reassign_open_tasks(db, cid, new)
        db.commit()
    assert moved == 4                    # Nov (due 20 Dec) to Mar = 5 tasks, minus the filed one
    assert {t["period"]: t["assigned_to"] for t in tasks(app, cid)}["2026-11"] == old   # filed one stays
