"""Generates fictional data for 12 Goa client sites (Dec 2025 - Nov 2026) plus December test-upload files.

    python generate_data.py          -> data/base/*.csv  and  data/test_uploads/*

Each site has a 'personality' so the demo tells a story: 5 GREEN (well run), 4 AMBER (one or two problems), 3 RED (several problems).
All names, numbers and people are fictional. Amounts are INR ex-GST.
"""
from __future__ import annotations

import calendar
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from fm import geo

SEED = 2026
BASE_MONTHS = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)]   # 12 months: Dec 2025 - Nov 2026
REF = 11            # index of Nov 2026: site parameters below describe Nov 2026; trends run backwards from it
START = {"S03": 4}  # Zephyr Tech Park: new contract from Apr 2026 (FY 2026-27)
DECLINE = {"S10", "S11", "S12"}
TEST_MONTH = "2026-12"
ALL_MONTHS = BASE_MONTHS + [TEST_MONTH]

# id, client/site, industry, locality, contracted, rate/head, fixed fee, wage cost/head, fill0, attr, attr_trend, hire, absent, ot, cons, cons_trend, complaints/mo, sla_perf, other_pct
SITES = [
    # ---- GREEN: well run, healthy margin
    ("S01", "Aurum Beach Resort", "Hospitality", "Calangute", 36, 31000, 60000, 23800, 1.00, 0.012, 0.000, 0.20, 0.04, 0.03, 1.00, 0.000, 7, 0.95, 0.035),
    ("S02", "Meridian Multispeciality Hospital", "Healthcare", "Panaji", 48, 32500, 80000, 24800, 0.99, 0.014, 0.000, 0.20, 0.04, 0.04, 1.01, 0.000, 9, 0.94, 0.035),
    ("S03", "Zephyr Tech Park", "Corporate/IT", "Porvorim", 30, 30000, 50000, 23200, 1.00, 0.010, 0.000, 0.20, 0.03, 0.03, 0.99, 0.000, 5, 0.96, 0.035),
    ("S04", "Sahyadri Pharma Plant", "Manufacturing", "Verna", 40, 29500, 45000, 22400, 0.99, 0.013, 0.000, 0.20, 0.04, 0.04, 1.02, 0.000, 6, 0.93, 0.035),
    ("S05", "Coral Cove Hotel", "Hospitality", "Colva", 26, 30500, 40000, 23600, 1.00, 0.015, 0.000, 0.20, 0.04, 0.03, 1.00, 0.000, 6, 0.94, 0.035),
    # ---- AMBER: one or two problems
    ("S06", "Palms Retreat", "Hospitality", "Candolim", 34, 30500, 55000, 23600, 0.96, 0.042, 0.004, 0.08, 0.05, 0.05, 1.03, 0.000, 8, 0.90, 0.04),
    ("S07", "Orion Mall", "Retail", "Margao", 44, 30000, 70000, 24200, 0.99, 0.018, 0.000, 0.15, 0.05, 0.05, 1.10, 0.012, 11, 0.84, 0.04),
    ("S08", "Delta Auto Components", "Manufacturing", "Ponda", 38, 29000, 35000, 23000, 0.97, 0.020, 0.000, 0.12, 0.05, 0.10, 1.05, 0.000, 7, 0.92, 0.04),
    ("S09", "Lotus Heights Residency", "Residential", "Mapusa", 24, 29500, 30000, 23200, 0.99, 0.018, 0.000, 0.15, 0.04, 0.05, 1.04, 0.000, 13, 0.80, 0.04),
    # ---- RED: several problems
    ("S10", "Harbour View Resort", "Hospitality", "Vasco da Gama", 42, 30000, 50000, 25000, 0.92, 0.060, 0.004, 0.05, 0.08, 0.11, 1.14, 0.010, 14, 0.75, 0.05),
    ("S11", "Tropica Business Park", "Corporate/IT", "Bicholim", 32, 28500, 40000, 24800, 0.90, 0.055, 0.004, 0.03, 0.07, 0.10, 1.18, 0.012, 16, 0.70, 0.05),
    ("S12", "Blue Lagoon Resort", "Hospitality", "Arambol", 28, 29000, 45000, 25300, 0.88, 0.060, 0.005, 0.04, 0.09, 0.10, 1.12, 0.008, 12, 0.72, 0.05),
]
ITEMS = [("Floor Cleaner", "L", 95, 3.2), ("Disinfectant", "L", 140, 1.6), ("Hand Wash", "L", 110, 2.2), ("Garbage Bags", "pack", 180, 4.0), ("Toilet Tissue", "case", 820, 0.9)]
FIRST = ["Rohan", "Pooja", "Anil", "Sneha", "Vishal", "Kavita", "Ganesh", "Maria", "Joaquim", "Sheela", "Deepak", "Rita", "Santosh", "Anita", "Suresh", "Lourdes", "Prakash", "Cecilia", "Mahesh", "Shweta", "Ravi", "Nisha", "Dinesh", "Alina"]
LAST = ["Naik", "Gawas", "Fernandes", "Borkar", "Parab", "Volvoikar", "Pereira", "Dessai", "Gaonkar", "Shet", "Sawant", "Kamat", "D'Souza", "Phadte", "Velip", "Lobo"]
EXIT_REASONS = [("Better pay elsewhere", 0.34), ("Long commute / remote site", 0.20), ("Personal / family", 0.18), ("Left without notice", 0.14), ("Shift / overtime burden", 0.09), ("Retired / health", 0.05)]
SLA_H = {"Critical": 4, "High": 8, "Medium": 24, "Low": 48}
CATS = ["Housekeeping", "Pantry/Consumables", "Technical", "Staff Behaviour", "Safety"]
RECRUIT_COST = 8000   # recruitment + training cost per joiner (assumption, shown on screen)


def month_days(m):
    y, mo = map(int, m.split("-"))
    return [dt.date(y, mo, d) for d in range(1, calendar.monthrange(y, mo)[1] + 1)]


def simulate(seed=SEED):
    rng = np.random.default_rng(seed)
    emps, att, cons, cmp_, fin, sites = [], [], [], [], [], []
    for (sid, name, ind, loc, hc, rate, fixed, wage, fill0, attr, trend, hire, absent, ot, cf, ctr, cpm, slap, oth) in SITES:
        t, la, lo, _ = geo.LOCALITIES[loc][0], geo.LOCALITIES[loc][1], geo.LOCALITIES[loc][2], None
        sites.append(dict(site_id=sid, site_name=name, industry=ind, locality=loc, taluka=t, lat=la, lon=lo, contracted_hc=hc, rate_per_head=rate, fixed_fee=fixed, sla_target=90))
        seq = 0

        def new_emp(join, exit_=None, reason=""):
            nonlocal seq
            seq += 1
            emps.append(dict(emp_id=f"{sid}-E{seq:03d}", site_id=sid, emp_name=f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                             designation=rng.choice(["Housekeeper", "Housekeeper", "Housekeeper", "Supervisor", "Technician", "Gardener"], p=[.4, .25, .1, .1, .1, .05]),
                             join_date=join, exit_date=exit_, exit_reason=reason))
            return emps[-1]
        st = START.get(sid, 0)
        f0 = fill0 if sid not in DECLINE else 0.985
        start_day = dt.date(*map(int, ALL_MONTHS[st].split("-")), 1)
        active = [new_emp(start_day - dt.timedelta(days=int(rng.integers(3, 25)) if st else int(rng.integers(60, 1100)))) for _ in range(round(hc * f0))]
        for i, m in enumerate(ALL_MONTHS):
            if i < st:
                continue
            days = month_days(m)
            back = i - REF
            a_m = max(attr * 0.4, attr + trend * back) if sid not in DECLINE else max(0.012, attr + 0.0045 * back)
            cf_m = max(1.0, cf + (ctr if sid not in DECLINE else 0.012) * back)
            sla_m = min(0.97, slap - (0.02 if sid in DECLINE else 0.0) * back)
            peak = sid in ("S01", "S05", "S06", "S10", "S12") and int(m[5:]) in (11, 12, 1, 2)
            hire_m = hire if sid not in DECLINE else (0.06 if i < 5 else 0.03)
            leavers = [e for e in active if rng.random() < a_m]
            for e in leavers:
                e["exit_date"] = days[int(rng.integers(0, len(days) - 3))] + dt.timedelta(days=int(rng.integers(0, 3)))
                e["exit_reason"] = rng.choice([r for r, _ in EXIT_REASONS], p=[p for _, p in EXIT_REASONS])
                if sid in ("S10", "S11", "S12") and rng.random() < 0.35:
                    e["exit_reason"] = "Long commute / remote site" if sid == "S12" else "Better pay elsewhere"
            remaining = [e for e in active if e not in leavers]
            gap = hc - len(remaining)
            n_join = int(min(max(gap, 0), max(1, round(hc * hire_m)) + (1 if rng.random() < 0.3 else 0)))
            if sid in ("S06",) and i >= 7:
                n_join = max(0, n_join - 1)
            if sid in DECLINE:   # recruitment dries up as the site's reputation falls (remote / low pay)
                n_join = min(max(gap, 0), 3 if i < 5 else (1 if i < 8 else int(rng.random() < 0.45)))
            joiners = [new_emp(days[int(rng.integers(3, len(days)))]) for _ in range(n_join)]
            active = remaining + joiners
            # --- attendance (Mon-Sat), employee rostered when joined<=d and (no exit or exit>d)
            rost_days = [d for d in days if d.weekday() != 6]
            rostered_total, p_total, ot_total = 0, 0, 0.0
            site_emps = [e for e in emps if e["site_id"] == sid]
            for d in rost_days:
                for e in site_emps:
                    if e["join_date"] <= d and (e["exit_date"] is None or e["exit_date"] > d):
                        r = rng.random()
                        status = "A" if r < absent else ("L" if r < absent + 0.02 else "P")
                        oth_h = round(min(4.0, rng.exponential(8 * ot)) * 2) / 2 if status == "P" else 0.0
                        att.append((e["emp_id"], sid, d.isoformat(), status, oth_h))
                        rostered_total += 1
                        p_total += status == "P"
                        ot_total += oth_h
            deployed = rostered_total / len(rost_days)
            # --- consumption (monthly by item)
            cons_cost = 0.0
            for (it, unit, cost, per_head) in ITEMS:
                std = round(per_head * hc)
                f = cf_m + rng.normal(0, 0.02) + (0.10 if (it == "Floor Cleaner" and sid in ("S07", "S10", "S11")) else 0)
                qty = round(std * f)
                cons.append((sid, m, it, unit, qty, std, cost))
                cons_cost += qty * cost
            # --- complaints
            n_c = rng.poisson(cpm * (1.3 if peak else 1.0))
            ok = 0
            due = 0
            end = days[-1]
            for k in range(n_c):
                sev = rng.choice(["Critical", "High", "Medium", "Low"], p=[.12, .25, .38, .25])
                opened = dt.datetime.combine(days[int(rng.integers(0, len(days)))], dt.time(int(rng.integers(8, 19)), int(rng.integers(0, 60))))
                sh = SLA_H[sev]
                good = rng.random() < sla_m
                took = sh * (rng.uniform(0.3, 0.95) if good else rng.uniform(1.15, 2.6))
                closed = opened + dt.timedelta(hours=float(took))
                if closed > dt.datetime.combine(end, dt.time(23, 59)):
                    closed_s = ""
                else:
                    closed_s = closed.strftime("%Y-%m-%d %H:%M:%S")
                cmp_.append((f"CMP-{sid}-{m[2:4]}{m[5:7]}-{k + 1:03d}", sid, rng.choice(CATS), sev, opened.strftime("%Y-%m-%d %H:%M:%S"), closed_s, sh))
                deadline = opened + dt.timedelta(hours=sh)
                is_due = bool(closed_s) or deadline <= dt.datetime.combine(end, dt.time(23, 59))
                due += is_due
                ok += bool(closed_s) and closed <= deadline
            sla_pct = ok / due * 100 if due else 100.0
            # --- financials
            potential = rate * hc + fixed
            gross_bill = rate * deployed + fixed
            penalty = min(0.06, max(0.0, 90 - sla_pct) / 100 * 0.2) * gross_bill
            invoice = round((gross_bill - penalty) / 100) * 100
            ot_pct = ot_total / max(p_total * 8, 1)
            wage_m = wage * (1 + 0.0075 * back) if sid in DECLINE else wage   # agency cover + retention premiums creep up through the year
            labour = round(deployed * wage_m * (1 + ot_pct * 0.8) * rng.normal(1, 0.015) / 100) * 100
            other = round((oth * potential + len(joiners) * RECRUIT_COST + rng.normal(0, 3000)) / 100) * 100
            fin.append((sid, m, invoice, labour, other))
    emp_df = pd.DataFrame(emps)
    for c in ("join_date", "exit_date"):
        emp_df[c] = emp_df[c].map(lambda x: "" if x is None else x.isoformat())
    return (pd.DataFrame(sites), emp_df, pd.DataFrame(att, columns=["emp_id", "site_id", "work_date", "status", "ot_hours"]),
            pd.DataFrame(cons, columns=["site_id", "month", "item", "unit", "qty_used", "std_qty", "unit_cost"]),
            pd.DataFrame(cmp_, columns=["complaint_id", "site_id", "category", "severity", "opened_at", "closed_at", "sla_hours"]),
            pd.DataFrame(fin, columns=["site_id", "month", "invoice_amount", "labour_cost", "other_direct"]))


def build(root="data"):
    root = Path(root)
    base, test = root / "base", root / "test_uploads"
    base.mkdir(parents=True, exist_ok=True)
    test.mkdir(parents=True, exist_ok=True)
    for f in list(base.glob("*")) + list(test.glob("*")):
        f.unlink()
    sites, emps, att, cons, cmp_, fin = simulate()
    last_base = BASE_MONTHS[-1]
    cut = dt.date(2026, 11, 30).isoformat()  # base data = Dec 2025 - Nov 2026
    # ---- base (Jun-Nov): exits after 30 Nov are unknown yet; joiners after 30 Nov not yet on payroll
    b_emps = emps[emps.join_date <= cut].copy()
    b_emps.loc[b_emps.exit_date > cut, ["exit_date", "exit_reason"]] = ""
    sites.to_csv(base / "sites.csv", index=False)
    b_emps.to_csv(base / "employees.csv", index=False)
    att[att.work_date <= cut].to_csv(base / "attendance.csv", index=False)
    cons[cons.month <= last_base].to_csv(base / "consumption.csv", index=False)
    cmp_[cmp_.opened_at.str[:7] <= last_base].assign(closed_at=lambda d: d.closed_at.where(d.closed_at.str[:10] <= cut, "")).to_csv(base / "complaints.csv", index=False)
    fin[fin.month <= last_base].to_csv(base / "financials.csv", index=False)
    # ---- December test uploads (what the company would receive after month end)
    dcut = "2026-12-01"
    dec_att = att[att.work_date >= dcut]
    dec_att.to_csv(test / "1_attendance_2026-12.csv", index=False)
    new_emps = emps[emps.join_date >= dcut]
    exits = emps[(emps.exit_date >= dcut) & (emps.join_date < dcut)]
    pd.concat([new_emps, exits]).to_csv(test / "2_employee_joiners_leavers_2026-12.csv", index=False)
    cons[cons.month == TEST_MONTH].to_csv(test / "3_consumption_2026-12.csv", index=False)
    cmp_[cmp_.opened_at.str[:7] == TEST_MONTH].to_csv(test / "4_complaints_2026-12.csv", index=False)
    fin[fin.month == TEST_MONTH].to_csv(test / "5_financials_2026-12.csv", index=False)
    # a single Excel pack with all December sheets (shows multi-sheet upload)
    with pd.ExcelWriter(test / "6_december_pack.xlsx") as xw:
        cons[cons.month == TEST_MONTH].to_excel(xw, sheet_name="consumption", index=False)
        fin[fin.month == TEST_MONTH].to_excel(xw, sheet_name="financials", index=False)
        cmp_[cmp_.opened_at.str[:7] == TEST_MONTH].to_excel(xw, sheet_name="complaints", index=False)
    # error file for the validation demo
    bad = dec_att[dec_att.site_id == "S10"].head(60).copy()
    bad.iloc[0, 3] = "X"                       # invalid status
    bad.iloc[1, 4] = -2                        # negative OT
    bad.iloc[2, 2] = "2026-13-45"              # impossible date
    bad.iloc[3, 1] = "S99"                     # unknown site
    bad.iloc[4, 0] = ""                        # missing employee id
    bad = pd.concat([bad, bad.iloc[[10]]])     # duplicate row
    bad.to_csv(test / "7_attendance_2026-12_with_errors.csv", index=False)
    (test / "README_test_files.md").write_text(README, encoding="utf-8")
    return sites, emps, att, cons, cmp_, fin


README = """# Test files for the Import page (December 2026)

Base data (Dec 2025 - Nov 2026) is already loaded. Import in this order, then select December 2026 in the sidebar.

| File | Page | What it shows |
|---|---|---|
| 7_attendance_2026-12_with_errors.csv | Import Data | 6 deliberate errors are rejected with reasons; clean rows load |
| 1_attendance_2026-12.csv | Import Data | December attendance: shortage and absenteeism update |
| 2_employee_joiners_leavers_2026-12.csv | Import Data | New joiners and exits: attrition and next-month shortage forecast update |
| 3_consumption_2026-12.csv | Import Data | Consumables vs standard by item |
| 4_complaints_2026-12.csv | Import Data | Complaints and SLA |
| 5_financials_2026-12.csv | Import Data | Invoices, labour and other direct cost: revenue and gross margin |
| 6_december_pack.xlsx | Import Data | Multi-sheet Excel pack (consumption, financials, complaints) - same data as 3, 4, 5 |

Files 6 and 3/4/5 contain the same data: load either, re-loading is safe (existing rows are skipped).
"""

if __name__ == "__main__":
    s, e, a, c, k, f = build()
    print({"sites": len(s), "employees": len(e), "attendance": len(a), "complaints": len(k)})
