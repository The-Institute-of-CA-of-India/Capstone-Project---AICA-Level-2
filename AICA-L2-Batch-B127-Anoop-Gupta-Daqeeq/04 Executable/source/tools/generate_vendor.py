"""Generate a synthetic multi-entity VENDOR master with injected errors, plus the
own-entity (group companies) master used by the seller-side checks.

Some suppliers are also customers (same VATIN and name) and the group companies
trade with each other, so the customer-vendor cross-check has real matches.
Every injected error is written to a ground-truth file. All data is fictitious.

    python tools/generate_vendor.py --customers sample_data/customer_master_30k.csv --seed 7
"""

import argparse
import random
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_synthetic import GROUP, FAMILIES, FIRST_NAMES, GOV_CITIES, GOV_WEIGHTS, QUALIFIERS, QUALIFIERS_AR, \
    SUFFIXES, WORDS, rand_date  # noqa: E402
from fawtara_readiness.normalise import name_key  # noqa: E402

FOREIGN = [("AE", "Dubai", 0.35), ("SA", "Riyadh", 0.2), ("GB", "London", 0.15), ("DE", "Hamburg", 0.1),
           ("QA", "Doha", 0.1), ("BH", "Manama", 0.1)]
OM_BANKS = ["018", "026", "028", "011", "013", "024", "030"]
WHT = ["Royalty 10%", "Management fee 10%", "Services 10%", "Exempt - treaty", "Not applicable - goods"]
STYPE = {"B2B": "Registered Supplier", "B2B-NR": "Unregistered Supplier", "FOREIGN": "Foreign Supplier"}


def iban(cc: str, bban: str) -> str:
    num = "".join(str(int(ch, 36)) for ch in (bban + cc + "00"))
    return f"{cc}{98 - int(num) % 97:02d}{bban}"


def bban_for(rng, cc):
    d = lambda n: "".join(str(rng.randint(0, 9)) for _ in range(n))
    return {"OM": lambda: rng.choice(OM_BANKS) + d(16), "AE": lambda: d(3) + d(16), "SA": lambda: d(2) + d(18),
            "GB": lambda: "NWBK" + d(14), "DE": lambda: d(18), "QA": lambda: "QNBA" + d(21),
            "BH": lambda: "NBOB" + d(14)}[cc]()


_CR_USED = set()


def _unique_cr(rng):
    while True:
        cr = str(rng.randint(1400000, 1799999))       # vendor CR range never overlaps customers by accident
        if cr not in _CR_USED:
            _CR_USED.add(cr)
            return cr


def make_supplier(rng, used_keys, used_vat, force_om=False):
    while True:
        fam, w1, q = rng.choice(list(FAMILIES)), rng.choice(list(WORDS)), rng.choice(QUALIFIERS)
        name = f"{q} {fam} {w1} Supplies {rng.choice(SUFFIXES)}" if rng.random() < 0.5 else f"{fam} {q} {w1} Services {rng.choice(SUFFIXES)}"
        if name_key(name) not in used_keys:
            used_keys.add(name_key(name))
            break
    foreign = not force_om and rng.random() < 0.15
    if foreign:
        cc, city = rng.choices([(c, t) for c, t, _ in FOREIGN], weights=[w for *_, w in FOREIGN])[0]
        kind = "FOREIGN"
    else:
        cc, city, kind = "OM", None, "B2B" if (force_om or rng.random() < 0.8) else "B2B-NR"
    vat, cr, ids, idv, zone, gov = "", "", "", "", "", ""
    if cc == "OM":
        gov = rng.choices(list(GOV_CITIES), weights=GOV_WEIGHTS)[0]
        city = rng.choice(GOV_CITIES[gov])
        cr = _unique_cr(rng)
        zone = "MO"
        if rng.random() < 0.05:
            zone = rng.choice(["SEZAD", "SHRFZ", "SLLFZ"]); ids, idv = "SZLN", f"{zone[:2]}-{rng.randint(10000, 99999)}"
        if kind == "B2B":
            while True:
                vat = f"OM11{rng.randint(0, 99999999):08d}"
                if vat not in used_vat:
                    used_vat.add(vat); break
    else:
        ids, idv = "TIN", str(rng.randint(10**8, 10**9 - 1))
    services = rng.random() < 0.6
    slug = "".join(ch for ch in name.lower() if ch.isalnum())[:14]
    created = rand_date(rng, date(2005, 1, 1), date(2026, 6, 30))
    last = rand_date(rng, created, date(2026, 11, 20)) if rng.random() < 0.9 else None
    return {
        "Supplier Name": name, "Arabic Name": f"شركة {FAMILIES[fam]} {QUALIFIERS_AR[q]} {WORDS[w1]}" if cc == "OM" else "",
        "VAT Number": vat, "CR Number": cr, "Identifier Type": ids, "Identifier Value": idv,
        "Supplier Type": STYPE[kind], "Country": cc, "Zone": zone, "Governorate": gov, "City": city,
        "Address Line 1": f"Way {rng.randint(100, 9999)}, Building {rng.randint(1, 999)}",
        "Address Line 2": f"Block {rng.randint(100, 999)}", "Address Line 3": f"PO Box {rng.randint(10, 9999)}",
        "Post Code": str(rng.choice([111, 112, 113, 114, 121, 130, 211, 311, 322, 611])) if cc == "OM" else str(rng.randint(10000, 99999)),
        "Phone": f"+968 {rng.choice(['9', '7', '2'])}{rng.randint(1000000, 9999999)}" if cc == "OM" else f"+{rng.randint(30, 99)} {rng.randint(10**8, 10**9 - 1)}",
        "Email": f"accounts@{slug}.om" if cc == "OM" else f"ar@{slug}.com",
        "IBAN": iban(cc, bban_for(rng, cc)), "Bank Country": cc,
        "Reverse Charge": ("Y" if services else "N") if foreign else "N",
        "WHT Treatment": rng.choice(WHT) if foreign else "",
        "Beneficiary SWIFT": (rng.choice(["NBOB", "BMUS", "HSBC", "CITI", "SCBL", "DEUT", "NWBK"]) + cc + "XX")
                             if foreign else "",
        "Intermediary Bank": rng.choice(["Citibank N.A. New York", "JPMorgan Chase Bank New York",
                                         "Standard Chartered Bank New York"]) if foreign else "",
        "Intermediary SWIFT": rng.choice(["CITIUS33", "CHASUS33", "SCBLUS33"]) if foreign else "",
        "Intercompany Code": "", "Created Date": created.isoformat(),
        "Last Transaction Date": last.isoformat() if last else "",
    }


def main(customers, rows=6000, seed=7, out_dir="sample_data"):
    rng = random.Random(seed)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    ents = list(GROUP)
    used_keys, used_vat = set(), set()
    records, truth, seq = [], [], {e: 50000 for e in ents}

    def add(e, sup):
        seq[e] += 1
        rec = {"Entity": e, "Supplier Code": f"V{e.split('-')[1][:3]}-{seq[e]}", **sup,
               "Status": "Active" if rng.random() > 0.06 else "Blocked", "Payment Terms": rng.choice([30, 45, 60, 90])}
        records.append(rec)
        return len(records) - 1

    def mark(i, c):
        truth.append((i, c))

    shared_rows, ic_rows = [], {}

    # ---- third-party suppliers; some serve several entities
    for _ in range(int(rows * 0.85)):
        sup = make_supplier(rng, used_keys, used_vat)
        rows_ = [add(e, dict(sup)) for e in rng.sample(ents, 1 if rng.random() < 0.85 else 2)]
        if len(rows_) > 1:
            shared_rows.append(rows_)

    # ---- customers that are also suppliers (cross-check matches)
    cust = pd.read_csv(customers, dtype=str, keep_default_na=False)
    clean = (cust["VAT Number"].str.fullmatch(r"OM11\d{8}") & (cust["Country"] == "OM")
             & cust["CR Number"].str.fullmatch(r"\d{7}") & cust["Arabic Name"].ne("")
             & cust["Customer Name"].str.fullmatch(r"[A-Za-z][A-Za-z .]*[A-Za-z.]") & ~cust["Customer Name"].str.contains("  ")
             & ~cust["Customer Name"].str.contains(r"OLD|DO NOT|BLOCKED", regex=True))
    pool = cust[clean].drop_duplicates("VAT Number").drop_duplicates("Customer Name")
    for _, c in pool.sample(n=min(250, len(pool)), random_state=seed).iterrows():
        sup = make_supplier(rng, used_keys, used_vat, force_om=True)
        sup.update({"Supplier Name": c["Customer Name"].strip(), "Arabic Name": c["Arabic Name"], "VAT Number": c["VAT Number"],
                    "CR Number": c["CR Number"] or sup["CR Number"], "Country": "OM", "City": c["City"] or sup["City"],
                    "Supplier Type": STYPE["B2B"], "Reverse Charge": "N", "WHT Treatment": "",
                    "IBAN": iban("OM", bban_for(rng, "OM")), "Bank Country": "OM", "Zone": "MO",
                    "Identifier Type": "", "Identifier Value": "", "Post Code": c["Postal Code"] if len(str(c["Postal Code"])) == 3 else "112"})
        add(c["Entity"], sup)

    # ---- intercompany: each entity buys from two sister companies
    for e in ents:
        for sister in rng.sample([x for x in ents if x != e], 2):
            nm, ar, vat, cr = GROUP[sister]
            sup = make_supplier(rng, used_keys, used_vat, force_om=True)
            sup.update({"Supplier Name": nm, "Arabic Name": ar, "VAT Number": vat, "CR Number": cr, "Country": "OM",
                        "Zone": "MO", "Identifier Type": "", "Identifier Value": "", "Supplier Type": STYPE["B2B"],
                        "Reverse Charge": "N", "WHT Treatment": "", "IBAN": iban("OM", bban_for(rng, "OM")),
                        "Bank Country": "OM", "Intercompany Code": "IC-" + sister.split("-")[1][:4]})
            i = add(e, sup)
            ic_rows.setdefault(sister, []).append(i)
            if rng.random() < 0.3:
                records[i]["Intercompany Code"] = ""           # cross-check flags this

    pick = lambda cond, share: rng.sample([i for i, r in enumerate(records) if cond(r)],
                                          int(sum(1 for r in records if cond(r)) * share))
    om_vat = lambda r: (r["Country"] == "OM" and len(r["VAT Number"]) == 12 and r["VAT Number"].startswith("OM")
                        and not r["Intercompany Code"])
    iban_touched = set()
    om = lambda r: r["Country"] == "OM"
    foreign = lambda r: r["Country"] not in ("", "OM")

    for i in pick(om_vat, 0.05):
        records[i]["VAT Number"] = ""; mark(i, "VAT-01")
    for i in pick(om_vat, 0.02):
        v = records[i]["VAT Number"]; records[i]["VAT Number"] = v[:-1]; mark(i, "VAT-02")
    for i in pick(om_vat, 0.03):
        v = records[i]["VAT Number"]; records[i]["VAT Number"] = f"OM {v[2:6]} {v[6:]}"; mark(i, "VAT-06")
    for i in pick(lambda r: True, 0.03):
        n = records[i]["Supplier Name"]; records[i]["Supplier Name"] = n + "  "; mark(i, "NAM-03")
    for i in pick(lambda r: om(r) and r["Arabic Name"], 0.2):
        records[i]["Arabic Name"] = ""; mark(i, "NAM-04")
    for i in pick(lambda r: True, 0.01):
        records[i]["Supplier Name"] = records[i]["Supplier Name"].strip() + " - DO NOT USE"; mark(i, "NAM-05")
    for i in pick(lambda r: True, 0.03):
        records[i]["Address Line 1"] = ""; records[i]["City"] = ""; mark(i, "ADR-01")
    for i in pick(lambda r: r["Address Line 1"], 0.04):
        records[i]["Address Line 3"] = ""; mark(i, "ADR-05")
    for i in pick(lambda r: True, 0.02):
        records[i]["Post Code"] = ""; mark(i, "ADR-06")
    for i in pick(lambda r: r["Zone"] == "MO", 0.04):
        records[i]["Zone"] = ""; mark(i, "ADR-08")
    for i in pick(lambda r: r["Identifier Type"] == "SZLN", 0.3):
        records[i]["Identifier Type"] = ""; records[i]["Identifier Value"] = ""; mark(i, "ADR-07")
    for i in pick(lambda r: r["CR Number"] and om(r), 0.05):
        records[i]["CR Number"] = ""; mark(i, "REG-01")
    for i in pick(lambda r: True, 0.04):
        records[i]["Phone"] = ""; mark(i, "CON-04")
    for i in pick(lambda r: r["Email"], 0.02):
        records[i]["Email"] = records[i]["Email"].replace("@", " at "); mark(i, "CON-01")
    # supplier tax and payments
    for i in pick(lambda r: om(r) and not r["Intercompany Code"], 0.01):
        records[i]["Reverse Charge"] = "Y"; mark(i, "VND-01")
    for i in pick(foreign, 0.15):
        records[i]["Reverse Charge"] = ""; mark(i, "VND-02")
    for i in pick(foreign, 0.15):
        records[i]["WHT Treatment"] = ""; mark(i, "VND-03")
    for i in pick(foreign, 0.15):
        records[i][rng.choice(["Intermediary Bank", "Intermediary SWIFT", "Beneficiary SWIFT"])] = ""; mark(i, "VND-08")
    for i in pick(lambda r: foreign(r) and r["Intermediary SWIFT"], 0.04):
        records[i]["Intermediary SWIFT"] = rng.choice(["CITI33", "CITIUS", "CITI-US-33"]); mark(i, "VND-09")
    for i in pick(lambda r: r["IBAN"], 0.02):
        b = records[i]["IBAN"]
        records[i]["IBAN"] = b[:-1] + str((int(b[-1]) + 1) % 10) if rng.random() < 0.6 else b[:-2]; mark(i, "VND-04")
        iban_touched.add(i)
    for i in pick(lambda r: om(r) and r["IBAN"].startswith("OM") and not r["Intercompany Code"], 0.01):
        records[i]["IBAN"] = iban("AE", bban_for(rng, "AE")); records[i]["Bank Country"] = "AE"; mark(i, "VND-06")
        iban_touched.add(i)
    for i in [i for i in pick(lambda r: r["IBAN"], 0.03) if i not in iban_touched]:
        records[i]["IBAN"] = ""; records[i]["Bank Country"] = ""
        if records[i]["Status"] == "Active" and records[i]["Last Transaction Date"] >= "2023-11-26":
            mark(i, "VND-07")
    # one IBAN on two different suppliers (payment fraud / diversion red flag)
    cands = [i for i, r in enumerate(records) if r["IBAN"].startswith("OM") and not r["Intercompany Code"]
             and i not in iban_touched]
    for a, b in zip(*[iter(rng.sample(cands, 60))] * 2):
        if name_key(records[a]["Supplier Name"]) != name_key(records[b]["Supplier Name"]):
            records[b]["IBAN"] = records[a]["IBAN"]; mark(a, "VND-05"); mark(b, "VND-05")
    # exact duplicates (same supplier keyed twice in one entity)
    base_n = len(records)
    for i in rng.sample(range(base_n), int(base_n * 0.02)):
        src = dict(records[i]); e = src["Entity"]; seq[e] += 1
        src["Supplier Code"] = f"V{e.split('-')[1][:3]}-{seq[e]}"
        records.append(src); j = len(records) - 1
        mark(i, "DUP-01"); mark(j, "DUP-01")
        for _, c in [t for t in truth if t[0] == i and not t[1].startswith("DUP")]:
            mark(j, c)
    for i in pick(lambda r: True, 0.004):
        records[i]["Supplier Code"] = ""; mark(i, "LIF-02")

    # ---- side effects that are genuine findings: same supplier in two entities whose copies now disagree
    # on VATIN (DUP-03), and an IBAN now shared by differently named records (VND-05)
    by_name = {}
    for i, r in enumerate(records):
        k = name_key(r["Supplier Name"])
        if k:
            by_name.setdefault(k, []).append(i)
    for k, rows_ in by_name.items():
        if len({records[i]["Entity"] for i in rows_}) > 1:
            vats = {records[i]["VAT Number"].replace(" ", "").upper() for i in rows_}
            if len(vats) > 1:
                for i in rows_:
                    mark(i, "DUP-03")
    by_iban = {}
    for i, r in enumerate(records):
        if r["IBAN"]:
            by_iban.setdefault(r["IBAN"].replace(" ", "").upper(), []).append(i)
    marked = {i for i, c in truth if c in ("VND-05", "NAM-05")}
    for rows_ in by_iban.values():
        if len({name_key(records[i]["Supplier Name"]) for i in rows_}) > 1 and marked & set(rows_):
            for i in rows_:
                mark(i, "VND-05")

    # ---- v3.2 group policy (CR-33): one supplier record for all entities, so a supplier (or sister
    # company) held under a different code in each entity is a duplicate
    for rows_ in shared_rows + list(ic_rows.values()):
        if len(rows_) > 1:
            for i in rows_:
                mark(i, "DUP-01")

    df = pd.DataFrame(records)
    order = list(range(len(df))); rng.shuffle(order)
    remap = {old: new for new, old in enumerate(order)}
    df = df.iloc[order].reset_index(drop=True)
    df.to_csv(out / "vendor_master_6k.csv", index=False, encoding="utf-8-sig")
    gt = pd.DataFrame([(f"R{remap[i] + 1:06d}", c) for i, c in truth], columns=["record_id", "code"]).drop_duplicates()
    gt.to_csv(out / "vendor_ground_truth.csv", index=False)

    # ---- own entities (seller side): two deliberate gaps
    own = []
    for e, (nm, ar, vat, cr) in GROUP.items():
        own.append({"Entity": e, "Entity Code": e, "Legal Name": nm, "Arabic Name": ar, "VAT Number": vat,
                    "CR Number": cr, "Party Type": "Registered Business", "Country": "OM", "Zone": "MO",
                    "Governorate": "Muscat", "City": "Muscat", "Address Line 1": "Way 3011, Building 120",
                    "Address Line 2": "Al Khuwair, Block 230", "Address Line 3": "PO Box 1500",
                    "Post Code": "133", "Phone": "+968 24400000", "Email": f"finance.{e.split('-')[1].lower()}@horizon-group.om",
                    "Status": "Active"})
    own[2]["Phone"] = ""              # CON-04 seller telephone (IBR-011-OM)
    own[4]["Address Line 3"] = ""     # ADR-05 seller address (IBR-010-OM)
    pd.DataFrame(own).to_excel(out / "own_entities.xlsx", index=False)
    print(f"{len(df):,} vendor records, {len(gt):,} injected anomalies; own entities: {len(own)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", default="sample_data/customer_master_30k.csv")
    ap.add_argument("--rows", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="sample_data")
    a = ap.parse_args()
    main(a.customers, a.rows, a.seed, a.out)
