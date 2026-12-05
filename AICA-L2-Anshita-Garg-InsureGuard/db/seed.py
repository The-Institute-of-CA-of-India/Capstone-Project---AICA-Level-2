"""Seed InsureGuard's Supabase database with synthetic, fictional data.

Every company, asset, vessel, surveyor and person here is invented.

Usage (from the repo root):
    pip install -r db/requirements.txt
    python db/seed.py             # wipe all InsureGuard tables, then insert
    python db/seed.py --dry-run   # generate and summarise only; no database access

Reads SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from the environment or from
the repo's .env file. The service role key is needed because RLS blocks writes
from every other role.

Data model notes:
  * A fixed seed (42) makes every run produce identical rows, including UUIDs.
  * Money is whole INR rupees. 1 lakh = 1,00,000; 1 crore = 1,00,00,000.
  * Each policy row is the current (FY2025-26) term of a continuing programme.
    premium_history holds its five most recent renewals and claims span ten
    financial years, all linked to that programme's policy row.
  * The data is a snapshot as at AS_OF (31 Mar 2026, the end of FY2025-26).
  * claims.reserve is the total incurred estimate (including paid), and
    claims.paid always equals the sum of that claim's claim_payments.
  * documents rows point at storage_path in Supabase Storage; the files
    themselves are not uploaded. policy_analyses hold AI-extracted sub-limits,
    each value with its source clause and page (keys named sub_limit_*).
  * renewal_tasks holds checklist progress for renewals due within a year of
    AS_OF. Steps are completed in order; a few due ones are left open, so
    some show as overdue.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import uuid
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

SEED = 42
AS_OF = date(2026, 3, 31)
LAKH = 100_000
CRORE = 10_000_000
ZERO_UUID = "00000000-0000-0000-0000-000000000000"

# Children before parents so foreign keys never block the wipe.
DELETE_ORDER = [
    "renewal_tasks", "alerts", "policy_analyses", "documents", "claim_payments", "claims",
    "premium_history", "policy_layers", "policies", "policy_classes",
    "brokers", "insurers",
]
INSERT_ORDER = list(reversed(DELETE_ORDER))

PREMIUM_YEARS = [2021, 2022, 2023, 2024, 2025]      # FY2021-22 .. FY2025-26
CLAIM_YEARS = list(range(2016, 2026))               # FY2016-17 .. FY2025-26

# Market-wide yearly change in rate on line, (low, high), applied on renewal.
# Hardening after FY2020-21, flat by FY2023-24, softening since.
MARKET_RATE_CHANGE = {
    2022: (0.04, 0.14),
    2023: (-0.02, 0.06),
    2024: (-0.07, 0.01),
    2025: (-0.10, -0.02),
}

# -----------------------------------------------------------------------------
# Fictional reference data
# -----------------------------------------------------------------------------

INSURERS = [
    ("Saptarishi General Insurance Co. Ltd", "public"),
    ("Nilgiri General Assurance Co. Ltd", "public"),
    ("Kestrel General Insurance Ltd", "private"),
    ("Vantage Shield General Insurance Ltd", "private"),
    ("Pranavi Health Insurance Ltd", "standalone"),
]
BROKERS = [
    "Lighthouse Insurance Brokers Pvt Ltd",
    "Tamarind Risk Advisors Pvt Ltd",
]

GROUP = "Veltora Energy Ltd"

SURVEYORS = {
    "property": ["Pinnacle Loss Assessors Pvt Ltd", "Meghdoot Surveyors & Loss Assessors",
                 "Coralstone Adjusters Pvt Ltd"],
    "marine": ["Bluewater Marine Surveyors LLP", "Ashwath & Ranade Surveyors"],
    "financial": ["Kalpavriksha Forensic Advisory LLP", "Coralstone Adjusters Pvt Ltd"],
    "motor": ["Ashwath & Ranade Surveyors", "Meghdoot Surveyors & Loss Assessors"],
}

# Per class: code, insured entity, territory, policy start (month, day) within
# FY2025-26, FY2021-22 sum insured / limit, FY2021-22 rate on line, FY2021-22
# deductible, extra yearly rate drift, insurer panel size, broker index,
# surveyor pool, assets, locations, causes, and claim weights by severity band.
CLASSES = [
    dict(name="Offshore Property/OEE", code="OFF", entity="Veltora Offshore Pvt Ltd",
         territory="Indian offshore waters and onshore terminals", start=(4, 1),
         si=42_000 * CRORE, rol=0.0012, ded=10 * CRORE, drift=0.03, panel=4, broker=0,
         surveyor="property",
         assets=["Neelvarna-A wellhead platform", "Neelvarna-B process platform",
                 "Tarangini FPSO", "Ratnadeep jack-up rig", "Veltora-North subsea pipeline",
                 "Suvarnarekha onshore receiving terminal"],
         locations=["Western offshore block VL-1", "Western offshore block VL-2",
                    "Eastern offshore block VL-4", "Onshore terminal, Gujarat coast",
                    "Onshore terminal, Andhra coast"],
         causes=["Fire", "Explosion", "Cyclone damage", "Machinery breakdown",
                 "Riser damage", "Supply vessel collision with platform", "Lightning strike"],
         weights=dict(small=0, medium=6, large=4)),
    dict(name="Marine Cargo", code="MC", entity=GROUP, territory="Worldwide", start=(4, 1),
         si=24_000 * CRORE, rol=0.0003, ded=2 * LAKH, drift=0.0, panel=3, broker=0,
         surveyor="marine",
         assets=["line pipe consignment", "subsea valve consignment", "gas turbine spares",
                 "drilling chemicals consignment", "regasification skid module",
                 "solar module consignment"],
         locations=["Nhava Sheva to Hazira road transit", "Singapore to Visakhapatnam voyage",
                    "Rotterdam to Kandla voyage", "Chennai port container yard",
                    "Mundra to Ahmedabad rail transit"],
         causes=["Wet damage", "Handling damage", "Theft and pilferage", "Short delivery",
                 "Truck overturned in transit", "Container lost overboard"],
         weights=dict(small=22, medium=3, large=0)),
    dict(name="Marine Hull", code="MH", entity="Veltora Shipping Ltd",
         territory="Worldwide trading limits", start=(7, 1),
         si=5_800 * CRORE, rol=0.0060, ded=1 * CRORE, drift=0.02, panel=3, broker=1,
         surveyor="marine",
         assets=["MV Veltora Pride", "MT Veltora Meghna", "OSV Coral Sentinel",
                 "AHTS Sea Lantern", "DSV Deepreach"],
         locations=["Off Mumbai outer anchorage", "Kandla approach channel", "Gulf of Oman",
                    "Paradip port", "Strait of Malacca"],
         causes=["Collision", "Grounding", "Heavy weather damage", "Main engine breakdown",
                 "Engine room fire", "Contact damage at berth"],
         weights=dict(small=6, medium=4, large=2)),
    dict(name="CGL", code="CGL", entity=GROUP, territory="India", start=(4, 1),
         si=500 * CRORE, rol=0.0150, ded=25 * LAKH, drift=0.0, panel=2, broker=0,
         surveyor="property",
         assets=["Hazira fabrication yard", "Corporate office, Navi Mumbai",
                 "Pipeline right-of-way near Vadodara", "Visakhapatnam storage depot"],
         locations=["Hazira", "Navi Mumbai", "Vadodara", "Visakhapatnam"],
         causes=["Third-party bodily injury", "Third-party property damage",
                 "Sudden and accidental pollution", "Product liability"],
         weights=dict(small=5, medium=2, large=1)),
    dict(name="Terrorism", code="TER", entity=GROUP, territory="India", start=(4, 1),
         si=30_000 * CRORE, rol=0.0002, ded=5 * CRORE, drift=0.0, panel=2, broker=0,
         surveyor="property",
         assets=["Eastern offshore control room", "Suvarnarekha onshore receiving terminal",
                 "Hazira fabrication yard"],
         locations=["Eastern offshore block VL-4", "Onshore terminal, Andhra coast", "Hazira"],
         causes=["Sabotage", "Riot and civil commotion damage", "Malicious damage"],
         weights=dict(small=0, medium=1, large=1)),
    dict(name="EAR/CAR", code="EAR", entity="Veltora Projects Ltd",
         territory="Project sites in India", start=(4, 1),
         si=7_500 * CRORE, rol=0.0015, ded=1 * CRORE, drift=0.0, panel=3, broker=1,
         surveyor="property",
         assets=["Green hydrogen pilot plant, Kutch", "Coastal LNG jetty phase II",
                 "Solar park expansion block C", "Desalination unit, Hazira"],
         locations=["Kutch", "Kakinada", "Rajasthan solar zone", "Hazira"],
         causes=["Collapse during erection", "Flood and water ingress",
                 "Failure during testing and commissioning", "Fire at site",
                 "Theft of materials"],
         weights=dict(small=7, medium=4, large=2)),
    dict(name="D&O", code="DO", entity=GROUP, territory="Worldwide excluding USA/Canada",
         start=(10, 1),
         si=400 * CRORE, rol=0.0200, ded=1 * CRORE, drift=-0.02, panel=2, broker=1,
         surveyor="financial",
         assets=["Board of Veltora Energy Ltd", "Board of Veltora Shipping Ltd"],
         locations=["Navi Mumbai"],
         causes=["Securities claim", "Regulatory investigation costs",
                 "Employment practices claim"],
         weights=dict(small=2, medium=1, large=0)),
    dict(name="Cyber", code="CY", entity=GROUP, territory="Worldwide", start=(10, 1),
         si=250 * CRORE, rol=0.0300, ded=2 * CRORE, drift=0.06, panel=2, broker=1,
         surveyor="financial",
         assets=["Offshore SCADA network", "Group ERP system", "Corporate email platform",
                 "Terminal control network"],
         locations=["Navi Mumbai data centre", "Western offshore block VL-1", "Hazira"],
         causes=["Ransomware", "Business email compromise", "Data breach", "System outage"],
         weights=dict(small=3, medium=2, large=0)),
    dict(name="Group Health", code="GH", entity=GROUP, territory="India", start=(1, 1),
         si=750 * CRORE, rol=0.0350, ded=0, drift=0.04, panel=1, broker=0,
         surveyor=None,
         assets=["Group health scheme"],
         locations=["Mumbai", "Vadodara", "Kakinada", "Chennai", "Delhi"],
         causes=["Hospitalisation - cardiac", "Hospitalisation - accident",
                 "Critical illness treatment", "Hospitalisation - oncology"],
         weights=dict(small=10, medium=0, large=0)),
    dict(name="Motor", code="MOT", entity=GROUP, territory="India", start=(4, 1),
         si=400 * CRORE, rol=0.0200, ded=5_000, drift=0.01, panel=1, broker=0,
         surveyor="motor",
         assets=["Fleet tanker truck TK-117", "Fleet tanker truck TK-204", "Site crane truck CT-09",
                 "Staff bus SB-31", "Executive car EC-12"],
         locations=["Hazira", "Vadodara", "Kakinada", "Navi Mumbai", "Ahmedabad"],
         causes=["Own damage - collision", "Third-party property damage", "Fire", "Theft of vehicle"],
         weights=dict(small=30, medium=0, large=0)),
    dict(name="Money", code="MON", entity=GROUP, territory="India", start=(4, 1),
         si=50 * CRORE, rol=0.0040, ded=50_000, drift=0.0, panel=1, broker=0,
         surveyor="financial",
         assets=["Cash in transit, Vadodara office", "Site safe, Hazira",
                 "Cash counter, Kakinada base"],
         locations=["Vadodara", "Hazira", "Kakinada"],
         causes=["Cash-in-transit robbery", "Burglary of safe", "Cash counter shortage"],
         weights=dict(small=6, medium=0.5, large=0)),
    dict(name="Fidelity", code="FID", entity=GROUP, territory="India", start=(4, 1),
         si=100 * CRORE, rol=0.0050, ded=10 * LAKH, drift=0.0, panel=2, broker=0,
         surveyor="financial",
         assets=["Procurement department", "Stores, Kakinada base", "Accounts payable team"],
         locations=["Navi Mumbai", "Kakinada", "Vadodara"],
         causes=["Employee fraud - procurement", "Inventory misappropriation", "Embezzlement"],
         weights=dict(small=4, medium=1, large=0)),
]

BANDS = {  # name: (count, low, high), all in rupees
    "small": (96, 5 * LAKH, 5 * CRORE),
    "medium": (18, 5 * CRORE, 50 * CRORE),
    "large": (6, 50 * CRORE, 500 * CRORE),
}

# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------


def fy_label(start_year: int) -> str:
    return f"FY{start_year}-{(start_year + 1) % 100:02d}"


def fy_of(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def fy_bounds(start_year: int) -> tuple[date, date]:
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


def add_year(d: date) -> date:
    """End of a one-year term starting on d: the day before the same date next
    year. A term starting 29 Feb ends 28 Feb (there is no 29 Feb next year)."""
    try:
        return d.replace(year=d.year + 1) - timedelta(days=1)
    except ValueError:  # 29 February
        return date(d.year + 1, 2, 28)


def new_id(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def log_uniform(rng: random.Random, low: float, high: float) -> float:
    return math.exp(rng.uniform(math.log(low), math.log(high)))


def round_to(x: float, step: int) -> int:
    return int(round(x / step)) * step


def nice_deductible(x: float) -> int:
    """Round a deductible up to a figure an underwriter would quote."""
    if x == 0:
        return 0
    step = 5_000 if x < 5 * LAKH else (LAKH if x < 5 * CRORE else 50 * LAKH)
    return int(math.ceil(x / step)) * step


def split_shares(rng: random.Random, n: int) -> list[float]:
    """Lead share first; all shares are multiples of 5 and sum to exactly 100."""
    while True:
        cuts = sorted(rng.sample(range(5, 100, 5), n - 1))
        shares = sorted((b - a for a, b in zip([0] + cuts, cuts + [100])), reverse=True)
        if shares[0] >= 30 and shares[-1] >= 10:    # a meaningful lead, no token lines
            return [float(s) for s in shares]


# -----------------------------------------------------------------------------
# Data generation
# -----------------------------------------------------------------------------


# Days each (fictional) wording allows for notifying a loss, from the date of loss.
# Same values as db/migrations/003_draft_claims.sql.
NOTIFICATION_DAYS = {"OFF": 30, "MC": 7, "MH": 14, "CGL": 30, "TER": 7, "EAR": 14,
                     "DO": 30, "CY": 3, "GH": 30, "MOT": 7, "MON": 7, "FID": 30}


def build(rng: random.Random) -> dict[str, list[dict]]:
    data: dict[str, list[dict]] = {t: [] for t in INSERT_ORDER}

    insurers = [dict(id=new_id(rng), name=n, type=t) for n, t in INSURERS]
    brokers = [dict(id=new_id(rng), name=n) for n in BROKERS]
    data["insurers"], data["brokers"] = insurers, brokers
    general = [i for i in insurers if i["type"] != "standalone"]
    health = [i for i in insurers if i["type"] == "standalone"]

    policy_by_code: dict[str, dict] = {}
    deductible_by_code: dict[str, int] = {}
    limit_by_code: dict[str, int] = {}

    for seq, c in enumerate(CLASSES, start=1):
        class_row = dict(id=new_id(rng), name=c["name"])
        data["policy_classes"].append(class_row)

        start = date(2025 if c["start"][0] >= 4 else 2026, *c["start"])
        policy = dict(
            id=new_id(rng),
            policy_no=f"IG/{c['code']}/2025-26/{seq:04d}",
            class_id=class_row["id"],
            broker_id=brokers[c["broker"]]["id"],
            insured_entity=c["entity"],
            period_start=start.isoformat(),
            period_end=add_year(start).isoformat(),
            currency="INR",
            status="active",
            territory=c["territory"],
            description=f"{c['name']} programme for {c['entity']} and group companies "
                        f"(fictional). Renewed annually.",
            claim_notification_days=NOTIFICATION_DAYS[c["code"]],
        )
        data["policies"].append(policy)
        policy_by_code[c["code"]] = policy

        # Five renewals of premium history.
        si, rol, ded = float(c["si"]), c["rol"], float(c["ded"])
        for i, fy in enumerate(PREMIUM_YEARS):
            if i > 0:
                si *= 1 + rng.uniform(0.03, 0.06)
                lo, hi = MARKET_RATE_CHANGE[fy]
                rol *= 1 + rng.uniform(lo, hi) + c["drift"]
                if ded and rng.random() < 0.2:
                    ded *= rng.choice([1.25, 1.5, 2.0])
            si_r = round_to(si, LAKH)
            rol_r = round(rol, 6)
            premium = int(round(si_r * rol_r))
            ded_r = nice_deductible(ded)
            data["premium_history"].append(dict(
                id=new_id(rng), policy_id=policy["id"], financial_year=fy_label(fy),
                premium=premium, sum_insured=si_r, deductible=ded_r, rate_on_line=rol_r,
                tax=int(round(premium * 0.18)),       # GST at 18%
            ))
        deductible_by_code[c["code"]] = nice_deductible(c["ded"])
        limit_by_code[c["code"]] = round_to(c["si"], LAKH)

        # One layer from ground up to the current limit, shared across the panel.
        panel = health if c["code"] == "GH" else rng.sample(general, c["panel"])
        for idx, (ins, share) in enumerate(zip(panel, split_shares(rng, len(panel)))):
            data["policy_layers"].append(dict(
                id=new_id(rng), policy_id=policy["id"], insurer_id=ins["id"],
                role="lead" if idx == 0 else "follower", share_pct=share,
                layer_from=0, layer_to=si_r,
            ))

    data["claims"], data["claim_payments"] = build_claims(
        rng, policy_by_code, deductible_by_code, limit_by_code)

    # Paperwork uses its own random stream, so adding it left every row above
    # exactly as it was.
    data["documents"], data["policy_analyses"] = build_paperwork(
        random.Random(SEED + 1), data, policy_by_code)
    data["renewal_tasks"] = build_renewal_tasks(random.Random(SEED + 2), data["policies"])
    return data


def build_claims(rng, policy_by_code, deductible_by_code, limit_by_code):
    by_code = {c["code"]: c for c in CLASSES}

    # 1. Draw each claim's severity band, class, amount and loss date.
    #    Years get a slowly rising quota (10..14 claims). Large claims fall in
    #    distinct years and medium ones are spread 1-2 a year, so no year is
    #    left with only small losses.
    quotas = dict(zip(CLAIM_YEARS, [10, 11, 11, 12, 12, 12, 12, 13, 13, 14]))
    assert sum(quotas.values()) == sum(count for count, _, _ in BANDS.values())
    order = rng.sample(CLAIM_YEARS, len(CLAIM_YEARS))
    years_for = {
        "large": rng.sample(CLAIM_YEARS, BANDS["large"][0]),
        "medium": [order[i % len(order)] for i in range(BANDS["medium"][0])],
    }
    left = Counter(quotas)
    left.subtract(years_for["large"] + years_for["medium"])
    years_for["small"] = [fy for fy, n in left.items() for _ in range(n)]
    rng.shuffle(years_for["small"])

    drafts = []
    for band, (count, low, high) in BANDS.items():
        for fy in years_for[band]:
            amount = round_to(log_uniform(rng, low, high), 1_000)
            eligible = [c for c in CLASSES
                        if c["weights"][band] > 0
                        and deductible_by_code[c["code"]] <= amount
                        and amount <= 0.8 * limit_by_code[c["code"]]]
            c = rng.choices(eligible, weights=[x["weights"][band] for x in eligible])[0]
            fy_start, fy_end = fy_bounds(fy)
            fy_end = min(fy_end, AS_OF - timedelta(days=3))
            loss = fy_start + timedelta(days=rng.randrange((fy_end - fy_start).days + 1))
            drafts.append(dict(band=band, code=c["code"], amount=amount, loss=loss))
    drafts.sort(key=lambda d: d["loss"])

    # 2. Intimation date: usually within two weeks; three intimated very late.
    late = set(rng.sample([i for i, d in enumerate(drafts)
                           if d["loss"] <= AS_OF - timedelta(days=260)], 3))
    for i, d in enumerate(drafts):
        if i in late:
            delay = rng.randint(95, 240)
        elif d["code"] in ("MOT", "GH", "MON"):
            delay = rng.randint(0, 3)
        else:
            delay = min(int(rng.expovariate(1 / 5)), 30)
        d["intimation"] = min(d["loss"] + timedelta(days=delay), AS_OF)
        d["late"] = i in late

    # 3. Natural settlement time by severity; pick 10 open claims of varied age.
    for d in drafts:
        lo, hi = {"small": (30, 200), "medium": (120, 600), "large": (300, 1000)}[d["band"]]
        d["natural_close"] = d["intimation"] + timedelta(days=rng.randint(lo, hi))
    still_running = [i for i, d in enumerate(drafts) if d["natural_close"] > AS_OF]
    recent = sorted(still_running, key=lambda i: drafts[i]["loss"], reverse=True)
    open_idx = set(recent[:3])                                       # newest
    open_idx |= set(rng.sample(recent[3:], min(4, len(recent) - 3)))  # this and last year
    old = [i for i, d in enumerate(drafts)
           if d["band"] != "small" and 2018 <= fy_of(d["loss"]) <= 2023 and i not in open_idx]
    open_idx |= set(rng.sample(old, 10 - len(open_idx)))             # 2-7 years old, disputed

    closed_idx = [i for i in range(len(drafts)) if i not in open_idx]
    small_closed = [i for i in closed_idx if drafts[i]["band"] == "small"]
    nil_idx = rng.sample(small_closed, 6)
    repudiated, withdrawn = set(nil_idx[:4]), set(nil_idx[4:])

    # 4. Build rows.
    claims, payments = [], []
    seq_by_fy: Counter = Counter()
    for i, d in enumerate(drafts):
        c = by_code[d["code"]]
        fy = fy_of(d["loss"])
        seq_by_fy[fy] += 1
        asset = rng.choice(c["assets"])
        cause = rng.choice(c["causes"])
        pool = SURVEYORS.get(c["surveyor"]) if c["surveyor"] else None
        surveyor = rng.choice(pool) if pool else None
        description = f"{cause}: {asset}."
        if d["late"]:
            description += " Intimated late; delay under review with insurers."

        closed_date = None
        if i in open_idx:
            age = (AS_OF - d["loss"]).days
            status = "intimated" if age <= 45 else ("under_survey" if age <= 365 else "open")
            reserve = round_to(d["amount"] * rng.uniform(0.9, 1.2), 100)
            paid_share = {"intimated": 0.0, "under_survey": rng.uniform(0, 0.3),
                          "open": rng.uniform(0.2, 0.7)}[status]
            paid = round_to(reserve * paid_share, 100)
        else:
            closed = min(d["natural_close"], AS_OF - timedelta(days=rng.randint(0, 20)))
            closed_date = max(closed, d["intimation"])
            if i in repudiated or i in withdrawn:
                status, reserve, paid = ("repudiated" if i in repudiated else "withdrawn"), 0, 0
                description += (" Repudiated: loss not covered under policy terms."
                                if i in repudiated else " Withdrawn by insured.")
            else:
                status = "closed"
                paid = reserve = round_to(d["amount"] * rng.uniform(0.75, 1.0), 100)

        claim_id = new_id(rng)
        claims.append(dict(
            id=claim_id,
            claim_no=f"CLM/{fy_label(fy)[2:]}/{d['code']}/{seq_by_fy[fy]:03d}",
            policy_id=policy_by_code[d["code"]]["id"],
            date_of_loss=d["loss"].isoformat(),
            intimation_date=d["intimation"].isoformat(),
            cause_of_loss=cause,
            location=rng.choice(c["locations"]),
            description=description,
            reserve=reserve,
            paid=paid,
            status=status,
            surveyor=surveyor,
            closed_date=closed_date.isoformat() if closed_date else None,
        ))
        payments += build_payments(rng, claim_id, paid, d["intimation"],
                                   closed_date or AS_OF, final=closed_date is not None)
    return claims, payments


def build_payments(rng, claim_id, paid, first_day, last_day, final):
    """Split `paid` into interim and final payments that sum to it exactly."""
    if paid <= 0:
        return []
    n = 1 if paid < 50 * LAKH else rng.randint(2, 3)
    if not final:
        n = rng.randint(1, 2)
    cuts = sorted(rng.uniform(0.2, 0.8) for _ in range(n - 1))
    parts, prev = [], 0
    for cut in cuts:
        amt = round_to(paid * (cut - prev), 100)
        parts.append(amt)
        prev = cut
    parts.append(paid - sum(parts))

    span = max((last_day - first_day).days, len(parts))
    days = sorted(rng.sample(range(1, span + 1), len(parts)))
    rows = []
    for k, (amt, offset) in enumerate(zip(parts, days)):
        is_last = k == len(parts) - 1
        pay_date = last_day if (final and is_last) else min(first_day + timedelta(days=offset), last_day)
        rows.append(dict(
            id=new_id(rng), claim_id=claim_id, payment_date=pay_date.isoformat(), amount=amt,
            type="final" if (final and is_last) else "interim",
        ))
    return rows


# -----------------------------------------------------------------------------
# Documents and AI analyses (sub-limits)
# -----------------------------------------------------------------------------

# Sub-limits per class, as an AI Analyser run would extract them from the policy
# wording: (key suffix, value, source clause, page). Values are whole rupees,
# or text where the wording states a basis rather than an amount. Motor has
# none, so one policy shows the empty state.
SUB_LIMITS = {
    "OFF": [("named_windstorm", 5_000 * CRORE, "Section I, Clause 4.2 - Named windstorm and cyclone", 14),
            ("earthquake", 2_500 * CRORE, "Section I, Clause 4.3 - Earthquake and volcanic eruption", 14),
            ("removal_of_wreck", 500 * CRORE, "Section I, Clause 7.1 - Removal of wreck and debris", 19),
            ("contractors_equipment", 100 * CRORE, "Section I, Clause 9 - Contractors' equipment on site", 22)],
    "MC": [("any_one_conveyance", 150 * CRORE, "Clause 3.1 - Limit per bottom or conveyance", 4),
           ("intermediate_storage", 50 * CRORE, "Clause 3.4 - Storage at intermediate locations", 5),
           ("war_and_strikes", 75 * CRORE, "Clause 11 - War and strikes extension", 12)],
    "MH": [("collision_liability", "Three-fourths collision liability", "Clause 8 - Three-fourths collision liability", 9),
           ("sue_and_labour", "25% of the hull value", "Clause 11 - Duty of assured (sue and labour)", 11),
           ("crew_effects", 50 * LAKH, "Additional perils clause 3 - Crew personal effects", 16)],
    "CGL": [("sudden_accidental_pollution", 50 * CRORE, "Section II, Clause 2.6 - Sudden and accidental pollution", 7),
            ("products_aggregate", 100 * CRORE, "Section II, Clause 3 - Products and completed operations aggregate", 8),
            ("defence_costs", 10 * CRORE, "Section IV, Clause 1 - Legal defence costs", 12)],
    "TER": [("business_interruption", 3_000 * CRORE, "Clause 5 - Business interruption following terrorism", 6)],
    "EAR": [("maintenance_visits", 50 * CRORE, "Endorsement 003 - Extended maintenance visits", 18),
            ("surrounding_property", 25 * CRORE, "Endorsement 119 - Existing and surrounding property", 21),
            ("expediting_expenses", 10 * CRORE, "Endorsement 006 - Express freight and overtime", 19),
            ("third_party_liability", 25 * CRORE, "Section II - Third-party liability, any one accident", 9)],
    "DO": [("investigation_costs", 20 * CRORE, "Extension 2.4 - Regulatory investigation costs", 6),
           ("crisis_communication", 2 * CRORE, "Extension 2.9 - Crisis communication costs", 7)],
    "CY": [("cyber_extortion", 25 * CRORE, "Insuring clause 4 - Cyber extortion and ransom", 5),
           ("regulatory_fines", 15 * CRORE, "Insuring clause 6 - Regulatory fines and penalties, where insurable", 6),
           ("public_relations", 2 * CRORE, "Insuring clause 8 - Public relations expenses", 7)],
    "GH": [("room_rent", "1% of sum insured per day", "Benefit table, item 2 - Room, boarding and nursing", 3),
           ("maternity", 75_000, "Benefit table, item 9 - Maternity, normal and caesarean", 4),
           ("cataract", 40_000, "Benefit table, item 12 - Cataract surgery, per eye", 4)],
    "MON": [("cash_in_transit", 50 * LAKH, "Section I - Cash in transit, any one carrying", 3),
            ("cash_in_safe", 25 * LAKH, "Section II - Cash in locked safe, any one premises", 3)],
    "FID": [("any_one_employee", 5 * CRORE, "Clause 2 - Limit any one employee", 2)],
}

# The offshore wording was re-read after a mid-term endorsement raised the
# earthquake sub-limit: the newer analysis supersedes that one value.
ENDORSEMENT_UPDATES = {
    "OFF": [("earthquake", 3_000 * CRORE, "Endorsement 004 - Revised earthquake sub-limit", 2)],
}


def slug(text: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in text).strip("-")


def doc(rng, name, path, doc_type, created: date, policy_id=None, claim_id=None) -> dict:
    return dict(id=new_id(rng), policy_id=policy_id, claim_id=claim_id, name=name,
                storage_path=path, doc_type=doc_type,
                created_at=f"{min(created, AS_OF).isoformat()}T10:00:00+05:30")


SEED_REVIEWER = "Risk cell reviewer (synthetic)"


def analysis(rng, policy_id, items, created: date, verified: bool, primary: tuple[str, int]) -> dict:
    extracted = {f"sub_limit_{key}": {"value": value, "source_clause": clause, "page": page}
                 for key, value, clause, page in items}
    created_at = f"{min(created, AS_OF).isoformat()}T15:30:00+05:30"
    verified_at = f"{min(created + timedelta(days=2), AS_OF).isoformat()}T11:00:00+05:30"
    return dict(id=new_id(rng), policy_id=policy_id, extracted=extracted,
                source_clause=primary[0], page=primary[1], verified=verified,
                verified_by=SEED_REVIEWER if verified else None,
                verified_at=verified_at if verified else None,
                risk_rating=rng.choice(["low", "medium", "medium", "high"]),
                created_at=created_at)


def build_paperwork(rng, data, policy_by_code):
    """Policy wordings, schedules and endorsements; claim forms, survey reports
    and settlement vouchers for larger claims; and AI analyses of sub-limits,
    each value carrying its source clause and page. Files live at
    storage_path in Supabase Storage (not uploaded by this script)."""
    documents, analyses = [], []

    for code, policy in policy_by_code.items():
        pid, start = policy["id"], date.fromisoformat(policy["period_start"])
        folder = f"policies/{slug(policy['policy_no'])}"
        documents.append(doc(rng, f"Policy wording {policy['policy_no']}.pdf",
                             f"{folder}/wording.pdf", "policy_wording", start - timedelta(days=5), policy_id=pid))
        documents.append(doc(rng, f"Policy schedule {policy['policy_no']}.pdf",
                             f"{folder}/schedule.pdf", "schedule", start - timedelta(days=2), policy_id=pid))

        if code in SUB_LIMITS:
            items = SUB_LIMITS[code]
            analyses.append(analysis(rng, pid, items, start + timedelta(days=rng.randint(10, 30)),
                                     verified=rng.random() < 0.6, primary=("Schedule of sub-limits", items[0][3])))
        if code in ENDORSEMENT_UPDATES:
            when = start + timedelta(days=150)
            documents.append(doc(rng, f"Endorsement 004 {policy['policy_no']}.pdf",
                                 f"{folder}/endorsement-004.pdf", "endorsement", when, policy_id=pid))
            analyses.append(analysis(rng, pid, ENDORSEMENT_UPDATES[code], when + timedelta(days=3),
                                     verified=False, primary=ENDORSEMENT_UPDATES[code][0][2:]))

    # Claim papers for claims of ₹5 crore or more, and every repudiation letter.
    for c in data["claims"]:
        if c["reserve"] < 5 * CRORE and c["status"] != "repudiated":
            continue
        cid, no = c["id"], c["claim_no"]
        folder = f"claims/{slug(no)}"
        intimated = date.fromisoformat(c["intimation_date"])
        documents.append(doc(rng, f"Claim form {no}.pdf", f"{folder}/claim-form.pdf", "claim_form",
                             intimated, claim_id=cid))
        if c["surveyor"]:
            survey = intimated + timedelta(days=rng.randint(20, 75))
            if survey <= AS_OF:
                documents.append(doc(rng, f"Survey report {no}.pdf", f"{folder}/survey-report.pdf",
                                     "survey_report", survey, claim_id=cid))
        if c["closed_date"] and c["paid"] > 0:
            documents.append(doc(rng, f"Settlement voucher {no}.pdf", f"{folder}/settlement-voucher.pdf",
                                 "settlement_voucher", date.fromisoformat(c["closed_date"]), claim_id=cid))
        if c["status"] == "repudiated":
            documents.append(doc(rng, f"Repudiation letter {no}.pdf", f"{folder}/repudiation-letter.pdf",
                                 "correspondence", date.fromisoformat(c["closed_date"]), claim_id=cid))

    return documents, analyses


# -----------------------------------------------------------------------------
# Renewal checklist progress
# -----------------------------------------------------------------------------

# Same steps and target dates (days before expiry) as apps/web/lib/renewals/compute.ts.
RENEWAL_STEPS = [
    ("info_to_broker", 90, "Exposure values and 5-year claims history sent to the broker."),
    ("quotes_received", 45, "Quotes in from the lead and two follow markets."),
    ("terms_finalised", 30, "Rate, deductible and panel shares agreed."),
    ("approval", 21, "Approved by the risk committee."),
    ("cover_note", 7, "Cover note received from the lead insurer."),
    ("premium_paid", 0, "Premium paid by NEFT before inception."),
]
STUCK_NOTES = {
    "quotes_received": "Follow market quote still awaited.",
    "terms_finalised": "Lead insurer pushing for a higher deductible.",
    "approval": "Waiting for the risk committee meeting.",
    "cover_note": "Chased the broker for the cover note.",
    "premium_paid": "Payment request raised with treasury.",
}


def build_renewal_tasks(rng, policies):
    """Checklist rows for every policy expiring within a year of AS_OF.

    Steps are done in order. Once due, the first step is always done and each
    later one 85% of the time; one not yet due is done early only if its target is within
    two weeks. The first step left open may carry a note on why it is stuck.
    """
    rows = []
    for p in policies:
        end = date.fromisoformat(p["period_end"])
        if not 0 <= (end - AS_OF).days <= 365:
            continue
        for step, before, note in RENEWAL_STEPS:
            due = end - timedelta(days=before)
            if due <= AS_OF:
                # Every renewal has at least been started once its first target passes.
                done = step == "info_to_broker" or rng.random() < 0.85
            else:
                done = (due - AS_OF).days <= 14 and rng.random() < 0.5
            if not done:
                if due < AS_OF and step in STUCK_NOTES and rng.random() < 0.7:
                    rows.append(dict(id=new_id(rng), policy_id=p["id"], term_end=p["period_end"], step=step,
                                     done=False, done_at=None, note=STUCK_NOTES[step]))
                break
            done_on = min(due - timedelta(days=rng.randint(0, 8)), AS_OF)
            rows.append(dict(id=new_id(rng), policy_id=p["id"], term_end=p["period_end"], step=step,
                             done=True, done_at=f"{done_on.isoformat()}T11:00:00+05:30",
                             note=note if rng.random() < 0.5 else None))
    return rows


# -----------------------------------------------------------------------------
# Summary and database I/O
# -----------------------------------------------------------------------------


def crore(x: float) -> str:
    return f"₹{x / CRORE:,.2f} Cr"


def summarise(data: dict[str, list[dict]]) -> None:
    claims = data["claims"]
    print("Generated rows:")
    for t in INSERT_ORDER:
        print(f"  {t:<16} {len(data[t]):>4}")
    statuses = Counter(c["status"] for c in claims)
    open_n = sum(statuses[s] for s in ("intimated", "under_survey", "open"))
    print(f"\nClaim status: {dict(sorted(statuses.items()))} -> {open_n} open")
    print(f"Claims by FY: {dict(sorted(Counter(c['claim_no'][4:11] for c in claims).items()))}")
    late = [c for c in claims
            if (date.fromisoformat(c["intimation_date"]) - date.fromisoformat(c["date_of_loss"])).days > 60]
    print(f"Late intimations (>60 days): {len(late)}")
    sizes = Counter("small" if c["reserve"] < 5 * CRORE else "medium" if c["reserve"] < 50 * CRORE
                    else "large" for c in claims if c["reserve"] > 0)
    print(f"Incurred size mix (non-nil claims): {dict(sizes)}")
    print(f"Total incurred: {crore(sum(c['reserve'] for c in claims))}, "
          f"paid: {crore(sum(c['paid'] for c in claims))}")


def load_env() -> None:
    env = Path(__file__).resolve().parents[1] / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def connect():
    load_env()
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        sys.exit("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set (in .env or the environment).")
    try:
        from supabase import create_client
    except ImportError:
        sys.exit("The supabase package is missing. Run: pip install -r db/requirements.txt")
    return create_client(url, key)


def seed(client, data: dict[str, list[dict]]) -> None:
    for table in DELETE_ORDER:
        client.table(table).delete().neq("id", ZERO_UUID).execute()
    print("Deleted existing rows.")

    for table in INSERT_ORDER:
        rows = data[table]
        for start in range(0, len(rows), 200):
            client.table(table).insert(rows[start:start + 200]).execute()

    print("\nRow counts in database:")
    for table in INSERT_ORDER:
        count = client.table(table).select("id", count="exact").limit(1).execute().count
        print(f"  {table:<16} {count:>4}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed InsureGuard with synthetic data.")
    parser.add_argument("--dry-run", action="store_true",
                        help="generate and summarise the data without touching the database")
    args = parser.parse_args()

    data = build(random.Random(SEED))
    if args.dry_run:
        summarise(data)
        return
    seed(connect(), data)


if __name__ == "__main__":
    main()
