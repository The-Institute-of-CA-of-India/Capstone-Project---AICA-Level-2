"""Reads Tally vouchers once and keeps only the facts needed for the tax audit working."""
import re

def entries(v, amount):
    """[(ledger, amount Dr+)] of a voucher, including ledger allocations inside item invoices."""
    def pair(e): return ((e.findtext("LEDGERNAME") or "").strip(), amount(e.findtext("AMOUNT")))
    rows = [pair(e) for e in (v.findall("ALLLEDGERENTRIES.LIST") or v.findall("LEDGERENTRIES.LIST"))]
    if abs(sum(a for _, a in rows)) > 0.5:            # item invoice: sales / purchase ledger sits under the stock lines
        for inv in v.findall("ALLINVENTORYENTRIES.LIST") or v.findall("INVENTORYENTRIES.LIST"):
            rows += [pair(e) for e in inv.findall("ACCOUNTINGALLOCATIONS.LIST")]
    return [(n, a) for n, a in rows if n and a]

def fmt(day): return f"{day[6:8]}-{day[4:6]}-{day[:4]}" if len(day) == 8 else day

def kind(L):
    up = " ".join(L.get("chain", [])).upper()
    if "CASH-IN-HAND" in up or "CASH IN HAND" in up: return "cash"
    if "BANK OD" in up or "BANK OCC" in up or "BANK ACCOUNTS" in up: return "bank"
    if "LOANS (LIABILITY)" in up or "SECURED LOAN" in up or "UNSECURED LOAN" in up: return "loan"
    if "FIXED ASSET" in up: return "asset"
    if "CAPITAL ACCOUNT" in up: return "capital"
    if "DUTIES" in up: return "duty"
    if "SUNDRY CREDITOR" in up or "SUNDRY DEBTOR" in up: return "party"
    if "PURCHASE" in up or "EXPENSE" in up: return "expense"
    return "other"

def scan(vouchers, ledgers, frm, to, amount):
    k = {n: kind(L) for n, L in ledgers.items()}
    tot = dict(cash_receipts=0.0, bank_receipts=0.0, cash_payments=0.0, bank_payments=0.0)
    paid, recd = {}, {}             # (date, party) -> cash amount
    loans, additions, tds, itc, qty, gst = [], [], {}, {}, {}, {}
    dep = {}                        # asset ledger -> depreciation booked in vouchers
    party = {}                      # ledger -> [date, amount Dr+] for ageing
    count = 0
    for v in vouchers:
        if (v.findtext("ISCANCELLED") or "").strip() == "Yes" or (v.findtext("ISOPTIONAL") or "").strip() == "Yes": continue
        day = (v.findtext("DATE") or "").strip()
        if day and not frm <= day <= to: continue
        ref = f"{(v.findtext('VOUCHERTYPENAME') or '').strip()} {(v.findtext('VOUCHERNUMBER') or '').strip()}".strip()
        rows = entries(v, amount)
        count += 1
        money = [(n, a) for n, a in rows if k.get(n) in ("cash", "bank")]
        other = [(n, a) for n, a in rows if k.get(n) not in ("cash", "bank")]
        cash_in = sum(a for n, a in money if k[n] == "cash" and a > 0)
        cash_out = -sum(a for n, a in money if k[n] == "cash" and a < 0)
        if other and money:                                   # a contra entry is neither receipt nor payment
            tot["cash_receipts"] += cash_in; tot["cash_payments"] += cash_out
            tot["bank_receipts"] += sum(a for n, a in money if k[n] == "bank" and a > 0)
            tot["bank_payments"] -= sum(a for n, a in money if k[n] == "bank" and a < 0)
            drs = [(n, a) for n, a in other if a > 0]; crs = [(n, -a) for n, a in other if a < 0]
            for total_cash, side, book in ((cash_out, drs, paid), (cash_in, crs, recd)):
                if total_cash <= 0 or not side: continue
                whole = sum(a for _, a in side)
                parties = [(n, a) for n, a in side if k.get(n) == "party"]
                if len(parties) == 1: side, whole = parties, parties[0][1]    # an invoice: tax lines follow the party
                for n, a in side:
                    r = book.setdefault((day, n), [0.0, []])
                    r[0] += total_cash * a / whole; r[1].append(ref)
        if any(a > 0 and k.get(n) != "asset" and re.search(r"deprec|amorti[sz]", n, re.I) for n, a in rows):
            for n, a in rows:
                if k.get(n) == "asset" and a < 0: dep[n] = round(dep.get(n, 0.0) - a, 2)
        mode = "Cash" if cash_in or cash_out else "Bank (verify account payee / electronic)" if money else "Journal / adjustment"
        for n, a in rows:
            kd = k.get(n)
            if kd == "party" and day: party.setdefault(n, []).append([day, round(a, 2)])
            if kd == "loan": loans.append([fmt(day), n, "Accepted" if a < 0 else "Repaid / debited", round(abs(a), 2), mode, ref])
            if kd == "asset" and a > 0: additions.append([fmt(day), n, round(a, 2), "Less than 180 days" if day > f"{frm[:4]}1003" else "180 days or more", ref])
            low = n.lower()
            if kd == "duty" and ("tds" in low or "tax deducted" in low):
                t = tds.setdefault(n, [0.0, 0.0]); t[0 if a < 0 else 1] += abs(a)
            elif kd == "duty" and re.search(r"input|\bitc\b|credit ledger", low):
                t = itc.setdefault(n, [0.0, 0.0]); t[0 if a > 0 else 1] += abs(a)
        # GST status of the supplier against each expense / purchase debit (clause 44)
        spend = sum(a for n, a in rows if k.get(n) in ("expense", "asset"))
        if spend > 0:
            sup = next((n for n, a in rows if a < 0 and k.get(n) == "party"), None)
            typ = (ledgers[sup].get("gst") if sup else "") or "Status not recorded"
            gst[typ] = gst.get(typ, 0.0) + spend
        for inv in v.findall("ALLINVENTORYENTRIES.LIST") or v.findall("INVENTORYENTRIES.LIST"):
            item = (inv.findtext("STOCKITEMNAME") or "").strip()
            text = (inv.findtext("ACTUALQTY") or inv.findtext("BILLEDQTY") or "").split("=")[0]
            m = re.search(r"-?[\d,]+(?:\.\d+)?", text)
            if not item or not m: continue
            q = abs(float(m.group().replace(",", "")))
            unit = text[m.end():].strip()[:12]
            r = qty.setdefault(item, [0.0, 0.0, unit])
            r[0 if (inv.findtext("ISDEEMEDPOSITIVE") or "").strip() == "Yes" else 1] += q
    def over(book, limit, inclusive=False):
        out = [[fmt(day), n, round(v[0], 2), ", ".join(v[1][:4])] for (day, n), v in sorted(book.items())
               if (v[0] >= limit if inclusive else v[0] > limit)]
        return out
    return dict(vouchers=count, totals={x: round(y, 2) for x, y in tot.items()},
                cash_paid=[r for r in over(paid, 10000) if k.get(r[1]) not in ("capital", "loan", "duty")],
                cash_recd=[r for r in over(recd, 200000, True) if k.get(r[1]) != "capital"],
                loans=loans, additions=additions, tds=tds, itc=itc, party=party, dep=dep, qty=qty, gst={x: round(y, 2) for x, y in gst.items()})
