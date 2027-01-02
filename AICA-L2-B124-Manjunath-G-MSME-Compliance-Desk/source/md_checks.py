"""MSME Compliance Desk - checks on imported data, and the Bills Payable comparison.

You do not need to open this file. Run app.py.
"""
import re
from collections import defaultdict
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from md_db import (APP_VERSION, OLDEST, DeskError, fy_end, fy_label, fy_of, gstin_ok, now, pan_ok, rupees, show_date)
from md_import import Chart, records_of

HIGH, MEDIUM, LOW = "High", "Medium", "Low"
ORDER = {HIGH: 0, MEDIUM: 1, LOW: 2}


# Indian commas in Excel: lakh and crore groups
RUPEES = '[>=10000000]##\\,##\\,##\\,##0.00;[>=100000]##\\,##\\,##0.00;##,##0.00'


def data_date(client):
    return client.one("SELECT MAX(date) FROM vouchers WHERE counts=1")[0]


def _norm_name(s):
    s = re.sub(r"\(.*?\)", " ", s.lower())
    s = re.sub(r"\b(m/s|messrs|pvt|private|ltd|limited|llp|co|company|and|the|old|new)\b\.?", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def _norm_ref(s):
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", re.sub(r"[^a-z0-9]", "", (s or "").lower()))


def balances(client, upto):
    """Ledger balance in Tally terms (credit plus) for every ledger, up to a date."""
    return {r["id"]: r["bal"] for r in client.q(
        "SELECT g.id, g.opening + COALESCE((SELECT SUM(l.amount) FROM lines l JOIN vouchers v ON v.id=l.voucher_id "
        "WHERE l.ledger_id=g.id AND v.counts=1 AND v.date<=?),0) AS bal FROM ledgers g", (upto,))}


def run_checks(client):
    """Finds problems and refreshes the exceptions list. Cleared items stay cleared."""
    found = {}
    upto = data_date(client)
    if not upto:
        return 0
    chart = Chart(client)
    prof = client.profile()
    used = {r[0] for r in client.q("SELECT DISTINCT l.ledger_id FROM lines l JOIN vouchers v ON v.id=l.voucher_id "
                                   "WHERE v.counts=1")}
    bal = balances(client, upto)
    creditors = [i for i, k in chart.kind.items() if k == "creditor" and (i in used or chart.row[i]["opening"])]

    vendor = {r["ledger_name"].lower(): r for r in client.q(
        "SELECT k.ledger_name, v.* FROM vendor_links k JOIN vendors v ON v.id=k.vendor_id")}
    oldest = {i for i in creditors if records_of(client, chart.name[i]) == OLDEST}

    def add(code, sev, title, party, detail, key, amount=None, voucher=None):
        found[f"{code}|{key}"] = (code, sev, title, party, detail, amount, voucher)

    # ---- vendor details
    by_pan, by_gst, by_name = defaultdict(list), defaultdict(list), defaultdict(list)
    for i in creditors:
        r, name = chart.row[i], chart.name[i]
        ven = vendor.get(name.lower())
        pan, gst = r["pan"] or (ven and ven["pan"]) or "", r["gstin"] or (ven and ven["gstin"]) or ""
        if not pan:
            hint = f" The GSTIN suggests {gst[2:12]}." if gstin_ok(gst) else ""
            add("PAN_MISSING", HIGH, "PAN missing", name, "No PAN is recorded. MSME-1 needs it." + hint, name)
        elif not pan_ok(pan):
            add("PAN_WRONG", HIGH, "PAN not valid", name, f"'{pan}' is not in the form of a PAN.", name)
        if gst and not gstin_ok(gst):
            add("GSTIN_WRONG", MEDIUM, "GSTIN not valid", name, f"'{gst}' fails the GSTIN check.", name)
        elif gst and pan_ok(pan) and gst[2:12] != pan:
            add("PAN_GSTIN", HIGH, "PAN and GSTIN disagree", name, f"PAN is {pan} but the GSTIN contains {gst[2:12]}.", name)
        if not r["billwise"] and i not in oldest:
            add("BILLWISE_OFF", MEDIUM, "Bill-wise details off", name,
                "Bill-by-bill tracking is off in Tally, so payments are matched oldest first. "
                "If this is usual, choose 'Without bill references' in Client details or for this vendor.", name)
        real = pan if pan_ok(pan) else gst[2:12] if gstin_ok(gst) else ""
        if real:
            by_pan[real].append(i)
        if gst:
            by_gst[gst].append(i)
        by_name[_norm_name(name)].append(i)
    seen = set()
    for label, sev, groups in (("same GSTIN", HIGH, by_gst), ("same PAN", HIGH, by_pan), ("nearly the same name", MEDIUM, by_name)):
        for k, ids in groups.items():
            ids = tuple(sorted(ids))
            owners = {vendor[chart.name[i].lower()]["id"] if chart.name[i].lower() in vendor else -i for i in ids}
            if k and len(owners) > 1 and ids not in seen:
                seen.add(ids)
                names = sorted(chart.name[i] for i in ids)
                add("VENDOR_DUP", sev, "Possible duplicate vendor", names[0],
                    f"These ledgers have the {label}: " + " and ".join(names) + ".", "|".join(names))

    # ---- bills
    group_of = {i: k for k, ids in by_pan.items() for i in ids}
    bills = client.q("SELECT * FROM bills ORDER BY bill_date,id")
    dup = defaultdict(list)
    for b in bills:
        name = chart.name[b["ledger_id"]]
        if b["no_ref"] and not b["is_opening"] and b["ledger_id"] not in oldest:
            add("BILL_NO_REF", MEDIUM, "Bill reference missing", name,
                f"Bill {b['bill_no']} of {show_date(b['bill_date'])} has no bill reference in Tally.",
                b["bill_key"], b["gross"], b["voucher_id"])
        if b["is_opening"] and b["no_ref"]:
            add("OPEN_NO_BILL", HIGH, "Opening balance without bills", name,
                "The opening balance is not split into bills, so its age is not known.", b["bill_key"], b["gross"])
        if b["bill_date"] > b["book_date"]:
            add("BILL_DATE", MEDIUM, "Bill dated after its entry", name,
                f"Bill {b['bill_no']} is dated {show_date(b['bill_date'])} but was entered on {show_date(b['book_date'])}.",
                b["bill_key"], b["gross"], b["voucher_id"])
        if not b["no_ref"]:
            who = group_of.get(b["ledger_id"], b["ledger_id"])
            dup[(who, _norm_ref(b["bill_no"]), fy_of(b["bill_date"]))].append(b)
    for (who, ref, fy), rows in dup.items():
        if ref and len({(b["voucher_id"], b["is_opening"]) for b in rows}) > 1:
            b = rows[-1]
            add("BILL_DUP", HIGH, "Possible duplicate bill", chart.name[b["ledger_id"]],
                f"Bill {b['bill_no']} appears {len(rows)} times in {fy}: " +
                "; ".join(f"{show_date(x['book_date'])} for {rupees(x['gross'])}" for x in rows) + ".",
                f"{who}|{ref}|{fy}", b["gross"], b["voucher_id"])

    # ---- payments
    no_bank = defaultdict(list)
    for s in client.q("SELECT s.*, COALESCE((SELECT SUM(amount) FROM matches m WHERE m.settlement_id=s.id AND basis='Estimated'),0) AS est, "
                      "EXISTS(SELECT 1 FROM matches m WHERE m.settlement_id=s.id AND basis='Manual') AS manual "
                      "FROM settlements s ORDER BY s.voucher_date,s.id"):
        name = chart.name[s["ledger_id"]]
        key = f"{name}|{s['voucher_id'] and client.one('SELECT guid FROM vouchers WHERE id=?', (s['voucher_id'],))[0]}|{s['kind']}|{s['ref']}|{s['amount']}"
        what = f"{s['kind']} of {rupees(abs(s['amount']))} on {show_date(s['voucher_date'])}"
        open_amt = s["unused"]
        if s["amount"] > 0:
            if s["ledger_id"] in oldest:
                pass            # shown once for the vendor, below
            elif s["manual"]:
                pass            # matched by the user, with a reason
            elif not s["ref"]:
                detail = f"{what} has no bill reference."
                if s["est"]:
                    detail += f" {rupees(s['est'])} was matched to the oldest bills as an estimate."
                if open_amt > 0:
                    detail += f" {rupees(open_amt)} could not be matched to any bill."
                add("PAY_NO_REF", MEDIUM, "Payment not allocated to a bill", name, detail, key, s["amount"], s["voucher_id"])
            elif s["est"] and s["ref_type"].lower() == "agst ref":
                add("PAY_REF", HIGH, "Payment reference does not fit", name,
                    f"{what} refers to bill {s['ref']}, which was not found or is already paid. "
                    f"{rupees(s['est'])} was matched to other bills as an estimate.", key, s["est"], s["voucher_id"])
            elif open_amt > 0 and s["ref_type"].lower() == "agst ref":
                add("PAY_REF", HIGH, "Payment reference does not fit", name,
                    f"{what} refers to bill {s['ref']}. {rupees(open_amt)} is more than the bill, or the bill was not found.",
                    key, open_amt, s["voucher_id"])
            elif open_amt > 0:
                add("ADVANCE_OPEN", LOW, "Advance not yet adjusted", name, f"{what}: {rupees(open_amt)} is still open.",
                    key, open_amt, s["voucher_id"])
        elif open_amt < 0:
            add("REFUND_OPEN", HIGH, "Refund or reversal not matched", name,
                f"{what}: {rupees(-open_amt)} could not be linked to any earlier payment.", key, open_amt, s["voucher_id"])
        if s["date_basis"].startswith("Voucher date, no bank") and s["ledger_id"] in oldest:
            no_bank[s["ledger_id"]].append(s["amount"])
        elif s["date_basis"].startswith("Voucher date, no bank"):
            add("NO_BANK_DATE", LOW, "No bank clearing date", name,
                f"{what} has no bank date in Tally, so the voucher date is used.", key, s["amount"], s["voucher_id"])
        elif s["date_basis"] == "Bank date" and fy_of(s["actual_date"]) != fy_of(s["voucher_date"]):
            add("CHEQUE_YEAR_END", HIGH, "Cheque cleared after year end", name,
                f"{what} cleared on {show_date(s['actual_date'])}, after {show_date(fy_end(fy_of(s['voucher_date'])))}. "
                "For tax a cheque counts from the date it was given, unless you chose the clearing date under Rules. Keep proof of when it was handed over.", key, s["amount"], s["voucher_id"])
    for i in sorted(oldest):
        e = client.one("SELECT COUNT(DISTINCT settlement_id), COALESCE(SUM(m.amount),0) FROM matches m JOIN bills b ON b.id=m.bill_id "
                       "WHERE b.ledger_id=? AND m.basis='Estimated'", (i,))
        if e[0]:
            add("OLDEST_FIRST", MEDIUM, "Payments matched oldest first", chart.name[i],
                f"{e[0]} payment(s) of {rupees(e[1])} were matched to the oldest bills because this vendor is kept without bill references. "
                "The result is an estimate. A signed statement of account from the vendor would support it.", chart.name[i], e[1])
        if no_bank[i]:
            add("NO_BANK_DATE", LOW, "No bank clearing date", chart.name[i],
                f"{len(no_bank[i])} payment(s) of {rupees(sum(no_bank[i]))} have no bank date in Tally, so the voucher date is used.",
                chart.name[i] + "|all", sum(no_bank[i]))
    for i in creditors:
        if bal[i] < 0:
            add("DEBIT_BALANCE", HIGH, "Debit balance", chart.name[i],
                f"The vendor owes the client {rupees(-bal[i])} on {show_date(upto)}. Check for an advance, a missing bill or a wrong entry.",
                chart.name[i], bal[i])

    # ---- vouchers and files
    for v in client.q("SELECT * FROM vouchers WHERE counts=1 AND (problem IS NOT NULL OR missing_since IS NOT NULL)"):
        who = f"{v['vtype']} {v['number']} of {show_date(v['date'])}"
        if v["problem"]:
            add("VCH_BALANCE", HIGH, "Voucher does not balance", v["party"], f"{who}: {v['problem'].lower()}.", v["guid"], None, v["id"])
        if v["missing_since"]:
            add("VCH_GONE", HIGH, "Voucher not in the latest Tally file", v["party"],
                f"{who} was imported earlier but is absent from a newer file for the same dates. "
                "If it was deleted in Tally, remove the Tally data and import again.", v["guid"], None, v["id"])
    for i, r in chart.row.items():
        if not r["in_masters"]:
            add("NOT_IN_MASTERS", HIGH, "Ledger not in Masters", r["name"],
                "This ledger is used in the Day Book but is not in the Masters file, so the app cannot tell if it is a vendor. "
                "Export Masters again.", r["name"])
        elif chart.kind[i] == "other" and r["billwise"] and i in used and bal[i] > 0 and \
                set(chart.chain(r["parent"])) & {"current liabilities", "provisions", "loans (liability)"}:
            add("OTHER_GROUP", MEDIUM, "Payable outside the vendor groups", r["name"],
                f"This bill-wise ledger is under '{r['parent']}', so it is left out. If it is a vendor, add the group in Client details.",
                r["name"], bal[i])
    for r in client.q("SELECT party, COUNT(*) AS n, MIN(number) AS no FROM vouchers WHERE counts=1 AND narration='Amount not split into expense and GST in the file' GROUP BY party"):
        add("NO_SPLIT", MEDIUM, "GST not shown separately", r["party"], f"{r['n']} bill(s) from an Excel file have only the total. The whole amount is treated as expense, "
            "so the disallowance may be overstated if it includes GST that was claimed.", r["party"])
    _coverage(client, prof, add)
    from md_vendors import vendor_checks
    vendor_checks(client, chart, add)
    from md_calc import calc_checks, load_rules
    from md_db import Common
    com = Common()
    try:
        calc_checks(client, load_rules(com, client), add)
        from md_reports import filing_checks
        filing_checks(client, com, add)
    finally:
        com.con.close()
    for r in compare_bills_payable(client):
        if r["status"] == "Differs":
            add("BP_DIFF", HIGH, "Differs from Bills Payable", r["party"],
                f"On {show_date(r['as_on'])} the Tally report shows {rupees(r['file'])} and the Day Book gives {rupees(r['app'])}. "
                + r["why"], f"{r['as_on']}|{r['party']}", r["diff"])

    con = client.con
    con.execute("UPDATE exceptions SET active=0")
    con.executemany(
        "INSERT INTO exceptions(key,code,severity,title,party,detail,amount,voucher_id,active) VALUES(?,?,?,?,?,?,?,?,1) "
        "ON CONFLICT(key) DO UPDATE SET severity=excluded.severity,title=excluded.title,party=excluded.party,"
        # a cleared item opens again if its facts have changed
        "cleared_note=CASE WHEN detail=excluded.detail THEN cleared_note END,"
        "cleared_by=CASE WHEN detail=excluded.detail THEN cleared_by END,"
        "cleared_at=CASE WHEN detail=excluded.detail THEN cleared_at END,"
        "detail=excluded.detail,amount=excluded.amount,voucher_id=excluded.voucher_id,active=1",
        [(k, *v) for k, v in found.items()])
    con.commit()
    return len(found)


def _coverage(client, prof, add):
    first, last = client.one("SELECT MIN(date), MAX(date) FROM vouchers")
    opening = prof["opening_date"]
    if not opening:
        add("OPENING_DATE", HIGH, "Opening balance date not set", "",
            "Enter in Client details the date of the opening balances in the Masters file (the date the Tally books begin).", "x")
        opening = first
    if first < opening:
        add("BEFORE_OPENING", HIGH, "Vouchers before the opening date", "",
            f"The Day Book starts on {show_date(first)}, but opening balances are as on {show_date(opening)}. "
            "Amounts may be counted twice.", "x")
    have = {r[0] for r in client.q("SELECT DISTINCT substr(date,1,7) FROM vouchers")}
    y, m = int(opening[:4]), int(opening[5:7])
    gaps = []
    while f"{y}-{m:02d}" <= last[:7]:
        if f"{y}-{m:02d}" not in have:
            gaps.append(date(y, m, 1).strftime("%b %Y"))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    if gaps:
        shown = ", ".join(gaps[:12]) + (f" and {len(gaps) - 12} more" if len(gaps) > 12 else "")
        add("MONTH_GAP", HIGH, "Months without any voucher", "",
            f"No vouchers were imported for {shown}. Import the Day Book for these months, or confirm there were none.", ",".join(gaps))
    if not client.one("SELECT 1 FROM imports WHERE kind='Masters'") and client.one("SELECT 1 FROM vouchers WHERE guid NOT LIKE 'XL%'"):
        add("NO_MASTERS", HIGH, "Masters file not imported", "", "Import the Tally Masters file so that vendors can be recognised.", "x")


def exceptions(client):
    rows = client.q("SELECT e.*, v.number AS vno FROM exceptions e LEFT JOIN vouchers v ON v.id=e.voucher_id WHERE active=1")
    return sorted(rows, key=lambda r: (bool(r["cleared_note"]), ORDER[r["severity"]], r["title"], r["party"] or ""))


def clear_exception(client, key, note, user):
    if not note.strip():
        raise DeskError("Please write how this was resolved.")
    client.con.execute("UPDATE exceptions SET cleared_note=?,cleared_by=?,cleared_at=? WHERE key=?",
                       (note.strip(), user, now(), key))
    client.log(user, f"Cleared exception {key}: {note.strip()}")
    client.con.commit()


# ------------------------------------------------------------------ Bills Payable comparison
def pending_refs(client, upto):
    """Open balance of each bill reference, worked out the way Tally does it."""
    chart = Chart(client)
    out = defaultdict(lambda: defaultdict(int))
    cred = {i for i, k in chart.kind.items() if k == "creditor"}
    for i in cred:
        out[i][""] += chart.row[i]["opening"]
    for r in client.q("SELECT ledger_id,ref,amount FROM opening_bills"):
        if r["ledger_id"] in cred:
            out[r["ledger_id"]][r["ref"].upper()] += r["amount"]
            out[r["ledger_id"]][""] -= r["amount"]
    for r in client.q("SELECT l.ledger_id, l.amount FROM lines l JOIN vouchers v ON v.id=l.voucher_id "
                      "WHERE v.counts=1 AND v.date<=?", (upto,)):
        if r["ledger_id"] in cred:
            out[r["ledger_id"]][""] += r["amount"]
    for r in client.q("SELECT l.ledger_id, f.ref, f.ref_type, f.amount FROM line_refs f JOIN lines l ON l.id=f.line_id "
                      "JOIN vouchers v ON v.id=l.voucher_id WHERE v.counts=1 AND v.date<=?", (upto,)):
        if r["ledger_id"] in cred and r["ref"] and r["ref_type"].lower() != "on account":
            out[r["ledger_id"]][r["ref"].upper()] += r["amount"]
            out[r["ledger_id"]][""] -= r["amount"]
    return chart, {i: {k: v for k, v in refs.items() if v} for i, refs in out.items()}


def compare_bills_payable(client, as_on=None):
    """Party by party: Tally's Bills Payable against the bills built from the Day Book."""
    result = []
    for imp in client.q("SELECT * FROM imports WHERE kind IN ('Bills Payable','Vendor balances') ORDER BY as_on"):
        if as_on and imp["as_on"] != as_on:
            continue
        chart, pend = pending_refs(client, imp["as_on"])
        names = {chart.name[i].lower(): i for i in pend}
        files, label = defaultdict(lambda: defaultdict(int)), {}
        for r in client.q("SELECT * FROM bp_rows WHERE import_id=?", (imp["id"],)):
            files[r["party"].lower()][(r["ref"] or "").upper()] += r["amount"]
            label[r["party"].lower()] = r["party"]
        for p in sorted(set(files) | {n for n, i in names.items() if pend[i]}):
            f, a = files.get(p, {}), pend[names[p]] if p in names else {}
            tf, ta = sum(f.values()), sum(a.values())
            credit = sum(v for v in a.values() if v > 0)
            why, status = "", "Agrees"
            if imp["kind"] == "Vendor balances":
                status = "Agrees" if tf == ta else "Differs"
                why = ("" if p in names else "This party is not in the vendor groups. ") + "Only the closing balance was compared, because the file has no bills."
            elif tf == ta:
                off = [k for k in set(f) | set(a) if f.get(k, 0) != a.get(k, 0)]
                if off:
                    why = "The total agrees but the split by bill differs: " + ", ".join(sorted(x or "On Account" for x in off)) + "."
            elif tf == credit and all(v > 0 for v in f.values()):
                status = "Agrees"
                why = f"Debit items of {rupees(credit - ta)} are not in Bills Payable. Tally shows them under Bills Receivable."
            else:
                status = "Differs"
                bits = [f"{k or 'On Account'}: Tally {rupees(f.get(k, 0))}, app {rupees(a.get(k, 0))}"
                        for k in sorted(set(f) | set(a)) if f.get(k, 0) != a.get(k, 0)]
                why = ("" if p in names else "This party is not in the vendor groups. ") + "; ".join(bits[:6]) + "."
            result.append(dict(as_on=imp["as_on"], party=chart.name[names[p]] if p in names else label[p],
                               file=tf, app=ta, diff=tf - ta if status == "Differs" else 0, status=status, why=why))
    return result


def self_proof(client):
    """Bills less payments must equal the Tally ledger balance, vendor by vendor."""
    upto = data_date(client)
    chart, bal, bad = Chart(client), balances(client, upto), []
    for i, k in chart.kind.items():
        if k == "creditor":
            b = client.one("SELECT COALESCE(SUM(gross),0) FROM bills WHERE ledger_id=?", (i,))[0]
            s = client.one("SELECT COALESCE(SUM(amount),0) FROM settlements WHERE ledger_id=?", (i,))[0]
            if b - s != bal[i]:
                bad.append((chart.name[i], b - s, bal[i]))
    return bad


def match_word(b):
    return "Estimated" if b["est"] else "By hand" if b["manual"] else "Actual" if b["paid"] else ""


def bill_list(client, ledger_id=None, search=""):
    rows = client.q(
        "SELECT b.*, g.name AS party, COALESCE((SELECT SUM(amount) FROM matches m WHERE m.bill_id=b.id),0) AS paid, "
        "EXISTS(SELECT 1 FROM matches m WHERE m.bill_id=b.id AND basis='Estimated') AS est, "
        "EXISTS(SELECT 1 FROM matches m WHERE m.bill_id=b.id AND basis='Manual') AS manual "
        "FROM bills b JOIN ledgers g ON g.id=b.ledger_id ORDER BY g.name COLLATE NOCASE, b.bill_date, b.id")
    s = search.strip().lower()
    return [r for r in rows if (not ledger_id or r["ledger_id"] == ledger_id) and
            (not s or s in r["party"].lower() or s in (r["bill_no"] or "").lower())]


# ------------------------------------------------------------------ Excel
def _sheet(wb, title, head, rows, widths, client, fy, user):
    ws = wb.create_sheet(title)
    p, d = client.profile(), data_date(client)
    year = client.one("SELECT preparer,reviewer FROM years WHERE fy=?", (fy,))
    top = [p["name"] + "  |  PAN " + p["pan"], title, f"Year: {fy_label(fy)}   Data up to: {show_date(d)}",
           f"Prepared by: {(year and year['preparer']) or user}   Reviewed by: {(year and year['reviewer']) or 'not yet reviewed'}",
           f"Printed {now().replace('T', ' ')} by {user}, MSME Compliance Desk {APP_VERSION}"]
    for t in top:
        ws.append([t])
        ws.cell(ws.max_row, 1).data_type = "s"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"].font = Font(bold=True, size=12)
    ws.append([])
    ws.append(head)
    hr = ws.max_row
    for c in ws[hr]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for r in rows:
        ws.append(r)
        for c in ws[ws.max_row]:
            if isinstance(c.value, str):
                c.data_type = "s"           # text from Tally is never run as a formula
                c.alignment = Alignment(wrap_text=True, vertical="top")
            elif isinstance(c.value, float):
                c.number_format = RUPEES
                c.alignment = Alignment(vertical="top")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(hr + 1, 1)
    ws.auto_filter.ref = f"A{hr}:{get_column_letter(len(head))}{max(ws.max_row, hr)}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def export_checks(client, fy, user, path):
    wb = Workbook()
    wb.remove(wb.active)
    m = lambda x: None if x is None else x / 100
    _sheet(wb, "Exceptions", ["Seriousness", "Problem", "Party", "Detail", "Amount (Rs.)", "Voucher", "How resolved", "By"],
           [[r["severity"], r["title"], r["party"], r["detail"], m(r["amount"]), r["vno"], r["cleared_note"], r["cleared_by"]]
            for r in exceptions(client)], [12, 28, 30, 70, 16, 14, 35, 14], client, fy, user)
    _sheet(wb, "Bills Payable comparison", ["As on", "Party", "Tally Bills Payable (Rs.)", "Day Book (Rs.)", "Difference (Rs.)", "Result", "Explanation"],
           [[show_date(r["as_on"]), r["party"], m(r["file"]), m(r["app"]), m(r["diff"]), r["status"], r["why"]]
            for r in compare_bills_payable(client)], [13, 32, 20, 18, 16, 12, 70], client, fy, user)
    _sheet(wb, "Bills", ["Party", "Bill no.", "Bill date", "Entered on", "Bill amount (Rs.)", "Expense (Rs.)", "GST (Rs.)",
                         "Capital (Rs.)", "Other (Rs.)", "Settled (Rs.)", "Open (Rs.)", "Matching"],
           [[b["party"], b["bill_no"], show_date(b["bill_date"]), show_date(b["book_date"]), m(b["gross"]), m(b["expense"]),
             m(b["gst"]), m(b["capital"]), m(b["other"]), m(b["paid"]), m(b["gross"] - b["paid"]),
             match_word(b)] for b in bill_list(client)],
           [32, 18, 13, 13, 17, 15, 14, 14, 14, 15, 15, 12], client, fy, user)
    try:
        wb.save(path)
    except PermissionError:
        raise DeskError("The file could not be saved. If it is open in Excel, close it and try again.")
