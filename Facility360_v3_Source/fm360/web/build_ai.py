"""Generates the AI-agent demo data: vendor master, POs, GRN/SES, Oct ledger, Nov 2026 invoice inbox (raw text in 3 layouts), draft client invoices."""
import json, random
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent
B = ROOT / "data/base"
CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
def chk(s):
    t = 0
    for i, c in enumerate(s):
        p = CH.index(c) * (1 if i % 2 == 0 else 2); t += p // 36 + p % 36
    return CH[(36 - t % 36) % 36]
def gstin(st, pan): b = f"{st}{pan}1Z"; return b + chk(b)
assert gstin("27", "AAPFU0939F") == "27AAPFU0939F1ZV"          # public sample GSTIN - checksum algorithm verified
random.seed(7)
sites = pd.read_csv(B / "sites.csv").set_index("site_id")
cons = pd.read_csv(B / "consumption.csv")
V = [dict(id="V01", name="Sai Hygiene Supplies Pvt Ltd", city="Margao", state="30", pan="AAJCS4821K", bank="HDFC Bank", acct="4471", kind="Goods", tds=None),
     dict(id="V02", name="Konkan Paper Products", city="Verna", state="30", pan="AAKFK7310M", bank="Bank of India", acct="2290", kind="Goods", tds=None),
     dict(id="V03", name="PestAway Services LLP", city="Panaji", state="30", pan="ABAFP5562Q", bank="ICICI Bank", acct="7810", kind="Services", tds=["194C", 2]),
     dict(id="V04", name="Coastal Manpower Agency Pvt Ltd", city="Mapusa", state="30", pan="AAHCC9043L", bank="Axis Bank", acct="3318", kind="Services", tds=["194C", 2]),
     dict(id="V05", name="Mangalore Uniform House", city="Mangaluru", state="29", pan="AAMFM2208R", bank="Canara Bank", acct="6025", kind="Goods", tds=None),
     dict(id="V06", name="Deccan Chemicals Pvt Ltd", city="Pune", state="27", pan="AADCD7716H", bank="SBI", acct="1157", kind="Goods", tds=None)]
for v in V: v["gstin"] = gstin(v["state"], v["pan"])
PO = [dict(po="PO-2604-011", vendor="V01", items=[["Floor Cleaner", "L", 95, 18, "3402"], ["Disinfectant", "L", 140, 18, "3808"], ["Hand Wash", "L", 110, 18, "3401"]]),
      dict(po="PO-2604-014", vendor="V02", items=[["Garbage Bags", "pack", 180, 18, "3923"], ["Toilet Tissue", "case", 820, 18, "4818"]]),
      dict(po="PO-2604-020", vendor="V03", items=[["Pest Control Service", "site-month", 3500, 18, "998531"]]),
      dict(po="PO-2604-022", vendor="V04", items=[["Agency Manpower", "manday", 950, 18, "998519"]]),
      dict(po="PO-2610-031", vendor="V05", items=[["Uniform Set", "set", 1250, 5, "6211"]]),
      dict(po="PO-2610-034", vendor="V06", items=[["Disinfectant", "L", 125, 18, "3808"]])]
for p in PO: p.update(valid_from="2026-04-01", valid_to="2027-03-31")
VX = {v["id"]: v for v in V}; POX = {p["vendor"]: p for p in PO}
def q(sid, m, item): return int(cons[(cons.site_id == sid) & (cons.month == m) & (cons.item == item)].qty_used.iloc[0])
V01S, V02S = ["S01", "S02", "S04", "S05", "S06", "S07", "S10", "S11"], ["S02", "S03", "S05", "S07", "S08", "S09", "S12"]
I1, I2 = ["Floor Cleaner", "Disinfectant", "Hand Wash"], ["Garbage Bags", "Toilet Tissue"]
grn, n = [], 0
def addg(v, s, item, qty, kind="GRN", d="2026-11-20"):
    global n; n += 1; grn.append(dict(ref=f"{kind}-2611-{n:03d}", type=kind, vendor=v, po=POX[v]["po"], site=s, item=item, qty=qty, date=d))
for s in V01S:
    for it in I1: addg("V01", s, it, q(s, "2026-11", it))
for s in V02S:
    for it in I2: addg("V02", s, it, q(s, "2026-11", it))
for s in sites.index:
    if s != "S12": addg("V03", s, "Pest Control Service", 1, "SES")
for s, md in [("S10", 210), ("S11", 184), ("S12", 96)]: addg("V04", s, "Agency Manpower", md, "SES")
addg("V05", "S01", "Uniform Set", 60); addg("V06", "S02", "Disinfectant", 300)
RATE = {(p["vendor"], i[0]): i for p in PO for i in p["items"]}
def money(x): return f"{x:,.2f}"
# ---- October ledger (already booked) for duplicate checks across periods
ledger, oct_tot = [], {}
for k, s in enumerate(V01S):
    lines = [(it, q(s, "2026-10", it), RATE[("V01", it)][2]) for it in I1]
    tx = sum(a * b for _, a, b in lines); tot = round(tx * 1.18, 2); oct_tot[s] = (lines, tot)
    ledger.append(dict(vendor="V01", inv_no=f"SHS/{1090 + k}", date=f"2026-10-{24 + k % 5}", site=s, total=tot, voucher=f"PUR-2610-{40 + k}"))
for k, s in enumerate(V02S):
    tx = sum(q(s, "2026-10", it) * RATE[("V02", it)][2] for it in I2)
    ledger.append(dict(vendor="V02", inv_no=f"KPP/2610/{30 + k:03d}", date="2026-10-28", site=s, total=round(tx * 1.18, 2), voucher=f"PUR-2610-{60 + k}"))
# ---- document builders (3 layouts)
def doc_text(layout, v, inv, date, po, site, lines, tax=None, bank=None, gst=None, arith=0, vendor_line=None):
    s = sites.loc[site] if site in sites.index else None
    tx = round(sum(a * b for _, a, b, *_ in lines), 2)
    t = tax or ("IGST" if v["state"] != "30" else "CGST")
    rate = lines[0][3] if len(lines[0]) > 3 else 18
    taxes = [("IGST", rate, round(tx * rate / 100, 2))] if t == "IGST" else [("CGST", rate / 2, round(tx * rate / 200, 2)), ("SGST", rate / 2, round(tx * rate / 200, 2))]
    total = round(tx + sum(x[2] for x in taxes) + arith, 2)
    g = gst or v["gstin"]; vn = vendor_line or v["name"]; ac = bank or v["acct"]
    ship = f"{s.site_name}, {s.locality} ({site})" if s is not None else "Multiple sites - see annexure"
    d, m, y = date[8:], date[5:7], date[:4]
    if layout == "A":
        L = [f"From: accounts@{vn.split()[0].lower()}{vn.split()[1].lower()}.in", f"Subject: Invoice {inv} - {ship.split(',')[0]} - Nov 2026", "", "Dear Sir/Madam, please find our tax invoice below.", "",
             "TAX INVOICE", vn, f"{v['city']}  |  GSTIN: {g}", "", f"Invoice No: {inv}            Date: {d}-{m}-{y}", f"PO Ref: {po}" if po else "", f"Ship to: {ship}", "",
             f"{'Description':<30}{'Qty':>8}  {'Unit':<10}{'Rate':>10}{'Amount':>14}"]
        for desc, qty, r, *_ in lines: L.append(f"{desc:<30}{qty:>8}  {lines and _unit(desc):<10}{money(r):>10}{money(qty * r):>14}")
        L += ["", f"{'Taxable value':<60}{money(tx):>14}"] + [f"{(n_ + ' @ ' + f'{p:g}%'):<60}{money(a):>14}" for n_, p, a in taxes] + [f"{'Invoice total':<60}{money(total):>14}", "", f"Bank: {v['bank']} A/c XXXXXX{ac}  |  Payment terms: 30 days", "Regards, Accounts team"]
    elif layout == "B":
        L = ["=" * 78, f"{vn.upper():^78}", f"{v['city'] + ', ' + ('Goa' if v['state'] == '30' else 'Karnataka' if v['state'] == '29' else 'Maharashtra'):^78}", f"Seller: {vn}", f"Our GSTIN: {g}      PAN: {v['pan']}", "=" * 78,
             f"Bill No. {inv}                                    Inv Dt: {d}/{m}/{y}", f"Your PO: {po}" if po else "Your PO: -", f"Consignee: {ship}", "-" * 78,
             f"{'Sr':<4}| {'Item':<28}| {'HSN/SAC':<8}| {'Qty':>7} | {'Rate':>10} | {'Value':>12}", "-" * 78]
        for i, (desc, qty, r, *rest) in enumerate(lines, 1): L.append(f"{i:<4}| {desc:<28}| {RATE.get((v['id'], _master(desc)), [0, 0, 0, 0, '9999'])[4]:<8}| {qty:>7} | {money(r):>10} | {money(qty * r):>12}")
        L += ["-" * 78, f"{'Sub Total':>60}  {money(tx):>14}"] + [f"{(n_ + ' ' + f'{p:g}%'):>60}  {money(a):>14}" for n_, p, a in taxes] + [f"{'Grand Total Rs.':>60}  {money(total):>14}", "-" * 78, f"Remit to: {v['bank']}, A/c No. XXXX{ac}", "This is a computer generated invoice."]
    else:  # OCR of a scanned copy: label noise, O/0 and l/I confusions
        L = [vn.upper().replace("O", "0", 1), f"{v['city'].upper()}", f"G5TIN : {g}", "T A X   l N V 0 I C E", f"lnv0ice N0 : {inv}", f"Dated : {d}.{m}.{y}", f"P.0. : {po}" if po else "P.0. : ----", f"Deliver to : {ship}", "",
             "ITEM                         QTY     RATE        AMT"]
        for desc, qty, r, *_ in lines: L.append(f"{desc:<28} {qty:>5}  {money(r):>9}  {money(qty * r):>11}")
        L += ["", f"T@xable Value        {money(tx)}"] + [f"{n_} {p:g}%      {money(a)}" for n_, p, a in taxes] + [f"T0TAL AM0UNT        {money(total)}", f"A/c n0 XXXX{ac}", "[scan quality: medium - fold marks, stamp over text]"]
    return "\n".join(x for x in L if x is not None), total
UNIT = {"Floor Cleaner": "L", "Disinfectant": "L", "Hand Wash": "L", "Garbage Bags": "pack", "Toilet Tissue": "case", "Pest Control Service": "site-month", "Agency Manpower": "manday", "Uniform Set": "set"}
ALIAS = {"Floor Cleaner": "Floor Cleaner 5L can", "Disinfectant": "Disinfectant (Phenyl)", "Hand Wash": "Liquid Hand Wash", "Garbage Bags": "Garbage Bags 30x37", "Toilet Tissue": "Toilet Tissue Roll (case)", "Pest Control Service": "Pest control - monthly", "Agency Manpower": "Housekeeping staff (mandays)", "Uniform Set": "Staff uniform set"}
def _master(desc): return next((k for k, a in ALIAS.items() if a == desc or k == desc), desc)
def _unit(desc): return UNIT.get(_master(desc), "nos")
docs = []
def add(layout, vid, inv, date, site, lines, channel, fname, recv, **kw):
    v = VX[vid] if vid in VX else kw.pop("vobj")
    po = kw.pop("po", POX[vid]["po"] if vid in POX else None)
    txt, tot = doc_text(layout, v, inv, date, po, site, lines, **kw)
    docs.append(dict(doc=f"DOC-{len(docs) + 1:03d}", channel=channel, file=fname, received=recv, layout=layout, text=txt))
def L1(s, over=None, rate=None, m="2026-11"):
    out = []
    for it in I1:
        qty = q(s, m, it) + (over if over and it == "Floor Cleaner" else 0)
        r = rate if rate and it == "Disinfectant" else RATE[("V01", it)][2]
        out.append((ALIAS[it], qty, r, 18))
    return out
def L2(s): return [(ALIAS[it], q(s, "2026-11", it), RATE[("V02", it)][2], 18) for it in I2]
day = iter(range(100))
for k, s in enumerate(V01S):
    inv, dt = f"SHS/{1185 + k}", f"2026-11-{25 + k % 5}"
    if s == "S07":    # re-bills October quantities under a new number: possible duplicate of a booked invoice
        add("A", "V01", inv, dt, s, [(ALIAS[it], qy, r, 18) for it, qy, r in oct_tot["S07"][0]], "Email body", f"mail_{inv.replace('/', '-')}.eml", "2026-11-28 10:12")
    elif s == "S10": add("B", "V01", inv, dt, s, L1(s, rate=155), "Email PDF", f"{inv.replace('/', '_')}.pdf", "2026-11-28 11:40")
    elif s == "S11": add("A", "V01", inv, dt, s, L1(s, over=40), "Email body", f"mail_{inv.replace('/', '-')}.eml", "2026-11-28 11:55")
    else: add("A" if k % 2 == 0 else "B", "V01", inv, dt, s, L1(s), "Email body" if k % 2 == 0 else "Email PDF", f"{'mail_' + inv.replace('/', '-') + '.eml' if k % 2 == 0 else inv.replace('/', '_') + '.pdf'}", f"2026-11-{27 + k % 3} 09:{10 + k * 5:02d}")
docs.append(dict(docs[0], doc=f"DOC-{len(docs) + 1:03d}", channel="Email (sent again)", file="FW_" + docs[0]["file"], received="2026-11-29 16:05"))   # exact duplicate
for k, s in enumerate(V02S):
    inv, dt = f"KPP/2611/{41 + k:03d}", "2026-11-27"
    if s == "S05": add("B", "V02", inv, dt, s, L2(s), "Email PDF", f"KPP_2611_{41 + k:03d}.pdf", "2026-11-28 14:02", arith=1000)
    elif s == "S12": add("B", "V02", inv, dt, s, L2(s), "Email PDF", f"KPP_2611_{41 + k:03d}.pdf", "2026-11-28 14:05", tax="IGST")
    else: add("B", "V02", inv, dt, s, L2(s), "Email PDF", f"KPP_2611_{41 + k:03d}.pdf", f"2026-11-28 14:{k:02d}")
    if s == "S08": add("C", "V02", f"KPP-2611-{41 + k}", dt, s, L2(s), "Scanned copy (courier)", "scan_0457.jpg", "2026-11-29 12:30")   # near-duplicate scan
add("B", "V03", "PAS/26-27/118", "2026-11-29", "S01", [(f"{ALIAS['Pest Control Service']} - {sites.loc[s].site_name}", 1, 3500, 18) for s in sites.index], "Vendor portal", "PAS_26-27_118.pdf", "2026-11-29 18:20")
for s, md, kw in [("S10", 210, {}), ("S11", 202, {}), ("S12", 96, {"bank": "9902"})]:
    add("A", "V04", f"CMA/1126/{s[1:]}", "2026-11-30", s, [(ALIAS["Agency Manpower"], md, 950, 18)], "Email body", f"mail_CMA-1126-{s}.eml", "2026-11-30 09:30", **kw)
add("B", "V05", "MUH/2026/889", "2026-12-05", "S01", [(ALIAS["Uniform Set"], 60, 1250, 5)], "Email PDF", "MUH_2026_889.pdf", "2026-11-30 10:15")
add("B", "V06", "DCPL/NV/4471", "2026-11-26", "S02", [(ALIAS["Disinfectant"], 300, 125, 18)], "Email PDF", "DCPL_NV_4471.pdf", "2026-11-27 17:45")
bad = dict(id="X", name="Shine Facility Mart", city="Margao", state="30", pan="AFLPS3390N", bank="Kotak Bank", acct="5521", kind="Goods", tds=None)
g = gstin("30", "AFLPS3390N"); bad_g = g[:-1] + ("A" if g[-1] != "A" else "B")
add("C", "X", "SFM-0093", "2026-11-26", "S09", [(ALIAS["Hand Wash"], 50, 135, 18)], "Scanned copy (handed in at site)", "scan_0461.jpg", "2026-11-29 17:10", vobj=bad, po=None, gst=bad_g)
# ---- draft client invoices for Nov (billing team) - two deliberate errors
fin = pd.read_csv(B / "financials.csv"); fn = fin[fin.month == "2026-11"].set_index("site_id")
sales = []
for k, (s, r) in enumerate(sites.iterrows()):
    amt = float(fn.loc[s, "invoice_amount"]); heads = None
    if s == "S05": amt -= r.fixed_fee               # fixed fee left out
    if s == "S10": amt = round((r.rate_per_head * r.contracted_hc + r.fixed_fee) / 100) * 100; heads = int(r.contracted_hc)   # billed full contract heads
    sales.append(dict(inv=f"FM/26-27/{1101 + k}", site=s, date="2026-11-30", taxable=amt, heads_billed=heads))
out = dict(vendors=V, pos=PO, grn=grn, ledger=ledger, docs=docs, sales=sales, period="2026-11", run_date="2026-11-30")
(Path(__file__).parent / "ai_data.json").write_text(json.dumps(out, separators=(",", ":")))
print(len(docs), "docs;", len(grn), "GRN/SES;", len(ledger), "ledger;", len(sales), "sales")
print(docs[-1]["text"]); print("----"); print(docs[13]["text"])
