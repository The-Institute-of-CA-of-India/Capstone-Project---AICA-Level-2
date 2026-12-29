"""Calculation engine and reconciliation checks.

Every figure that reaches Annexure A, the MRL or the report comes from compute().
"""
from decimal import Decimal

from .schema import (HEADS, HEAD_ADMIN, SECTIONS, REVIEW_DOC_TYPES)
from .util import (D, r0, r2, to_date, fy_label, next_fy_label, inr,
                   PAN_RE, GSTIN_RE, CSR1_RE, UDIN_RE, IFSC_RE)

TOL = Decimal("1.00")  # rupee tolerance for rounding


def line_total(l):
    return D(l.get("taxable")) + D(l.get("cgst")) + D(l.get("sgst")) + D(l.get("igst"))


def fee_amount(p):
    d = p["donor"]
    if str(d.get("fee_mode", "")).startswith("Rate"):
        return r0(D(d.get("fee_rate")) / 100 * D(d.get("fee_base")) * D(d.get("fee_months")) / 12)
    return r0(d.get("fee_amount"))


def spend_basis_paid(p):
    return str(p["funds"].get("spend_basis", "")).startswith("Paid")


def compute(p):
    r = {}
    pr, fu = p["project"], p["funds"]
    ps, pe = to_date(pr.get("period_start")), to_date(pr.get("period_end"))
    r["fy"] = fy_label(ps) if ps else ""
    r["next_fy"] = next_fy_label(r["fy"])
    r["paid_basis"] = spend_basis_paid(p)

    budget = p["budget"]
    codes = {b["code"] for b in budget if b.get("code")}
    head_of = {b["code"]: b.get("head") for b in budget if b.get("code")}

    # ---- vouching lines -----------------------------------------------------
    lines = []
    for i, l in enumerate(p["vouching"], 1):
        tot = line_total(l)
        paid = D(l.get("paid_amt"))
        excl = bool(l.get("excluded"))
        counted = Decimal(0) if excl else (paid if r["paid_basis"] else tot)
        lines.append({"n": i, "total": tot, "paid": paid, "pending": tot - paid,
                      "excluded": excl, "counted": counted, "src": l})
    r["lines"] = lines
    live = [x for x in lines if not x["excluded"]]

    by_code = {}
    for x in live:
        c = x["src"].get("code", "")
        b = by_code.setdefault(c, {"invoices": Decimal(0), "paid": Decimal(0), "counted": Decimal(0)})
        b["invoices"] += x["total"]
        b["paid"] += x["paid"]
        b["counted"] += x["counted"]
    r["by_code"] = by_code

    # ---- admin reconciliation (V18) ------------------------------------------
    total_admin = D(fu.get("total_admin_annual"))
    months = D(fu.get("admin_months"))
    admin_prop = r2(total_admin * months / 12)
    admin_annex2 = sum((D(b.get(q)) for b in budget if b.get("head") == HEAD_ADMIN
                        for q in ("q1", "q2", "q3", "q4")), Decimal(0))
    r["admin"] = {"total": total_admin, "months": months, "proportionate": admin_prop,
                  "annex2": r2(admin_annex2), "diff": r2(admin_prop - admin_annex2)}

    # ---- summary per budget code ---------------------------------------------
    summary = []
    for b in budget:
        c = b.get("code")
        if not c:
            continue
        annex2 = sum((D(b.get(q)) for q in ("q1", "q2", "q3", "q4")), Decimal(0))
        v = by_code.get(c, {"invoices": Decimal(0), "paid": Decimal(0), "counted": Decimal(0)})
        invoices = admin_prop if b.get("head") == HEAD_ADMIN else v["invoices"]
        summary.append({"code": c, "name": b.get("name", ""), "invoices": r2(invoices), "annex2": r2(annex2),
                        "paid": r2(v["paid"]), "pending": r2(annex2 - v["paid"]), "diff": r2(invoices - annex2),
                        "remark": b.get("remark", ""), "reply": b.get("reply", ""),
                        "budget": D(b.get("budget")), "head": b.get("head")})
    r["summary"] = summary
    r["tot_invoices"] = sum((s["invoices"] for s in summary), Decimal(0))
    r["tot_annex2"] = sum((s["annex2"] for s in summary), Decimal(0))
    r["tot_paid"] = sum((s["paid"] for s in summary), Decimal(0))
    r["tot_budget"] = sum((s["budget"] for s in summary), Decimal(0))

    # ---- Statement B -----------------------------------------------------------
    heads = {h: Decimal(0) for h in HEADS if h != HEAD_ADMIN}
    for c, v in by_code.items():
        h = head_of.get(c)
        if h in heads:
            heads[h] += v["counted"]
    r["heads_exact"] = dict(heads)
    heads = {h: r0(v) for h, v in heads.items()}
    r["heads"] = heads
    r["total_spent"] = sum(heads.values(), Decimal(0))
    r["fee"] = fee_amount(p)

    opening = sum((D(o.get("amount")) for o in p["opening"]), Decimal(0))
    receipts = sum((D(x.get("amount")) for x in p["receipts"]), Decimal(0))
    refunds = D(fu.get("refunds"))
    r["opening"], r["receipts"], r["refunds"] = opening, receipts, refunds
    r["fund_after_fee"] = opening + receipts - r["fee"]
    r["balance_row4"] = r["fund_after_fee"] - r["total_spent"] - refunds
    r["excess_income"] = Decimal(0)
    r["closing"] = r["balance_row4"] - r["excess_income"]   # negative = excess spent

    # ---- Statement A -----------------------------------------------------------
    fy = r["fy"]
    phased = next((D(x.get("amount")) for x in p["phasing"] if (x.get("fy") or "").strip() == fy), None)
    r["A"] = {
        "budget_total": D(pr.get("budget_total")), "budget_period": phased,
        "received_till_date": D(fu.get("received_prior")) + receipts,
        "adv_received_prior": D(fu.get("adv_received_prior")), "receipt_year": receipts,
        "available": opening + receipts, "actual": r["fee"] + r["total_spent"],
        "adv_paid_prior": D(fu.get("adv_paid_prior")),
        "corpus": ("Not Applicable" if not p["project"].get("corpus")
                   else (pr.get("corpus_status") or "Corpus received - status to be stated")),
        "closing": r["closing"],
    }
    r["commitments"] = sum((D(c.get("amount")) for c in p["commitments"] if c.get("kind") == "Commitment"),
                           Decimal(0))
    r["checks"] = run_checks(p, r)
    r["fails"] = [c for c in r["checks"] if c["status"] == "FAIL"]
    r["ready"] = not r["fails"]
    return r


# ----- checks --------------------------------------------------------------------
def _missing_required(p):
    out = []
    for sec, (title, fields) in SECTIONS.items():
        for key, label, typ, _c, req in fields:
            need = req is True or (isinstance(req, str) and bool(p[sec].get(req)))
            if not need or typ == "bool":
                continue
            v = p[sec].get(key)
            if v is None or str(v).strip() == "":
                out.append(f"{title}: {label}")
    return out


def _list(items, n=8):
    items = list(items)
    s = "; ".join(items[:n])
    return s + (f" ... (+{len(items) - n} more)" if len(items) > n else "")


def run_checks(p, r):
    ck = []

    def add(title, status, detail="", gate="all"):
        ck.append({"title": title, "status": status, "detail": detail, "gate": gate})

    pr, e, en, mg, fu = p["project"], p["entity"], p["engagement"], p["mgmt"], p["funds"]
    ps, pe = to_date(pr.get("period_start")), to_date(pr.get("period_end"))
    ds, de = to_date(pr.get("start")), to_date(pr.get("end"))
    budget_codes = {b["code"] for b in p["budget"] if b.get("code")}

    # 1. Required data
    miss = _missing_required(p)
    add("Required client / firm data complete",
        "FAIL" if miss else "PASS", f"{len(miss)} missing: " + _list(miss) if miss else "All required fields present.")

    # 2. Structure
    if not p["budget"]:
        add("Budget lines loaded (P7)", "FAIL", "No budget lines. Import or enter the budget.")
    unmapped = [b["code"] for b in p["budget"] if b.get("code") and not b.get("head")]
    add("Every budget code mapped to a Statement B head (P8)", "FAIL" if unmapped else "PASS",
        "Unmapped: " + ", ".join(unmapped) if unmapped else "All mapped.")
    bad_codes = sorted({x["src"].get("code", "") or "(blank)" for x in r["lines"]
                        if x["src"].get("code", "") not in budget_codes})
    add("Vouching codes exist in budget (V1)", "FAIL" if bad_codes else "PASS",
        "Unknown codes: " + ", ".join(bad_codes) if bad_codes else "OK")
    if r["A"]["budget_period"] is None:
        add("Phased budget for reporting year (P6, item 4b)", "FAIL",
            f"No phasing row for FY {r['fy'] or '?'}; Statement A 4b cannot be stated. Enter it in Funds > Budget phasing.")
    else:
        add("Phased budget for reporting year (P6, item 4b)", "PASS", f"FY {r['fy']}: {inr(r['A']['budget_period'])}")

    # 3. Reconciliations
    diffs = []
    for s in r["summary"]:
        if abs(s["diff"]) > TOL:
            diffs.append((s, bool(s["remark"]) and bool(s["reply"])))
    unexplained = [s for s, ok in diffs if not ok]
    if unexplained:
        add("Vouching vs Budget-vs-Actual (Annexure 2) by code", "FAIL",
            _list(f"{s['code']} {s['name']}: invoices {inr(s['invoices'])} vs Annex 2 {inr(s['annex2'])} "
                  f"(diff {inr(s['diff'])})" for s in unexplained) + ". Record remark and client reply to explain.")
    elif diffs:
        add("Vouching vs Budget-vs-Actual (Annexure 2) by code", "WARN",
            f"{len(diffs)} difference(s), each with remark and reply.")
    else:
        add("Vouching vs Budget-vs-Actual (Annexure 2) by code", "PASS", "All codes agree.")

    d_total = r["tot_invoices"] - r["tot_annex2"]
    add("Total vouching + admin agrees with Annexure 2 total", "PASS" if abs(d_total) <= TOL else
        ("WARN" if not unexplained else "FAIL"),
        f"Vouching + admin {inr(r['tot_invoices'], 2)} vs Annexure 2 {inr(r['tot_annex2'], 2)}; "
        f"difference {inr(d_total, 2)}")

    counted_total = sum((x["counted"] for x in r["lines"]), Decimal(0))
    spent_diff = (r["total_spent"] + r["fee"]) - (counted_total + r["admin"]["proportionate"])
    tol_b = TOL + len(r["heads"]) * Decimal("0.5")
    add("Statement B total spent = counted vouching lines + admin cost (after exclusions)",
        "PASS" if abs(spent_diff) <= tol_b else "FAIL",
        f"Statement B {inr(r['total_spent'] + r['fee'])} vs workings "
        f"{inr(counted_total + r['admin']['proportionate'], 2)}; difference {inr(spent_diff, 2)}")

    credits = D(fu.get("bank_credits_total"))
    if not fu.get("bank_credits_total"):
        add("Statement C agrees with bank statement credits", "FAIL",
            "Enter total project credits per bank statement (Bank, funds & admin).")
    else:
        d = r["receipts"] - credits
        add("Statement C agrees with bank statement credits", "PASS" if abs(d) <= TOL else "FAIL",
            f"Statement C {inr(r['receipts'])} vs bank {inr(credits)}; difference {inr(d)}")
    unver = [x for x in p["receipts"] if not x.get("verified")]
    add("Each receipt verified to bank statement", "WARN" if unver else "PASS",
        f"{len(unver)} receipt(s) not ticked as verified." if unver else "All verified.", gate="info")

    if str(mg.get("confirmed_closing", "")).strip() == "":
        add("Closing balance confirmed by client (U1)", "FAIL",
            f"System closing balance {inr(r['closing'])}; client has not confirmed. "
            "Enter the confirmed figure (excess as negative).")
    else:
        d = r["closing"] - D(mg.get("confirmed_closing"))
        add("Closing balance agrees with figure quoted in MRL (U1)", "PASS" if abs(d) <= TOL else "FAIL",
            f"System {inr(r['closing'])} vs confirmed {inr(D(mg.get('confirmed_closing')))}")

    a = r["admin"]
    note = bool(str(fu.get("admin_reco_note", "")).strip())
    if abs(a["diff"]) <= TOL:
        add("Admin cost reconciliation (total x months/12 vs Annexure 2)", "PASS",
            f"{inr(a['proportionate'], 2)} vs {inr(a['annex2'], 2)}; difference {inr(a['diff'], 2)}")
    else:
        add("Admin cost reconciliation (total x months/12 vs Annexure 2)", "WARN" if note else "FAIL",
            f"{inr(a['proportionate'], 2)} vs {inr(a['annex2'], 2)}; difference {inr(a['diff'], 2)}"
            + ("" if note else ". Enter an explanation."))
    fee_d = r["fee"] - a["annex2"]
    add("Programme fee in Statement B agrees with admin cost per Annexure 2",
        "PASS" if abs(fee_d) <= TOL else "FAIL",
        f"Fee {inr(r['fee'])} vs Annexure 2 admin {inr(a['annex2'], 2)}; difference {inr(fee_d, 2)}")

    # 4. Dates
    if ps and pe and ds and de:
        ok = ds <= ps <= pe <= de
        add("Reporting period lies inside project duration (P3)", "PASS" if ok else "FAIL",
            f"{ps} to {pe} within {ds} to {de}" if ok else "Reporting period is outside the project duration.")
    out = [f"#{x['n']} {x['src'].get('party', '')} {x['src'].get('date', '')}" for x in r["lines"]
           if not x["excluded"] and ps and pe and not (to_date(x["src"].get("date")) and ps <= to_date(x["src"]["date"]) <= pe)]
    add("No expense line dated outside reporting period (V4)", "FAIL" if out else "PASS",
        _list(out) if out else "OK")
    rout = [f"{x.get('date')} {inr(x.get('amount'))}" for x in p["receipts"]
            if ps and pe and not (to_date(x.get("date")) and ps <= to_date(x["date"]) <= pe)]
    add("All receipts dated inside reporting period", "FAIL" if rout else "PASS", _list(rout) if rout else "OK")
    md, rd, ed = to_date(en.get("mrl_date")), to_date(en.get("report_date")), to_date(en.get("el_date"))
    if md and rd:
        add("MRL date not later than report date (F4)", "PASS" if md <= rd else "FAIL", f"MRL {md}, report {rd}")
    if rd and pe:
        add("Report date after period end", "PASS" if rd >= pe else "FAIL", f"Report {rd}, period end {pe}")
    if ed and rd and ed > rd:
        add("Engagement letter dated on or before report", "FAIL", f"Engagement letter {ed} is after report {rd}.")

    # 5. Duplicates, evidence
    seen, dups = {}, []
    for x in r["lines"]:
        s = x["src"]
        inv = str(s.get("inv_no", "")).strip().lower()
        if not inv or x["excluded"] or s.get("dup_cleared"):
            continue
        key = (str(s.get("party", "")).strip().lower(), inv, r2(x["total"]))
        if key in seen:
            dups.append(f"#{seen[key]} and #{x['n']} ({s.get('party')} inv {s.get('inv_no')})")
        else:
            seen[key] = x["n"]
    add("No duplicate invoice counted (party + number + amount) (V5)", "FAIL" if dups else "PASS",
        _list(dups) + ". Exclude one line or tick 'Duplicate cleared'." if dups else "OK")
    marked = [x["n"] for x in r["lines"] if "duplicate" in str(x["src"].get("remarks", "")).lower()
              and not x["excluded"] and not x["src"].get("dup_cleared")]
    if marked:
        add("Lines remarked 'duplicate' (V11)", "WARN",
            f"{len(marked)} line(s) carry a duplicate remark and are counted (e.g. #{marked[0]}). "
            "Exclude them, or tick 'Duplicate cleared' once confirmed as a duplicate document copy only.", gate="info")
    nodoc = [x["n"] for x in r["lines"] if not x["excluded"] and not x["src"].get("doc_path")]
    add("Scanned supporting document linked to every line (V12)", "WARN" if nodoc else "PASS",
        f"{len(nodoc)} of {len(r['lines'])} lines without a linked document." if nodoc else "OK", gate="info")
    rev = [x["n"] for x in r["lines"] if x["src"].get("doctype") in REVIEW_DOC_TYPES and not x["excluded"]]
    add("Cash memo / payment voucher lines flagged for review (V9)", "WARN" if rev else "PASS",
        f"{len(rev)} line(s) rest on cash memo or payment voucher; review evidence." if rev else "None.", gate="info")
    badalloc = [x["n"] for x in r["lines"] if D(x["src"].get("alloc_pct")) > 100]
    if badalloc:
        add("Allocation percentage within 100% (V13)", "FAIL", "Lines: " + _list(map(str, badalloc)))
    pend = [x for x in r["lines"] if not x["excluded"] and x["pending"] > TOL]
    if pend:
        pa = sum((x["pending"] for x in pend), Decimal(0))
        if r["paid_basis"]:
            add("Pending lines are commitments, not spend (V10)", "PASS",
                f"{len(pend)} line(s), {inr(pa)} unpaid and excluded from spend (paid-only basis).", gate="info")
        else:
            add("Unpaid lines counted as spend (incurred basis) (V10)", "WARN",
                f"{len(pend)} line(s), {inr(pa)} are unpaid and counted as spend on the mercantile basis. "
                "Switch Spend basis to 'Paid only' to treat them as commitments.", gate="info")
    tot_neg = [x["n"] for x in r["lines"] if D(x["src"].get("taxable")) < 0]
    if tot_neg:
        add("Taxable values are not negative (V6)", "FAIL", "Lines: " + _list(map(str, tot_neg)))

    # 6. Format checks
    fmt = []
    for lbl, val, rx in (("PAN", e.get("pan"), PAN_RE), ("CSR-1", e.get("csr1_no"), CSR1_RE),
                         ("IFSC", fu.get("bank_ifsc"), IFSC_RE)):
        if val and not rx.match(str(val).strip().upper()):
            fmt.append(f"{lbl} '{val}'")
    for x in r["lines"]:
        g, pn = str(x["src"].get("gstin", "")).strip().upper(), str(x["src"].get("pan", "")).strip().upper()
        if g and not GSTIN_RE.match(g):
            fmt.append(f"line #{x['n']} GSTIN")
        if pn and not PAN_RE.match(pn):
            fmt.append(f"line #{x['n']} PAN")
    add("Format checks (PAN, CSR-1, IFSC, GSTIN)", "WARN" if fmt else "PASS",
        "Invalid: " + _list(fmt) if fmt else "OK", gate="info")

    # 7. Representations vs data
    flags = [("non-residents (V16)", mg.get("nonresident")), ("related parties (V16)", mg.get("related_party")),
             ("TDS default (V15)", mg.get("tds_exception")), ("cash-limit exception (V17)", mg.get("cash_exception"))]
    hit = [n for n, v in flags if v]
    add("Management representations consistent with data collected", "WARN" if hit else "PASS",
        ("Exceptions declared for: " + ", ".join(hit) + ". The standard MRL denial/compliance wording is replaced "
         "by a statement referring to the details; review the letter before signing.") if hit else
        "No exceptions declared; standard MRL wording applies.", gate="info")
    if mg.get("ineligible") and not any(x["excluded"] for x in r["lines"]):
        add("Ineligible expenditure excluded from Statement B (U5)", "FAIL",
            "Ineligible expenditure is declared but no vouching line is excluded.")

    # 8. Process controls
    inds = [en.get(k) for k in ("ind_independence", "ind_acceptance", "ind_ethics", "ind_sqc")]
    add("Independence and acceptance checklist complete (F5)", "PASS" if all(inds) else "FAIL",
        "All confirmed." if all(inds) else "Tick every item in Firm & engagement.")
    openq = [q for q in p["queries"] if q.get("status") != "Closed"]
    add("All queries closed", "FAIL" if openq else "PASS", f"{len(openq)} query(ies) not closed." if openq else "OK")
    pb, rb = str(en.get("prepared_by", "")).strip(), str(en.get("reviewed_by", "")).strip()
    add("Maker-checker: reviewer recorded and different from preparer",
        "PASS" if pb and rb and pb.lower() != rb.lower() else "FAIL",
        f"Prepared by {pb or '-'}, reviewed by {rb or '-'}")
    u = str(en.get("udin", "")).strip().upper()
    add("UDIN entered (F3)", "PASS" if UDIN_RE.match(u) else "FAIL",
        "OK" if UDIN_RE.match(u) else "Enter the 18-character UDIN before issue.", gate="issue")
    return ck
