"""Due-date rules engine (CLAUDE.md section 7).

Three parts:
1. The standard compliance LIST (DEFAULT_RULES) and one-click groups (PRESETS).
2. Pure date calculations: periods_for(rule code, financial year) -> every period and its due date.
   These do not touch the database, so they are easy to test.
3. Database work: create tasks for clients, and apply / remove revised dates (extensions).

IMPORTANT: the owner must verify every rule (and the GSTR-3B QRMP state lists below) against
current CBIC/CBDT notifications. All seeded rules start as needs_verification = 1.

The rule NAME is how the program recognises a seeded rule (presets, Excel import),
so seeded names should not be renamed.
"""
from calendar import monthrange
from collections import namedtuple
from datetime import date, datetime

ALL_TYPES = ("individual", "HUF", "firm", "LLP", "company", "trust")
NON_COMPANY = ("individual", "HUF", "firm", "LLP", "trust")

# due_rule codes:
#   monthly:D              -> day D of the next month
#   monthly:D;march:MM-DD  -> same, except the March period, which is due on MM-DD
#   quarterly:D            -> day D of the month after each quarter
#   qrmp_months_1_2:D      -> day D of the next month, for months 1 and 2 of each quarter only
#   quarterly_by_state:A/B -> day A or B of the month after each quarter, by the GSTIN state
#   fixed:MM-DD x4         -> one date per quarter, falling AFTER that quarter ends
#   instalments:MM-DD x4   -> one date per instalment, falling INSIDE the financial year
#   half_yearly:MM-DD x2   -> one date per half-year (Apr–Sep, Oct–Mar), falling AFTER that half ends
#   after_fy:MM-DD         -> that date in the year after the financial year ends
#   after_fy:MM-DD+1       -> the same, one more year later
DEFAULT_RULES = [
    # ---- GST returns ----
    {"name": "GSTR-1 (monthly)", "module": "gst_returns", "frequency": "monthly",
     "due_rule": "monthly:11", "applies_to": ALL_TYPES},
    {"name": "GSTR-1 (QRMP, quarterly)", "module": "gst_returns", "frequency": "quarterly",
     "due_rule": "quarterly:13", "applies_to": ALL_TYPES},
    {"name": "IFF (QRMP, optional)", "module": "gst_returns", "frequency": "monthly",
     "due_rule": "qrmp_months_1_2:13", "applies_to": ALL_TYPES},
    {"name": "GSTR-3B (monthly)", "module": "gst_returns", "frequency": "monthly",
     "due_rule": "monthly:20", "applies_to": ALL_TYPES},
    {"name": "GSTR-3B (QRMP)", "module": "gst_returns", "frequency": "quarterly",
     "due_rule": "quarterly_by_state:22/24", "applies_to": ALL_TYPES},
    {"name": "GSTR-9 annual return", "module": "gst_returns", "frequency": "yearly",
     "due_rule": "after_fy:12-31", "applies_to": ALL_TYPES},
    # ---- TDS / TCS ----
    {"name": "TDS/TCS payment", "module": "tds_returns", "frequency": "monthly",
     "due_rule": "monthly:7;march:04-30", "applies_to": ALL_TYPES},
    {"name": "TDS returns (24Q/26Q)", "module": "tds_returns", "frequency": "quarterly",
     "due_rule": "fixed:07-31,10-31,01-31,05-31", "applies_to": ALL_TYPES},
    {"name": "TCS return (27EQ)", "module": "tds_returns", "frequency": "quarterly",
     "due_rule": "fixed:07-15,10-15,01-15,05-15", "applies_to": ALL_TYPES},
    # ---- Advance tax ----
    {"name": "Advance tax", "module": "advance_tax", "frequency": "quarterly",
     "due_rule": "instalments:06-15,09-15,12-15,03-15", "applies_to": ALL_TYPES},
    # ---- Income tax returns ----
    {"name": "ITR-1 / ITR-2 (non-audit)", "module": "itr", "frequency": "yearly",
     "due_rule": "after_fy:07-31", "applies_to": ("individual", "HUF")},
    {"name": "ITR-3 / ITR-4 and other non-audit business cases", "module": "itr", "frequency": "yearly",
     "due_rule": "after_fy:08-31", "applies_to": NON_COMPANY},   # companies are always audit cases
    {"name": "ITR - audit cases", "module": "itr", "frequency": "yearly",
     "due_rule": "after_fy:10-31", "applies_to": ALL_TYPES},
    {"name": "ITR - transfer pricing cases", "module": "itr", "frequency": "yearly",
     "due_rule": "after_fy:11-30", "applies_to": ALL_TYPES},
    {"name": "Belated return", "module": "itr", "frequency": "yearly",
     "due_rule": "after_fy:12-31", "applies_to": ALL_TYPES},
    {"name": "Revised return", "module": "itr", "frequency": "yearly",
     "due_rule": "after_fy:03-31+1", "applies_to": ALL_TYPES},
    # ---- Tax audit ----
    {"name": "Tax audit report", "module": "tax_audits", "frequency": "yearly",
     "due_rule": "after_fy:09-30", "applies_to": ALL_TYPES},
    # ---- ROC / MCA (companies and LLPs) ----
    {"name": "AOC-4 (financial statements)", "module": "roc", "frequency": "yearly",
     "due_rule": "after_fy:10-30", "applies_to": ("company",)},
    {"name": "MGT-7 / MGT-7A (annual return)", "module": "roc", "frequency": "yearly",
     "due_rule": "after_fy:11-29", "applies_to": ("company",)},
    {"name": "ADT-1 (auditor appointment)", "module": "roc", "frequency": "yearly",
     "due_rule": "after_fy:10-14", "applies_to": ("company",)},
    {"name": "DPT-3 (return of deposits)", "module": "roc", "frequency": "yearly",
     "due_rule": "after_fy:06-30", "applies_to": ("company",)},
    {"name": "MSME-1 (half-yearly)", "module": "roc", "frequency": "half-yearly",
     "due_rule": "half_yearly:10-31,04-30", "applies_to": ("company",)},
    {"name": "DIR-3 KYC", "module": "roc", "frequency": "yearly",
     "due_rule": "after_fy:09-30", "applies_to": ("company", "LLP")},
    {"name": "LLP Form 11 (annual return)", "module": "roc", "frequency": "yearly",
     "due_rule": "after_fy:05-30", "applies_to": ("LLP",)},
    {"name": "LLP Form 8 (accounts and solvency)", "module": "roc", "frequency": "yearly",
     "due_rule": "after_fy:10-30", "applies_to": ("LLP",)},
    # ---- EPF and ESIC (employers) ----
    {"name": "EPF contribution and ECR", "module": "epf_esic", "frequency": "monthly",
     "due_rule": "monthly:15", "applies_to": ALL_TYPES},
    {"name": "ESIC contribution", "module": "epf_esic", "frequency": "monthly",
     "due_rule": "monthly:15", "applies_to": ALL_TYPES},
    # ---- FCRA (trusts, Section 8 companies receiving foreign contribution) ----
    {"name": "FCRA FC-4 annual return", "module": "fcra", "frequency": "yearly",
     "due_rule": "after_fy:12-31", "applies_to": ("trust", "company")},
    {"name": "FCRA quarterly disclosure", "module": "fcra", "frequency": "quarterly",
     "due_rule": "quarterly:15", "applies_to": ("trust", "company")},
]

# Short reminders shown with a rule on Settings -> Rules (the date may need adjusting per client).
RULE_HINTS = {
    "AOC-4 (financial statements)": "Assumes the AGM is on 30 September (30 days after). Change the due date "
                                    "on a client's task if their AGM is on another date.",
    "MGT-7 / MGT-7A (annual return)": "Assumes the AGM is on 30 September (60 days after).",
    "ADT-1 (auditor appointment)": "Assumes the AGM is on 30 September (15 days after).",
    "MSME-1 (half-yearly)": "Apr–Sep due 31 October; Oct–Mar due 30 April.",
    "FCRA quarterly disclosure": "Disclosure of foreign contribution received, within 15 days after each quarter.",
}

# The new boxes for these lists (an existing custom box with a matching name is reused instead).
# code -> (name, colour, words that identify an existing custom box)
EXTRA_MODULES = {
    "roc": ("ROC filings", "#334155", ("roc", "mca")),
    "epf_esic": ("EPF & ESIC", "#0E7490", ("epf", "esic", "pf")),
    "fcra": ("FCRA", "#A16207", ("fcra",)),
}

# One-click groups used by the client form buttons and the Excel import columns.
PRESETS = {
    "gst_monthly": {"label": "GST monthly",
                    "rules": ["GSTR-1 (monthly)", "GSTR-3B (monthly)", "GSTR-9 annual return"]},
    "gst_qrmp": {"label": "GST QRMP",
                 "rules": ["GSTR-1 (QRMP, quarterly)", "IFF (QRMP, optional)", "GSTR-3B (QRMP)",
                           "GSTR-9 annual return"]},
    "tds": {"label": "TDS deductor", "rules": ["TDS/TCS payment", "TDS returns (24Q/26Q)"]},
    "tcs": {"label": "TCS collector", "rules": ["TDS/TCS payment", "TCS return (27EQ)"]},
    "advance_tax": {"label": "Advance tax", "rules": ["Advance tax"]},
    "tax_audit": {"label": "Tax audit", "rules": ["Tax audit report", "ITR - audit cases"]},
    "itr12": {"label": "ITR-1/2", "rules": ["ITR-1 / ITR-2 (non-audit)"]},
    "itr34": {"label": "ITR-3/4 / non-audit business", "rules": ["ITR-3 / ITR-4 and other non-audit business cases"]},
    "itr_audit": {"label": "ITR audit case", "rules": ["ITR - audit cases"]},
    "itr_tp": {"label": "ITR transfer pricing", "rules": ["ITR - transfer pricing cases", "ITR - audit cases"]},
    "roc_company": {"label": "ROC company",
                    "rules": ["AOC-4 (financial statements)", "MGT-7 / MGT-7A (annual return)",
                              "ADT-1 (auditor appointment)", "DPT-3 (return of deposits)",
                              "MSME-1 (half-yearly)", "DIR-3 KYC"]},
    "roc_llp": {"label": "ROC LLP",
                "rules": ["LLP Form 11 (annual return)", "LLP Form 8 (accounts and solvency)", "DIR-3 KYC"]},
    "epf_esic": {"label": "EPF & ESIC", "rules": ["EPF contribution and ECR", "ESIC contribution"]},
    "fcra": {"label": "FCRA", "rules": ["FCRA FC-4 annual return", "FCRA quarterly disclosure"]},
}

SEEDED_NAMES = {r["name"] for r in DEFAULT_RULES}     # the standard rules; anything else was added by the firm


# ============================================================================
# 2. Date calculations (no database)
# ============================================================================

# GSTR-3B for QRMP taxpayers: due on the 22nd or the 24th of the month after the quarter,
# depending on the state (first 2 digits of the GSTIN). OWNER TO VERIFY against CBIC.
STATE_CODES_22 = {"22", "23", "24", "25", "26", "27", "29", "30", "31", "32", "33", "34", "35", "36", "37"}
STATE_CODES_24 = {f"{n:02d}" for n in range(1, 22)} | {"38"}

# Income-tax items use "Tax year" / "AY" wording; GST and TDS items use "FY" / quarters.
INCOME_TAX_MODULES = {"itr", "tax_audits", "advance_tax"}
# Tasks in these states can still change; Filed and Closed tasks are history and are never touched.
OPEN_STATUSES = ("Pending", "Awaiting data", "In progress")

MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
QUARTERS = [  # (quarter number, first month, last month, months in words)
    (1, 4, 6, "Apr–Jun"), (2, 7, 9, "Jul–Sep"), (3, 10, 12, "Oct–Dec"), (4, 1, 3, "Jan–Mar"),
]

# One period of a rule: key is stored in the database, label is shown to people.
Period = namedtuple("Period", "key label due note")


def fy_text(start_year):
    """2026 -> '2026-27'."""
    return f"{start_year}-{str(start_year + 1)[2:]}"


def fy_start(text):
    """'2026-27' -> 2026."""
    return int(text[:4])


def fy_of(day):
    """The financial year (start year) a date falls in: April to March."""
    return day.year if day.month >= 4 else day.year - 1


def income_tax_year_label(start_year):
    """From 2026-27 the Income-tax Act, 2025 says 'Tax year'; older years use the assessment year."""
    if start_year >= 2026:
        return f"Tax year {fy_text(start_year)}"
    return f"AY {fy_text(start_year + 1)}"


def safe_date(year, month, day):
    """A date, moving day 31 back to 30 (or 28/29 in February) when the month is shorter."""
    return date(year, month, min(day, monthrange(year, month)[1]))


def _month_after(year, month):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _months(start_year):
    """The 12 months of a financial year: (2026, 4) ... (2027, 3)."""
    return [(start_year if m >= 4 else start_year + 1, m) for m in (4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3)]


def _quarters(start_year):
    """(number, year the quarter ends in, last month, months in words) for Q1 to Q4."""
    return [(n, start_year if last >= 4 else start_year + 1, last, words) for n, _first, last, words in QUARTERS]


def _mm_dd(text):
    month, day = text.split("-")
    return int(month), int(day)


def qrmp_day(gstin, day_a, day_b):
    """Pick the 22nd/24th by state. Unknown state (or no GSTIN): the EARLIER date, to be safe."""
    state = (gstin or "")[:2]
    if state in STATE_CODES_24:
        return day_b, None
    if state in STATE_CODES_22:
        return day_a, None
    return day_a, f"State not known from GSTIN - using the earlier date (the {day_a}nd)."


def periods_for(due_rule, start_year, gstin=None, income_tax=False):
    """Every period of one rule in one financial year, with its standard due date.

    Example: periods_for("monthly:20", 2026)[7] -> Period("2026-11", "Nov 2026", date(2026, 12, 20), None)
    """
    kind, _, spec = due_rule.partition(":")
    fy = fy_text(start_year)

    if kind == "monthly":
        day_text, _, march = spec.partition(";march:")
        result = []
        for year, month in _months(start_year):
            if march and month == 3:
                due = safe_date(year, *_mm_dd(march))          # e.g. TDS for March: 30 April
            else:
                due = safe_date(*_month_after(year, month), int(day_text))
            result.append(Period(f"{year}-{month:02d}", f"{MONTHS[month]} {year}", due, None))
        return result

    if kind == "qrmp_months_1_2":
        # Only the 1st and 2nd month of each quarter (Apr, May, Jul, Aug, Oct, Nov, Jan, Feb).
        return [p for p in periods_for(f"monthly:{spec}", start_year)
                if int(p.key[-2:]) not in (3, 6, 9, 12)]

    if kind in ("quarterly", "quarterly_by_state", "fixed"):
        result = []
        dates = spec.split(",") if kind == "fixed" else []
        for i, (n, end_year, last_month, words) in enumerate(_quarters(start_year)):
            note = None
            if kind == "fixed":
                month, day = _mm_dd(dates[i])
                due = safe_date(end_year, month, day)
                if due <= safe_date(end_year, last_month, 31):   # must fall after the quarter ends
                    due = safe_date(end_year + 1, month, day)
            else:
                if kind == "quarterly":
                    day = int(spec)
                else:
                    day_a, day_b = (int(x) for x in spec.split("/"))
                    day, note = qrmp_day(gstin, day_a, day_b)
                due = safe_date(*_month_after(end_year, last_month), day)
            result.append(Period(f"{fy}-Q{n}", f"Q{n} {fy} ({words})", due, note))
        return result

    if kind == "instalments":
        ordinals = ["1st", "2nd", "3rd", "4th"]
        year_label = income_tax_year_label(start_year) if income_tax else f"FY {fy}"
        result = []
        for i, text in enumerate(spec.split(",")):
            month, day = _mm_dd(text)
            due = safe_date(start_year if month >= 4 else start_year + 1, month, day)
            result.append(Period(f"{fy}-I{i + 1}", f"{ordinals[i]} instalment, {year_label}", due, None))
        return result

    if kind == "half_yearly":
        # H1 = April–September (ends 30 Sep), H2 = October–March (ends 31 Mar); each date falls after its half.
        halves = [(1, start_year, 9, "Apr–Sep"), (2, start_year + 1, 3, "Oct–Mar")]
        result = []
        for (n, end_year, last_month, words), text in zip(halves, spec.split(",")):
            month, day = _mm_dd(text)
            due = safe_date(end_year, month, day)
            if due <= safe_date(end_year, last_month, 31):
                due = safe_date(end_year + 1, month, day)
            result.append(Period(f"{fy}-H{n}", f"H{n} {fy} ({words})", due, None))
        return result

    if kind == "after_fy":
        date_text, _, extra = spec.partition("+")
        month, day = _mm_dd(date_text)
        due = safe_date(start_year + 1 + int(extra or 0), month, day)
        label = income_tax_year_label(start_year) if income_tax else f"FY {fy}"
        return [Period(fy, label, due, None)]

    raise ValueError(f"Unknown due-date rule: {due_rule}")


def describe(due_rule):
    """The standard date in plain words, for the rules screen."""
    def ordinal(n):
        return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"

    def nice(text):
        month, day = _mm_dd(text)
        return f"{day} {MONTHS[month]}"

    kind, _, spec = due_rule.partition(":")
    if kind == "monthly":
        day_text, _, march = spec.partition(";march:")
        text = f"{ordinal(int(day_text))} of next month"
        return text + (f" (March: {nice(march)})" if march else "")
    if kind == "quarterly":
        return f"{ordinal(int(spec))} of the month after the quarter"
    if kind == "qrmp_months_1_2":
        return f"{ordinal(int(spec))} of next month, for months 1 and 2 of each quarter"
    if kind == "quarterly_by_state":
        a, b = spec.split("/")
        return f"{ordinal(int(a))} or {ordinal(int(b))} of the month after the quarter (by state)"
    if kind in ("fixed", "instalments"):
        return ", ".join(nice(d) for d in spec.split(","))
    if kind == "half_yearly":
        first, second = spec.split(",")
        return f"Apr–Sep: {nice(first)}; Oct–Mar: {nice(second)}"
    if kind == "after_fy":
        date_text, _, extra = spec.partition("+")
        later = " a further year" if extra else ""
        return f"{nice(date_text)}{later} after the year ends"
    return due_rule


# ============================================================================
# 3. Database work: tasks and revised dates
# ============================================================================

def today():
    """Today's date. A separate function so tests can pretend it is another day."""
    return date.today()


def _now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _client_rules(db, client_ids=None):
    """(client, rule) pairs for active clients and their ticked, active rules."""
    sql = ("SELECT c.id AS client_id, c.name AS client_name, c.gstin, c.assigned_user_id, "
           "r.id AS rule_id, r.name AS rule_name, r.due_rule, r.module_id, m.code AS module_code "
           "FROM client_compliances cc JOIN clients c ON c.id = cc.client_id "
           "JOIN compliance_rules r ON r.id = cc.rule_id JOIN modules m ON m.id = r.module_id "
           "WHERE c.active = 1 AND r.active = 1")
    params = []
    if client_ids is not None:
        if not client_ids:
            return []
        sql += f" AND c.id IN ({','.join('?' * len(client_ids))})"   # only '?' marks are added
        params = list(client_ids)
    return db.execute(sql, params).fetchall()


def plan_tasks(db, start_year, client_ids=None, from_date=None):
    """Work out which NEW tasks a financial year needs (nothing is saved here).

    from_date: skip deadlines before this date (None = include deadlines already passed).
    """
    existing = {(r["client_id"], r["rule_id"], r["period"]) for r in db.execute(
        "SELECT client_id, rule_id, period FROM tasks WHERE rule_id IS NOT NULL")}
    overrides = {(r["rule_id"], r["period"]): r["revised_date"] for r in db.execute(
        "SELECT rule_id, period, revised_date FROM due_date_overrides")}
    new = []
    for cr in _client_rules(db, client_ids):
        income_tax = cr["module_code"] in INCOME_TAX_MODULES
        for p in periods_for(cr["due_rule"], start_year, cr["gstin"], income_tax):
            if from_date and p.due < from_date:
                continue
            if (cr["client_id"], cr["rule_id"], p.key) in existing:
                continue
            revised = overrides.get((cr["rule_id"], p.key))
            if revised and revised <= p.due.isoformat():
                revised = None                       # an "extension" earlier than this date does not apply
            new.append({
                "client_id": cr["client_id"], "rule_id": cr["rule_id"], "module_id": cr["module_id"],
                "title": f"{cr['rule_name']} – {p.label}", "period": p.key,
                "original_due": p.due.isoformat(), "revised_due": revised,
                "assigned_to": cr["assigned_user_id"], "remarks": p.note, "client_name": cr["client_name"],
            })
    return new


def create_tasks(db, planned, created_by=None):
    """Save planned tasks. A task that already exists is skipped (the database refuses duplicates)."""
    created = 0
    for t in planned:
        cursor = db.execute(
            "INSERT OR IGNORE INTO tasks (client_id, rule_id, module_id, title, period, original_due, "
            "revised_due, assigned_to, created_by, status, remarks) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)",
            (t["client_id"], t["rule_id"], t["module_id"], t["title"], t["period"], t["original_due"],
             t["revised_due"], t["assigned_to"], created_by, t["remarks"]),
        )
        created += cursor.rowcount
    return created


def sync_client_tasks(db, client_id, created_by=None):
    """After a client is added or edited: remove Pending tasks for unticked compliances,
    then create tasks due from today in the previous and current financial year.
    Returns (created, removed). The caller commits."""
    removed = db.execute(
        "DELETE FROM tasks WHERE client_id = ? AND status = 'Pending' AND rule_id IS NOT NULL "
        "AND rule_id NOT IN (SELECT rule_id FROM client_compliances WHERE client_id = ?)",
        (client_id, client_id),
    ).rowcount
    now = today()
    created = 0
    for start_year in (fy_of(now) - 1, fy_of(now)):
        created += create_tasks(db, plan_tasks(db, start_year, [client_id], from_date=now), created_by)
    return created, removed


def reassign_open_tasks(db, client_id, user_id):
    """When a client's assigned staff changes, their open compliance tasks move too."""
    placeholders = ",".join("?" * len(OPEN_STATUSES))
    return db.execute(
        f"UPDATE tasks SET assigned_to = ?, updated_at = ? WHERE client_id = ? AND rule_id IS NOT NULL "
        f"AND status IN ({placeholders})",
        (user_id, _now_text(), client_id, *OPEN_STATUSES),
    ).rowcount


def set_override(db, rule_id, period, original, revised, notification_ref, user_id):
    """Save a revised date (extension) and move every OPEN task for that rule and period.
    Filed/Closed tasks keep their dates. Returns how many tasks were updated."""
    db.execute(
        "INSERT INTO due_date_overrides (rule_id, period, original_date, revised_date, notification_ref, entered_by) "
        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(rule_id, period) DO UPDATE SET "
        "revised_date = excluded.revised_date, notification_ref = excluded.notification_ref, "
        "entered_by = excluded.entered_by, entered_at = datetime('now', 'localtime')",
        (rule_id, period, original, revised, notification_ref or None, user_id),
    )
    placeholders = ",".join("?" * len(OPEN_STATUSES))
    return db.execute(
        f"UPDATE tasks SET revised_due = ?, updated_at = ? WHERE rule_id = ? AND period = ? "
        f"AND original_due < ? AND status IN ({placeholders})",
        (revised, _now_text(), rule_id, period, revised, *OPEN_STATUSES),
    ).rowcount


def remove_override(db, override):
    """Delete an extension; open tasks go back to their standard date. Returns tasks updated."""
    placeholders = ",".join("?" * len(OPEN_STATUSES))
    updated = db.execute(
        f"UPDATE tasks SET revised_due = NULL, updated_at = ? WHERE rule_id = ? AND period = ? "
        f"AND status IN ({placeholders})",
        (_now_text(), override["rule_id"], override["period"], *OPEN_STATUSES),
    ).rowcount
    db.execute("DELETE FROM due_date_overrides WHERE id = ?", (override["id"],))
    return updated
