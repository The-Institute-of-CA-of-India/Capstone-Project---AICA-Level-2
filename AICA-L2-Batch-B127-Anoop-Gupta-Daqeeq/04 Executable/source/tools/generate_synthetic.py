"""Generate a synthetic multi-entity customer master that behaves like one built
over two decades: shared group customers, duplicates, legacy placeholders and
the typical errors found in Omani masters.

Every injected error is recorded in a ground-truth file so detection accuracy
can be measured. All names, numbers and contacts are fictitious.

    python tools/generate_synthetic.py --rows 30500 --seed 42
"""

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fawtara_readiness.normalise import clean_vatin, name_key  # noqa: E402

FAMILIES = {
    "Al Habsi": "الحبسي", "Al Balushi": "البلوشي", "Al Hinai": "الهنائي", "Al Busaidi": "البوسعيدي",
    "Al Harthy": "الحارثي", "Al Kindi": "الكندي", "Al Maskari": "المسكري", "Al Rawahi": "الرواحي",
    "Al Shukaili": "الشكيلي", "Al Siyabi": "السيابي", "Al Zadjali": "الزدجالي", "Al Lawati": "اللواتي",
    "Al Raisi": "الرئيسي", "Al Amri": "العامري", "Al Ghafri": "الغافري", "Al Hashmi": "الهاشمي",
    "Al Jabri": "الجابري", "Al Kharusi": "الخروصي", "Al Mamari": "المعمري", "Al Nabhani": "النبهاني",
    "Al Riyami": "الريامي", "Al Saadi": "السعدي", "Al Shamsi": "الشامسي", "Al Wahaibi": "الوهيبي",
    "Al Yahyai": "اليحيائي", "Al Farsi": "الفارسي", "Al Mahrouqi": "المحروقي", "Al Abri": "العبري",
    "Al Toubi": "التوبي", "Al Hosni": "الحسني", "Majan": "مجان", "Sohar": "صحار", "Ibri": "عبري",
    "Nizwa": "نزوى", "Sur": "صور", "Dhofar": "ظفار", "Musandam": "مسندم", "Batinah": "الباطنة",
    "Sharqiyah": "الشرقية", "Wadi": "الوادي",
}
WORDS = {
    "Steel": "للصلب", "Cement": "للأسمنت", "Foods": "للأغذية", "Pharma": "للأدوية", "Logistics": "للخدمات اللوجستية",
    "Electrical": "للكهربائيات", "Contracting": "للمقاولات", "Engineering": "للهندسة", "Medical": "الطبية",
    "Motors": "للسيارات", "Marine": "البحرية", "Textiles": "للمنسوجات", "Furniture": "للأثاث",
    "Plastics": "للبلاستيك", "Packaging": "للتغليف", "Technologies": "للتقنيات", "Builders": "للبناء",
    "Oilfield": "لخدمات حقول النفط", "Hospitality": "للضيافة", "Travel": "للسفر", "Agro": "الزراعية",
    "Fisheries": "للأسماك", "Glass": "للزجاج", "Paints": "للدهانات", "Security": "للأمن",
    "Printing": "للطباعة", "Dairy": "للألبان", "Water": "للمياه", "Energy": "للطاقة", "Cables": "للكابلات",
    "Granite": "للجرانيت", "Timber": "للأخشاب", "Tyres": "للإطارات", "Optics": "للبصريات",
    "Catering": "للتموين", "Interiors": "للديكور", "Chemicals": "للكيماويات", "Bakery": "للمخابز",
    "Garments": "للملابس", "Tiles": "للبلاط",
}
QUALIFIERS = ["Gulf", "National", "Modern", "United", "Premier", "Golden", "Royal", "Star", "Pearl",
              "Falcon", "Crescent", "Horizon", "Delta", "Summit", "Coastal", "Desert", "Green", "Blue",
              "Silver", "Prime", "Al Noor", "Al Maha", "Al Fajr", "Al Waha", "Al Bahar"]
QUALIFIERS_AR = {
    "Gulf": "الخليج", "National": "الوطنية", "Modern": "الحديثة", "United": "المتحدة", "Premier": "الأولى",
    "Golden": "الذهبية", "Royal": "الملكية", "Star": "النجمة", "Pearl": "اللؤلؤة", "Falcon": "الصقر",
    "Crescent": "الهلال", "Horizon": "الأفق", "Delta": "الدلتا", "Summit": "القمة", "Coastal": "الساحلية",
    "Desert": "الصحراء", "Green": "الخضراء", "Blue": "الزرقاء", "Silver": "الفضية", "Prime": "الممتازة",
    "Al Noor": "النور", "Al Maha": "المها", "Al Fajr": "الفجر", "Al Waha": "الواحة", "Al Bahar": "البحر",
}
SUFFIXES = ["LLC", "SAOG", "SPC", "Trading LLC", "Co. LLC", "Est.", "SAOC"]
MINISTRIES = ["Ministry of Health", "Ministry of Education", "Ministry of Housing", "Muscat Municipality",
              "Public Authority for Social Insurance", "Ministry of Transport", "Dhofar Municipality",
              "Ministry of Agriculture and Fisheries", "Public Authority for Water", "Ministry of Heritage and Tourism"]
FIRST_NAMES = ["Ahmed", "Mohammed", "Salim", "Said", "Khalid", "Hamad", "Sultan", "Fatma", "Aisha",
               "Maryam", "Yousuf", "Nasser", "Zahra", "Ali", "Hilal", "Badar", "Muna", "Rashid"]
GOV_CITIES = {
    "Muscat": ["Muscat", "Seeb", "Bawshar", "Muttrah", "Al Amerat", "Qurayyat"],
    "Dhofar": ["Salalah", "Taqah", "Mirbat"], "Musandam": ["Khasab"], "Al Buraimi": ["Buraimi"],
    "Ad Dakhiliyah": ["Nizwa", "Bahla", "Samail"], "Al Batinah North": ["Sohar", "Saham", "Shinas"],
    "Al Batinah South": ["Rustaq", "Barka", "Nakhal"], "Ash Sharqiyah South": ["Sur", "Jalan Bani Bu Ali"],
    "Ash Sharqiyah North": ["Ibra", "Al Mudhaibi"], "Ad Dhahirah": ["Ibri"], "Al Wusta": ["Duqm", "Haima"],
}
GOV_WEIGHTS = [45, 10, 1, 3, 8, 12, 9, 4, 4, 3, 1]
FOREIGN = [("AE", "Dubai"), ("SA", "Riyadh"), ("QA", "Doha"), ("KW", "Kuwait City"), ("BH", "Manama"),
           ("IN", "Mumbai"), ("GB", "London"), ("CN", "Shanghai"), ("DE", "Hamburg")]
GROUP = {  # own entities: entity code -> (legal name, Arabic, VATIN, CR)
    "OPCO-TRADING": ("Horizon Group Trading LLC", "شركة مجموعة الأفق للتجارة", "OM1100900011", "1090011"),
    "OPCO-CONTRACTING": ("Horizon Group Contracting LLC", "شركة مجموعة الأفق للمقاولات", "OM1100900022", "1090022"),
    "OPCO-FOODS": ("Horizon Foods SAOC", "شركة الأفق للأغذية", "OM1100900033", "1090033"),
    "OPCO-AUTOMOTIVE": ("Horizon Motors LLC", "شركة الأفق للسيارات", "OM1100900044", "1090044"),
    "OPCO-HEALTHCARE": ("Horizon Healthcare SPC", "شركة الأفق للرعاية الصحية", "OM1100900055", "1090055"),
    "OPCO-LOGISTICS": ("Horizon Logistics LLC", "شركة الأفق للخدمات اللوجستية", "OM1100900066", "1090066"),
}
ENTITIES = {  # entity -> (ERP flavour for party type labels)
    "OPCO-TRADING": "sap", "OPCO-CONTRACTING": "sap", "OPCO-FOODS": "tally",
    "OPCO-AUTOMOTIVE": "dynamics", "OPCO-HEALTHCARE": "zoho", "OPCO-LOGISTICS": "tally",
}
PTYPE_LABELS = {
    "sap": {"B2B": "B2B", "B2B-NR": "B2B Not Registered", "B2G": "B2G", "B2C": "B2C"},
    "tally": {"B2B": "Registered Business", "B2B-NR": "Unregistered Business", "B2G": "Government", "B2C": "Consumer"},
    "dynamics": {"B2B": "Corporate", "B2B-NR": "Corporate - VAT not registered", "B2G": "Government", "B2C": "Individual"},
    "zoho": {"B2B": "vat_registered", "B2B-NR": "vat_not_registered", "B2G": "government", "B2C": "consumer"},
}


def rand_date(rng, start, end):
    return start + timedelta(days=rng.randint(0, (end - start).days))


def _cr(rng, used):
    while True:
        cr = str(rng.randint(1000000, 1399999))
        if cr not in used:
            used.add(cr)
            return cr


def make_parties(rng, n):
    parties, used_keys, used_vat, used_cr = [], set(), set(), set()
    while len(parties) < n:
        roll = rng.random()
        country, city, gov = "OM", None, None
        if roll < 0.05:
            ptype = "B2G"
            name = rng.choice(MINISTRIES) + ("" if rng.random() < 0.3 else f" - {rng.choice(['Directorate', 'Department', 'Office'])} {rng.randint(1, 400)}")
            name_ar = "وزارة " + rng.choice(list(FAMILIES.values()))
        elif roll < 0.18:
            ptype = "B2C"
            fam = rng.choice(list(FAMILIES))
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice(FIRST_NAMES)} {fam}"
            name_ar = FAMILIES[fam]
        else:
            fam, w1, q = rng.choice(list(FAMILIES)), rng.choice(list(WORDS)), rng.choice(QUALIFIERS)
            w2 = rng.choice(list(WORDS))
            name = f"{fam} {q} {w1} {w2} {rng.choice(SUFFIXES)}" if rng.random() < 0.5 else f"{q} {fam} {w1} {rng.choice(SUFFIXES)}"
            name_ar = f"شركة {FAMILIES[fam]} {QUALIFIERS_AR[q]} {WORDS[w1]}" + (f" {WORDS[w2]}" if name.startswith(fam) else "")
            ptype = "B2B" if rng.random() < 0.85 else "B2B-NR"
            if rng.random() < 0.12:
                country, city = rng.choice(FOREIGN)
        key = name_key(name)
        if key in used_keys:
            continue
        used_keys.add(key)
        if country == "OM":
            gov = rng.choices(list(GOV_CITIES), weights=GOV_WEIGHTS)[0]
            city = rng.choice(GOV_CITIES[gov])
        vat = ""
        if ptype == "B2B" and country == "OM":
            while True:
                vat = f"OM11{rng.randint(0, 99999999):08d}"
                if vat not in used_vat:
                    used_vat.add(vat)
                    break
        elif ptype == "B2B" and country in ("AE", "SA"):
            vat = str(rng.randint(10**14, 10**15 - 1))      # 15-digit GCC TRN style
        zone, id_scheme, id_value = "", "", ""
        if country == "OM":
            zone = "MO"
            if ptype in ("B2B", "B2B-NR") and rng.random() < 0.06:
                zone = rng.choice(["SEZAD", "SHRFZ", "SLLFZ", "AFZ"])
                id_scheme, id_value = "SZLN", f"{zone[:2]}-{rng.randint(10000, 99999)}"
            elif ptype == "B2G":
                id_scheme, id_value = "OTHID", f"GOV-{rng.randint(1000, 9999)}"
        elif ptype in ("B2B", "B2B-NR") and not vat:
            id_scheme, id_value = "TIN", str(rng.randint(10**8, 10**9 - 1))
        area = rng.choice(["Al Khuwair", "Ruwi", "Ghala", "Al Hail", "Madinat Sultan Qaboos", "Wadi Kabir",
                           "Al Mabelah", "Industrial Area", "Souq Area", "Al Qurum", "Business District"])
        line2 = f"{area}, Block {rng.randint(100, 999)}"
        line3 = f"PO Box {rng.randint(10, 9999)}"
        if ptype == "B2C" and rng.random() < 0.5:
            line2, line3 = "", ""
        created = rand_date(rng, date(2005, 1, 1), date(2026, 6, 30))
        last = rand_date(rng, created, date(2026, 11, 20)) if rng.random() < 0.93 else None
        slug = "".join(ch for ch in name.lower() if ch.isalnum())[:14] or "contact"
        parties.append({
            "name_en": name, "name_ar": name_ar, "vatin": vat, "ptype": ptype, "country": country,
            "governorate": gov or "", "city": city or "",
            "address": f"Way {rng.randint(100, 9999)}, Building {rng.randint(1, 999)}",
            "line2": line2, "line3": line3, "zone": zone, "id_scheme": id_scheme, "id_value": id_value,
            "postal_code": str(rng.choice([111, 112, 113, 114, 115, 116, 118, 121, 130, 133, 211, 311, 411, 511, 611])) if country == "OM" else str(rng.randint(10000, 99999)),
            "phone": f"+968 {rng.choice(['9', '7', '2'])}{rng.randint(1000000, 9999999)}" if country == "OM" else f"+{rng.randint(1, 99)} {rng.randint(10**8, 10**9 - 1)}",
            "email": f"accounts@{slug}.om" if country == "OM" else f"ap@{slug}.com",
            "cr_number": _cr(rng, used_cr) if country == "OM" and ptype in ("B2B", "B2B-NR") else "",
            "created": created, "last": last,
        })
    return parties


def main(rows=31300, seed=42, out_dir="sample_data"):
    rng = random.Random(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    parties = make_parties(rng, int(rows * 0.78))
    ents = list(ENTITIES)
    records, truth = [], []
    code_seq = {e: 10000 for e in ents}

    def add(e, p, extra_truth=()):
        code_seq[e] += 1
        flavour = ENTITIES[e]
        rec = {
            "Entity": e, "Customer Code": f"{e.split('-')[1][:3]}-{code_seq[e]}",
            "Customer Name": p["name_en"], "Arabic Name": p["name_ar"], "VAT Number": p["vatin"],
            "CR Number": p["cr_number"], "Customer Type": PTYPE_LABELS[flavour][p["ptype"]],
            "Country": p["country"], "Governorate": p["governorate"], "City": p["city"],
            "Address": p["address"], "Address Line 2": p["line2"], "Address Line 3": p["line3"],
            "Zone": ("Mainland" if flavour == "tally" and p["zone"] == "MO" else p["zone"]),
            "Identifier Type": p["id_scheme"], "Identifier Value": p["id_value"], "Postal Code": p["postal_code"], "Phone": p["phone"], "Email": p["email"],
            "Created Date": p["created"].isoformat(),
            "Last Transaction Date": p["last"].isoformat() if p["last"] else "",
            "Intercompany Code": p.get("ic", ""),
            "Status": "Active" if rng.random() > 0.07 else "Blocked",
            "Internal Credit Limit": rng.choice([0, 5000, 10000, 25000, 50000]),   # not needed: dropped on load
        }
        records.append(rec)
        for c in extra_truth:
            truth.append((len(records) - 1, c))
        return len(records) - 1

    party_rows = {}
    for i, p in enumerate(parties):
        k = 1 if rng.random() < 0.85 else rng.choice([2, 2, 3])          # shared group customers
        party_rows[i] = [add(e, p) for e in rng.sample(ents, k)]

    def mark(idx, code):
        truth.append((idx, code))

    # ---- group companies selling to each other (intercompany customers); some lack the IC code
    group_rows = []
    for e in ents:
        for sister in rng.sample([x for x in ents if x != e], 2):
            nm, ar, vat, cr = GROUP[sister]
            gp = {"name_en": nm, "name_ar": ar, "vatin": vat, "ptype": "B2B", "country": "OM", "governorate": "Muscat",
                  "city": "Muscat", "address": "Way 3011, Building 120", "line2": "Al Khuwair, Block 230",
                  "line3": "PO Box 1500", "zone": "MO", "id_scheme": "", "id_value": "", "postal_code": "133",
                  "phone": "+968 24400000", "email": f"finance.{sister.split('-')[1].lower()}@horizon-group.om",
                  "cr_number": cr, "created": date(2010, 1, 1), "last": date(2026, 11, 1),
                  "ic": "" if rng.random() < 0.3 else "IC-" + sister.split("-")[1][:4]}
            group_rows.append(add(e, gp))
    group_rows_set = set(group_rows)

    def pick(cond, share):
        cands = [i for i, r in enumerate(records) if cond(r) and i not in group_rows_set]
        return rng.sample(cands, int(len(cands) * share))

    om_b2b = lambda r: r["Country"] == "OM" and r["VAT Number"].startswith("OM")

    # ---- VAT errors
    for i in pick(om_b2b, 0.05):
        records[i]["VAT Number"] = ""; mark(i, "VAT-01")
    for i in pick(om_b2b, 0.02):
        v = records[i]["VAT Number"]; records[i]["VAT Number"] = v[:-1] if rng.random() < 0.5 else v[:5] + "O" + v[6:]; mark(i, "VAT-02")
    for i in pick(om_b2b, 0.008):
        records[i]["VAT Number"] = rng.choice(["OM0000000000", "OM1111111111", "OM1234567890"]); mark(i, "VAT-03")
    for i in pick(om_b2b, 0.03):
        v = records[i]["VAT Number"]; records[i]["VAT Number"] = rng.choice([f"om{v[2:]}", f"OM {v[2:6]} {v[6:]}", f"{v[:6]}-{v[6:]}"]); mark(i, "VAT-06")
    for i in pick(om_b2b, 0.003):
        records[i]["Country"] = "AE"; records[i]["Governorate"] = ""; mark(i, "VAT-04")
    pool = pick(om_b2b, 0.004)
    for a, b in zip(pool[::2], pool[1::2]):
        records[b]["VAT Number"] = records[a]["VAT Number"]; mark(a, "VAT-05"); mark(b, "VAT-05")

    # ---- Names
    for i in pick(lambda r: True, 0.003):
        records[i]["Customer Name"] = ""; records[i]["Arabic Name"] = ""; mark(i, "NAM-01")
    for i in pick(lambda r: r["Customer Name"], 0.04):
        n = records[i]["Customer Name"]; records[i]["Customer Name"] = rng.choice([n + "  ", " " + n, n.replace(" ", "  ", 1)]); mark(i, "NAM-03")
    for i in pick(lambda r: r["Country"] == "OM" and r["Customer Type"] not in ("B2C", "Consumer", "Individual", "consumer") and r["Arabic Name"], 0.25):
        records[i]["Arabic Name"] = ""; mark(i, "NAM-04")
    for i in pick(lambda r: r["Customer Name"], 0.015):
        records[i]["Customer Name"] = records[i]["Customer Name"].strip() + rng.choice([" (OLD)", " - DO NOT USE", " BLOCKED", " 99123456"]); mark(i, "NAM-05")
    for i in pick(lambda r: r["Arabic Name"] and r["Customer Name"], 0.005):
        records[i]["Customer Name"] = records[i]["Arabic Name"]; records[i]["Arabic Name"] = ""; mark(i, "NAM-06")

    # ---- Address and zone (PINT OM: IBR-019-OM, CL-13-OM, IBR-150..152-OM)
    not_b2c = lambda r: r["Customer Type"] not in ("B2C", "Consumer", "Individual", "consumer")
    for i in pick(not_b2c, 0.04):
        records[i]["Address"] = ""; records[i]["City"] = ""; mark(i, "ADR-01")
    for i in pick(lambda r: not_b2c(r) and r["Address"] and r["Address Line 2"], 0.04):
        records[i][rng.choice(["Address Line 2", "Address Line 3"])] = ""; mark(i, "ADR-05")
    for i in pick(lambda r: not_b2c(r) and r["Postal Code"], 0.02):
        records[i]["Postal Code"] = ""; mark(i, "ADR-06")
    for i in pick(lambda r: r["Country"] == "OM" and r["Postal Code"], 0.02):
        records[i]["Postal Code"] = rng.choice(["PC 112", "11200", "P.O. 33"]); mark(i, "ADR-04")
    for i in pick(lambda r: r["Zone"] in ("MO", "Mainland"), 0.02):
        records[i]["Zone"] = rng.choice(["Free Zone", "Industrial", "N/A", "Knowledge Oasis"]); mark(i, "ADR-02")
    for i in pick(lambda r: not_b2c(r) and r["Zone"] in ("MO", "Mainland"), 0.05):
        records[i]["Zone"] = ""; mark(i, "ADR-08")
    for i in pick(lambda r: r["Identifier Type"] == "SZLN", 0.3):
        records[i]["Identifier Type"] = ""; records[i]["Identifier Value"] = ""; mark(i, "ADR-07")
    for i in pick(lambda r: r["Country"] not in ("", "OM"), 0.05):
        records[i]["Country"] = rng.choice(["", "GCC", "Overseas"]); mark(i, "ADR-03")
        if records[i]["VAT Number"]:
            mark(i, "VAT-02")

    # ---- Classification
    for i in pick(lambda r: r["Customer Type"], 0.05):
        records[i]["Customer Type"] = ""; mark(i, "CLS-01")
    for i in pick(lambda r: r["VAT Number"].startswith("OM") and len(r["VAT Number"]) == 12, 0.005):
        e = records[i]["Entity"]; records[i]["Customer Type"] = PTYPE_LABELS[ENTITIES[e]]["B2C"]; mark(i, "CLS-02")
    for i in pick(lambda r: r["Customer Type"] in ("B2G", "Government", "government"), 0.3):
        e = records[i]["Entity"]; records[i]["Customer Type"] = PTYPE_LABELS[ENTITIES[e]]["B2B-NR"]; mark(i, "CLS-03")

    # ---- Registration and identifiers (IBR-016-OM, CL-06-OM)
    for i in pick(lambda r: r["CR Number"] and r["VAT Number"].startswith("OM"), 0.08):
        records[i]["CR Number"] = ""; mark(i, "REG-01")
    for i in pick(lambda r: r["CR Number"], 0.01):
        records[i]["CR Number"] = rng.choice(["CR-" + records[i]["CR Number"], records[i]["CR Number"][:4] + "A", "1-" + records[i]["CR Number"]]); mark(i, "REG-02")
    for i in pick(lambda r: r["CR Number"] and not r["VAT Number"] and not r["Identifier Value"]
                  and r["Customer Type"] in [v["B2B-NR"] for v in PTYPE_LABELS.values()], 0.15):
        records[i]["CR Number"] = ""; mark(i, "REG-03"); mark(i, "REG-01")
    for i in pick(lambda r: r["Identifier Type"] == "TIN" and not r["VAT Number"], 0.15):
        records[i]["Identifier Type"] = ""; records[i]["Identifier Value"] = ""; mark(i, "REG-03")
    for i in pick(lambda r: r["Identifier Type"] in ("TIN", "OTHID"), 0.1):
        records[i]["Identifier Type"] = rng.choice(["Licence", "Gov Ref", "Tax Code"]); mark(i, "REG-04")

    # ---- Contacts
    for i in pick(lambda r: r["Email"], 0.02):
        records[i]["Email"] = rng.choice([records[i]["Email"].replace("@", " at "), records[i]["Email"].replace(".om", ""), "accounts@"]); mark(i, "CON-01")
    for i in pick(lambda r: r["Country"] == "OM" and r["Phone"], 0.02):
        records[i]["Phone"] = rng.choice(["968 123", "+968 1234567", "0000000", "+968 88888888"]); mark(i, "CON-02")
    for i in pick(lambda r: True, 0.03):
        records[i]["Phone"] = ""; records[i]["Email"] = ""; mark(i, "CON-03")
    for i in pick(lambda r: True, 0.005):
        records[i]["Customer Code"] = ""; mark(i, "LIF-02")

    # ---- Cross-entity identity conflict: shared party, VATIN blank in one entity
    shared = [rows_ for rows_ in party_rows.values() if len(rows_) > 1 and records[rows_[0]]["VAT Number"].startswith("OM")]
    for rows_ in rng.sample(shared, int(len(shared) * 0.15)):
        tgt = rng.choice(rows_)
        if records[tgt]["VAT Number"]:
            records[tgt]["VAT Number"] = ""
            mark(tgt, "VAT-01")

    # ---- DUP-03 truth: shared party whose copies (same name) disagree on VATIN after all injections
    for rows_ in party_rows.values():
        if len(rows_) < 2:
            continue
        live = [r_ for r_ in rows_ if name_key(records[r_]["Customer Name"]) == name_key(records[rows_[0]]["Customer Name"])
                and name_key(records[r_]["Customer Name"])
                and len({records[x]["Entity"] for x in rows_}) > 1]
        vats = {clean_vatin(records[r_]["VAT Number"]) for r_ in live}
        if len(live) > 1 and len({records[r_]["Entity"] for r_ in live}) > 1 and (len(vats - {""}) > 1 or ("" in vats and len(vats) > 1)):
            for r_ in live:
                mark(r_, "DUP-03")

    # ---- Exact duplicates within entity (copied record, new code)
    base_n = len(records)
    for i in rng.sample([k for k in range(base_n) if k not in group_rows_set], int(base_n * 0.02)):
        src = dict(records[i]); e = src["Entity"]; code_seq[e] += 1
        src["Customer Code"] = f"{e.split('-')[1][:3]}-{code_seq[e]}"
        records.append(src); j = len(records) - 1
        mark(i, "DUP-01"); mark(j, "DUP-01")
        for (ri, c) in [t for t in truth if t[0] == i and not c_is_dup(t[1])]:
            mark(j, c)

    # ---- Probable duplicates within entity (typo, word order, abbreviation)
    for i in rng.sample([k for k in range(base_n) if k not in group_rows_set], int(base_n * 0.02)):
        src = dict(records[i]); n = src["Customer Name"].strip()
        if not n or len(n.split()) < 3:
            continue
        words = n.split()
        variant = rng.choice(["typo", "swap", "drop"])
        if variant == "typo":
            w = max(range(len(words)), key=lambda k: len(words[k])); t = words[w]
            words[w] = t[:len(t) // 2] + t[len(t) // 2 + 1:]
        elif variant == "swap":
            words[1], words[2] = words[2], words[1]
        else:
            words = words[:2] + words[3:] if len(words) > 4 else words[:-2] + ["Est."]
        src["Customer Name"] = " ".join(words)
        e = src["Entity"]; code_seq[e] += 1
        src["Customer Code"] = f"{e.split('-')[1][:3]}-{code_seq[e]}"
        records.append(src); j = len(records) - 1
        # v3.2 (CR-33): a shared VAT or CR number makes it the same customer even with a misspelt name
        dcode = "DUP-01" if (src["VAT Number"] or src["CR Number"]) else "DUP-02"
        mark(i, dcode); mark(j, dcode)

    # ---- v3.2 group policy (CR-33): one customer record for all entities. A shared group customer
    # held under a different code in each entity, and a sister company set up as a customer in
    # several entities, are duplicates of each other.
    for rows_ in party_rows.values():
        if len(rows_) > 1:
            for r_ in rows_:
                mark(r_, "DUP-01")
    by_name = {}
    for r_ in group_rows:
        by_name.setdefault(records[r_]["Customer Name"], []).append(r_)
    for rows_ in by_name.values():
        if len(rows_) > 1:
            for r_ in rows_:
                mark(r_, "DUP-01")

    # ---- Legacy placeholders
    for e in ents:
        for nm in rng.sample(["CASH CUSTOMER", "CASH SALES", "TEST CUSTOMER", "DUMMY", "MISC SALES", "WALK-IN", "SUNDRY DEBTORS - GENERAL", "XXX"], 4):
            code_seq[e] += 1
            records.append({"Entity": e, "Customer Code": f"{e.split('-')[1][:3]}-{code_seq[e]}", "Customer Name": nm,
                            "Arabic Name": "", "VAT Number": "", "CR Number": "", "Customer Type": "",
                            "Country": "OM", "Governorate": "Muscat", "City": "Muscat", "Address": "", "Address Line 2": "",
                            "Address Line 3": "", "Zone": "", "Identifier Type": "", "Identifier Value": "", "Postal Code": "",
                            "Intercompany Code": "",
                            "Phone": "", "Email": "", "Created Date": "2006-01-01", "Last Transaction Date": "2026-11-01",
                            "Status": "Active", "Internal Credit Limit": 0})
            for c in ("NAM-02", "CLS-01", "ADR-01", "ADR-06", "ADR-08", "CON-03"):
                mark(len(records) - 1, c)

    df = pd.DataFrame(records)
    order = list(range(len(df))); rng.shuffle(order)
    remap = {old: new for new, old in enumerate(order)}
    df = df.iloc[order].reset_index(drop=True)
    df.to_csv(out / "customer_master_30k.csv", index=False, encoding="utf-8-sig")
    gt = pd.DataFrame([(f"R{remap[i] + 1:06d}", c) for i, c in truth], columns=["record_id", "code"]).drop_duplicates()
    gt.to_csv(out / "ground_truth_30k.csv", index=False)

    # SME-sized exports with different headers to demonstrate column mapping
    small = df[df["Entity"] == "OPCO-FOODS"].head(400)
    small.rename(columns={"Customer Name": "Ledger Name", "VAT Number": "VAT TIN", "Customer Type": "Registration Type",
                          "Governorate": "State", "Customer Code": "Ledger Code", "Phone": "Mobile No",
                          "Email": "Email ID", "Last Transaction Date": "Last Invoice Date"}) \
        .drop(columns=["Entity"]).to_excel(out / "sme_tally_style_ledgers.xlsx", index=False)
    small2 = df[df["Entity"] == "OPCO-HEALTHCARE"].head(400)
    small2.rename(columns={"Customer Name": "Display Name", "VAT Number": "Tax Registration Number",
                           "Customer Type": "VAT Treatment", "Governorate": "Billing State", "City": "Billing City",
                           "Address": "Billing Address", "Customer Code": "Contact ID", "Phone": "Mobile Phone",
                           "Email": "Email Address", "Country": "Billing Country"}) \
        .drop(columns=["Entity"]).to_csv(out / "sme_zoho_style_contacts.csv", index=False, encoding="utf-8-sig")
    print(f"{len(df):,} records, {len(gt):,} injected anomalies, entities: {df['Entity'].nunique()}")


def c_is_dup(code):
    return code.startswith("DUP")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=31300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="sample_data")
    a = ap.parse_args()
    main(a.rows, a.seed, a.out)
