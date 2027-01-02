"""Form 3CA / 3CB - 3CD working (AY 2026-27 format, Notification 23/2025). Drafts only: the auditor decides."""
import re
import engine, extras
from export_pdf import inr

AUTO, CHECK, FILL, OWN = "From books", "From books - verify", "Auditor to fill", "Auditor's text"
CONF = "Auditor to confirm"        # standard wording only; nothing in the books was tested

def rs(v): return "Rs. " + inr(v) if abs(v) >= 0.005 else "Nil"

def build(d, model):
    fy = d["fy_start"]
    ent = d["entity"] or d["company"] or "Entity"
    sc = d.get("scan") or {}
    scanned = bool(sc)
    tax = d.get("tax", {})
    info = tax.get("info", {})
    stock = engine.stock_values(d)
    data, cfg, m, py, _ = extras.analytics(d)
    cls = {n: engine.classify(d, n) for n in d["ledgers"]}
    L = d["ledgers"]
    def bal(n): return L[n]["cy"]
    def of(*names): return [n for n in L if cls[n] in names and (bal(n) or d["py"].get(n))]
    def total(names, sign=1): return round(sum(sign * bal(n) for n in names), 2)
    def named(rx, names): return [n for n in names if re.search(rx, n.lower())]
    def listing(names, sign=1): return "; ".join(f"{n} {rs(sign * bal(n))}" for n in names)
    nil_scan = "Not checked: vouchers have not been read. Press 'Refresh from Tally' with the company open."

    turnover = total(of("Revenue from Operations"), -1)
    purchases = total(of("Purchases"))
    gross = turnover + stock["close"] - stock["open"] - purchases - total(of("Direct Expenses"))
    net = model["pat"]
    sched = []

    # ---- cash test and 44AB ----
    t = sc.get("totals", {})
    rec, pay = t.get("cash_receipts", 0) + t.get("bank_receipts", 0), t.get("cash_payments", 0) + t.get("bank_payments", 0)
    rp = 100 * t.get("cash_receipts", 0) / rec if rec else 0.0
    pp = 100 * t.get("cash_payments", 0) / pay if pay else 0.0
    digital = scanned and rp <= 5 and pp <= 5
    limit = 10_00_00_000 if digital else 1_00_00_000
    cash_text = (f"Cash receipts {rp:.2f}% and cash payments {pp:.2f}% of totals." if scanned else nil_scan)
    if turnover > limit: applies = f"Turnover {rs(turnover)} exceeds the limit of {rs(limit)}: audit under section 44AB(a) applies."
    elif turnover > 1_00_00_000 and not scanned: applies = f"Turnover {rs(turnover)} exceeds Rs. 1 crore. Check the 5% cash test to decide applicability."
    else: applies = f"Turnover {rs(turnover)} is within the limit of {rs(limit)}; check other limbs of section 44AB (presumptive provisions) before concluding."

    # ---- partners ----
    firm = d["constitution"] in ("Partnership Firm",)
    rem, intr = total(of("Partners Remuneration")), total(of("Interest to Partners"))
    book = net + rem
    allow = (max(3_00_000, 0.9 * min(book, 6_00_000)) + 0.6 * max(0, book - 6_00_000)) if book > 0 else 3_00_000
    excess = max(0.0, rem - allow)

    # ---- schedules from vouchers ----
    cash_paid, cash_recd = sc.get("cash_paid", []), sc.get("cash_recd", [])
    def is_bank_lender(n): return bool(re.search(r"bank|finance|nbfc|\bltd\b|limited", n.lower()))
    loans = sc.get("loans", [])
    acc = {}
    for r in loans:
        if not is_bank_lender(r[1]):
            a = acc.setdefault((r[1], r[2]), 0.0); acc[(r[1], r[2])] = a + r[3]
    loan31 = [r for r in loans if not is_bank_lender(r[1]) and (r[3] >= 20000 or acc[(r[1], r[2])] >= 20000)]
    cash_loans = [r for r in loan31 if r[4] == "Cash"]
    if scanned:
        sched.append(("40A(3) Cash payments", ["Date", "Paid to / head", "Cash paid (day total)", "Voucher"], cash_paid,
                      "Per person per day above Rs. 10,000 (Rs. 35,000 for goods-carriage operators). Examine rule 6DD exceptions."))
        sched.append(("269ST Cash receipts", ["Date", "Received from", "Cash received (day total)", "Voucher"], cash_recd,
                      "Rs. 2,00,000 or more in cash from a person in a day. Also check per transaction and per event."))
        sched.append(("Cl 31 Loans", ["Date", "Lender / ledger", "Nature", "Amount", "Mode", "Voucher"], loan31,
                      "Loans / deposits of Rs. 20,000 or more, other than banks and companies identified by name. Verify PAN, address, mode and the form's nature code."))

    # ---- TDS ----
    heads = [("194C", r"contract|labour|job ?work|freight|transport|carriage|advert|printing|security|housekeep", 100000, "single 30,000 / year 1,00,000"),
             ("194J", r"professional|consult|legal|audit fee|technical|software dev", 50000, "50,000"),
             ("194I", r"\brent\b|lease rent", 600000, "50,000 per month"),
             ("194H", r"commission|brokerage", 20000, "20,000"),
             ("194A", r"interest.*(loan|unsecured|deposit)|interest on unsecured", 10000, "10,000"),
             ]
    tds_rows = []
    exp = of("Direct Expenses", "Other Expenses", "Finance Costs")
    for sec, rx, lim, text in heads:
        for n in named(rx, exp):
            if "bank" in n.lower(): continue
            if bal(n) > (30000 if sec == "194C" else lim if sec != "194I" else 50000):
                tds_rows.append([sec, n, bal(n), text, "Check party-wise payments and deduction"])
    salary = total(of("Employee Benefits"))
    if salary > 0: tds_rows.append(["192", "Salary / employee heads", salary, "Taxable salary above exemption", "Check employee-wise computation"])
    if firm and rem + intr > 20000:
        tds_rows.append(["194T", "Partners' remuneration and interest", rem + intr, "20,000 per partner", "TDS at 10% applies from 1 April 2025"])
    tds_led = sc.get("tds", {})
    sched.append(("Cl 34 TDS heads", ["Section", "Expense ledger", "Amount", "Threshold (Rs.)", "To verify"], tds_rows,
                  "Heads picked by ledger name. Thresholds are per payee; reconcile with Form 26Q / 24Q and TRACES."))
    if scanned:
        sched.append(("Cl 34 TDS ledgers", ["TDS ledger", "Deducted during year", "Paid / adjusted", "Balance at year end"],
                      [[n, v[0], v[1], -L[n]["cy"] if n in L else 0.0] for n, v in tds_led.items()], "From TDS ledgers in Duties & Taxes."))

    # ---- statutory dues (43B), MSME ----
    dues = [n for n in of("Other Current Liabilities", "Short-term Provisions", "Long-term Provisions")
            if bal(n) < 0 and re.search(r"gst|pf\b|provident|esi|professional tax|bonus|gratuity|leave|vat|cess|duty|tax payable", n.lower())
            and not re.search(r"tds|tcs|income tax", n.lower())]
    sched.append(("Cl 26 43B dues", ["Liability ledger", "Outstanding at year end", "Date paid", "Amount paid", "Paid before return due date?"],
                  [[n, -bal(n), "", "", ""] for n in dues], "Fill payment details from next year's books / challans."))
    msme = [n for n in d["msme"] if n in L and bal(n) < 0]
    sched.append(("Cl 22 MSME", ["Supplier", "Outstanding at year end", "Bill date", "Due date (15 / 45 days)", "Paid on", "Disallowable u/s 43B(h)"],
                  [[n, -bal(n), "", "", "", ""] for n in msme],
                  "Suppliers marked MSME on the Ledgers tab. Only micro and small enterprises are covered by section 43B(h); exclude traders as applicable."))

    # ---- quantities, additions, GST, ITC ----
    qty = sc.get("qty", {})
    if qty:
        sched.append(("Cl 35 Quantities", ["Stock item", "Unit", "Inward in year", "Outward in year", "Opening qty", "Closing qty", "Shortage / excess", "Yield / remarks"],
                      [[n, v[2], round(v[0], 3), round(v[1], 3), "", "", "", ""] for n, v in sorted(qty.items())],
                      "Inward and outward from stock entries in vouchers (returns and transfers included). Fill opening and closing quantity from the stock summary."))
    adds = sc.get("additions", [])
    if scanned:
        sched.append(("Cl 18 Additions", ["Date", "Asset ledger", "Amount", "Use period (if put to use on purchase)", "Voucher"], adds,
                      "Dates are voucher dates. Confirm put-to-use date, block and rate, ITC reversal and deletions."))
    gst = sc.get("gst", {})
    exp_total = round(sum(bal(n) for n in of("Purchases", "Direct Expenses", "Other Expenses", "Finance Costs")), 2)
    if scanned:
        sched.append(("Cl 44 GST breakup", ["GST status of supplier (as in Tally)", "Expenditure traced from vouchers"], [[k, v] for k, v in sorted(gst.items())],
                      f"Purchases and expenses as per books: {rs(exp_total)}. Includes capital additions; exclude salary, depreciation and money-lending items. Split registered suppliers into exempt, composition and other; reconcile with GSTR-2B."))
    itc = sc.get("itc", {})
    if itc:
        sched.append(("Cl 27 ITC", ["Input tax ledger", "Opening balance (Dr)", "Availed in year", "Utilised / reversed", "Closing balance (Dr)"],
                      [[n, L.get(n, {}).get("open", 0.0), v[0], v[1], L.get(n, {}).get("cy", 0.0)] for n, v in sorted(itc.items())], "Reconcile with GSTR-3B."))

    # ---- ratios (clause 40) ----
    pst = stock
    def pr(v, base): return f"{100 * v / base:.2f}%" if base else "-"
    prev_turn = round(sum(-d["py"].get(n, 0.0) for n in L if cls[n] == "Revenue from Operations"), 2)
    prev_gross = prev_turn + pst["py_close"] - pst["py_open"] - sum(d["py"].get(n, 0.0) for n in L if cls[n] in ("Purchases", "Direct Expenses"))
    prev_net = py["profit"] if py else 0.0
    ratios = [["Total turnover", rs(turnover), rs(prev_turn)],
              ["Gross profit / turnover", pr(gross, turnover), pr(prev_gross, prev_turn)],
              ["Net profit / turnover", pr(net, turnover), pr(prev_net, prev_turn)],
              ["Stock-in-trade / turnover", pr(stock["close"], turnover), pr(stock["py_close"], prev_turn)],
              ["Material consumed / finished goods produced", "Manufacturers: from quantity records", ""]]
    sched.append(("Cl 40 Ratios", ["Ratio", "Year", "Previous year"], ratios, "Gross profit = turnover + closing stock - opening stock - purchases - direct expenses."))

    # ---- items picked by ledger name ----
    allexp = of("Direct Expenses", "Employee Benefits", "Finance Costs", "Other Expenses", "Exceptional Items", "Tax Expense")
    penalty = named(r"penalty|\bfine\b|late fee|interest on (tds|tcs|income)|income tax|compound", allexp)
    personal = named(r"personal|donation|political|club|drawing", allexp)
    capital_exp = named(r"capital expend|construction|renovation", allexp)
    prior = of("Prior Period Items")
    pf_emp = named(r"(employee|staff).*(pf|provident|esi)|(pf|esi).*(employee)", list(L))
    bonus = named(r"bonus|commission to (staff|employee)", allexp)
    written_back = named(r"written ?back|bad debts? recover|sundry balance|remission|liabilit.*no longer", of("Other Income", "Revenue from Operations"))
    gratuity = named(r"gratuity", allexp)
    contingent = named(r"contingen", list(L))
    capital_ledgers = [n for n in L if cls[n] == "Owners Capital" and not extras.is_pl(n) and "drawing" not in n.lower()]

    C = []
    def add(no, title, text, basis="", status=CHECK): C.append([no, title, text, basis, status])
    form = tax.get("form", "3CB")
    add("1", "Name of the assessee", ent, "Client file", AUTO)
    add("2", "Address", info.get("address") or "", "", CHECK if info.get("address") else FILL)
    add("3", "PAN / Aadhaar", info.get("pan") or "", "", CHECK if info.get("pan") else FILL)
    add("4", "Indirect tax registration (GST etc.)", f"Yes. GSTIN: {info['gstin']}" if info.get("gstin") else "", "GST certificate", CHECK if info.get("gstin") else FILL)
    add("5", "Status", d["constitution"], "Client file", AUTO)
    add("6", "Previous year", f"1 April {fy} to 31 March {fy+1}", "", AUTO)
    add("7", "Assessment year", f"{fy+1}-{(fy+2) % 100:02d}", "", AUTO)
    add("8", "Relevant clause of section 44AB", applies, cash_text)
    add("8a", "Option under 115BA / BAA / BAB / BAC / BAD / BAE", "", "Return / Form 10-IEA / 10-IE", FILL)
    add("9", "Partners / members, profit sharing ratio and changes", "Partner ledgers: " + ", ".join(capital_ledgers) + ". Enter ratios and any change with date." if capital_ledgers else "", "Partnership deed", CHECK if capital_ledgers else FILL)
    add("10", "Nature of business and changes", info.get("business") or "", "Books, GST registration", CHECK if info.get("business") else FILL)
    add("11", "Books of account maintained, place, and books examined", "Cash book, bank book, sales and purchase registers, journal, ledger (computerised, TallyPrime)" + (", stock records" if qty else "") + ". Enter the address where kept and the documents examined.", "Tally")
    add("12", "Presumptive profits included in P&L", "Not identified from the books.", "Section 44AD / ADA / AE / BB etc.", CHECK)
    add("13", "Method of accounting, change, ICDS adjustments", "Mercantile system. Confirm no change from last year and report ICDS I to X adjustments, if any.", "Policies")
    add("14", "Method of valuation of closing stock and deviation u/s 145A", f"Closing stock {rs(stock['close'])}; valued at lower of cost and net realisable value (confirm, including the cost formula and treatment of taxes).", "Stock records")
    add("15", "Capital asset converted into stock-in-trade", "None identified from the books.", "Management representation")
    add("16", "Amounts not credited to P&L (refunds, claims, escalation, capital receipts)", "Check GST refunds, duty drawback, subsidies and capital receipts credited to balance sheet ledgers.", "Ledger scrutiny")
    add("17", "Land / building transferred below stamp duty value (43CA / 50C)", "Not identified from the books.", "Sale deeds")
    add("18", "Depreciation allowable (block-wise)", (f"{len(adds)} addition entr(ies), {rs(sum(a[2] for a in adds))}. See schedule. " if adds else "No fixed asset additions in vouchers. " if scanned else nil_scan + " ") + "Prepare block-wise chart with opening WDV as per last return.", "Fixed asset ledgers", CHECK if scanned else FILL)
    add("19", "Deductions u/s 32 to 35E (33AB, 35, 35AD, 35D, 35E etc.)", "None identified from the books.", "Computation")
    add("20(a)", "Bonus / commission to employees otherwise payable as profit or dividend", listing(bonus) or "No such ledger identified.", "Expense ledgers")
    add("20(b)", "Employees' PF / ESI contributions and dates of payment", (listing(pf_emp) + ". " if pf_emp else "") + "Report month-wise due date and actual payment date; delayed employee contribution is disallowable.", "Challans / ECR")
    add("21(a)", "Capital, personal, advertisement in political publications, club, penalty expenditure", "; ".join(x for x in (listing(capital_exp), listing(personal), listing(penalty)) if x) or "No ledger identified by name; scrutinise expense ledgers.", "Ledger names")
    add("21(b)", "Amounts inadmissible u/s 40(a) (TDS not deducted / not paid)", "Verify TDS on heads in schedule 'Cl 34 TDS heads'; 30% of resident payments in default is disallowable.", "TDS schedules")
    add("21(c)", "Interest, salary, remuneration u/s 40(b) / 40(ba)", (f"Remuneration {rs(rem)}, interest {rs(intr)}. Indicative book profit {rs(book)}; limit on that basis {rs(allow)}; excess {rs(excess)}. "
        "Verify deed authorisation, working partners and interest not above 12% simple.") if firm else "Not applicable to this constitution.", "P&L; deed", CHECK if firm else AUTO)
    add("21(d)", "Disallowance u/s 40A(3) / 40A(3A) - cash payments", (f"{len(cash_paid)} case(s) of cash above Rs. 10,000 in a day, {rs(sum(r[2] for r in cash_paid))}. Examine rule 6DD." if cash_paid else "No cash payment above Rs. 10,000 per person per day found in vouchers.") if scanned else nil_scan, "Vouchers", CHECK if scanned else FILL)
    add("21(e)", "Provision for gratuity not allowable u/s 40A(7)", listing(gratuity) or "None identified.", "Ledger")
    add("21(f)", "Sum paid as employer not allowable u/s 40A(9)", "None identified.", "Ledger")
    add("21(g)", "Contingent liabilities debited to P&L", listing(contingent) or "None identified.", "Ledger")
    add("21(h)", "Deduction inadmissible u/s 14A", "Check if exempt income exists.", "Computation")
    add("21(i)", "Interest inadmissible under proviso to 36(1)(iii)", "Check borrowing used for assets not yet put to use.", "Loan use")
    add("22", "MSMED Act: interest inadmissible u/s 23 and amounts inadmissible u/s 43B(h)", f"{len(msme)} MSME supplier(s), {rs(-total(msme))} outstanding at year end. Report total payable, paid within time, not paid in time and the disallowance." if msme else "No supplier is marked MSME. Obtain Udyam status of suppliers and mark them on the Ledgers tab.", "Ledgers; Udyam", CHECK if msme else FILL)
    add("23", "Payments to persons specified u/s 40A(2)(b)", "List each related person, relation, PAN, nature and amount, and comment on reasonableness. Partners: " + (", ".join(capital_ledgers) or "-") + ".", "Related party list", FILL)
    add("24", "Deemed profits u/s 32AC / 33AB / 33ABA / 33AC", "None identified.", "Computation")
    add("25", "Profit chargeable u/s 41", listing(written_back, -1) or "No written-back ledger identified; check creditors written back.", "Income ledgers")
    add("26", "Sums referred to in section 43B", f"{len(dues)} statutory / employee liability ledger(s), {rs(-total(dues))} outstanding. Fill payment dates in schedule; state whether passed through P&L." if dues else "No 43B liability identified at year end.", "Balance sheet")
    add("27(a)", "CENVAT / input tax credit availed and utilised", "See schedule 'Cl 27 ITC'." if itc else "Input tax ledgers not identified; fill from GST returns.", "Duties ledgers", CHECK if itc else FILL)
    add("27(b)", "Prior period income / expenditure", listing(prior) or "No prior period ledger in the books.", "Ledger")
    add("28 / 29", "Omitted from Form 3CD (Notification 23/2025)", "Not applicable.", "", AUTO)
    add("29A", "Advance forfeited, chargeable u/s 56(2)(ix)", "None identified.", "Management representation")
    add("29B", "Receipts chargeable u/s 56(2)(x)", "None identified.", "Management representation")
    add("30", "Hundi borrowing / repayment otherwise than by account payee cheque (69D)", "None identified.", "Loan ledgers")
    add("30A", "Secondary adjustment u/s 92CE", "Not applicable unless there are international / specified domestic transactions.", "")
    add("30B", "Interest limitation u/s 94B", "Not applicable (applies to Indian companies / PEs of foreign companies).", "", AUTO)
    add("30C", "Impermissible avoidance arrangement (GAAR)", "None identified.", "Management representation")
    add("31(a),(b)", "Loans / deposits and specified sums accepted (269SS)", (f"{sum(1 for r in loan31 if r[2]=='Accepted')} acceptance entr(ies); {sum(1 for r in cash_loans if r[2]=='Accepted')} in cash. See schedule 'Cl 31 Loans'." if scanned else nil_scan), "Vouchers", CHECK if scanned else FILL)
    add("31(ba)-(bd)", "Receipts / payments of Rs. 2 lakh or more otherwise than by prescribed modes (269ST)", (f"{len(cash_recd)} cash receipt case(s) of Rs. 2,00,000 or more. Check cash payments of that size in schedule '40A(3)' too." if scanned else nil_scan), "Vouchers", CHECK if scanned else FILL)
    add("31(c)-(e)", "Repayment of loans / deposits / specified advance (269T)", (f"{sum(1 for r in loan31 if r[2]!='Accepted')} repayment entr(ies); {sum(1 for r in cash_loans if r[2]!='Accepted')} in cash." if scanned else nil_scan), "Vouchers", CHECK if scanned else FILL)
    add("32", "Brought forward loss / depreciation; change in shareholding; speculation loss", "", "Last return / assessment orders", FILL)
    add("33", "Deductions under Chapter VI-A / III (10AA)", "", "Computation; donation receipts", FILL)
    add("34(a)", "TDS / TCS: section-wise details", "See schedules. Reconcile with quarterly statements." + ("" if tds_led else " No TDS ledger with entries found: examine non-deduction."), "Books; TRACES")
    add("34(b)", "TDS / TCS statements filed in time", "", "TRACES", FILL)
    add("34(c)", "Interest u/s 201(1A) / 206C(7)", listing(named(r"interest.*(tds|tcs)", allexp)) or "No ledger identified; check TRACES demand.", "TRACES")
    add("35", "Quantitative details of goods / raw material / finished products", f"{len(qty)} stock item(s) with movement. See schedule 'Cl 35 Quantities'." if qty else ("No stock entries in vouchers: state that quantity records are not maintained, if so." if scanned else nil_scan), "Tally inventory", CHECK if qty else FILL)
    add("36", "Tax on distributed profits (domestic company)", "Not applicable to a non-corporate assessee.", "", AUTO)
    add("36A", "Deemed dividend u/s 2(22)(e)", "Check loans received from closely held companies where the assessee has substantial interest.", "Loan ledgers")
    add("36B", "Amount received on buy-back of shares", "Check investment ledgers; none identified.", "Investments")
    add("37", "Cost audit", "Not applicable / enter details.", "", FILL)
    add("38", "Audit under Central Excise Act", "Not applicable / enter details.", "", FILL)
    add("39", "Audit of service tax", "Not applicable / enter details.", "", FILL)
    add("40", "Turnover, GP, NP, stock and material ratios (two years)", "; ".join(f"{a}: {b} (previous {c or '-'})" for a, b, c in ratios[:4]), "Financial statements", CHECK if py else FILL)
    add("41", "Demand raised / refund issued under other tax laws", "", "GST and other portals / orders", FILL)
    add("42", "Form 61 / 61A / 61B statements", "", "Insight portal; check SFT applicability (cash sales above limits)", FILL)
    add("43", "Country-by-country report (section 286)", "Not applicable.", "", CHECK)
    add("44", "Break-up of total expenditure by GST registration of suppliers", f"Expenditure as per books {rs(exp_total)}. See schedule 'Cl 44 GST breakup'." if scanned else nil_scan, "Vouchers; GSTR-2B", CHECK if scanned else FILL)
    for c in C:
        if c[0] in ("11", "12", "13", "15", "16", "17", "19", "21(b)", "21(f)", "21(h)", "21(i)", "24", "29A", "29B", "30", "30A", "30C", "36A", "36B", "43"):
            c[4] = CONF
    for c in C:                                   # the auditor's own wording wins
        own = tax.get("clauses", {}).get(c[0], "").strip()
        if own: c[2], c[4] = own, OWN

    # ---- key points straight from the books ----
    points = [("Tax audit applicability and 5% cash test", applies + " " + cash_text, "High" if turnover > limit else "Medium")]
    if scanned:
        n = len(cash_paid) + len(cash_recd) + len(cash_loans)
        points.append(("Cash transactions (40A(3), 269SS, 269T, 269ST)",
            f"Cash payments above Rs. 10,000: {len(cash_paid)} ({rs(sum(r[2] for r in cash_paid))}). Cash receipts of Rs. 2 lakh or more: {len(cash_recd)} ({rs(sum(r[2] for r in cash_recd))}). Loan entries in cash: {len(cash_loans)}.", "High" if n else "Low"))
    else:
        points.append(("Cash transactions (40A(3), 269SS, 269T, 269ST)", nil_scan, "Medium"))
    if firm and (rem or intr):
        points.append(("Partners: 40(b) limit and TDS u/s 194T", f"Remuneration {rs(rem)} against an indicative limit of {rs(allow)}; excess {rs(excess)}. TDS u/s 194T applies to remuneration and interest above Rs. 20,000 per partner.", "High" if excess else "Medium"))
    elif dues or msme:
        points.append(("43B / 43B(h) items", f"Statutory dues outstanding {rs(-total(dues))}; MSME dues {rs(-total(msme))}. Verify payment within time.", "Medium"))
    rev = model.get("reverse", {})
    flags = [[n, L[n].get("group", ""), rev[n][0], round(abs(L[n]["cy"]), 2), "Dr" if L[n]["cy"] > 0 else "Cr", "Obtain confirmation; check for misposting"]
             for n in sorted(rev, key=str.lower) if abs(L[n]["cy"]) > 0.005]
    if flags:
        shown = "; ".join(f"{r[0]} {rs(r[3])} {r[4]} (normally {r[2]})" for r in flags[:10]) + ("; and others" if len(flags) > 10 else "")
        points.append(("RED FLAG: balances opposite to normal nature", f"{len(flags)} ledger(s): {shown}. Obtain confirmations and check for misposting.", "High"))
        sched.append(("Red flag - reverse balances", ["Ledger", "Tally group", "Normal balance", f"Balance 31-3-{fy + 1}", "Dr/Cr", "Audit action"], flags,
                      "Balances opposite to their normal nature. Verify each one before signing."))

    # ---- audit working programme ----
    P = [[a, b, c, "", "", ""] for a, b, c in (
        ("Planning", "Engagement letter, independence, UDIN, predecessor communication", "To be done"),
        ("Opening balances", "Agree opening balances with last signed statements", "To be done"),
        ("Trial balance", "Agree statements to Tally trial balance", "Balance Sheet tallies" if all(abs(x) < .5 for x in model["diff"]) else "DOES NOT TALLY"),
        ("Revenue", "Reconcile turnover with GSTR-1 / 3B and e-invoices; cut-off", f"Turnover per books {rs(turnover)}"),
        ("Purchases", "Reconcile with GSTR-2B; vouch major invoices", f"Purchases per books {rs(purchases)}"),
        ("Stock", "Physical verification certificate, valuation and quantity tally", f"Closing stock {rs(stock['close'])}"),
        ("Cash and bank", "Cash count certificate, bank reconciliation, negative cash", rs(total(of('Cash & Bank')))),
        ("Receivables / payables", "Balance confirmations and ageing; review reverse balances", f"{len(rev)} reverse balance(s)"),
        ("Loans", "Confirmations, PAN, source and interest; mode of receipt and repayment", f"{len(loan31)} entries" if scanned else "Not checked"),
        ("Fixed assets", "Invoices, put-to-use evidence, depreciation chart", f"{len(adds)} addition(s)" if scanned else "Not checked"),
        ("Expenses", "Vouch large, round-sum and cash expenses; personal and capital items", f"{len(cash_paid)} cash case(s)" if scanned else "Not checked"),
        ("Statutory dues", "GST, TDS, PF, ESI returns and challans", f"{len(dues)} outstanding ledger(s)"),
        ("Completion", "Management representation, subsequent events, signing", "To be done"))]
    P = [[a, b, c, "", "", ""] for a, b, c, *_ in P]
    return dict(entity=ent, fy=fy, form=form, clauses=C, points=points, schedules=sched, programme=P, scanned=scanned,
                report=audit_report(d, ent, fy, form))

def audit_report(d, ent, fy, form):
    s = d["sign"]; bs = f"31 March {fy+1}"
    head = f"Form No. {form} - draft"
    if form == "3CA":
        body = [f"The accounts of {ent} for the year ended {bs} have been audited by (name of auditor) under (name of the law). A copy of that audit report and of the audited Balance Sheet and Statement of Profit and Loss is annexed.",
                "The statement of particulars required under section 44AB is annexed in Form No. 3CD. In our opinion and to the best of our information, the particulars given are true and correct, subject to the following observations / qualifications:"]
    else:
        body = [f"We have examined the Balance Sheet of {ent} as at {bs} and the Statement of Profit and Loss for the year ended on that date, annexed to this report.",
                "We certify that the Balance Sheet and the Statement of Profit and Loss are in agreement with the books of account maintained at (address).",
                "(a) Observations / comments / discrepancies / inconsistencies, if any: ",
                "(b) Subject to the above: we have obtained all information and explanations necessary for the audit; proper books of account have been kept; and the accounts, read with the notes, give a true and fair view of the state of affairs as at the above date and of the profit or loss for the year.",
                "The statement of particulars required under section 44AB is annexed in Form No. 3CD. In our opinion the particulars given are true and correct, subject to the following observations / qualifications:"]
    sign = [f"For {s['firm'] or '____________________'}, Chartered Accountants", f"Firm Regn. No.: {s['frn']}",
            f"{s['member'] or '(Name of member)'}, M. No.: {s['mno']}", f"UDIN: {s['udin']}", f"Place: {s['place']}    Date: {s['date']}"]
    return [head] + body + [""] + sign

def note_for_year(fy):
    return ("" if fy <= 2025 else "Tax year 2026-27 onwards is governed by the Income-tax Act, 2025 and Form No. 26. "
            "This working follows Form 3CD (AY 2026-27 and earlier); use it only for data collection.")

# ---------------- exports ----------------
def tables(w):
    """[(sheet name, column widths, header, rows, note)] shared by Excel and PDF."""
    out = [("Key points", [6, 42, 110, 10], ["No.", "Point", "What the books show", "Priority"],
            [[i, a, b, c] for i, (a, b, c) in enumerate(w["points"], 1)], note_for_year(w["fy"])),
           ("Audit report draft", [140], [f"Form {w['form']}"], [[x] for x in w["report"]], "Draft wording; check against the form on the e-filing portal before signing."),
           ("Form 3CD", [12, 40, 72, 20, 18, 24], ["Clause", "Particulars", "Reporting detail (draft)", "Source", "Status", "Auditor remarks"],
            [c + [""] for c in w["clauses"]], "Status 'From books - verify' means drafted from ledgers / vouchers and not yet verified.")]
    for name, head, rows, note in w["schedules"]:
        width = [max(12, min(44, 2 + max([len(str(head[i]))] + [len(str(r[i])) for r in rows]))) for i in range(len(head))]
        out.append((name, width, head, rows or [["No entries"] + [""] * (len(head) - 1)], note))
    out.append(("Audit working", [22, 62, 34, 12, 14, 14], ["Area", "Procedure", "Position from books", "WP ref", "Done by", "Reviewed by"], w["programme"], ""))
    return out

def export_excel(w, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    wb = Workbook(); wb.remove(wb.active)
    line = Side(style="thin", color="999999")
    for name, widths, head, rows, note in tables(w):
        ws = wb.create_sheet(re.sub(r"[\\/*?:\[\]]", "-", name)[:31])
        for i, wd in enumerate(widths): ws.column_dimensions[chr(65 + i)].width = wd
        ws.append([f"{w['entity']} - Tax audit AY {w['fy']+1}-{(w['fy']+2) % 100:02d} - {name}"]); ws["A1"].font = Font(name="Arial", size=12, bold=True)
        ws.append([note] if note else []); ws["A2"].font = Font(name="Arial", size=9, italic=True)
        ws.append(head)
        for r in rows: ws.append(list(r))
        for r in ws.iter_rows(min_row=3):
            for c in r:
                c.border = Border(left=line, right=line, top=line, bottom=line)
                c.alignment = Alignment(wrap_text=True, vertical="top")
                c.font = Font(name="Arial", size=10, bold=c.row == 3)
                if isinstance(c.value, float): c.number_format = "#,##0.00"
                if isinstance(c.value, str) and c.value.startswith("="): c.data_type = "s"
                if c.row == 3: c.fill = PatternFill("solid", fgColor="D9E1F2")
                elif c.value == FILL or c.value == "High": c.fill = PatternFill("solid", fgColor="FFF2AB")
        ws.freeze_panes = "A4"; ws.print_title_rows = "3:3"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4; ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0; ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)

def export_pdf(w, path):
    from xml.sax.saxutils import escape
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, PageBreak
    from export_pdf import fonts
    F, FB = fonts()
    p = ParagraphStyle("p", fontName=F, fontSize=8.5, leading=11)
    b = ParagraphStyle("b", parent=p, fontName=FB)
    h = ParagraphStyle("h", parent=b, fontSize=12, leading=16, spaceAfter=4)
    width = landscape(A4)[0] - 24 * mm
    story = []
    for i, (name, widths, head, rows, note) in enumerate(tables(w)):
        if i: story.append(PageBreak())
        story.append(Paragraph(escape(f"{w['entity']} - Tax audit AY {w['fy']+1}-{(w['fy']+2) % 100:02d} - {name}"), h))
        if note: story.append(Paragraph(escape(note), ParagraphStyle("n", parent=p, spaceAfter=5)))
        def cell(v, st=p): return Paragraph(escape(inr(v) if isinstance(v, float) else str(v)), st)
        data = [[cell(x, b) for x in head]] + [[cell(x) for x in r] for r in rows]
        total = sum(widths)
        scale = min(width / total, 2.6 * mm)
        story.append(Table(data, colWidths=[x * scale for x in widths], repeatRows=1, style=TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E1F2")),
            ("VALIGN", (0, 0), (-1, -1), "TOP")])))
    def foot(c, doc):
        c.setFont(F, 7.5); c.drawCentredString(landscape(A4)[0] / 2, 7 * mm, f"Page {doc.page}")
    SimpleDocTemplate(path, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=13 * mm).build(story, onFirstPage=foot, onLaterPages=foot)
