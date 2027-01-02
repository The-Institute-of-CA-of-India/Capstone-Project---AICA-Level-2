"""MSME Compliance Desk - self-test. Loads the dummy company into a temporary folder, works out the tax
and compares it with answers worked out by hand. Your own clients are not touched.

You do not need to open this file. Run app.py.
"""
import tempfile
from pathlib import Path

import md_calc as calc
import md_files as files
import md_reports as reports
import md_vendors as ven
from md_db import STD_RULES, Client, DeskError, rupees

DUMMY = Path(__file__).resolve().parent / "dummy_data"
PROFILE = dict(name="Self-test", pan="ZZZCD0001Z", gstin="", constitution="Company", books_basis="Mercantile", accounts_audited=1, tax_audit=1,
               presumptive=0, itc="Full", opening_date="01-04-2025", creditor_groups="Sundry Creditors")
# Typed from hand-worked answers, not produced by this app.
# vendor: (what it tests, disallowed 2025-26, allowed 2026-27, disallowed 2026-27, interest 2025-26, interest 2026-27)
ANSWERS = {
    "Aarav Castings": ("Paid on day 15", 0, 0, 52000, 0.00, 0.00),
    "Bhavani Tools": ("Paid on day 16", 0, 0, 0, 28.36, 0.00),
    "Chetak Polymers Pvt Ltd": ("Paid on day 45", 0, 0, 110000, 0.00, 0.00),
    "Deccan Springs": ("Limit cut to 45 days, due 24-Feb-2026", 0, 0, 0, 542.47, 0.00),
    "Eshwar Packaging": ("Due 14-Feb-2026, unpaid at 31 March", 120000, 120000, 0, 2584.87, 5642.11),
    "Falcon Fabricators": ("Due and paid 4-Apr-2026", 0, 0, 0, 0.00, 0.00),
    "Ganga Printers": ("Due 4-Apr-2026, paid 10-Apr-2026", 45000, 45000, 0, 0.00, 122.05),
    "Himalaya Coatings Pvt Ltd": ("Due 18-Mar-2026, paid 15-Sep-2026, before the return due date", 90000, 90000, 0, 528.90, 7050.79),
    "Indus Gaskets": ("Disallowed, then paid next year", 70000, 70000, 0, 3125.19, 1139.15),
    "Jupiter Alloys Ltd": ("Medium is not covered", 0, 0, 0, 0.00, 0.00),
    "Kaveri Traders": ("Trader switch is on", 0, 0, 0, 0.00, 0.00),
    "Lotus Engineering": ("One bill before and one after registration", 35000, 0, 0, 1968.01, 4775.04),
    "Meera Plastics": ("Category by year", 55000, 0, 0, 907.48, 7191.03),
    "Nandi Steel Corporation": ("Declaration on file", 0, 0, 0, 0.00, 0.00),
    "Orchid Chemicals": ("No status yet", 0, 0, 0, 0.00, 0.00),
    "Pragati Moulds": ("Part payments of 40,000 and 25,000", 35000, 0, 45000, 1028.93, 4596.33),
    "Quality Bearings": ("Advance 20,000 and debit note 10,000", 60000, 0, 0, 2537.44, 8077.45),
    "Ravi Technical Services": ("TDS 2,000 and set-off 30,000", 68000, 0, 0, 1166.70, 8894.33),
    "Sagar Wires": ("Cheque of 28-Mar-2026 cleared 3-Apr-2026", 0, 0, 0, 461.10, 0.00),
    "Tulsi Rubber Works": ("Objection removed 25-Mar-2026, due and paid 9-Apr-2026", 0, 0, 0, 0.00, 0.00),
    "Udaya Electricals": ("Acceptance date missing, bill date used", 65000, 0, 0, 1310.78, 8543.95),
    "Vijay Hardware Industries": ("60,000 paid without reference, oldest first", 30000, 0, 0, 1606.42, 3937.88),
    "Warana Machines": ("GST 18,000 as ITC and machine 2,36,000", 100000, 0, 0, 10788.68, 46920.46),
    "Xpert Dies & Jigs": ("Bill of 15-Feb-2023; interest across rate changes", 0, 0, 0, 27947.73, 22832.42),
    "Yash Fasteners": ("Same bill entered twice; second ledger without PAN and with a debit balance", 25000, 0, 0, 1328.07, 3392.67),
}

# Added up by hand from the vouchers
REPORT_ANSWERS = [("Clause 22(ii): bills of covered suppliers, less debit notes", 1764000.0), ("Clause 22(iii)(a): paid in time", 372000.0), ("MSME-1, October to March: paid after 45 days", 175000.0),
                  ("MSME-1, October to March: unpaid beyond 45 days", 1107000.0), ("Ageing at 31-Mar-2026: MSME", 1287000.0), ("Section 22: paid beyond the appointed day", 340000.0),
                  ("Differences between the filings that are not explained, both years", 0.0)]


def run(say=lambda text: None):
    """[(vendor, what was tested, expected, found, passed)]"""
    items = [files.recognise(f) for f in sorted(DUMMY.glob("[1-9]*")) + sorted((DUMMY / "certificates").glob("*.pdf"))]
    if len(items) < 31:
        raise DeskError("The dummy_data folder is missing or incomplete. Install or unzip the app again.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        c = Client("selftest", Path(tmp) / "client")
        try:
            return _run(c, items, say)
        finally:
            c.close()


def _run(c, items, say):
    me = "Self-test"
    c.save_profile(PROFILE, me)
    results, found = files.load(c, items, me, say)
    bad = [r for r in results if not r[1]]
    if bad:
        raise DeskError(f"The self-test could not load {bad[0][0]}: {bad[0][2]}")
    say("Comparing with the hand-worked answers...")
    for x in found:
        vid = ven.find_vendor(c, x) if x["kind"] != ven.OTHER else None
        if vid:
            ven.accept_certificate(c, vid, x, me)
    ids = {r["name"]: r["id"] for r in c.q("SELECT id,name FROM vendors")}
    ven.add_evidence(c, ids["Udaya Electricals"], ven.CERT, DUMMY / "certificates" / "21_Udaya_Udyam.pdf", "", "", me)
    ven.save_vendor(c, ids["Udaya Electricals"], {"status": "Verified"}, me)
    ven.merge_vendors(c, ids["Yash Fasteners"], ids["Yash Fasteners (Old)"], "Same GSTIN", me)
    rules = calc.Rules([dict(code=r[0], from_date=r[1], value=r[2]) for r in STD_RULES])
    book = calc.Book(c)
    a, b = ({v["vendor"]: v for v in calc.by_vendor(calc.year_result(book, rules, fy))} for fy in ("2025-26", "2026-27"))
    show = lambda t: "disallowed {}, then allowed {}; next year {}; interest {} and {}".format(*(rupees(round(x * 100)) for x in t))
    out = []
    for name, (what, *want) in ANSWERS.items():
        x, y = a.get(name), b.get(name)
        got = [x["added"] / 100, y["allowed"] / 100, y["added"] / 100, x["interest"] / 100, y["interest"] / 100] if x and y else None
        out.append((name, what, show(want), show(got) if got else "vendor not found", got == [float(w) for w in want]))
    i = rules.interest(10_000_000, "2027-02-24", "2027-03-31")
    out.append(("Interest example", "1,00,000 due 24-Feb-2027, unpaid on 31-Mar-2027", "1,927.71", f"{i / 100:,.2f}", i == 192771))
    say("Checking the reports...")
    p, q = (reports.Pack(c, None, fy, me, rules) for fy in ("2025-26", "2026-27"))
    total, parts = reports.clause22(p)
    h, age = p.half(2), sum(x[4] for x in reports.ageing_rows(p, p.end) if x[1] == "MSME")
    found = [total / 100, parts[0][1] / 100, sum(g["a"][2] for g in h["rows"]) / 100, sum(g["a"][4] for g in h["rows"]) / 100, age / 100, reports._s22(p)["late"] / 100,
             float(len(reports.agreement_lines(p)[3]) + len(reports.agreement_lines(q)[3]))]
    for (what, want), got in zip(REPORT_ANSWERS, found):
        out.append(("Reports", what, f"{want:,.2f}", f"{got:,.2f}", want == got))
    return out
