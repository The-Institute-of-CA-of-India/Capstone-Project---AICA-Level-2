"""Random Tally / GSTR-8A sheets with the messy variations seen in real files (for differential tests)."""
import random

from gstrecon.gstin import make_gstin

PREF = ["INV", "SI", "TAX", "", "", "BILL", "GST", "KOL", "HS35", "ABC", "JIE", "PO"]


def inv_variants(rng, base_no, pref, fy):
    n = str(base_no)
    forms = [f"{pref}-{n.zfill(rng.choice([3, 4, 6]))}", f"{pref}/{n}/{fy}", f"{n}/{fy}", n, f"{pref}{n}",
             f"{pref} {n}", f"{n}", f"{pref}/{n.zfill(3)}/20{fy[:2]}-{fy[-2:]}", f"{pref}-{n}-{fy}", f"{pref}.{n}"]
    return rng.choice(forms) if pref else rng.choice([n, n.zfill(4), f"{n}/{fy}", f"{n}/20{fy[:2]}-{fy[-2:]}"])


def typo(rng, s):
    if len(s) < 4:
        return s
    i = rng.randrange(len(s))
    return s[:i] + rng.choice("0123456789O") + s[i + 1:]


def fmt_date(rng, serial):
    import datetime as dt
    d = dt.date(1899, 12, 30) + dt.timedelta(days=serial)
    return rng.choice([serial, serial + 0.0, d.strftime("%d-%m-%Y"), d.strftime("%d/%m/%Y"), d.strftime("%d-%b-%Y"),
                       d.strftime("%d-%b-%y"), d.strftime("%Y-%m-%d"), d.strftime("%d.%m.%y")])


def fmt_amt(rng, rupees, tally=False):
    if rupees == 0:
        return rng.choice(["", 0, "-"])
    choices = [rupees, round(rupees, 2), f"{rupees:,.2f}"]
    if tally:
        choices += [f"{rupees:,.2f} Dr", f"₹ {rupees:,.2f}"]
    return rng.choice(choices)


def make(seed: int, n: int = 60):
    rng = random.Random(seed)
    sups = []
    for i in range(max(4, n // 6)):
        pan = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(5)) + f"{rng.randrange(10000):04d}" + \
            rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ")
        st = rng.choice(["27", "29", "24", "19", "33", "07"])
        sups.append((make_gstin(st, pan), f"Supplier {i} Pvt Ltd", st == "27", rng.choice(PREF)))
    fy = rng.choice(["25-26", "24-25"])
    G_rows, T_rows = [], []
    for k in range(n):
        g, name, intra, pref = rng.choice(sups)
        no = rng.randrange(1, 3000)
        inv8 = inv_variants(rng, no, pref, fy)
        serial = 45748 + rng.randrange(0, 360)
        tv = round(rng.choice([rng.uniform(100, 200000), rng.randrange(1, 500) * 100.0]), 2)
        rate = rng.choice([0.05, 0.12, 0.18, 0.28])
        tax = round(tv * rate, 2)
        igst, cgst, sgst = (0.0, round(tax / 2, 2), round(tax / 2, 2)) if intra else (tax, 0.0, 0.0)
        rcm = rng.random() < 0.06
        in8a = rng.random() < 0.9
        intally = rng.random() < 0.88
        if in8a:
            G_rows.append([g, name, inv8, "Regular", fmt_date(rng, serial), tv + tax, "27-Maharashtra",
                           "Y" if rcm else "N", tv, igst, cgst, sgst, 0, "Apr-25", "11-05-2025", "Yes"])
        if intally:
            tinv = inv8 if rng.random() < 0.5 else inv_variants(rng, no, pref if rng.random() < 0.7 else "", fy)
            if rng.random() < 0.05:
                tinv = typo(rng, tinv)
            tg = g if rng.random() < 0.95 else (rng.choice(sups)[0] if rng.random() < 0.7 else "")
            tserial = serial + rng.choice([0, 0, 0, 0, 1, 2, 5, -3, 12])
            tvt = tv if rng.random() < 0.85 else round(tv + rng.choice([0.5, 1, 10, -250, 1000]), 2)
            split = rng.random() < 0.2
            l1, l2 = (round(tvt * 0.7, 2), round(tvt - round(tvt * 0.7, 2), 2)) if split else (tvt, 0)
            ti, tc, ts = (igst, cgst, sgst) if rng.random() < 0.9 else (igst + 50, cgst, sgst)
            if rcm:
                ti = tc = ts = 0
            gross = round(l1 + l2 + ti + tc + ts, 2)
            T_rows.append([fmt_date(rng, tserial + 2), name, rng.choice(["Purchase", "Purchase", "Journal"]),
                           str(k + 1), tinv, fmt_date(rng, tserial), tg, fmt_amt(rng, l1, True),
                           fmt_amt(rng, l2, True), fmt_amt(rng, tc, True), fmt_amt(rng, ts, True),
                           fmt_amt(rng, ti, True), rng.choice(["", 0.2, -0.4]), fmt_amt(rng, gross, True)])
        if rng.random() < 0.04 and T_rows:                       # duplicate booking
            T_rows.append(list(T_rows[-1]))
    G = [["Goods and Services Tax - GSTR-8A"], [], [
        "GSTIN of supplier", "Trade/Legal name", "Invoice details", "Invoice details", "Invoice details",
        "Invoice details", "Place of supply", "Supply Attract Reverse Charge", "Taxable Value (₹)", "Tax Amount",
        "Tax Amount", "Tax Amount", "Tax Amount", "GSTR-1/IFF/GSTR-5 Period", "GSTR-1/IFF/GSTR-5 Filing Date",
        "ITC Availability"],
        ["", "", "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(₹)", "", "", "",
         "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)", "", "", ""]] + G_rows
    T = [["Demo Company"], ["Purchase Register"], ["1-Apr-2025 to 31-Mar-2026"], [],
         ["Date", "Particulars", "Voucher Type", "Voucher No.", "Supplier Invoice No.", "Supplier Invoice Date",
          "GSTIN/UIN", "PURCHASE", "Labour Charges", "INPUT CGST (9%)", "INPUT SGST (9%)", "INPUT IGST",
          "Round Off", "Gross Total"]] + T_rows + [["", "Grand Total"]]
    width_t, width_g = 14, 16
    T = [r + [""] * (width_t - len(r)) for r in T]
    G = [r + [""] * (width_g - len(r)) for r in G]
    return {"T": T, "G": G}
