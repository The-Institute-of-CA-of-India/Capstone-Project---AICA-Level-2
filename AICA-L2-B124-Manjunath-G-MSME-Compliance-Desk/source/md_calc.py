"""MSME Compliance Desk - due dates, disallowance, later-year allowance, interest, dues and what-if.

You do not need to open this file. Run app.py.

How a bill is worked out
1. Is the vendor covered? Micro or small, not a trader, registered on Udyam by the bill date.
2. The clock starts on acceptance. The due date is 15 days later, or the agreed days up to 45.
3. The bill is cut into parts: one for each payment, and one for what is unpaid.
4. A part is disallowed if it was paid neither by 31 March nor by the due date. It is allowed in
   the year it is paid.
5. Interest runs on each late part from the day after the due date, at 3 times the Bank Rate,
   added to the balance every month.
Nothing here is stored. Figures are worked out afresh from the bills each time.
"""
import json
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from openpyxl import Workbook

from md_checks import _sheet, bill_list, data_date
from md_db import DeskError, fy_end, fy_label, fy_of, fy_start, guarded, now, read_date, rupees, show_date
from md_import import _share
from md_vendors import category_for, credit_terms, vendor

COUNTED, LEFT, DECIDE, OLD = "Counted", "Left out", "To decide", "Before FY 2023-24"
SWITCHES = {        # code: (title, choices with the default first, explanation)
    "TRADERS": ("Traders", ["Leave out", "Include"], "The exclusion rests on office memoranda, not on the Act."),
    "BEFORE_UDYAM": ("Bills dated before the Udyam registration", ["Leave out", "Include"], "The supplier was not registered on that date."),
    "CHEQUE": ("Date of payment by cheque", ["Date the cheque was given", "Bank clearing date"],
               "Supreme Court rulings (Ogale Glass, Raunaq Education) treat an honoured cheque as paid when given. The Tally entry date is used, or the date on the cheque if later. Keep proof of handing over."),
    "PRESUMPTIVE": ("Presumptive or cash-basis clients", ["Note only", "Calculate"], "With 'Note only' no disallowance is shown."),
    "GST_COST": ("Share of GST that is a cost (%), when input credit is Partial", ["0"], "Type the percentage of GST that could not be claimed."),
}
# A payment is taken as made through TReDS if the narration or a ledger names one of the platforms, unless marked otherwise.
TREDS_SQL = "(" + " OR ".join(f"COALESCE(v.narration,'') LIKE '%{x}%' OR EXISTS(SELECT 1 FROM lines l JOIN ledgers g ON g.id=l.ledger_id WHERE l.voucher_id=v.id AND g.name LIKE '%{x}%')"
                              for x in ("treds", "rxil", "m1xchange", "invoicemart")) + ")"
RULE_NAMES = {"BANK_RATE": "RBI Bank Rate (%)", "INTEREST_MULTIPLE": "Interest: times the Bank Rate", "LIMIT_NO_AGREEMENT_DAYS": "Days allowed without an agreement",
              "LIMIT_MAX_DAYS": "Most days an agreement can give", "MSME1_DAYS": "Days for MSME Form 1", "TAX_SECTION": "Section for the disallowance",
              "FIRST_DAY": "First day covered by the disallowance"}
TAX_DEFAULT = {"Company": 25.168}


def next_fy(fy):
    y = int(fy[:4]) + 1
    return f"{y}-{str(y + 1)[2:]}"


def _d(iso):
    return date.fromisoformat(iso)


def add_days(iso, n):
    return (_d(iso) + timedelta(days=n)).isoformat()


# ------------------------------------------------------------------ rules
class Rules:
    def __init__(self, rows, switches=None):
        self.dated = defaultdict(list)
        for r in rows:
            self.dated[r["code"]].append((r["from_date"], r["value"]))
        for v in self.dated.values():
            v.sort()
        self.switch = {k: x[1][0] for k, x in SWITCHES.items()}
        self.switch.update(switches or {})
        self.pending_as_micro = self.assumed_as_15 = False      # used only by what-if
        self._growth = lru_cache(maxsize=200_000)(self._grow)

    def copy(self, **changes):
        new = Rules([], {**self.switch, **{k: v for k, v in changes.items() if k in SWITCHES}})
        new.dated = self.dated
        new._growth = self._growth
        for k in ("pending_as_micro", "assumed_as_15"):
            setattr(new, k, changes.get(k, getattr(self, k)))
        return new

    def at(self, code, iso):
        rows = self.dated[code]
        if not rows:
            raise DeskError(f"The rule '{RULE_NAMES.get(code, code)}' is missing.")
        return rows[max(bisect_right(rows, (iso, "\uffff")) - 1, 0)][1]

    def rate(self, iso):
        """Interest rate a year, in per cent."""
        return Decimal(self.at("BANK_RATE", iso)) * Decimal(self.at("INTEREST_MULTIPLE", iso))

    def periods(self, due, end):
        """[(from, to, days, average rate, growth)] from the day after the due date to the end date.
        A full month earns rate / 12. Days left over earn rate x days / 365. Balances grow monthly."""
        out, first, n = [], _d(due) + timedelta(days=1), 0
        last = _d(end)
        changes = [f for c in ("BANK_RATE", "INTEREST_MULTIPLE") for f, _ in self.dated[c]]
        while True:
            a, b = _month(first, n), _month(first, n + 1) - timedelta(days=1)
            if a > last:
                return out
            stop, full = min(b, last), b <= last
            cuts = sorted({a} | {_d(x) for x in changes if a < _d(x) <= stop})
            days = (stop - a).days + 1
            weighted = sum(self.rate(x.isoformat()) * ((cuts[i + 1] if i + 1 < len(cuts) else stop + timedelta(days=1)) - x).days for i, x in enumerate(cuts))
            rate = weighted / days
            growth = 1 + (rate / 1200 if full else weighted / 36500)
            out.append((a.isoformat(), stop.isoformat(), days, rate, growth))
            n += 1

    def _grow(self, due, end):
        g = Decimal(1)
        if end > due:
            for p in self.periods(due, end):
                g *= p[4]
        return g

    def interest(self, amount, due, end):
        """Interest in paise from the day after the due date up to and including the end date."""
        return int((amount * (self._growth(due, end) - 1)).quantize(Decimal(1), ROUND_HALF_UP))


def _month(first, n):
    """The same day n months later, or the last day of a shorter month."""
    y, m = divmod(first.month - 1 + n, 12)
    y, m = first.year + y, m + 1
    for d in range(first.day, 27, -1):
        try:
            return date(y, m, d)
        except ValueError:
            pass
    return date(y, m, min(first.day, 28))


def load_rules(common, client, fy=None):
    """For a locked year, the rules that were in force when it was locked."""
    r = client.one("SELECT frozen FROM years WHERE fy=? AND locked=1", (fy,)) if fy else None
    if r and r["frozen"]:
        f = json.loads(r["frozen"])
        return Rules([dict(code=c, from_date=d, value=v) for c, d, v, _ in f["rules"]], f["switch"])
    sw = {}
    for r in client.q("SELECT code,value FROM client_rules ORDER BY id"):
        sw[r["code"]] = r["value"]
    return Rules(common.rules() if common else client_rules_rows(client), sw)


def save_switch(client, code, value, reason, user):
    title, choices, _ = SWITCHES[code]
    if client.any_locked():
        raise DeskError("A year is locked for this client, so its settings cannot be changed. A Reviewer can unlock the year on the Reports page.")
    if code == "GST_COST":
        try:
            ok = 0 <= float(value) <= 100
        except ValueError:
            ok = False
        if not ok:
            raise DeskError("Type a percentage from 0 to 100.")
    elif value not in choices:
        raise DeskError("Please choose one of the options.")
    if not (reason or "").strip():
        raise DeskError("Please write the reason for this choice.")
    client.con.execute("INSERT INTO client_rules(code,value,reason,user,at) VALUES(?,?,?,?,?)", (code, value, reason.strip(), user, now()))
    client.log(user, f"Setting '{title}' changed to '{value}': {reason.strip()}")
    client.con.commit()


def tax_rate(client, fy):
    """(rate, was it entered by the user)"""
    r = client.one("SELECT tax_rate FROM years WHERE fy=?", (fy,))
    if r and r["tax_rate"] is not None:
        return r["tax_rate"], True
    return TAX_DEFAULT.get(client.profile()["constitution"], 31.2), False


def save_tax_rate(client, fy, text, user):
    try:
        rate = float(str(text).replace("%", ""))
    except ValueError:
        raise DeskError("Please type the tax rate as a number, for example 25.168.")
    if not 0 <= rate <= 60:
        raise DeskError("The tax rate must be between 0 and 60.")
    client.use_year(fy)
    client.con.execute("UPDATE years SET tax_rate=? WHERE fy=?", (rate, fy))
    client.log(user, f"Tax rate for {fy} set to {rate}%")
    client.con.commit()


@guarded
def adjust_bill(client, b, expense, leave_out, reason, user):
    """Change by hand. expense = amount charged to profit and loss in paise, or None for automatic."""
    if expense is not None and not 0 <= expense <= b["gross"]:
        raise DeskError("The expense part must be between zero and the bill amount.")
    if not (reason or "").strip():
        raise DeskError("Please write the reason.")
    old = client.one("SELECT * FROM bill_adjust WHERE bill_key=?", (b["bill_key"],))
    say = lambda e, x: ("automatic" if e is None else f"expense {rupees(e)}") + (", left out" if x else "")
    if expense is None and not leave_out:
        client.con.execute("DELETE FROM bill_adjust WHERE bill_key=?", (b["bill_key"],))
    else:
        client.con.execute("INSERT OR REPLACE INTO bill_adjust VALUES(?,?,?,?,?,?)", (b["bill_key"], expense, 1 if leave_out else 0, reason.strip(), user, now()))
    client.con.execute("INSERT INTO overrides(record,field,old,new,reason,user,at) VALUES(?,?,?,?,?,?,?)",
                       (b["bill_key"], "Bill treatment", say(old["expense"], old["leave_out"]) if old else "automatic", say(expense, leave_out), reason.strip(), user, now()))
    client.log(user, f"Bill {b['bill_no']} of {b['party']} changed by hand to {say(expense, leave_out)}: {reason.strip()}")
    client.con.commit()


# ------------------------------------------------------------------ reading the bills once
class Book:
    """All bills of a client with their payments, held in memory so that what-if is quick."""

    def __init__(self, client):
        self.upto = data_date(client)
        self.profile = client.profile()
        self.note = "Presumptive taxation applies" if self.profile["presumptive"] else \
            "Books are on cash basis" if self.profile["books_basis"] == "Cash" else ""
        link = {r["ledger_name"].lower(): r["vendor_id"] for r in client.q("SELECT * FROM vendor_links")}
        self.vendors = {i: vendor(client, i) for i in set(link.values())}
        self.client = client
        inputs = {r["bill_key"]: r for r in client.q("SELECT * FROM bill_inputs")}
        hand = {r["bill_key"]: r for r in client.q("SELECT * FROM bill_adjust")}
        cheque = {r[0]: r[1] for r in client.q("SELECT voucher_id, MAX(COALESCE(instrument_date,'')) FROM lines WHERE bank_date IS NOT NULL AND (pay_mode IS NULL OR pay_mode='' OR lower(pay_mode) LIKE '%cheque%') GROUP BY voucher_id")}
        paid = defaultdict(list)
        for m in client.q("SELECT m.bill_id, m.amount, m.basis, s.kind, s.voucher_id, s.voucher_date, s.actual_date, s.date_basis, s.skey, "
                          "COALESCE(t.yes, " + TREDS_SQL + ") AS treds FROM matches m JOIN settlements s ON s.id=m.settlement_id "
                          "LEFT JOIN vouchers v ON v.id=s.voucher_id LEFT JOIN treds t ON t.skey=s.skey ORDER BY s.actual_date, s.id"):
            paid[m["bill_id"]].append(dict(amount=m["amount"], basis=m["basis"], kind=m["kind"], voucher_id=m["voucher_id"], clear=m["actual_date"], booked=m["voucher_date"], treds=m["treds"],
                                           given=min(max(m["voucher_date"], cheque[m["voucher_id"]]), m["actual_date"]) if m["voucher_id"] in cheque else m["actual_date"]))
        self.bills = []
        for r in bill_list(client):
            b = dict(r)
            b["vid"] = link.get(b["party"].lower())
            b["vendor"] = self.vendors[b["vid"]]["name"] if b["vid"] else b["party"]
            b["in"], b["hand"] = inputs.get(b["bill_key"]), hand.get(b["bill_key"])
            b["parts"] = paid[b["id"]]
            b["no_ref_opening"] = bool(b["is_opening"] and b["no_ref"])     # its age is not known
            b["year"] = fy_of(b["bill_date"] if b["is_opening"] else b["book_date"])
            self.bills.append(b)
        self.terms = {}

    def days(self, b, start, rules):
        law, cap = int(rules.at("LIMIT_NO_AGREEMENT_DAYS", start)), int(rules.at("LIMIT_MAX_DAYS", start))
        v = self.vendors.get(b["vid"])
        if not v:
            return law, f"No written agreement, {law} days", False
        k = (b["vid"], bool(v["terms_from"] and start < v["terms_from"]), law, cap)
        if k not in self.terms:
            self.terms[k] = credit_terms(self.client, v, start, law, cap, self.profile["default_days"])
        days, why, assumed = self.terms[k]
        if assumed and rules.assumed_as_15:
            return law, f"{law} days, as no agreement was seen", False
        return days, why, assumed


# ------------------------------------------------------------------ one bill
def supplier(book, b, rules):
    """Is the supplier of this bill micro or small? (True, False or None if not known, reason)"""
    v = book.vendors.get(b["vid"])
    if b["hand"] and b["hand"]["leave_out"]:
        return False, f"Left out by hand: {b['hand']['reason']}"
    if not v:
        return None, "The vendor is not in the vendor list"
    if v["status"] == "Declared non-MSME":
        return False, "Declared non-MSME"
    if v["status"] == "Pending" and not rules.pending_as_micro:
        return None, "MSME status pending"
    if v["status"] == "Verified":
        cat, _ = category_for(v, fy_of(b["bill_date"]))
        if not cat and v["category"]:
            cat = v["category"][min(v["category"])]
        if cat == "Medium":
            return False, "Medium enterprise"
        if not cat:
            return None, "Category not known"
        if v["activity"] == "Trader" and rules.switch["TRADERS"] == "Leave out":
            return False, "Trader"
        if v["udyam_date"] and b["bill_date"] < v["udyam_date"] and rules.switch["BEFORE_UDYAM"] == "Leave out":
            return False, "Bill dated before Udyam registration"
    return True, ""


def _cover(book, b, rules):
    """(class, reason, micro or small?). Decides whether the limits apply to this bill."""
    mse, why = supplier(book, b, rules)
    if not mse:
        return (DECIDE if mse is None else LEFT), why, mse
    if b["is_opening"] and b["no_ref"]:
        return DECIDE, "Opening balance without bills, so its age is not known", True
    if b["year"] < fy_of(rules.dated["FIRST_DAY"][0][1]):
        return OLD, "Expense of a year before the rule began", True
    if b["is_opening"] and not (b["hand"] and b["hand"]["expense"] is not None):
        return DECIDE, "Bill from before the Tally books begin: enter its expense part", True
    return COUNTED, "", True


def _clock(b):
    """(start date or None, explanation)"""
    i = b["in"]
    acc = i and i["accept_date"]
    start, why = (acc, "Accepted") if acc else (b["bill_date"], "Bill date used, acceptance date missing")
    if i and i["objection_date"]:
        if i["objection_date"] > add_days(start, 15):
            return start, why + ". Objection came after 15 days, so it is not counted"
        if not i["objection_removed"]:
            return None, "Written objection not yet removed, so the time has not started"
        return max(start, i["objection_removed"]), "Written objection removed"
    return start, why


def _expense(book, b, rules):
    if b["hand"] and b["hand"]["expense"] is not None:
        return b["hand"]["expense"]
    itc = book.profile["itc"]
    share = Decimal(0) if itc == "Full" else Decimal(1) if itc == "None" else Decimal(str(rules.switch["GST_COST"])) / 100
    e = b["expense"] + int((b["gst"] * share).quantize(Decimal(1), ROUND_HALF_UP))
    return min(max(e, 0), b["gross"])


def work_bill(book, b, rules, extra=None):
    """Everything about a bill that does not depend on the year chosen."""
    cls, why, mse = _cover(book, b, rules)
    start, start_why = _clock(b)
    r = dict(b=b, cls=cls, why=why, mse=mse, start=start, start_why=start_why, days=None, days_why="", assumed=False, due=None, mca_due=None, parts=[])
    if start:
        r["days"], r["days_why"], r["assumed"] = book.days(b, start, rules)
        r["due"] = add_days(start, r["days"])
        r["mca_due"] = add_days(start, int(rules.at("MSME1_DAYS", start)))
    given = rules.switch["CHEQUE"] == SWITCHES["CHEQUE"][1][0]
    parts = [dict(amount=p["amount"], on=p["given"] if given else p["clear"], kind=p["kind"], basis=p["basis"], voucher_id=p["voucher_id"], booked=p["booked"], treds=p["treds"]) for p in b["parts"]]
    left = b["gross"] - sum(p["amount"] for p in parts)
    for amount, on in (extra or []):
        parts.append(dict(amount=amount, on=on, kind="What-if payment", basis="What-if", voucher_id=None, booked=on, treds=0))
        left -= amount
    if left > 0:
        parts.append(dict(amount=left, on=None, kind="Unpaid", basis="", voucher_id=None, booked=None, treds=0))
    r["expense"] = _expense(book, b, rules)
    for p, e in zip(parts, _share(r["expense"], [p["amount"] for p in parts])):
        p["expense"] = e
    r["parts"] = parts
    ye = fy_end(b["year"])
    off = book.note and rules.switch["PRESUMPTIVE"] == "Note only"
    for p in parts:
        if r["due"] is None:
            p["result"] = "Time not started" if p["on"] is None else "Allowed"
        elif p["on"] and p["on"] <= max(ye, r["due"]):
            p["result"] = "Allowed" if p["on"] <= r["due"] or p["kind"] == "Debit note" else "Allowed, interest applies"
        elif p["on"] is None and r["due"] > ye and r["due"] >= (book.upto or ye):
            p["result"] = "Not yet due"
        else:
            p["result"] = "Disallowed" if p["expense"] else "No expense in this part"
        if p["result"] == "Disallowed" and off:
            p["result"] = "Note only"
    return r


def year_figures(r, fy, rules, asof):
    """Opening, added, allowed, closing and interest of one bill for one year, in paise."""
    out = dict(opening=0, added=0, allowed=0, closing=0, interest=0, possible=0, interest_to_date=0)
    made, first, last = r["b"]["year"], fy_start(fy), fy_end(fy)
    if made > fy:
        return out
    if r["cls"] in (COUNTED, DECIDE):
        for p in r["parts"]:
            if p["result"] != "Disallowed":
                continue
            if r["cls"] == DECIDE:
                out["possible"] += p["expense"] if made == fy else 0
                continue
            out["added" if made == fy else "opening"] += p["expense"] if made == fy or not p["on"] or p["on"] >= first else 0
            if p["on"] and first <= p["on"] <= last:
                out["allowed"] += p["expense"]
        out["closing"] = out["opening"] + out["added"] - out["allowed"]
    if r["mse"] and r["due"] and not r["b"]["no_ref_opening"]:
        for p in r["parts"]:
            if p["kind"] == "Debit note":
                continue
            end = min(p["on"], last) if p["basis"] == "What-if" else min(p["on"] or last, last, asof)
            to_end = rules.interest(p["amount"], r["due"], end)
            out["interest"] += to_end - rules.interest(p["amount"], r["due"], min(end, add_days(first, -1)))
            out["interest_to_date"] += to_end
    return out


# ------------------------------------------------------------------ a whole year
KEYS = ("opening", "added", "allowed", "closing", "interest", "possible")


def year_result(book, rules, fy, extra=None, asof=None):
    """extra = {bill id: [(amount, date)]} for what-if."""
    asof = asof or book.upto or fy_end(fy)
    rows, total = [], dict.fromkeys(KEYS, 0)
    for b in book.bills:
        r = work_bill(book, b, rules, (extra or {}).get(b["id"]))
        r.update(year_figures(r, fy, rules, asof))
        for k in KEYS:
            total[k] += r[k]
        rows.append(r)
    return dict(rows=rows, total=total, fy=fy, projected=bool(book.upto and book.upto < fy_end(fy)),
                note=book.note if book.note and rules.switch["PRESUMPTIVE"] == "Note only" else "")


def by_vendor(res):
    out = {}
    for r in res["rows"]:
        v = out.setdefault(r["b"]["vendor"], dict(vendor=r["b"]["vendor"], vid=r["b"]["vid"], bills=0, why=set(), **dict.fromkeys(KEYS, 0)))
        v["bills"] += 1
        for k in KEYS:
            v[k] += r[k]
        if r["cls"] != COUNTED:
            v["why"].add(r["why"])
    return sorted(out.values(), key=lambda v: v["vendor"].lower())


def register(book, rules, fy):
    """Year-to-year: one row for each year up to the chosen one."""
    years = sorted({b["year"] for b in book.bills if b["year"] >= fy_of(rules.dated["FIRST_DAY"][0][1])})
    if not years:
        return []
    y, out = years[0], []
    while y <= fy:
        out.append((y, year_result(book, rules, y)["total"]))
        y = next_fy(y)
    return out


def other_views(book, rules, fy):
    """How the disallowance changes if a doubtful point is decided the other way."""
    base = year_result(book, rules, fy)["total"]["added"]
    out = []
    flip = lambda code: {code: next(x for x in SWITCHES[code][1] if x != rules.switch[code])}
    for text, change in (("Vendors with an assumed agreement get only 15 days", dict(assumed_as_15=True)),
                         ("Pending vendors turn out to be micro or small", dict(pending_as_micro=True)),
                         (f"Cheques: {flip('CHEQUE')['CHEQUE'].lower()}", flip("CHEQUE")),
                         (f"Traders: {flip('TRADERS')['TRADERS'].lower()}", flip("TRADERS")),
                         (f"Bills before Udyam registration: {flip('BEFORE_UDYAM')['BEFORE_UDYAM'].lower()}", flip("BEFORE_UDYAM"))):
        x = year_result(book, rules.copy(**change), fy)["total"]["added"]
        if x != base:
            out.append((text, x, x - base))
    return out


# ------------------------------------------------------------------ dues and pay-first
def dues(book, rules, today, rate):
    """Unpaid bills as on a day, best tax saving first."""
    fy = fy_of(today)
    ye, out = fy_end(fy), []
    for b in book.bills:
        if b["gross"] <= b["paid"]:
            continue
        r = work_bill(book, b, rules)
        p = next(x for x in r["parts"] if x["on"] is None)
        late = (_d(today) - _d(r["due"])).days if r["due"] else None
        count = r["cls"] == COUNTED and r["due"] and not (book.note and rules.switch["PRESUMPTIVE"] == "Note only")
        deduct = p["expense"] if count and (r["due"] <= ye or b["year"] < fy and r["due"] < today) else 0
        out.append(dict(r=r, b=b, unpaid=p["amount"], due=r["due"], late=late, risk=deduct if b["year"] == fy else 0, earlier=deduct if b["year"] < fy else 0,
                        saved=int(deduct * rate / 100), ratio=deduct * rate / 100 / p["amount"],
                        interest=rules.interest(p["amount"], r["due"], today) if r["cls"] in (COUNTED, OLD) and r["due"] else 0))
    out.sort(key=lambda x: (x["r"]["cls"] not in (COUNTED, OLD), -round(x["ratio"], 6), x["due"] or "9999", -x["unpaid"]))
    return out


def dues_cards(rows):
    mine = [x for x in rows if x["r"]["cls"] in (COUNTED, OLD) and x["due"]]
    total = lambda f: sum(x["unpaid"] for x in mine if f(x))
    return dict(week=total(lambda x: -7 <= x["late"] <= 0), fortnight=total(lambda x: -15 <= x["late"] <= 0), overdue=total(lambda x: x["late"] > 0),
                risk=sum(x["risk"] for x in mine), earlier=sum(x["earlier"] for x in mine), interest=sum(x["interest"] for x in mine),
                decide=sum(x["unpaid"] for x in rows if x["r"]["cls"] == DECIDE))


def plan_payment(rows, amount, on, vendor=None):
    """Spreads an amount over unpaid bills in pay-first order. Returns {bill id: [(amount, date)]}."""
    out = {}
    for x in rows:
        if amount <= 0:
            break
        if x["r"]["cls"] not in (COUNTED, OLD) and not vendor or vendor and x["b"]["vendor"] != vendor:
            continue
        pay = min(amount, x["unpaid"])
        out[x["b"]["id"]] = [(pay, on)]
        amount -= pay
    return out, amount


# ------------------------------------------------------------------ explanation of one bill
def explain(r, fy, rules):
    b, say = r["b"], []
    say.append({COUNTED: "Covered: micro or small supplier.", LEFT: f"Left out: {r['why']}.", DECIDE: f"To decide: {r['why']}. Nothing is disallowed until this is settled.",
                OLD: "Listed separately: the expense is of a year before FY 2023-24, so it is not disallowed. Interest still applies."}[r["cls"]])
    if r["start"]:
        say.append(f"Time starts {show_date(r['start'])} ({r['start_why']}). {r['days_why']}. Due {show_date(r['due'])}.")
    else:
        say.append(r["start_why"] + ".")
    say.append(f"Bill {rupees(b['gross'])}, of which {rupees(r['expense'])} is an expense that can be disallowed.")
    if b["hand"]:
        say.append(f"Changed by hand by {b['hand']['user']}: {b['hand']['reason']}.")
    if r["cls"] == COUNTED:
        say.append(f"{fy_label(fy)}: disallowed {rupees(r['added'])}, allowed on payment {rupees(r['allowed'])}, carried forward {rupees(r['closing'])}, interest {rupees(r['interest'])}.")
    elif r["cls"] == DECIDE and r["possible"]:
        say.append(f"{fy_label(fy)}: {rupees(r['possible'])} would be disallowed if the vendor is micro or small.")
    elif r["cls"] == OLD:
        say.append(f"{fy_label(fy)}: interest {rupees(r['interest'])}.")
    return say


def interest_steps(r, rules, upto):
    """Month by month working for each late part: (amount, from, to, days, rate, opening, interest, closing)."""
    out = []
    if not r["mse"] or not r["due"] or r["b"]["no_ref_opening"]:
        return out
    for p in r["parts"]:
        end = min(p["on"] or upto, upto)
        if p["kind"] == "Debit note" or end <= r["due"]:
            continue
        g = Decimal(1)
        for a, z, days, rate, growth in rules.periods(r["due"], end):
            o, c = (int((p["amount"] * x).quantize(Decimal(1), ROUND_HALF_UP)) for x in (g, g * growth))
            out.append((p["amount"], a, z, days, rate, o, c - o, c))
            g *= growth
    return out


# ------------------------------------------------------------------ problems found while calculating
def calc_checks(client, rules, add):
    book = Book(client)
    missing, opening, other = [], defaultdict(list), defaultdict(list)
    for b in book.bills:
        r = work_bill(book, b, rules)
        if r["cls"] in (LEFT, OLD):
            continue
        name, i = b["vendor"], b["in"]
        if not (i and i["accept_date"]) and not b["is_opening"]:
            missing.append(b)
        if i and i["objection_date"]:
            if "after 15 days" in r["start_why"]:
                add("OBJECTION_LATE", "Medium", "Objection came too late", name, f"Bill {b['bill_no']}: the objection of {show_date(i['objection_date'])} is more than 15 days after acceptance, so the time is not extended.",
                    b["bill_key"], b["gross"], b["voucher_id"])
            elif not i["objection_removed"]:
                add("OBJECTION_OPEN", "Medium", "Objection not yet removed", name, f"Bill {b['bill_no']}: the time for payment has not started, so nothing is disallowed.", b["bill_key"], b["gross"], b["voucher_id"])
        if r["why"].startswith("Bill from before"):
            opening[name].append(b)
        if b["other"] > 100 and not b["is_opening"] and not b["hand"]:
            other[name].append(b)
    if missing:
        names = sorted({b["vendor"] for b in missing})
        add("ACCEPT_MISSING", "Medium", "Acceptance date missing", f"{len(names)} vendor(s)", f"{len(missing)} bill(s) have no acceptance date, so the time is counted from the bill date. Vendors: "
            + ", ".join(names[:10]) + (f" and {len(names) - 10} more" if len(names) > 10 else "") + ".", "x", sum(b["gross"] for b in missing))
    for name, rows in opening.items():
        add("OPENING_EXPENSE", "High", "Old bill needs its expense part", name, f"{len(rows)} bill(s) from before the Tally books begin: {', '.join(b['bill_no'] for b in rows[:6])}. "
            "The app cannot see how much was charged as expense, or what was disallowed last year.", name, sum(b["gross"] for b in rows))
    for name, rows in other.items():
        add("OTHER_PART", "Medium", "Part of a bill is not an expense", name, f"{len(rows)} bill(s), first {rows[0]['bill_no']}, have amounts posted to ledgers that are not expense, GST or fixed asset. "
            "These amounts are not disallowed.", name, sum(b["other"] for b in rows), rows[0]["voucher_id"])
    if book.profile["itc"] == "Partial" and rules.switch["GST_COST"] in ("0", "0.0") and any(b["gst"] for b in book.bills):
        add("GST_PARTIAL", "Medium", "GST share to be entered", "", "Input credit is Partial for this client. Enter the share of GST that is a cost under Rules, or no GST is disallowed.", "x")
    if book.note:
        add("NOTE_ONLY", "Low", "No disallowance worked out", "", f"{book.note}, so only a note is shown. This can be changed under Rules.", "x")


# ------------------------------------------------------------------ Excel working
def export_working(client, book, rules, fy, user, path):
    res = year_result(book, rules, fy)
    m = lambda x: x / 100
    rate, typed = tax_rate(client, fy)
    wb = Workbook()
    wb.remove(wb.active)
    put = lambda title, head, rows, widths: _sheet(wb, title, head, rows, widths, client, fy, user)
    t = res["total"]
    rows = [["Section", rules.at("TAX_SECTION", fy_start(fy))], ["Disallowed earlier, brought forward", m(t["opening"])], ["Disallowed this year", m(t["added"])],
            ["Allowed this year on payment", m(t["allowed"])], ["Carried forward", m(t["closing"])], ["Interest for the year, never deductible", m(t["interest"])],
            ["Possible, if undecided vendors are micro or small", m(t["possible"])], [f"Tax rate used (%){'' if typed else ', assumed'}", float(rate)]]
    if res["note"]:
        rows.insert(0, ["Note", res["note"] + ". No disallowance is worked out."])
    if res["projected"]:
        rows.insert(0, ["Year not complete", f"Tally data is up to {show_date(book.upto)}. Figures assume nothing more is paid by {show_date(fy_end(fy))}. Interest is up to the data date."])
    rows += [[f"If: {a}", m(b)] for a, b, _ in other_views(book, rules, fy)]
    put("Summary", ["Item", "Amount (Rs.)"], rows, [62, 60])
    put("By vendor", ["Vendor", "Bills", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward", "Interest", "Possible", "Remarks"],
        [[v["vendor"], v["bills"], *(m(v[k]) for k in KEYS), "; ".join(sorted(v["why"]))] for v in by_vendor(res)], [32, 8, 16, 16, 16, 16, 14, 14, 50])
    shown = [r for r in res["rows"] if r["b"]["year"] <= fy]
    put("By bill", ["Vendor", "Bill no.", "Bill date", "Time starts", "Basis", "Days", "Due date", "Bill", "Expense part", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward",
                    "Interest", "Treatment", "Remarks", "Matching"],
        [[r["b"]["vendor"], r["b"]["bill_no"], show_date(r["b"]["bill_date"]), show_date(r["start"]), f"{r['start_why']}. {r['days_why']}", r["days"], show_date(r["due"]), m(r["b"]["gross"]), m(r["expense"]),
          *(m(r[k]) for k in KEYS[:5]), r["cls"], r["why"], "Estimated" if r["b"]["est"] else ""] for r in shown], [30, 15, 13, 13, 36, 7, 13, 15, 15, 15, 15, 15, 15, 13, 14, 32, 12])
    put("Payments", ["Vendor", "Bill no.", "Due date", "Kind", "Date counted", "Amount", "Expense part", "Result", "Matching"],
        [[r["b"]["vendor"], r["b"]["bill_no"], show_date(r["due"]), p["kind"], show_date(p["on"]), m(p["amount"]), m(p["expense"]), p["result"] if r["cls"] == COUNTED else r["cls"], p["basis"]]
         for r in shown for p in r["parts"]], [30, 15, 13, 22, 13, 15, 15, 26, 12])
    put("Interest to date", ["Vendor", "Bill no.", "Late amount", "From", "To", "Days", "Rate % a year", "Opening", "Interest", "Closing"],
        [[r["b"]["vendor"], r["b"]["bill_no"], m(a), show_date(f), show_date(z), d, float(rt), m(o), m(i), m(c)] for r in shown
         for a, f, z, d, rt, o, i, c in interest_steps(r, rules, min(fy_end(fy), book.upto or fy_end(fy)))], [30, 15, 15, 13, 13, 7, 12, 15, 13, 15])
    put("Year to year", ["Year", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward", "Interest"], [[fy_label(y), *(m(x[k]) for k in KEYS[:5])] for y, x in register(book, rules, fy)], [20, 18, 18, 18, 18, 18])
    put("Rules used", ["Rule", "From", "Value", "Source or reason"],
        [[RULE_NAMES.get(r["code"], r["code"]), show_date(r["from_date"]), show_date(r["value"]) if r["code"] == "FIRST_DAY" else r["value"], r["note"]] for r in client_rules_rows(client)]
        + [[x[0], "", rules.switch[k], x[2]] for k, x in SWITCHES.items()]
        + [["GST, capital and expense in part payments", "", "In proportion", "Each payment is spread over the whole bill"], ["Interest method", "", "Monthly", "Full months at rate/12, days left at rate x days/365, until the bill is paid"]], [52, 13, 26, 70])
    try:
        wb.save(path)
    except PermissionError:
        raise DeskError("The file could not be saved. If it is open in Excel, close it and try again.")


def client_rules_rows(client):
    from md_db import Common
    com = Common()
    try:
        return com.rules()
    finally:
        com.con.close()


def export_dues(client, rows, today, rate, fy, user, path):
    wb = Workbook()
    wb.remove(wb.active)
    m = lambda x: x / 100
    _sheet(wb, "Pay first", ["Order", "Vendor", "Bill no.", "Bill date", "Due date", "Days late", "Unpaid (Rs.)", f"Tax saved at {rate}% (Rs.)", "Tax saved per Rs. 100 paid", "Interest to date (Rs.)", "Treatment", "Remarks"],
           [[n, x["b"]["vendor"], x["b"]["bill_no"], show_date(x["b"]["bill_date"]), show_date(x["due"]), x["late"], m(x["unpaid"]), m(x["saved"]), round(x["ratio"] * 100, 2), m(x["interest"]),
             x["r"]["cls"], x["r"]["why"] or f"As on {show_date(today)}"] for n, x in enumerate(rows, 1)], [8, 32, 16, 13, 13, 10, 16, 18, 14, 16, 16, 36], client, fy, user)
    try:
        wb.save(path)
    except PermissionError:
        raise DeskError("The file could not be saved. If it is open in Excel, close it and try again.")
