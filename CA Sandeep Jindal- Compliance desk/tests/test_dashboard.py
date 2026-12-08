"""Dashboard and calendar counts, checked against a known set of tasks.

Today is pretended to be Monday 7 December 2026, so "this week" = 7 to 13 December.

The known tasks:
  1  GST  due  1 Dec            Pending        Neha     -> overdue
  2  GST  due  5 Dec            Awaiting data  Neha     -> overdue, awaiting data
  3  GST  due 11 Dec, revised 12 Dec  In progress  Ravi -> this week, in progress, shows Original -> Revised
  4  GST  due 20 Dec            Pending        Ravi     -> open, later this month
  5  GST  due 20 Nov            Filed on 3 Dec  Neha    -> filed this month
  6  GST  due 11 Nov            Filed on 10 Nov         -> filed LAST month (not counted)
  7  TDS  due  7 Dec  x3 clients, same rule and period, Pending, Neha -> this week, shown as ONE row
  8  TDS  due  7 Dec            Closed on 7 Dec  Ravi   -> filed this month
  9  GST  due 20 Jan            Pending, not assigned   -> UPCOMING (more than 30 days away): not counted as active
"""
import re
from datetime import date

import pytest

from app import duedates as dd
from tests.conftest import add_user, run_sql


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: date(2026, 12, 7))


def module_id(app, code):
    return run_sql(app, "SELECT id FROM modules WHERE code = ?", (code,))[0]["id"]


def add_task(app, module, due, status="Pending", staff=None, revised=None, completed=None,
             client="Demo Alpha Traders", rule=None, period=None, title=None):
    run_sql(app, "INSERT OR IGNORE INTO clients (name, type) SELECT ?, 'firm' "
                 "WHERE NOT EXISTS (SELECT 1 FROM clients WHERE name = ?)", (client, client))
    client_id = run_sql(app, "SELECT id FROM clients WHERE name = ?", (client,))[0]["id"]
    run_sql(app, "INSERT INTO tasks (client_id, module_id, rule_id, period, title, original_due, revised_due, "
                 "status, assigned_to, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (client_id, module_id(app, module), rule, period, title or f"{module} task – {due}", due, revised,
             status, staff, completed))


@pytest.fixture
def known_tasks(app, login_as):
    """Log in as Admin and create the known tasks. Returns the two staff ids."""
    login_as("admin", name="Asha Admin")
    neha = add_user(app, "staff", name="Neha Test")
    ravi = add_user(app, "staff", name="Ravi Test")
    tds_rule = run_sql(app, "SELECT id FROM compliance_rules WHERE name = 'TDS/TCS payment'")[0]["id"]
    add_task(app, "gst_returns", "2026-12-01", staff=neha)
    add_task(app, "gst_returns", "2026-12-05", "Awaiting data", staff=neha)
    add_task(app, "gst_returns", "2026-12-11", "In progress", staff=ravi, revised="2026-12-12",
             title="GSTR-1 (monthly) – Nov 2026")
    add_task(app, "gst_returns", "2026-12-20", staff=ravi)
    add_task(app, "gst_returns", "2026-11-20", "Filed", staff=neha, completed="2026-12-03 10:00:00")
    add_task(app, "gst_returns", "2026-11-11", "Filed", completed="2026-11-10 10:00:00")
    for name in ("Demo Beta", "Demo Gamma", "Demo Delta"):
        add_task(app, "tds_returns", "2026-12-07", staff=neha, client=name, rule=tds_rule, period="2026-11",
                 title="TDS/TCS payment – Nov 2026")
    add_task(app, "tds_returns", "2026-12-07", "Closed", staff=ravi, completed="2026-12-07 09:00:00")
    add_task(app, "gst_returns", "2027-01-20")
    return neha, ravi


def stats(html):
    """{stat name: text} for every number marked with data-stat on the page."""
    return {name: text.strip() for name, text in
            re.findall(r'data-stat="([^"]+)"[^>]*>([^<]*)<', html)}


def number(text):
    return int(re.match(r"\d+", text).group(0))


# ---------------------------------------------------------------- the numbers

def test_box_and_strip_counts(known_tasks, client):
    s = stats(client.get("/").get_data(as_text=True))
    assert (s["box-gst_returns-open"], s["box-gst_returns-week"], s["box-gst_returns-overdue"]) == \
        ("4", "1 this week", "2 overdue")
    assert (s["box-tds_returns-open"], s["box-tds_returns-week"], s["box-tds_returns-overdue"]) == \
        ("3", "3 this week", "0 overdue")
    assert (s["strip-filed"], s["strip-progress"], s["strip-awaiting"], s["strip-overdue"]) == ("2", "1", "1", "2")
    assert s["header-week"] == "4 deadlines this week" and s["header-overdue"] == "2 overdue"


def test_workload_bars(known_tasks, client):
    neha, ravi = known_tasks
    s = stats(client.get("/").get_data(as_text=True))
    assert (s[f"workload-{neha}"], s[f"workload-{ravi}"]) == ("5 tasks", "2 tasks")
    assert "workload-none" not in s           # task 9 is the only unassigned one, and it is upcoming


def test_every_number_matches_its_task_list(known_tasks, client):
    """The key check: clicking any number must open a task list with exactly that many tasks."""
    html = client.get("/").get_data(as_text=True)
    links = re.findall(r'<a href="([^"]+)"[^>]*data-stat="([^"]+)">([^<]*)<', html)
    assert len(links) >= 15
    for href, name, text in links:
        page = client.get(href.replace("&amp;", "&")).get_data(as_text=True)
        total = int(re.search(r'data-total="(\d+)"', page).group(1))
        assert total == number(text), f"{name}: dashboard says {text}, task list shows {total}"


def test_next_seven_days_table(known_tasks, client):
    html = client.get("/").get_data(as_text=True)
    table = html.split('class="data-table next7"')[1].split("</table>")[0]
    rows = table.split("<tr>")[2:]                                  # skip the heading row
    assert len(rows) == 4                                            # 2 overdue, 1 group of 3, 1 this week
    assert "Overdue · Tue, 1 Dec 2026" in rows[0]
    assert "3 clients" in rows[2] and "TDS/TCS payment" in rows[2]
    assert "Original: 11 Dec 2026" in rows[3] and "Revised: Sat, 12 Dec 2026" in rows[3]
    assert "20 Dec" not in table                                     # beyond 7 days


def test_calendar_marks(known_tasks, client):
    html = client.get("/").get_data(as_text=True)
    marked = set(re.findall(r'data-day="([\d-]+)"', html))
    # Open deadlines in December (by effective due date); 7 Dec has the 3 open TDS tasks.
    assert marked == {"2026-12-01", "2026-12-05", "2026-12-07", "2026-12-12", "2026-12-20"}


def test_staff_dashboard_counts_only_their_tasks(known_tasks, app, client):
    neha, _ = known_tasks
    with client.session_transaction() as session:
        session["user_id"] = neha
    html = client.get("/").get_data(as_text=True)
    s = stats(html)
    assert (s["box-gst_returns-open"], s["box-gst_returns-overdue"], s["box-tds_returns-open"]) == ("2", "2 overdue", "3")
    assert s["strip-filed"] == "1"
    assert "Staff workload" not in html


def test_partner_sees_numbers_but_no_links(known_tasks, app, client):
    partner = add_user(app, "partner")
    with client.session_transaction() as session:
        session["user_id"] = partner
    html = client.get("/").get_data(as_text=True)
    assert stats(html)["box-gst_returns-open"] == "4"
    assert '<a href="/tasks' not in html


# ---------------------------------------------------------------- calendar page

def test_calendar_page_lists_deadlines(known_tasks, client):
    html = client.get("/calendar?month=2026-12").get_data(as_text=True)
    # December deadlines, open or done: tasks 1, 2, 3 (revised to 12 Dec), 4, the three TDS and the closed TDS.
    assert "8 deadlines in December 2026" in html
    assert html.count('class="cal-chip') == 7                       # 7 Dec has 4: 3 shown + "+1 more"
    assert "+1 more" in html


def test_calendar_is_always_the_current_month(known_tasks, client):
    html = client.get("/calendar?month=2027-01").get_data(as_text=True)    # other months cannot be opened
    assert "8 deadlines in December 2026" in html and "January 2027" not in html


def test_staff_calendar_shows_only_their_tasks(known_tasks, client):
    _, ravi = known_tasks
    with client.session_transaction() as session:
        session["user_id"] = ravi
    html = client.get("/calendar?month=2026-12&staff=999").get_data(as_text=True)
    assert "3 deadlines in December 2026" in html                  # tasks 3, 4 and the closed TDS
