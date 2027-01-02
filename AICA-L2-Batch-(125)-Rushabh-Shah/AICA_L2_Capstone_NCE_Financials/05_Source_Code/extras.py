"""Bridge between the NCE Financials client data and the dashboard / Genius modules, plus ledger clubbing."""
import os, re, sys
import engine, core, audit, genius
from heads import H

NO_CLUB = ("Owners Capital", "Inventories", "Property Plant & Equipment", "Intangible Assets")

HEAD = {"Reserves and Surplus": "RES_OTH", "Deferred Tax Liability": "DTL", "Other Long-term Liabilities": "LEASE",
        "Long-term Provisions": "PROV_EMP", "Short-term Borrowings": "SL_OD", "Trade Payables": "CREDITORS",
        "Property Plant & Equipment": "FA", "Intangible Assets": "FA", "Capital Work-in-Progress": "CWIP", "Investment": "INV_LTU",
        "Deferred Tax Asset": "DTA", "Long-term Loans & Advances": "LA_DEP", "Other Non-current Assets": "MISC_EXP",
        "Current Investments": "INV_EQ", "Trade Receivables": "DEBTORS", "Loans & Advances": "LA_ADV", "Other Current Assets": "OCA",
        "Revenue from Operations": "SALES", "Other Income": "OI_OTH", "Purchases": "PURCHASE", "Direct Expenses": "DIR_OTH",
        "Employee Benefits": "SALARY", "Finance Costs": "INTEREST", "Depreciation": "DEP", "Other Expenses": "OTH_EXP",
        "Exceptional Items": "OTH_EXP", "Extraordinary Items": "OTH_EXP", "Prior Period Items": "OTH_EXP",
        "Interest to Partners": "PARTNER_INT", "Partners Remuneration": "PARTNER_REM", "Tax Expense": "TAX"}

def is_pl(n): return n.lower().replace("&", "and") == "profit and loss a/c"

def head_code(d, name, cls):
    L = d["ledgers"][name]
    low, grp = name.lower(), " ".join(L.get("chain") or [L.get("group", "")]).lower()
    if cls == "Owners Capital": return "PL_APPR" if is_pl(name) else "DRAWINGS" if "drawing" in low else "CAPITAL"
    if cls == "Long-term Borrowings":
        return "UL_OTH" if "unsecured" in grp or ("secured" not in grp and "bank" not in low) else "SL_BANK"
    if cls == "Other Current Liabilities": return "DUTIES" if "duties" in grp else "ADV_OTH"
    if cls == "Short-term Provisions": return "PROV_TAX" if "tax" in low else "PROV_OTH"
    if cls == "Cash & Bank": return "CASH" if "cash" in grp or low == "cash" else "BANK"
    code = HEAD.get(cls)
    if code:       # finer Genius head by ledger name, only within the same statement line
        key = "DE" if code == "DIR_OTH" else "E" if H[code]["side"] == "E" else "I" if code == "OI_OTH" else None
        if key and code not in ("DEP", "TAX", "PARTNER_INT", "PARTNER_REM"):
            for rx, c in core.NAME_RULES[key]:
                if re.search(rx, low) and H[c]["line"] == H[code]["line"]: return c
    return code

def analytics(d):
    """The client's figures in the form the dashboard, audit review and Genius export use."""
    stock = engine.stock_values(d)
    leds, mapping = [], {}
    for name, L in d["ledgers"].items():
        cy, py, op = L["cy"], d["py"].get(name, 0.0), L.get("open", 0.0)
        if not (cy or py or op): continue
        cls = engine.classify(d, name)
        if cls == "Inventories": continue                 # stock comes from the stock figures
        leds.append(dict(name=name, group=L.get("group", ""), opening=op, closing=cy, py=py,
                         py_opening=d.get("py_open", {}).get(name, 0.0)))
        code = head_code(d, name, cls) if cls else None
        if code: mapping[name] = code
    sname, manuf = "Stock-in-hand (total)", d["nature"] != "Trading"
    if any(stock.values()):
        leds.append(dict(name=sname, group="Stock-in-Hand", opening=stock["open"], closing=stock["close"], py=stock["py_close"], py_opening=0.0))
        mapping[sname] = "STK_FG"
    ctype = {"Trust / Society": "Trust"}.get(d["constitution"], d["constitution"])
    entity = d["entity"] or d["company"] or "Entity"
    sign = d["sign"]
    cfg = dict(client=dict(name=entity, type=ctype, fy=f"{d['fy_start']}-{(d['fy_start']+1) % 100:02d}", manufacturer=False,
                           profit_mode="No", firm=sign.get("firm", ""), preparer=sign.get("member", ""), place=sign.get("place", "")),
               mapping=mapping, py_opening_stock={sname: stock["py_open"]},
               fa={n: {} for n in d["ledgers"]})
    for n in d["ledgers"]:                     # fixed asset movement as on the PPE Schedule
        L = d["ledgers"][n]
        dep = d["ppe"].get(n, {}).get("dep", 0.0)
        move = L["cy"] - L.get("open", 0.0) + dep
        cfg["fa"][n] = dict(add=max(0.0, move), sales=max(0.0, -move))
    data = dict(ledgers=leds, groups={}, source="NCE")
    m, py, checks = core.compute(data, cfg)
    keep = ("All ledgers", "Trial balance", "Balance Sheet agrees", "Previous year")
    checks = [c for c in checks if c["name"].startswith(keep)]
    return data, cfg, m, py, checks

def review(d):
    data, cfg, m, py, checks = analytics(d)
    rv = audit.review(data, cfg, m, py, checks)
    msme = [(n, -d["ledgers"][n]["cy"]) for n in d["msme"] if n in d["ledgers"] and d["ledgers"][n]["cy"] < 0]
    if msme:
        rv["observations"].append(dict(role=audit.SA, sev="Medium", area="MSME", title="Balances due to micro / small suppliers",
            finding=f"{len(msme)} supplier(s), Rs. {core.money(sum(a for _, a in msme))} outstanding at year end.",
            action="Verify payment within the MSMED Act time limit; consider section 43B(h)."))
        rv["count"]["Medium"] += 1
    return rv, m, py, cfg

def genius_export(d, path, pat):
    """Fill the Genius BS / P&L import template. Refuses to keep a file that does not tie."""
    data, cfg, m, py, checks = analytics(d)
    bad = [c["name"] + (" - " + c["detail"] if c["detail"] else "") for c in checks if not c["ok"] and not c["name"].startswith("Previous")]
    if bad: raise ValueError("Resolve these first (see Checks and Ledgers tabs):\n" + "\n".join(bad))
    if abs(m["profit"] - pat) > 0.01: raise ValueError(f"Profit for Genius ({core.money(m['profit'])}) differs from the statements ({core.money(pat)}).")
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    r = genius.export(os.path.join(base, "templates", "genius_template.xlsx"), path, m, cfg)
    if not r["ok"]:
        os.remove(path); raise ValueError("The Genius file did not tie to the statements, so it was not kept.")
    return r
