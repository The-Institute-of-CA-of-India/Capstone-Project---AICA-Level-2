"""MSME Compliance Desk - what each report contains.

You do not need to open this file. Run app.py.

Every report is built from the same bills and payments (class Pack), so the tax audit, MSME-1, the section 22
note and the ageing cannot drift apart. The 'agreement' report compares them and explains every difference.
md_output.py turns a report into Excel, PDF or Word.
"""
from collections import defaultdict

import md_calc as calc
import md_db as db
import md_lock as lock
from md_calc import COUNTED, DECIDE, LEFT, OLD, SWITCHES, add_days
from md_checks import balances, exceptions
from md_db import DeskError, fy_end, fy_label, fy_start, pan_ok, rupees, show_date
from md_import import Chart
from md_vendors import category_for, vendor_rows


class M(int):
    """An amount in paise. Shown as rupees in every output."""


class Section:
    def __init__(self, name, head=(), rows=(), widths=(), text=(), refs=None, total=False):
        self.name, self.head, self.rows, self.widths, self.text = name, list(head), [list(r) for r in rows], list(widths), list(text)
        self.refs = refs        # what a double-click opens: a bill or a voucher number
        if total and self.rows:
            self.rows.append(["Total"] + [M(sum(r[i] or 0 for r in self.rows)) if any(isinstance(r[i], M) for r in self.rows) else "" for i in range(1, len(self.head))])
            if self.refs:
                self.refs = list(self.refs) + [None]


class Report:
    def __init__(self, title, sections, intro=()):
        self.title, self.sections, self.intro = title, [s for s in sections if s], list(intro)


# ------------------------------------------------------------------ everything a year needs, worked out once
class Pack:
    def __init__(self, client, common, fy, user, rules=None):
        self.client, self.common, self.fy, self.user = client, common, fy, user
        self.rules, self.book = rules or calc.load_rules(common, client, fy), calc.Book(client)
        if not self.book.upto:
            raise DeskError("Add the Tally files first.")
        if self.book.upto < fy_start(fy):
            raise DeskError(f"There is no Tally data for {fy_label(fy)}. Data is up to {show_date(self.book.upto)}. Choose another year at the top right.")
        opening = self.book.profile["opening_date"]
        if opening and fy_end(fy) < opening:
            raise DeskError(f"The Tally books of this client begin on {show_date(opening)}, so there is nothing for {fy_label(fy)}. Choose another year at the top right.")
        self.end, self.first = fy_end(fy), fy_start(fy)
        self.asof = min(self.end, self.book.upto)
        self.res = calc.year_result(self.book, self.rules, fy)
        self.total, self.rows = self.res["total"], self.res["rows"]
        self.year, self.inputs, self.profile = lock.year(client, fy), lock.inputs(client, fy), self.book.profile
        self.company = self.profile["constitution"] == "Company"
        self.rate, self.rate_typed = calc.tax_rate(client, fy)
        self.new_act = int(fy[:4]) >= 2026
        self.section = self.rules.at("TAX_SECTION", self.first)
        self.vouchers = {r["id"]: r["number"] or "" for r in client.q("SELECT id,number FROM vouchers")}
        self.reasons = {(r["half"], r["vendor_id"]): r["reason"] for r in client.q("SELECT * FROM delay_reasons")}
        self._half = {}

    def cautions(self, tax=True):
        out = []
        if tax and self.res["note"]:
            out.append(f"{self.res['note']}. Only this note is given, and no disallowance is worked out.")
        if self.res["projected"]:
            out.append(f"PROVISIONAL. Tally data is up to {show_date(self.book.upto)}. Figures assume nothing more is paid by {show_date(self.end)}, and interest is up to the data date.")
        if tax and self.total["possible"]:
            out.append(f"Rs. {rupees(self.total['possible'])} more may be disallowed, for bills still to be decided. See the exceptions report.")
        return out

    def vno(self, vid):
        return self.vouchers.get(vid, "")

    def paid_interest(self, upto_fy):
        return sum(int(r[0]) for r in self.client.q("SELECT value FROM year_inputs WHERE key='interest_paid' AND fy<=?", (upto_fy,)))

    def half(self, n):
        """MSME-1 figures for a half-year, n = 1 or 2."""
        if n not in self._half:
            self._half[n] = msme1(self, n)
        return self._half[n]


def unpaid_at(r, day, key="on"):
    """Unpaid on a day. key 'booked' follows the Tally entry date, 'on' the date that counts as payment."""
    b = r["b"]
    if b["book_date"] > day:
        return 0
    return b["gross"] - sum(p["amount"] for p in r["parts"] if p[key] and p[key] <= day)


def whole(paise):
    """Whole rupees, as the income-tax forms take them."""
    return (int(paise) + 50) // 100 if paise >= 0 else -((-int(paise) + 50) // 100)


def _bill_cols(p, r):
    b = r["b"]
    return [b["vendor"], b["bill_no"], p.vno(b["voucher_id"]), show_date(b["bill_date"])]


BILL_HEAD, BILL_W = ["Vendor", "Bill no.", "Tally voucher", "Bill date"], [26, 13, 11, 12]


# ------------------------------------------------------------------ 1. tax audit
def clause22(p):
    """Splits every covered bill of the year, so that the parts add up to the total exactly."""
    names = ("(a) Paid within the time in section 15", "(b) Not paid in time and disallowed", "Paid late, but by 31 March, so not disallowed",
             "GST credit, capital or other part that is not an expense", "Not yet due, decided by later payment", "Time not started, written objection open", "Note only, no disallowance worked out")
    where = {"Allowed": 0, "Allowed, interest applies": 2, "No expense in this part": 3, "Not yet due": 4, "Time not started": 5, "Note only": 6}
    sums, whole_bills = [0] * len(names), 0
    for r in p.rows:
        if r["b"]["year"] != p.fy or r["cls"] != COUNTED:
            continue
        for x in r["parts"]:
            if x["kind"] == "Debit note" and x["result"] != "Disallowed":
                continue
            whole_bills += x["amount"]
            if x["result"] == "Disallowed":
                sums[1] += x["expense"]
                sums[3] += x["amount"] - x["expense"]
            else:
                sums[where[x["result"]]] += x["amount"]
    return whole_bills, list(zip(names, sums))


def tax_audit(p):
    t, gross, parts = p.total, *clause22(p)
    booked = p.inputs["interest_booked"]
    yes = lambda a: "Yes" if a else "No"
    debit = "not entered" if booked is None else f"Rs. {rupees(booked)}"
    if p.new_act:
        form = "Form 26, clause 33"
        rows = [["33(a)", "Interest not allowable under section 23 of the MSMED Act, debited to profit and loss", "To enter" if booked is None else yes(booked), M(booked or 0), whole(booked or 0),
                 f"From Year details. The app works out interest of Rs. {rupees(t['interest'])} for the year."],
                ["33(b)", "Amount debited to profit and loss, disallowable under section 37(2)(g)", yes(t["added"]), M(t["added"]), whole(t["added"]), "Unpaid beyond the section 15 time and unpaid on 31 March, expense part only"],
                ["33(c)", "Disallowed in an earlier year and allowable this year, as paid", yes(t["allowed"]), M(t["allowed"]), whole(t["allowed"]), "Includes amounts disallowed under section 43B(h) of the 1961 Act and paid this year"]]
        head = ["Clause", "Particulars", "Yes or No", "Amount (Rs.)", "Whole rupees", "Basis"]
        widths = [9, 50, 10, 16, 13, 46]
    else:
        form = "Form 3CD, clauses 22 and 26"
        rows = [["22(i)", "Interest inadmissible under section 23 of the MSMED Act", M(t["interest"]), whole(t["interest"]), f"Worked out for the year, whether or not booked. Debited to profit and loss: {debit}."],
                ["22(ii)", "Total required to be paid to micro and small enterprises (section 15)", M(gross), whole(gross), "All bills of the year from covered suppliers, with GST, less debit notes. Please confirm this basis."],
                ["22(iii)(a)", "Of (ii), paid within the time in section 15", M(parts[0][1]), whole(parts[0][1]), "Payment date on or before the due date"],
                ["22(iii)(b)", "Of (ii), not paid in time and inadmissible", M(t["added"]), whole(t["added"]), "Expense part only, unpaid on 31 March"],
                ["26(i)(A)(a)", "Section 43B(h): brought forward and paid this year", M(t["allowed"]), whole(t["allowed"]), "CSV file for the utility: see Clause 26 files"],
                ["26(i)(A)(b)", "Section 43B(h): brought forward and still unpaid", M(t["opening"] - t["allowed"]), whole(t["opening"] - t["allowed"]), "CSV file for the utility: see Clause 26 files"],
                ["26(i)(B)", "Section 43B(h): of this year", M(t["added"]), whole(t["added"]), "The Department's utility offers 43B(h) only under (A). So this amount is reported in clause 22(iii)(b). Please confirm."]]
        head, widths = ["Clause", "Particulars", "Amount (Rs.)", "Whole rupees", "Basis"], [12, 52, 17, 14, 52]
    late = [(r, x) for r in p.rows if r["cls"] == COUNTED and r["b"]["year"] == p.fy for x in r["parts"] if x["result"] in ("Disallowed", "Allowed, interest applies")]
    own = [r for r in p.rows if r["added"] or r["opening"] or r["allowed"]]
    return Report("Tax audit working and draft observations", [
        Section(form, head, rows, widths, p.cautions()),
        Section("Total and its parts", ["Part of the covered bills of the year", "Amount (Rs.)"], [[n, M(a)] for n, a in parts if a or n[0] == "("] + [["Total, as in 22(ii)" if not p.new_act else "Total of covered bills", M(sum(a for _, a in parts))]],
                [70, 20], ["Why the amounts paid in time and disallowed do not add up to the total."]),
        Section("Draft observations", ["No.", "Draft observation"], [[i, x] for i, x in enumerate(observations(p), 1)], [6, 140], ["Draft for the tax auditor. Please read and change before use."]),
        Section("By vendor", ["Vendor", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward", "Interest"],
                [[v["vendor"], *(M(v[k]) for k in calc.KEYS[:5])] for v in calc.by_vendor(p.res) if any(v[k] for k in calc.KEYS[:5])], [36, 17, 17, 19, 17, 15], total=True),
        Section("By bill", BILL_HEAD + ["Due date", "Bill (Rs.)", "Expense part", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward"],
                [_bill_cols(p, r) + [show_date(r["due"]), M(r["b"]["gross"]), M(r["expense"]), *(M(r[k]) for k in calc.KEYS[:4])] for r in own], BILL_W + [12, 15, 15, 15, 15, 15, 15], refs=own, total=True),
        Section("Late payments", BILL_HEAD + ["Due date", "Paid on", "Tally voucher of payment", "Amount (Rs.)", "Expense part", "Result"],
                [_bill_cols(p, r) + [show_date(r["due"]), show_date(x["on"]) or "Unpaid", p.vno(x["voucher_id"]), M(x["amount"]), M(x["expense"]), x["result"]] for r, x in late], BILL_W + [12, 12, 13, 15, 15, 24], refs=[r for r, _ in late])])


def observations(p):
    t, out = p.total, []
    say = lambda s: out.append(s)
    law = p.section + (" of the Income-tax Act, 2025" if p.new_act else " of the Income-tax Act, 1961")
    if p.res["note"]:
        say(f"{p.res['note']}. The disallowance under section {law} has not been worked out.")
    elif t["added"]:
        n = sum(1 for v in calc.by_vendor(p.res) if v["added"])
        say(f"Rs. {rupees(t['added'])} payable to {n} micro or small supplier(s) was not paid within the time in section 15 of the MSMED Act, 2006 and was unpaid on {show_date(p.end)}. It is not allowable for the year under section {law}.")
    else:
        say(f"On the records produced, no amount is disallowable for the year under section {law}.")
    if t["allowed"]:
        say(f"Rs. {rupees(t['allowed'])} disallowed in earlier years was paid during the year and is allowable this year.")
    if t["interest"]:
        b = p.inputs["interest_booked"]
        say(f"Interest under section 16 of the MSMED Act works out to Rs. {rupees(t['interest'])} for the year. " + ("The amount debited in the books has not been entered." if b is None else "It has not been provided in the books." if not b else f"The books carry Rs. {rupees(b)}.")
            + " It is not deductible, as section 23 of that Act provides.")
    pending = {r["b"]["vendor"] for r in p.rows if r["mse"] is None and r["b"]["year"] <= p.fy and r["cls"] == DECIDE}
    if pending:
        say(f"The MSME status of {len(pending)} supplier(s) could not be confirmed: {', '.join(sorted(pending)[:12])}{' and others' if len(pending) > 12 else ''}. No disallowance is reported for them." + (f" Up to Rs. {rupees(t['possible'])} could be disallowed." if t["possible"] else ""))
    noacc = [r for r in p.rows if r["cls"] == COUNTED and r["b"]["year"] == p.fy and not (r["b"]["in"] and r["b"]["in"]["accept_date"])]
    if noacc:
        say(f"The date of acceptance was not available for {len(noacc)} bill(s). The bill date has been used instead.")
    assumed = {r["b"]["vendor"] for r in p.rows if r["assumed"] and r["cls"] == COUNTED and r["b"]["year"] <= p.fy}
    if assumed:
        alt = calc.year_result(p.book, p.rules.copy(assumed_as_15=True), p.fy)["total"]["added"]
        say(f"Written agreements were not seen for {len(assumed)} supplier(s), and the management has stated that they exist. At 15 days the disallowance would be Rs. {rupees(alt)}.")
    est = sum(1 for r in p.rows if r["cls"] == COUNTED and r["b"]["est"] and r["b"]["year"] <= p.fy)
    if est:
        say(f"Payments could not be linked to {est} bill(s) from the records. They were set against the oldest bills first.")
    out_ = {r["why"] for r in p.rows if r["cls"] == LEFT and r["b"]["year"] == p.fy}
    if "Trader" in out_:
        x = calc.year_result(p.book, p.rules.copy(TRADERS="Include"), p.fy)["total"]["added"] - t["added"]
        say(f"Suppliers registered as traders have been left out, on the basis of the office memoranda of the Ministry of MSME. If they are covered, Rs. {rupees(x)} more would be disallowed.")
    say("The MSME status of suppliers is taken from the certificates and declarations produced by the assessee.")
    return out


# ------------------------------------------------------------------ 2. register
def register(p):
    own = [r for r in p.rows if r["added"] or r["opening"] or r["allowed"]]
    paid = [(r, x) for r in own for x in r["parts"] if x["result"] == "Disallowed" and x["on"] and p.first <= x["on"] <= p.end]
    return Report("Disallowance and later-year allowance", [
        Section("Year to year", ["Year", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward"],
                [[fy_label(y), *(M(x[k]) for k in calc.KEYS[:4])] for y, x in calc.register(p.book, p.rules, p.fy)], [22, 20, 20, 20, 20], p.cautions()),
        Section("By vendor", ["Vendor", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward"],
                [[v["vendor"], *(M(v[k]) for k in calc.KEYS[:4])] for v in calc.by_vendor(p.res) if any(v[k] for k in calc.KEYS[:4])], [38, 18, 18, 18, 18], total=True),
        Section("By bill", BILL_HEAD + ["Year of bill", "Due date", "Brought forward", "Disallowed", "Allowed on payment", "Carried forward"],
                [_bill_cols(p, r) + [fy_label(r["b"]["year"]), show_date(r["due"]), *(M(r[k]) for k in calc.KEYS[:4])] for r in own], BILL_W + [16, 12, 16, 16, 16, 16], refs=own, total=True),
        Section("Allowed on payment", BILL_HEAD + ["Paid on", "Tally voucher of payment", "Paid (Rs.)", "Allowed (Rs.)"],
                [_bill_cols(p, r) + [show_date(x["on"]), p.vno(x["voucher_id"]), M(x["amount"]), M(x["expense"])] for r, x in paid], BILL_W + [13, 15, 17, 17], ["Payments of this year against amounts disallowed earlier."],
                refs=[r for r, _ in paid], total=True)])


# ------------------------------------------------------------------ 3. tax effect
def tax_effect(p):
    t, rate = p.total, p.rate
    tax = lambda x: M(round(x * rate / 100))
    booked = p.inputs["interest_booked"] or 0
    base = t["added"] - t["allowed"] + booked
    extra = tax(base)
    rows = [["Disallowed this year", M(t["added"]), tax(t["added"])], ["Less: allowed this year on payment", M(-t["allowed"]), tax(-t["allowed"])],
            ["Interest debited to profit and loss, never deductible", M(booked), tax(booked)], ["Change in taxable income and tax", M(base), extra]]
    secs = [Section("Estimated tax effect", ["Item", "Income (Rs.)", "Tax (Rs.)"], rows, [64, 22, 22],
                    p.cautions() + [f"Tax rate {rate:g}%, {'as entered' if p.rate_typed else 'ASSUMED. Enter the right rate on the Tax result page'}. Losses, other adjustments and MAT are not considered."])]
    if extra > 0:
        sched = [("15 March", 100)] if p.profile["presumptive"] else [("15 June", 15), ("15 September", 45), ("15 December", 75), ("15 March", 100)]
        y = int(p.fy[:4])
        secs.append(Section("Advance tax effect", ["Due date", "Total to be paid by then (%)", "Extra advance tax by then (Rs.)"],
                            [[f"{d} {y + (d == '15 March')}", n, M(round(extra * n / 100))] for d, n in sched], [30, 26, 30],
                            ["The extra advance tax if the change in income were known from the start of the year. Interest for shortfall is not worked out here."]))
    else:
        secs.append(Section("Advance tax effect", text=["There is no extra tax this year, so there is no extra advance tax."]))
    if p.company:
        o, c = tax(t["opening"]), tax(t["closing"])
        move = M(c - o)
        secs.append(Section("Deferred tax", ["Item", "Timing difference (Rs.)", "Deferred tax asset (Rs.)"],
                            [["Brought forward", M(t["opening"]), o], ["Carried forward", M(t["closing"]), c], ["Change for the year", M(t["closing"] - t["opening"]), move]], [50, 26, 26],
                            ["A disallowance that is allowed on payment is a timing difference. Interest is a permanent difference, so no deferred tax arises on it.",
                             "Recognise the asset only if the test of certainty in AS 22 or Ind AS 12 is met."]))
        if move:
            a, b = ("Deferred tax asset", "Deferred tax (profit and loss)") if move > 0 else ("Deferred tax (profit and loss)", "Deferred tax asset")
            secs.append(Section("Deferred tax entry", ["Account", "Debit (Rs.)", "Credit (Rs.)"], [[a, M(abs(move)), ""], ["    To " + b, "", M(abs(move))]], [60, 20, 20], ["Proposed entry, for approval."]))
    return Report("Estimated tax, advance tax" + (" and deferred tax" if p.company else ""), secs)


# ------------------------------------------------------------------ 4. interest
def interest(p):
    own = [r for r in p.rows if r["interest"] or r["interest_to_date"]]
    by = defaultdict(lambda: [0, 0])
    for r in own:
        by[r["b"]["vendor"]][0] += r["interest"]
        by[r["b"]["vendor"]][1] += r["interest_to_date"]
    steps = [(r, s) for r in own for s in calc.interest_steps(r, p.rules, p.asof)]
    booked = p.inputs["interest_booked"]
    due = p.total["interest"] - (booked or 0)
    year = [(v, a) for v, (a, _) in sorted(by.items()) if a]
    if due > 0:
        entry = [["Interest on delayed payments to MSMEs", M(due), ""]]
        entry += [[f"    To Interest payable: {v}", "", M(a)] for v, a in year] if not booked else [["    To Interest payable to MSMEs", "", M(due)]]
    else:
        entry = []
    say = "Interest already debited has not been entered under Year details, so the entry is for the whole amount." if booked is None else f"Already debited in the books: Rs. {rupees(booked)}."
    return Report("Interest working and proposed journal entry", [
        Section("By vendor", ["Vendor", "For the year (Rs.)", "From the start to date (Rs.)"], [[v, M(a), M(c)] for v, (a, c) in sorted(by.items())], [46, 24, 26],
                p.cautions(False) + [f"Section 16 of the MSMED Act: compound interest with monthly rests at 3 times the Bank Rate, from the day after the due date. Worked up to {show_date(p.asof)}. Not deductible (section 23)."], total=True),
        Section("Journal entry", ["Account", "Debit (Rs.)", "Credit (Rs.)"], entry, [70, 20, 20],
                [say, f"Proposed entry dated {show_date(p.end)}, for approval. Being interest under section 16 of the MSMED Act for {fy_label(p.fy)}. Check whether tax is to be deducted at source."] if entry else [say, "No entry is needed."]),
        Section("By bill", BILL_HEAD + ["Due date", "Bill (Rs.)", "For the year (Rs.)", "To date (Rs.)"],
                [_bill_cols(p, r) + [show_date(r["due"]), M(r["b"]["gross"]), M(r["interest"]), M(r["interest_to_date"])] for r in own], BILL_W + [12, 16, 17, 17], refs=own, total=True),
        Section("Month by month", ["Vendor", "Bill no.", "Late amount", "From", "To", "Days", "Rate % a year", "Opening", "Interest", "Closing"],
                [[r["b"]["vendor"], r["b"]["bill_no"], M(a), show_date(f), show_date(z), d, f"{float(rt):.2f}", M(o), M(i), M(c)] for r, (a, f, z, d, rt, o, i, c) in steps],
                [26, 13, 15, 12, 12, 7, 11, 15, 13, 15], ["A full month earns rate / 12. Days left over earn rate x days / 365."], refs=[r for r, _ in steps])])


# ------------------------------------------------------------------ 5. section 22 note
def _s22(p):
    """The five items for the pack's year, in paise."""
    i1 = i2 = pay = delay = cum = before = 0
    last = add_days(p.first, -1)
    for r in p.rows:
        if not r["mse"]:
            continue
        i1 += unpaid_at(r, p.asof)
        cum += r["interest_to_date"]
        before += r["interest_to_date"] - r["interest"]
        if not r["due"] or r["b"]["no_ref_opening"]:
            continue
        for x in r["parts"]:
            if x["kind"] == "Debit note":
                continue
            if x["on"] and x["on"] <= p.end:
                if x["on"] >= p.first and x["on"] > r["due"]:
                    pay += x["amount"]
                    delay += p.rules.interest(x["amount"], r["due"], x["on"])
            elif r["b"]["book_date"] <= p.end:
                i2 += p.rules.interest(x["amount"], r["due"], p.asof)
    paid = p.paid_interest(p.fy)
    return dict(principal=i1, interest=i2, paid16=p.inputs["interest_paid"], late=pay, delay=delay, accrued=max(cum - paid, 0), further=max(before - paid, 0), cum=cum, before=before, paid=paid)


def section22(p):
    now_, old = _s22(p), None
    prev = f"{int(p.fy[:4]) - 1}-{p.fy[2:4]}"
    if p.profile["opening_date"] and p.profile["opening_date"] <= fy_start(prev):
        old = _s22(Pack(p.client, p.common, prev, p.user))
    lines = [("(i)", "Principal amount remaining unpaid to suppliers at the end of the year", "principal"), ("", "Interest due on it, remaining unpaid at the end of the year", "interest"),
             ("(ii)", "Interest paid under section 16 of the Act during the year", "paid16"), ("", "Payments made to suppliers beyond the appointed day during the year", "late"),
             ("(iii)", "Interest due and payable for the delay on payments made beyond the appointed day during the year, without adding the interest specified under the Act", "delay"),
             ("(iv)", "Interest accrued and remaining unpaid at the end of the year", "accrued"),
             ("(v)", "Further interest remaining due and payable even in the succeeding years, until the interest is actually paid, for the purpose of disallowance under section 23", "further")]
    show = lambda d, k: "To fill" if d is None else M(d[k] or 0)
    text = p.cautions(False)
    if p.inputs["interest_paid"] is None:
        text.append("Interest actually paid in the year has not been entered under Year details, so it is taken as nil.")
    if old is None:
        text.append("The previous year is not in the Tally data. Please fill that column from last year's signed accounts.")
    own = [r for r in p.rows if r["mse"] and unpaid_at(r, p.asof)]
    return Report("Dues to micro and small enterprises: disclosure under section 22 of the MSMED Act, 2006", [
        Section("Note for the accounts", ["", "Particulars", f"{show_date(p.asof)} (Rs.)", f"{show_date(fy_end(prev))} (Rs.)"], [[n, s, show(now_, k), show(old, k)] for n, s, k in lines], [6, 86, 20, 20], text),
        Section("Basis", text=["Dues to micro and small enterprises have been identified from the information available with the entity, based on Udyam certificates and declarations received from suppliers."
                               + (" Suppliers registered as traders are not included." if p.rules.switch["TRADERS"] == "Leave out" else ""),
                               "Item (v) is the part of item (iv) that relates to earlier years. Interest is worked out with monthly rests at three times the Bank Rate notified by the Reserve Bank of India."]),
        Section("Unpaid bills in item (i)", BILL_HEAD + ["Due date", "Unpaid (Rs.)"], [_bill_cols(p, r) + [show_date(r["due"]), M(unpaid_at(r, p.asof))] for r in own], [38, 16, 16, 14, 14, 20], refs=own, total=True)])


# ------------------------------------------------------------------ 6. ageing
BUCKETS = ["Not due", "Less than 1 year", "1 to 2 years", "2 to 3 years", "More than 3 years"]


def _bucket(due, day):
    if not due or due >= day:
        return 0
    return next((i for i in (1, 2, 3) if day <= f"{int(due[:4]) + i}{due[4:]}"), 4)


def ageing_rows(p, day):
    out = []
    for r in p.rows:
        x = unpaid_at(r, day, "booked")
        if not x:
            continue
        b = r["b"]
        due = r["due"] if r["mse"] else add_days(b["bill_date"], b["tally_credit_days"] or 0) if b["bill_date"] else None
        disputed = bool(b["in"] and b["in"]["disputed"])
        kind = ("Disputed dues: " if disputed else "") + ("MSME" if r["mse"] else "Others")
        out.append((r, kind, due, _bucket(due, day), x))
    return out


def advances(p, day):
    """Paid to vendors but not set against a bill by that day, vendor by vendor."""
    used = defaultdict(int)
    for r in p.rows:
        if r["b"]["book_date"] <= day:
            used[r["b"]["ledger_id"]] += sum(x["amount"] for x in r["parts"] if x["booked"] and x["booked"] <= day)
    out = {}
    for s in p.client.q("SELECT s.ledger_id, g.name, SUM(s.amount) AS a FROM settlements s JOIN ledgers g ON g.id=s.ledger_id WHERE s.voucher_date<=? GROUP BY s.ledger_id", (day,)):
        if s["a"] != used[s["ledger_id"]]:
            out[s["name"]] = s["a"] - used[s["ledger_id"]]
    return out


def tally_total(p, day):
    chart, bal = Chart(p.client), balances(p.client, day)
    return sum(bal[i] for i, k in chart.kind.items() if k == "creditor")


def ageing(p):
    rows, adv = ageing_rows(p, p.asof), advances(p, p.asof)
    table = {k: [0] * 5 for k in ("MSME", "Others", "Disputed dues: MSME", "Disputed dues: Others")}
    vend = defaultdict(lambda: [0] * 5)
    for r, kind, _, n, x in rows:
        table[kind][n] += x
        vend[(r["b"]["vendor"], kind)][n] += x
    line = lambda name, v: [name, *(M(x) for x in v), M(sum(v))]
    tot = [sum(v[i] for v in table.values()) for i in range(5)]
    um, uo = p.inputs["unbilled_msme"], p.inputs["unbilled_other"]
    total, net, tally = sum(tot), sum(adv.values()), tally_total(p, p.asof)
    pend = {r["b"]["vendor"] for r, k, *_ in rows if r["mse"] is None}
    text = p.cautions(False) + ["Age is counted from the due date. For other suppliers the Tally credit days are used, or the bill date if there are none."]
    if um is None or uo is None:
        text.append("Unbilled dues have not been entered under Year details.")
    if pend:
        text.append(f"Shown under Others because the MSME status is pending or not known: {', '.join(sorted(pend)[:10])}{' and others' if len(pend) > 10 else ''}.")
    w = [32, 16, 16, 16, 16, 18, 18]
    return Report("Trade payables ageing, Schedule III", [
        Section("Schedule III", ["Particulars", *BUCKETS, "Total"], [line(k, v) for k, v in table.items()] + [line("Total", tot), ["Unbilled dues: MSME", "", "", "", "", "", M(um or 0)], ["Unbilled dues: Others", "", "", "", "", "", M(uo or 0)],
                 ["Trade payables with unbilled dues", "", "", "", "", "", M(total + (um or 0) + (uo or 0))]], w, [f"Amounts in rupees, from the due date of payment, as on {show_date(p.asof)}."] + text),
        Section("Agreement with Tally", ["Item", "Amount (Rs.)"], [["Total of unpaid bills above", M(total)], ["Less: advances and debit balances, shown as assets", M(-net)], ["Net", M(total - net)],
                 ["Vendor ledgers in Tally, net", M(tally)], ["Difference", M(total - net - tally)]], [66, 22]),
        Section("By vendor", ["Vendor", "Class", *BUCKETS, "Total"], [[v, k, *(M(x) for x in a), M(sum(a))] for (v, k), a in sorted(vend.items())], [30, 22, 15, 15, 15, 15, 16, 16], total=True),
        Section("By bill", BILL_HEAD + ["Class", "Due date", "Age", "Unpaid (Rs.)"], [_bill_cols(p, r) + [k, show_date(d), BUCKETS[n], M(x)] for r, k, d, n, x in rows], BILL_W + [22, 13, 18, 17], refs=[x[0] for x in rows], total=True),
        Section("Advances", ["Vendor ledger", "Advance or debit balance (Rs.)"], [[n, M(a)] for n, a in sorted(adv.items())], [50, 28], ["Not trade payables. Show them under loans and advances."], total=True) if adv else None])


# ------------------------------------------------------------------ 7. MSME-1
def msme1(p, n):
    """One row for each PAN. The limit is always 45 days from acceptance."""
    half, a, z, form_due, text = lock.half_years(p.fy)[n - 1]
    if z > p.book.upto and a > p.book.upto:
        raise DeskError(f"There is no Tally data yet for {text}.")
    groups, bills, left = {}, [], []
    for r in p.rows:
        b = r["b"]
        if b["bill_date"] > z:
            continue
        unpaid = [x for x in r["parts"] if not x["on"] or max(x["on"], b["bill_date"]) > z]
        owed = sum(x["amount"] for x in unpaid)
        if r["mse"] is None or r["mse"] and b["no_ref_opening"]:
            if owed:
                left.append((r, owed, r["why"] or "Age not known"))
            continue
        if not r["mse"]:
            continue
        due = r["mca_due"]
        v = [0] * 5     # TReDS within 45, other within 45, paid after 45, unpaid up to 45, unpaid beyond 45
        for x in r["parts"]:
            on = x["on"] and max(x["on"], b["bill_date"])
            if x["kind"] != "Debit note" and on and a <= on <= z:
                v[2 if due and on > due else 0 if x["treds"] else 1] += x["amount"]
        v[4 if due and z > due else 3] += owed
        if not any(v):
            continue
        ven = p.book.vendors[b["vid"]]
        pan = (ven["pan"] or "").upper()
        good = pan_ok(pan)
        g = groups.setdefault(pan if good else f"#{b['vid']}", dict(names=[], pan=pan if good else "", n=[0] * 5, a=[0] * 5, vids=[]))
        if ven["name"] not in g["names"]:
            g["names"].append(ven["name"])
            g["vids"].append(b["vid"])
        for i, x in enumerate(v):
            g["a"][i] += x
            g["n"][i] += x > 0
        bills.append((r, v, g))
    for g in groups.values():
        g["late"] = g["a"][2] > 0 or g["a"][4] > 0
        g["reason"] = "; ".join(dict.fromkeys(x for x in (p.reasons.get((half, v)) for v in g["vids"]) if x))[:2000]
        g["name"] = g["names"][0]
    rows = sorted((g for g in groups.values() if g["late"]), key=lambda g: g["name"].lower())
    return dict(half=half, first=a, last=z, due=form_due, text=text, rows=rows, bills=bills, left=left, ready=p.book.upto >= z, all=list(groups.values()),
                no_pan=[g for g in rows if not g["pan"]], no_reason=[g for g in rows if not g["reason"]])


def msme1_notes(p, h):
    out = []
    if not h["ready"]:
        out.append(f"PROVISIONAL. The half-year ends on {show_date(h['last'])}, but Tally data is up to {show_date(p.book.upto)}.")
    if h["no_pan"]:
        out.append(f"Not in the MCA file because the PAN is missing or wrong: {', '.join(g['name'] for g in h['no_pan'])}. Enter the PAN on the Vendors page.")
    if h["no_reason"]:
        out.append(f"Reason for delay not entered for {len(h['no_reason'])} supplier(s): {', '.join(g['name'] for g in h['no_reason'][:8])}{' and others' if len(h['no_reason']) > 8 else ''}.")
    if h["left"]:
        out.append(f"{len(h['left'])} unpaid bill(s) are not included because the status or age is not known. See the last table.")
    return out


def need_company(p):
    if not p.company:
        raise DeskError(f"MSME-1 is filed only by companies. This client is marked as {p.profile['constitution']}.")


def msme1_working(p, n):
    need_company(p)
    h = p.half(n)
    cats = ["Paid within 45 days, TReDS", "Paid within 45 days, other", "Paid after 45 days", "Unpaid, up to 45 days", "Unpaid, over 45 days"]
    return Report(f"MSME-1 working, {h['text']}", [
        Section("As in the form", ["Supplier", "PAN", *(x for c in cats for x in ("No.", c)), "Reason for delay"], [[g["name"], g["pan"] or "MISSING", *(x for i in range(5) for x in (g["n"][i], M(g["a"][i]))), g["reason"] or "TO ENTER"] for g in h["rows"]],
                [24, 12] + [5, 14] * 5 + [30], [f"Due date of the form: {show_date(h['due'])}. Only suppliers with an amount paid after, or unpaid beyond, 45 days are listed."] + msme1_notes(p, h)),
        Section("By bill", BILL_HEAD + ["45 days end on", *cats, "In the form"], [_bill_cols(p, r) + [show_date(r["mca_due"]), *(M(x) for x in v), "Yes" if g["late"] and g["pan"] else "No PAN" if g["late"] else "No, nothing late"] for r, v, g in h["bills"]],
                BILL_W + [13, 14, 14, 14, 14, 14, 15], refs=[x[0] for x in h["bills"]], total=True),
        Section("Not included", BILL_HEAD + ["Unpaid (Rs.)", "Why"], [_bill_cols(p, r) + [M(x), w] for r, x, w in h["left"]], BILL_W + [16, 50], refs=[x[0] for x in h["left"]]) if h["left"] else None])


# ------------------------------------------------------------------ 8. vendor register
def vendors(p):
    rows = vendor_rows(p.client, p.fy)
    ev = [(v, e) for v in rows for e in v["evidence"]]
    years = sorted({y for v in rows for y in v["category"]})
    return Report("Vendor status and evidence register", [
        Section("Vendors", ["Vendor", "PAN", "GSTIN", "Udyam number", "Registered on", "Status", "Category", "Activity", "Days allowed", "Agreement", "Evidence", "Record quality"],
                [[v["name"], v["pan"], v["gstin"], v["udyam"], show_date(v["udyam_date"]), v["status"], v["cat"] + (" (from earlier year)" if v["cat_old"] else ""), v["activity"], v["days"], v["days_why"],
                  ", ".join(sorted({e["kind"] for e in v["evidence"]})) or "None", f"{v['grade']} ({v['score']})"] for v in rows], [24, 12, 17, 20, 12, 13, 13, 13, 8, 26, 20, 12]),
        Section("Category by year", ["Vendor", *years], [[v["name"], *(v["category"].get(y, "") for y in years)] for v in rows if v["category"]], [40] + [14] * len(years)) if years else None,
        Section("Evidence", ["Vendor", "Kind", "File", "Received on", "Added by", "File fingerprint (SHA-256)"], [[v["name"], e["kind"], e["file_name"], show_date(e["received"]), e["user"], (e["sha256"] or "")[:16]] for v, e in ev], [30, 24, 34, 13, 14, 24])])


# ------------------------------------------------------------------ 9. exceptions and assumptions
def assumptions(p):
    f, sw, t = show_date, p.rules.switch, p.total
    counted = [r for r in p.rows if r["cls"] == COUNTED and r["b"]["year"] <= p.fy]
    nodate = sum(1 for r in counted if not (r["b"]["in"] and r["b"]["in"]["accept_date"]))
    assumed = sorted({(r["b"]["vendor"], r["days"]) for r in counted if r["assumed"]})
    rows = [["Data", f"Tally data up to {f(p.book.upto)}. Later payments are not seen."],
            ["Rate of tax", f"{p.rate:g}%, {'entered by the user' if p.rate_typed else 'assumed'}"],
            ["Start of the time limit", f"Acceptance date. The bill date is used for {nodate} of {len(counted)} covered bills, where the acceptance date is missing."],
            ["Date of payment by cheque", sw["CHEQUE"] + ". A later date on the cheque is followed."], ["Tax deducted at source", "Counted as paid on the date it was deducted."],
            ["Traders", f"{sw['TRADERS']}. {SWITCHES['TRADERS'][2]}"], ["Bills before Udyam registration", f"{sw['BEFORE_UDYAM']}. {SWITCHES['BEFORE_UDYAM'][2]}"],
            ["Balances from before FY 2023-24", "Listed separately and not disallowed. Interest applies."],
            ["Part payments", "Each payment is spread over the expense, GST and capital parts in proportion."],
            ["Payments without a bill reference", f"Set against the oldest bill first and marked Estimated. {sum(1 for r in counted if r['b']['est'])} covered bill(s) are affected."],
            ["GST", {"Full": "Left out, as input credit is taken in full.", "None": "Included, as no input credit is taken.", "Partial": f"{sw['GST_COST']}% of GST is treated as a cost."}.get(p.profile["itc"], "")],
            ["Interest", "3 times the Bank Rate, monthly rests, from the day after the due date. Full months at rate/12, days left at rate x days/365."],
            ["MSME-1", "45 days from acceptance, whatever the agreement says. Full bill amounts with GST."]]
    alt = [[f"If: {a}", M(b), M(c)] for a, b, c in calc.other_views(p.book, p.rules, p.fy)]
    exc = exceptions(p.client)
    hand = p.client.q("SELECT * FROM overrides ORDER BY id")
    fix = agreement_lines(p)[3]
    return Report("Exceptions and assumptions used", [
        Section("Assumptions", ["Point", "What was done"], rows, [36, 110], p.cautions()),
        Section("Agreements assumed", ["Vendor", "Days used"], [[v, d] for v, d in assumed], [50, 14], ["No written agreement is on file for these vendors. They were given the agreed days because the user said so. Please obtain the agreements."]) if assumed else None,
        Section("If a view changes", ["If", "Disallowed would be (Rs.)", "Change (Rs.)"], alt, [70, 24, 22], [f"Disallowed now: Rs. {rupees(t['added'])}."]) if alt else None,
        Section("Exceptions", ["Seriousness", "Problem", "Party", "Detail", "Amount (Rs.)", "Tally voucher", "How resolved"],
                [["High", "Reports do not agree", "", x, "", "", ""] for x in fix] + [[e["severity"], e["title"], e["party"], e["detail"], M(e["amount"]) if e["amount"] is not None else "", e["vno"], f"{e['cleared_note']} ({e['cleared_by']})" if e["cleared_note"] else "OPEN"] for e in exc],
                [14, 24, 22, 58, 15, 11, 26], refs=[None] * len(fix) + [e["voucher_id"] for e in exc]),
        Section("Changes by hand", ["Date", "By", "Record", "What", "From", "To", "Reason"], [[h["at"].replace("T", " "), h["user"], h["record"], h["field"], h["old"], h["new"], h["reason"]] for h in hand], [18, 12, 34, 14, 26, 26, 30]),
        Section("Rates and dates", ["Rule", "From", "Value"], [[calc.RULE_NAMES.get(c, c), f(d), f(v) if c == "FIRST_DAY" else v] for c, x in sorted(p.rules.dated.items()) for d, v in x], [50, 16, 20])])


# ------------------------------------------------------------------ 10. do the filings agree?
def agreement_lines(p):
    """(side by side, differences, bill rows, failures, checks). Each difference is traced to its bills by cause."""
    end, t = p.asof, p.total
    s, diff, per_bill, bad = _s22(p), {}, [], []
    h = None
    if p.company and p.book.upto >= lock.half_years(p.fy)[1][1]:
        h = p.half(2)
    form = {id(r["b"]): (v, g) for r, v, g in h["bills"]} if h else {}

    def put(pair, cause, amount, r):
        if amount:
            d = diff.setdefault((pair, cause), [0, []])
            d[0] += amount
            d[1].append(r["b"]["bill_no"])
    sums = dict(age=0, law=0, past=0, m_all=0, m_late=0, m_file=0, tax=0)
    AGE, S22, PAST, M45, FILE, TAX = "Ageing, MSME", "Section 22 principal", "Section 22 principal past due", "Unpaid beyond 45 days", "MSME-1 file, beyond 45 days", "Tax carried forward"
    for r in p.rows:
        if not r["mse"]:
            if r["closing"]:
                bad.append(f"{r['b']['vendor']}, bill {r['b']['bill_no']}: tax is carried forward for a supplier that is not covered.")
            continue
        b = r["b"]
        age, law = unpaid_at(r, end, "booked"), unpaid_at(r, end)
        open_ = [x for x in r["parts"] if not (x["on"] and x["on"] <= end)] if b["book_date"] <= end else []
        past = law if r["due"] and r["due"] < end and not b["no_ref_opening"] else 0
        over = law if r["mca_due"] and r["mca_due"] < end and not b["no_ref_opening"] else 0
        put((AGE, S22), "Cheque entered by then, but dated later", sum(x["amount"] for x in r["parts"] if x["booked"] and x["booked"] <= end < x["on"]) if law != age else 0, r)
        put((S22, PAST), "Opening balance without bills, age not known" if b["no_ref_opening"] else "Written objection open" if not r["due"] else "Due date not yet passed", past - law, r)
        put((PAST, M45), "Past the due date, but within 45 days", over - past, r)
        v, g = form.get(id(b), ([0] * 5, None))
        if h:
            infile = v[4] if g and g["pan"] else 0
            put((M45, FILE), "No valid PAN" if g and not g["pan"] else "Bill entered in Tally after the year end", infile - over, r)
            sums["m_file"] += infile
        explained = 0
        for x in open_:
            if r["cls"] == OLD:
                cause, a = "Expense of a year before FY 2023-24", x["amount"]
            elif r["cls"] == DECIDE:
                cause, a = r["why"], x["amount"]
            elif x["result"] in ("Disallowed", "No expense in this part"):
                cause, a = "GST credit, capital or other part that is not an expense", x["amount"] - x["expense"]
            else:
                cause, a = {"Allowed": "Not due by then, and paid in time later", "Not yet due": "Not yet due", "Time not started": "Written objection open", "Note only": "Note only, no disallowance worked out"}.get(x["result"], x["result"]), x["amount"]
            put((S22, TAX), cause, -a, r)
            explained += a
        rest = law - explained - r["closing"]
        if abs(rest) > lock.NEAR:
            bad.append(f"{b['vendor']}, bill {b['bill_no']}: Rs. {rupees(rest)} between section 22 and tax is not explained.")
        put((S22, TAX), "NOT EXPLAINED", -rest, r)
        for k, x in (("age", age), ("law", law), ("past", past), ("m_late", over), ("tax", r["closing"])):
            sums[k] += x
        if age or law or r["closing"]:
            per_bill.append((r, [age, law, past, over, v[4] if h else 0, r["closing"]]))
    side = [["Trade payables ageing (Schedule III)", "MSME dues, all ages", sums["age"]], ["Section 22 note, item (i)", "Principal unpaid", sums["law"]], ["Section 22, of which", "Past the due date", sums["past"]],
            ["MSME-1 rule", "Unpaid beyond 45 days", sums["m_late"]]] + ([["MSME-1 file, October to March", "Unpaid beyond 45 days", sums["m_file"]]] if h else []) + \
           [["Tax audit and income-tax return", "Disallowed this year", t["added"]], ["Tax audit and income-tax return", "Allowed this year", t["allowed"]], ["Disallowance register", "Carried forward", sums["tax"]]]
    pairs = [(AGE, S22, sums["age"], sums["law"]), (S22, PAST, sums["law"], sums["past"]), (PAST, M45, sums["past"], sums["m_late"])] + ([(M45, FILE, sums["m_late"], sums["m_file"])] if h else []) + [(S22, TAX, sums["law"], sums["tax"])]
    lines = []
    for a, b, x, y in pairs:
        causes = [(c, d) for (pair, c), d in diff.items() if pair == (a, b)]
        lines.append([a, x, "", b, y])
        lines += [["", d[0], c, ", ".join(sorted(set(d[1]))[:12]) + (f" and {len(set(d[1])) - 12} more" if len(set(d[1])) > 12 else ""), ""] for c, d in sorted(causes, key=lambda z: -abs(z[1][0]))]
        gap = y - x - sum(d[0] for _, d in causes)
        if abs(gap) > lock.NEAR:
            bad.append(f"{a} to {b}: Rs. {rupees(gap)} is not explained.")
            lines.append(["", gap, "NOT EXPLAINED", "", ""])
    proofs, failed = _proofs(p, s)
    return side, lines, per_bill, bad + failed, proofs


def _proofs(p, s):
    """Independent checks: (rows, failures)."""
    t, rows, bad = p.total, [], []

    def check(text, a, b, near=0):
        ok = abs(a - b) <= near
        rows.append([text, M(a), M(b), "Agrees" if ok else "DIFFERS"])
        if not ok:
            bad.append(f"{text}: Rs. {rupees(a)} against Rs. {rupees(b)}.")
    gross, parts = clause22(p)
    check("Clause 22 parts add up to the total" if not p.new_act else "Covered bills: the parts add up to the total", sum(a for _, a in parts), gross)
    check("Disallowed in the tax audit, and in the register", parts[1][1], t["added"])
    prev = f"{int(p.fy[:4]) - 1}-{p.fy[2:4]}"
    was = lock.year(p.client, prev)
    if p.profile["opening_date"] and p.profile["opening_date"] <= fy_start(prev) or was["locked"]:
        last = sum(x[1][3] for x in lock.json.loads(was["frozen"])["rows"].values()) if was["locked"] and was["frozen"] else calc.year_result(p.book, p.rules, prev)["total"]["closing"]
        check(f"Brought forward, and carried forward in {fy_label(prev)}{' when it was locked' if was['locked'] else ''}", t["opening"], last, lock.NEAR)
    check("Brought forward, plus disallowed, less allowed, and carried forward", t["opening"] + t["added"] - t["allowed"], t["closing"])
    adv = sum(advances(p, p.asof).values())
    check("Ageing less advances, and the vendor ledgers in Tally", sum(x[4] for x in ageing_rows(p, p.asof)) - adv, tally_total(p, p.asof))
    steps = sum(x[6] for r in p.rows if r["interest_to_date"] for x in calc.interest_steps(r, p.rules, p.asof))
    check("Interest month by month, and interest in the section 22 note before payments", steps, s["cum"], 100)
    if p.year["locked"]:
        d = lock.differences(p.client, p.book, p.fy, p.rules)
        check("Carried forward now, and when the year was locked", t["closing"], t["closing"] + sum(y - x for _, w, x, y in d if w == lock.NAMES["closing"]))
    return rows, bad


def agreement(p):
    side, lines, per_bill, bad, proofs = agreement_lines(p)
    return Report("Do the filings agree?", [
        Section("Result", ["Check", "First (Rs.)", "Second (Rs.)", "Result"], proofs, [74, 20, 20, 14],
                p.cautions(False) + (["NOT EXPLAINED. Please look at these before filing:"] + bad if bad else ["Every difference between the filings is explained in the table 'Why they differ'."])),
        Section("Side by side", ["Filing", "Figure", "Amount (Rs.)"], [[a, b, M(c)] for a, b, c in side], [46, 36, 22],
                [f"Amounts as on {show_date(p.asof)}, for covered micro and small suppliers. They are not meant to be equal, as each law asks for something different."]),
        Section("Why they differ", ["From", "Amount (Rs.)", "Cause", "To, or bills", "Amount (Rs.) "], [[a, M(x), c, b, M(y) if y != "" else ""] for a, x, c, b, y in lines], [30, 18, 50, 46, 18]),
        Section("Bill by bill", BILL_HEAD + ["Ageing", "Section 22", "Past due", "Beyond 45 days", "In MSME-1 working", "Tax carried forward"], [_bill_cols(p, r) + [M(x) for x in v] for r, v in per_bill], BILL_W + [16] * 6,
                refs=[x[0] for x in per_bill], total=True)])


def filing_checks(client, common, add):
    """Anything the agreement check cannot explain goes to the Problems page."""
    last = db.fy_of(client.one("SELECT MAX(date) FROM vouchers WHERE counts=1")[0])
    for fy in (f"{int(last[:4]) - 1}-{last[2:4]}", last):
        try:
            bad = agreement_lines(Pack(client, common, fy, ""))[3]
        except DeskError:
            continue        # no data for that year
        for x in bad:
            add("FILINGS", "High", "Reports do not agree", "", f"{fy_label(fy)}: {x}", f"{fy}|{x[:60]}")


# ------------------------------------------------------------------ clause 26 files
def clause26(p):
    """Rows for the two files the Department's utility accepts for section 43B(h)."""
    if p.new_act:
        raise DeskError("Clause 26 belongs to Form 3CD, which ends with FY 2025-26. From Tax Year 2026-27 use the Form 26, clause 33 figures in the tax audit report.")
    paid, unpaid = defaultdict(int), defaultdict(int)
    for r in p.rows:
        paid[r["b"]["vendor"]] += r["allowed"]
        unpaid[r["b"]["vendor"]] += r["opening"] - r["allowed"]
    pick = lambda d: [(v, whole(a)) for v, a in sorted(d.items()) if whole(a) > 0]
    return dict(A_a=pick(paid), A_b=pick(unpaid))


# ------------------------------------------------------------------ the list shown on the Reports page
# key: (title, what it is for, file types, function)
REPORTS = {
    "audit": ("Tax audit working and observations", "Form 3CD clauses 22 and 26, or Form 26 clause 33, with draft remarks", ("xlsx", "pdf"), tax_audit),
    "clause26": ("Clause 26 files for the utility", "Section 43B(h) brought forward: CSV files in the Department's layout", ("csv",), None),
    "register": ("Disallowance register", "Disallowed, allowed on payment and carried forward, year to year", ("xlsx", "pdf"), register),
    "tax": ("Tax, advance tax and deferred tax", "Estimated effect of the disallowance", ("xlsx", "pdf"), tax_effect),
    "interest": ("Interest and journal entry", "Section 16 interest, month by month", ("xlsx", "pdf"), interest),
    "s22": ("Section 22 note for the accounts", "Disclosure of dues to micro and small enterprises", ("docx", "pdf"), section22),
    "ageing": ("Trade payables ageing", "Schedule III table, agreed with Tally", ("xlsx", "pdf"), ageing),
    "msme1_1": ("MSME-1, April to September", "MCA's own Excel file, due 31 October", ("mca", "xlsx", "pdf"), lambda p: msme1_working(p, 1)),
    "msme1_2": ("MSME-1, October to March", "MCA's own Excel file, due 30 April", ("mca", "xlsx", "pdf"), lambda p: msme1_working(p, 2)),
    "agree": ("Do the filings agree?", "Tax audit, MSME-1, section 22 and ageing compared", ("xlsx", "pdf"), agreement),
    "vendors": ("Vendor status and evidence", "Udyam details, category by year and proof held", ("xlsx", "pdf"), vendors),
    "exceptions": ("Exceptions and assumptions", "Open problems, changes by hand and rules used", ("xlsx", "pdf"), assumptions),
    "mrl": ("Management representation letter", "For the client to sign on its letterhead", ("docx", "pdf"), None),
    "confirm": ("Vendor confirmation letters", "One page for each vendor: balance and MSME status", ("docx", "pdf"), None),
}


def build(p, key):
    fn = REPORTS[key][3]
    if not fn:
        raise DeskError("This report has no table to show on screen. Please save the file.")
    return fn(p)
