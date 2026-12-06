"""Export a loaded Tally dataset as Zoho Books import files (CSV), optionally disguised.

Output (all CSV, UTF-8, comma separated, dates yyyy-mm-dd):
  01_Chart_of_Accounts.csv       Accountant > Chart of Accounts > gear > Import Chart of Accounts
  02_Customers.csv               Sales > Customers > More > Import Customers
  03_Vendors.csv                 Purchases > Vendors > More > Import Vendors
  04_Opening_Balances_<date>.csv Settings > Opening Balances > Import Opening Balances
  05.. Journals_<yyyy-mm>.csv    Accountant > Manual Journals > More > Import > Import Journals
  Disguise_Key_DO_NOT_UPLOAD.csv real name -> disguised name (stays on this PC)
  00_READ_ME_FIRST.txt           the steps, in order

Read-only: nothing is sent to Zoho from here. Sign convention of the dataset: Debit positive, Credit negative.
"""
import csv
import datetime as dt
import io
import re
import zipfile

# Accounts every new Zoho Books (India) organisation already has - an imported account with the same name is renamed
ZOHO_DEFAULT_ACCOUNTS = {
    "Accounts Payable", "Accounts Receivable", "Advance Tax", "Advertising And Marketing", "Automobile Expense", "Bad Debt",
    "Bank Fees and Charges", "Capital Stock", "Construction Loans", "Consultant Expense", "Contract Assets", "Cost of Goods Sold",
    "Credit Card Charges", "Depreciation And Amortisation", "Depreciation Expense", "Dimension Adjustments", "Discount",
    "Distributions", "Dividends Paid", "Drawings", "Employee Advance", "Employee Reimbursements", "Exchange Gain or Loss",
    "Furniture and Equipment", "GST Payable", "General Income", "IT and Internet Expenses", "Input CGST", "Input IGST",
    "Input SGST", "Input Tax Credits", "Interest Income", "Inventory Asset", "Investments", "Janitorial Expense", "Job Costing",
    "Labor", "Late Fee Income", "Lodging", "Materials", "Meals and Entertainment", "Merchandise", "Mortgages", "Office Supplies",
    "Opening Balance Adjustments", "Opening Balance Offset", "Other Charges", "Other Expenses", "Output CGST", "Output IGST",
    "Output SGST", "Owner's Equity", "Petty Cash", "Postage", "Prepaid Expenses", "Printing and Stationery", "Purchase Discounts",
    "Raw Materials And Consumables", "Rent Expense", "Repairs and Maintenance", "Retained Earnings",
    "Reverse Charge Tax Input but not due", "Salaries and Employee Wages", "Sales", "Shipping Charge", "Subcontractor",
    "TDS Payable", "TDS Receivable", "Tax Payable", "Telephone Expense", "Transportation Expense", "Travel Expense",
    "Uncategorized", "Undeposited Funds", "Unearned Revenue",
}

# Tally group (anywhere up the chain) -> Zoho account type; first match wins, so the most specific groups come first
TYPE_RULES = [
    ("Bank OD A/c", "Other Current Liability"), ("Bank OCC A/c", "Other Current Liability"),
    ("Bank Accounts", "Bank"), ("Cash-in-Hand", "Cash"), ("Cash-in-hand", "Cash"),
    ("Stock-in-Hand", "Stock"), ("Fixed Assets", "Fixed Asset"), ("Investments", "Other Current Asset"),
    ("Current Assets", "Other Current Asset"), ("Misc. Expenses (ASSET)", "Other Asset"),
    ("Duties & Taxes", "Other Current Liability"), ("Provisions", "Other Current Liability"),
    ("Current Liabilities", "Other Current Liability"), ("Loans (Liability)", "Long Term Liability"),
    ("Suspense A/c", "Other Current Liability"), ("Branch / Divisions", "Other Current Liability"),
    ("Capital Account", "Equity"), ("Reserves & Surplus", "Equity"),
    ("Sales Accounts", "Income"), ("Direct Incomes", "Income"), ("Indirect Incomes", "Other Income"),
    ("Purchase Accounts", "Cost Of Goods Sold"), ("Direct Expenses", "Cost Of Goods Sold"),
    ("Indirect Expenses", "Expense"),
]

GST_STATE = {  # GSTIN state code -> Zoho place-of-supply code
    "01": "JK", "02": "HP", "03": "PB", "04": "CH", "05": "UK", "06": "HR", "07": "DL", "08": "RJ", "09": "UP", "10": "BR",
    "11": "SK", "12": "AR", "13": "NL", "14": "MN", "15": "MZ", "16": "TR", "17": "ML", "18": "AS", "19": "WB", "20": "JH",
    "21": "OD", "22": "CG", "23": "MP", "24": "GJ", "26": "DN", "27": "MH", "29": "KA", "30": "GA", "31": "LD", "32": "KL",
    "33": "TN", "34": "PY", "35": "AN", "36": "TS", "37": "AD", "38": "LA", "97": "OT",
}
B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b", re.I)
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)
NOISE = {"chapter", "limited", "private", "pvt", "ltd", "the", "and", "llp", "company", "india", "trust", "foundation"}


def gstin_check(s14):
    tot, f = 0, 1
    for ch in s14:
        d = B36.index(ch) * f
        tot += d // 36 + d % 36
        f = 2 if f == 1 else 1
    return B36[(36 - tot % 36) % 36]


def fake_pan(i, kind):
    """Valid-format PAN that is obviously made up: starts with XX, keeps the holder type (C company, P person ...)."""
    a = B36[10 + (i // 26) % 26]
    b = B36[10 + i % 26]
    return "XX%s%s%s%04d%s" % (a, kind if kind and kind.isalpha() else "C", b, i % 10000, "Z")


def fake_gstin(real, i):
    st = real[:2] if real[:2].isdigit() else "27"
    pan = fake_pan(i, real[5].upper() if len(real) > 5 else "C")
    s14 = (st + pan + "1Z").upper()
    return s14 + gstin_check(s14), pan


def _fmt(a):
    return "%.2f" % round(abs(a) + 1e-9, 2)


def _csv(header, rows):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(header)
    w.writerows(rows)
    return out.getvalue()


def build_export(D, d1, d2, disguise=True):
    """Returns (files: {name: text}, summary: dict)."""
    d1, d2 = str(d1), str(d2)
    ob_date = (dt.date.fromisoformat(d1) - dt.timedelta(days=1)).isoformat()
    G = {g["name"]: g.get("parent") for g in D.get("groups", [])}

    def chain(n):
        out = []
        while n and n not in out and len(out) < 40:
            out.append(n)
            n = G.get(n)
        return out

    L = {l["name"]: l for l in D["ledgers"]}
    vouchers = [v for v in D["vouchers"] if d1 <= v["d"] <= d2 and not v.get("x")]
    used = {e["l"] for v in vouchers for e in v["e"]}
    # opening balance as at d1 = ledger opening + vouchers dated before d1 within the loaded data
    opening = {n: float(l.get("open") or 0.0) for n, l in L.items()}
    for v in D["vouchers"]:
        if v["d"] < d1 and not v.get("x"):
            for e in v["e"]:
                opening[e["l"]] = opening.get(e["l"], 0.0) + e["a"]
    rel = sorted(n for n in L if n in used or abs(opening.get(n, 0)) > 0.005)

    def party_kind(n):
        c = chain(L[n].get("parent"))
        return "C" if "Sundry Debtors" in c else "V" if "Sundry Creditors" in c else ""

    # ---------- disguise ----------
    key_rows, alias = [], {}
    parties = {"C": sorted(n for n in L if party_kind(n) == "C"), "V": sorted(n for n in L if party_kind(n) == "V")}
    for k, label in (("C", "Customer"), ("V", "Vendor")):
        for i, n in enumerate(parties[k], 1):
            alias[n] = ("%s %03d" % (label, i)) if disguise else n
    co_words = [w for w in re.findall(r"[A-Za-z]{3,}", D.get("company", "")) if w.lower() not in NOISE]
    emp = {"n": 0}

    def mask_digits(s):
        return re.sub(r"\d{6,}", lambda m: "XXXX" + m.group(0)[-4:], s)

    def ledger_alias(n):
        if n in alias:
            return alias[n]
        if not disguise:
            return n
        s = n
        for p in sorted(alias, key=len, reverse=True):     # e.g. "<member name> Advance" -> "Customer 004 Advance"
            if len(p) > 5 and p in s and alias[p] != p:
                s = s.replace(p, alias[p])
        par = L[n].get("parent") or ""
        if s == n and (re.match(r"(?i)salary payable", n) or "employee" in par.lower() or re.search(r"(?i)loan to\b", n)):
            emp["n"] += 1
            base = "Salary Payable" if re.match(r"(?i)salary payable", n) else "Employee Loan"
            s = "%s - Employee %d" % (base, emp["n"])
        for w in co_words:
            s = re.sub(r"(?i)\b%s\b" % re.escape(w), "Org", s)
        s = GSTIN_RE.sub("GSTIN-XXXX", s)
        s = PAN_RE.sub("PAN-XXXX", s)
        return mask_digits(s)

    names = {}
    for n in rel:
        a = ledger_alias(n)
        if a != n:
            key_rows.append(["Ledger" if not party_kind(n) else ("Customer" if party_kind(n) == "C" else "Vendor"), n, a])
        names[n] = a
    cc_alias = {}
    if D.get("costCentres") is not None:
        P = {c["name"]: c.get("parent") or "" for c in D.get("costCentres", [])}
        used_cc = sorted({c["n"] for v in vouchers for e in v["e"] for c in e.get("c", []) or []})
        for i, n in enumerate(used_cc, 1):
            par = P.get(n, "")
            cc_alias[n] = (("CC-%03d" % i) + (" (%s)" % par if par and par != "Primary" and par not in P else "")) if disguise else n
            if disguise:
                key_rows.append(["Cost centre", n, cc_alias[n]])

    # ---------- chart of accounts ----------
    taken = set(ZOHO_DEFAULT_ACCOUNTS)
    zname, ztype = {}, {}
    coa = []
    for n in rel:
        if party_kind(n):
            continue
        c = chain(L[n].get("parent"))
        t = "Equity" if n == "Profit & Loss A/c" else next((zt for g, zt in TYPE_RULES if g in c), "Other Current Liability")
        nm = names[n]
        if nm in taken or nm.lower() in {x.lower() for x in taken}:
            nm = nm + " - Tally"
        k = 2
        while nm.lower() in {x.lower() for x in taken}:
            nm = "%s - Tally %d" % (names[n], k)
            k += 1
        taken.add(nm)
        zname[n], ztype[n] = nm, t
        grp = L[n].get("parent") or ""
        coa.append([nm, "", t, "Tally group: %s" % (ledger_alias(grp) if grp in L else grp), "INR"])

    # ---------- contacts ----------
    states = {}
    for n in L:
        g = (L[n].get("gstin") or "").strip().upper()
        if party_kind(n) and g[:2] in GST_STATE:
            states[GST_STATE[g[:2]]] = states.get(GST_STATE[g[:2]], 0) + 1
    home = max(states, key=states.get) if states else "MH"
    contacts = {"C": [], "V": []}
    for k in ("C", "V"):
        for i, n in enumerate(parties[k], 1):
            if n not in used and abs(opening.get(n, 0)) < 0.005:
                continue
            g = (L[n].get("gstin") or "").strip().upper()
            gst, pan = "", ""
            if len(g) == 15:
                gst, pan = fake_gstin(g, i + (5000 if k == "V" else 0)) if disguise else (g, g[2:12])
            pos = GST_STATE.get(g[:2], home) if g else home
            contacts[k].append([alias[n], alias[n], "INR", "business_gst" if gst else "business_none", gst, pos, pan,
                                L[n].get("creditPeriod") or ""])
            if disguise and g:
                key_rows.append(["GSTIN of " + alias[n], g, gst])
    c_head = ["Display Name", "Company Name", "Currency Code", "GST Treatment", "GST Identification Number (GSTIN)",
              "Place of Supply", "PAN Number", "Payment Terms"]

    def scrub(t):
        t = str(t or "")
        if disguise:
            for w in co_words:
                t = re.sub(r"(?i)\b%s\b" % re.escape(w), "ORG", t)
            t = GSTIN_RE.sub("GSTIN-XXXX", PAN_RE.sub("PAN-XXXX", t))
        return t

    # ---------- opening balances: one balanced journal dated the day before the From date ----------
    j_head = ["Journal Date", "Journal Number", "Reference Number", "Notes", "Currency", "Account", "Description",
              "Contact Name", "Debit", "Credit", "Status"]
    ob, n_ob = [], 0
    for n in rel:
        a = round(opening.get(n, 0.0), 2)
        if abs(a) < 0.005:
            continue
        pk = party_kind(n)
        acct = "Accounts Receivable" if pk == "C" else "Accounts Payable" if pk == "V" else zname[n]
        ob.append([ob_date, "OPENING-1", "OPENING", "Opening balances from Tally as at %s" % ob_date, "INR", acct,
                   "Opening balance", alias.get(n, "") if pk else "", _fmt(a) if a > 0 else "", _fmt(a) if a < 0 else "", "Published"])
        n_ob += 1
    ob_diff = round(sum(round(opening.get(n, 0.0), 2) for n in rel), 2)
    if abs(ob_diff) >= 0.005:
        ob.append([ob_date, "OPENING-1", "OPENING", "Opening balances from Tally as at %s" % ob_date, "INR",
                   "Opening Balance Adjustments", "Difference in Tally opening balances", "",
                   _fmt(-ob_diff) if ob_diff < 0 else "", _fmt(ob_diff) if ob_diff > 0 else "", "Published"])

    # ---------- transactions ----------
    # Tally Payment (Dr vendor / Cr bank)  -> Zoho Payments Made
    # Tally Receipt (Dr bank / Cr customer) -> Zoho Payments Received
    # Tally Payment (Dr one expense / Cr bank) -> Zoho Expenses
    # everything else (sales, purchase/expense journals, contra, tax payments, mixed vouchers) -> Manual Journals
    VT = {t["name"]: t.get("parent") or t["name"] for t in D.get("vtypes", [])}

    def money_kind(n):
        c = chain(L[n].get("parent")) if n in L else []
        return "Cash" if "Cash-in-Hand" in c else "Bank" if ("Bank Accounts" in c or "Bank OD A/c" in c) else ""

    def is_expense(n):
        c = chain(L[n].get("parent")) if n in L else []
        return any(g in c for g in ("Indirect Expenses", "Direct Expenses", "Purchase Accounts"))

    def jlines(entries):
        lines = []
        for e in entries:
            if abs(e["a"]) < 0.005:
                continue
            pk = party_kind(e["l"])
            acct = "Accounts Receivable" if pk == "C" else "Accounts Payable" if pk == "V" else zname.get(e["l"], e["l"])
            contact = alias.get(e["l"], "") if pk else ""
            ccs = [c for c in (e.get("c") or []) if abs(c.get("a", 0)) >= 0.005]
            if ccs and abs(sum(c["a"] for c in ccs) - e["a"]) < 0.01:
                for c in ccs:
                    lines.append([acct, "Cost centre: " + cc_alias.get(c["n"], c["n"]), contact, c["a"]])
            else:
                lines.append([acct, "", contact, e["a"]])
        return lines

    def bills_of(e):
        refs = [scrub(b.get("n", "")) for b in (e.get("b") or []) if b.get("n") and str(b.get("t", "")).lower() != "on account"]
        return ("Against Tally bill " + ", ".join(mask_digits(r) for r in refs[:5])) if refs else ""

    months, unbal = {}, 0
    vpay, cpay, exps, fallback = [], [], [], []
    n_split = 0
    seen_num = {"OPENING-1"}
    p_head = ["Payment Date", "Payment Number", "Vendor Name", "Amount", "Payment Mode", "Paid Through", "Reference Number",
              "Description", "Currency Code"]
    r_head = ["Payment Date", "Payment Number", "Customer Name", "Amount", "Payment Mode", "Deposit To", "Reference Number",
              "Description", "Currency Code"]
    e_head = ["Expense Date", "Expense Account", "Amount", "Paid Through", "Reference#", "Description", "Currency Code"]

    def add_journal(v, num, vno, note, lines, target):
        nonlocal unbal
        diff = round(sum(x[3] for x in lines), 2)
        if abs(diff) >= 0.005:
            unbal += 1
            lines.append([zname.get("Round Off", "Round Off - Tally"), "Rounding difference from Tally", "", -diff])
        for acct, desc, contact, a in lines:
            target.append([v["d"], num, vno, note, "INR", acct, desc, contact,
                           _fmt(a) if a > 0 else "", _fmt(a) if a < 0 else "", "Published"])

    for v in sorted(vouchers, key=lambda v: (v["d"], v.get("t", ""), v.get("n", ""))):
        vno = scrub(v.get("n") or v.get("m") or "")
        abbr = "".join(w[0] for w in re.findall(r"[A-Za-z]+", v.get("t", ""))).upper()[:4] or "JV"
        num = base = ("%s-%s" % (abbr, vno))[:28]
        k = 2
        while num in seen_num:
            num = "%s/%d" % (base, k)
            k += 1
        seen_num.add(num)
        note = "Tally %s No. %s" % (scrub(v.get("t", "")), vno)
        if not disguise and v.get("r"):
            note += " - " + v["r"]
        nz = [e for e in v["e"] if abs(e["a"]) >= 0.005]
        bt = VT.get(v.get("t", ""), v.get("t", ""))
        banks = [e for e in nz if money_kind(e["l"])]
        rows = months.setdefault(v["d"][:7], [])
        done, pay_part = False, None
        if bt == "Payment" and len(banks) == 1 and banks[0]["a"] < 0:
            bank = banks[0]
            others = [e for e in nz if e is not bank]
            vend = [e for e in others if party_kind(e["l"]) == "V"]
            if len(vend) == 1 and vend[0]["a"] > 0 and all(e["a"] < 0 for e in others if e is not vend[0]):
                amt = -bank["a"]
                vpay.append([v["d"], num, alias[vend[0]["l"]], _fmt(amt), money_kind(bank["l"]) == "Cash" and "Cash" or "Bank Transfer",
                             zname[bank["l"]], vno, (note + ". " + bills_of(vend[0])).strip(". "), "INR"])
                pay_part = [dict(vend[0], a=amt, c=None), bank]
                rest = [dict(vend[0], a=round(vend[0]["a"] - amt, 2), c=None)] + [e for e in others if e is not vend[0]]
                if len(jlines(rest)) >= 2:
                    add_journal(v, num + "-TDS", vno, note + " (deduction part)", jlines(rest), rows)
                    n_split += 1
                done = True
            elif len(others) == 1 and others[0]["a"] > 0 and not party_kind(others[0]["l"]) and is_expense(others[0]["l"]):
                e = others[0]
                ccs = [c for c in (e.get("c") or []) if abs(c.get("a", 0)) >= 0.005]
                desc = note + (". Cost centre: " + ", ".join(cc_alias.get(c["n"], c["n"]) for c in ccs) if ccs else "")
                exps.append([v["d"], zname[e["l"]], _fmt(e["a"]), zname[bank["l"]], num, desc, "INR"])
                done = True
        elif bt == "Receipt" and len(banks) == 1 and banks[0]["a"] > 0:
            bank = banks[0]
            others = [e for e in nz if e is not bank]
            cust = [e for e in others if party_kind(e["l"]) == "C"]
            if len(cust) == 1 and cust[0]["a"] < 0 and all(e["a"] > 0 for e in others if e is not cust[0]):
                amt = bank["a"]
                cpay.append([v["d"], num, alias[cust[0]["l"]], _fmt(amt), money_kind(bank["l"]) == "Cash" and "Cash" or "Bank Transfer",
                             zname[bank["l"]], vno, (note + ". " + bills_of(cust[0])).strip(". "), "INR"])
                pay_part = [bank, dict(cust[0], a=-amt, c=None)]
                rest = [dict(cust[0], a=round(cust[0]["a"] + amt, 2), c=None)] + [e for e in others if e is not cust[0]]
                if len(jlines(rest)) >= 2:
                    add_journal(v, num + "-TDS", vno, note + " (deduction part)", jlines(rest), rows)
                    n_split += 1
                done = True
        lines = jlines(v["e"])
        if len(lines) < 2:
            continue
        if done:  # same transaction as a journal, used only if Zoho refuses the payment files
            add_journal(v, num, vno, note, jlines(pay_part) if pay_part else lines, fallback)
        else:
            add_journal(v, num, vno, note, lines, rows)
    months = {m: r for m, r in months.items() if r}

    files = {
        "01_Chart_of_Accounts.csv": _csv(["Account Name", "Account Code", "Account Type", "Description", "Currency"], coa),
        "02_Customers.csv": _csv(c_head, contacts["C"]),
        "03_Vendors.csv": _csv(c_head, contacts["V"]),
        "04_Opening_Balances_%s.csv" % ob_date: _csv(j_head, ob),
    }
    nxt = 5
    for m in sorted(months):
        files["%02d_Journals_%s.csv" % (nxt, m)] = _csv(j_head, months[m])
        nxt += 1
    for rows_, head_, label in ((vpay, p_head, "Vendor_Payments"), (cpay, r_head, "Customer_Receipts"), (exps, e_head, "Expenses")):
        if rows_:
            files["%02d_%s_%s_to_%s.csv" % (nxt, label, d1, d2)] = _csv(head_, rows_)
            nxt += 1
    if fallback:
        files["99_ONLY_IF_PAYMENT_IMPORT_FAILS_Payments_as_Journals.csv"] = _csv(j_head, fallback)
    if disguise:
        files["Disguise_Key_DO_NOT_UPLOAD.csv"] = _csv(["What", "Real name in Tally", "Name in the Zoho files"], key_rows)
    summary = {"from": d1, "to": d2, "obDate": ob_date, "accounts": len(coa), "customers": len(contacts["C"]),
               "vendors": len(contacts["V"]), "openingRows": n_ob, "openingDiff": ob_diff,
               "vouchers": sum(len({r[1] + r[0] for r in rows}) for rows in months.values()),
               "journalLines": sum(len(r) for r in months.values()), "months": sorted(months), "unbalanced": unbal,
               "costCentres": len(cc_alias), "disguised": disguise,
               "vendorPayments": len(vpay), "customerReceipts": len(cpay), "expenses": len(exps), "splitDeductions": n_split, "company": D.get("company", "")}
    files["00_READ_ME_FIRST.txt"] = readme(summary, files)
    return files, summary


def readme(s, files):
    jfiles = sorted(f for f in files if "_Journals_" in f)
    obd = dt.date.fromisoformat(s["obDate"]).strftime("%d-%b-%Y")
    return "\r\n".join([
        "TALLY -> ZOHO BOOKS SAMPLE IMPORT   (%s, %s to %s)" % ("names disguised" if s["disguised"] else "real names", s["from"], s["to"]),
        "",
        "Contents: %d accounts, %d customers, %d vendors, %d opening balances, %d manual journals (%d lines), %d vendor payments,"
        % (s["accounts"], s["customers"], s["vendors"], s["openingRows"], s["vouchers"], s["journalLines"], s["vendorPayments"]),
        "%d customer receipts, %d direct expenses, %d cost centres." % (s["customerReceipts"], s["expenses"], s["costCentres"]),
        "Never upload Disguise_Key_DO_NOT_UPLOAD.csv - it links the disguised names back to the real ones.",
        "",
        "Do the steps in this order. In every import: choose the file, keep Character Encoding UTF-8 and delimiter Comma,",
        "on 'Map Fields' check each column is matched (Zoho matches most by itself), then Next > Import.",
        "",
        "STEP 1  Opening balance date",
        "  Settings (gear, top right) > Organization Settings > Setup & Configurations > Opening Balances",
        "  Set the Opening Balance Date to %s and save." % obd,
        "",
        "STEP 2  Chart of accounts  -> 01_Chart_of_Accounts.csv",
        "  Accountant > Chart of Accounts > gear icon (top right) > Import Chart of Accounts.",
        "  Names that already exist in Zoho have ' - Tally' added, so nothing clashes.",
        "  If Zoho refuses the Bank / Cash rows, add those accounts under Banking with exactly the same names, then continue.",
        "",
        "STEP 3  Customers  -> 02_Customers.csv",
        "  Sales > Customers > More (three dots) > Import Customers.",
        "STEP 4  Vendors  -> 03_Vendors.csv",
        "  Purchases > Vendors > More > Import Vendors.",
        "  If Zoho rejects a GST Treatment value, map that column to 'Do not import' and import again.",
        "",
        "STEP 5  Opening balances  -> %s" % next(f for f in files if f.startswith("04_")),
        "  Accountant > Manual Journals > More > Import > Import Journals (same screen as step 6).",
        "  It is ONE journal dated %s holding every ledger's and every party's Tally opening balance; it balances to zero." % obd,
        "  If Zoho says the date is before the opening balance date, set the Opening Balance Date (step 1) one day earlier.",
        "",
        "STEP 6  Transactions  -> %s" % ", ".join(jfiles),
        "  Accountant > Manual Journals > More > Import > Import Journals. One file at a time, oldest month first.",
        "  Leave 'Auto-generate Journal Numbers' UNTICKED - the Journal Number keeps each Tally voucher's lines together",
        "  as one journal. Date format: yyyy-MM-dd. Sales, purchase / expense bookings, contra, tax payments and mixed vouchers are journals;",
        "  party lines go to Accounts Receivable / Payable with the contact, cost centres are in the line Description.",
        "",
        "STEP 7  Payments made to vendors  -> %s" % (next((f for f in files if "_Vendor_Payments_" in f), "(none in this period)")),
        "  Purchases > Payments Made > More (three dots) > Import Payments. Leave 'Auto-generate Payment Numbers' UNTICKED.",
        "  On Map Fields check: Vendor Name, Payment Date, Amount, Payment Mode, Paid Through (the bank / cash account),",
        "  Payment Number, Reference Number, Description. There are no Zoho bills yet, so each payment is recorded as an",
        "  advance (excess) payment to that vendor - the vendor's balance and the bank are still correct.",
        "",
        "STEP 8  Receipts from customers  -> %s" % (next((f for f in files if "_Customer_Receipts_" in f), "(none in this period)")),
        "  Sales > Payments Received > More > Import Payments. Leave auto-numbering UNTICKED.",
        "  Map Customer Name, Payment Date, Amount, Payment Mode, Deposit To (bank / cash account), Payment Number, Reference",
        "  Number, Description. With no Zoho invoices they are recorded as customer advances (unused credits).",
        "",
        "STEP 9  Direct expenses paid from bank / cash  -> %s" % (next((f for f in files if "_Expenses_" in f), "(none in this period)")),
        "  Purchases > Expenses > More > Import Expenses. Map Expense Date, Expense Account, Amount, Paid Through, Reference#.",
        "",
        "  Where a Tally payment or receipt also carried TDS or another deduction, only the bank amount is in the payment file;",
        "  the deduction part is in the monthly journal file as journal number <voucher>-TDS. Import both.",
        "",
        "  IF ZOHO REFUSES steps 7-9 (for example 'specify the invoice / bill'): skip those files and instead import",
        "  99_ONLY_IF_PAYMENT_IMPORT_FAILS_Payments_as_Journals.csv through Manual Journals (step 6 screen).",
        "  Never import both the payment files and the 99_ file - the amounts would be counted twice.",
        "",
        "STEP 10  Check in Tally Insight",
        "  Switch to Zoho Books > Load / Refresh data > From %s To %s > tick Full reload > Load from Zoho Books." % (s["from"], s["to"]),
        "  Compare the Trial Balance with the Tally company for the same dates.",
        "",
        "Known differences: GST and TDS are carried as plain ledger amounts (Zoho's GST returns will not use them),",
        "bill-wise references and stock items are not carried, narrations are replaced by the Tally voucher type and number",
        "when names are disguised.",
    ]) + "\r\n"


def build_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(files):
            z.writestr(n, files[n].encode("utf-8"))
    return buf.getvalue()
