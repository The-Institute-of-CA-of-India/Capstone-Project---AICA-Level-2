"""Synthetic demonstration data. ALL names, PANs and bank accounts are fictitious.

Used by the demo set-up (both apps: "Load demo data") and by the integration tests.
"""
from __future__ import annotations

import random
from decimal import Decimal

from core.fy import month_days
from database.repository import Repository
from services import payroll_service as ps

COMPANY = {"code": "BSPL", "name": "Business Solutions Pvt Ltd (DEMO)",
           "address": "Plot 12, Demo Industrial Estate, Verna, Goa 403722", "pan": "AAACB1234Z",
           "tan": "PNEB12345Z", "contact_person": "HR Manager (demo)", "email": "hr@example.com",
           "mobile": "9800000000", "payroll_frequency": "Monthly"}

FIRST = ["Aarav", "Diya", "Kabir", "Meera", "Rohan", "Sneha", "Vikram", "Ananya", "Ishaan", "Tara", "Neel", "Riya",
         "Arjun", "Kavya", "Dev", "Pooja"]
LAST = ["Naik", "Desai", "Kamat", "Prabhu", "Shetty", "Rao", "Gaonkar", "Sawant", "Pai", "Kulkarni", "Joshi", "Menon",
        "Bhat", "Fernandes", "Dsouza", "Pereira"]
ROLES = [("Accounts Executive", "ACCOUNTS"), ("Sales Manager", "SALES"), ("Inside Sales Executive", "SALES"),
         ("HR Executive", "HR"), ("Logistic Coordinator", "TRACK & TRACE"), ("Carrier Sales Representative", "DISPATCH"),
         ("IT Supervisor", "IT"), ("Support Staff", "SUPPORT")]
GROSS = [20000, 35000, 40000, 47500, 50000, 60000, 75000, 100000, 125000, 150000, 250000, 480000]


def fake_pan(rng: random.Random, surname: str) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return ("".join(rng.choice(letters) for _ in range(3)) + "P" + surname[0].upper() +
            f"{rng.randint(1000, 9999)}" + rng.choice(letters))


def split_gross(gross: int) -> dict:
    basic = round(gross * 0.5)
    hra = round(basic * 0.4)
    conv = 3300 if gross >= 30000 else 0
    med = 1250 if gross >= 30000 else 0
    return {"basic": basic, "hra": hra, "conveyance": conv, "medical": med,
            "supplementary": gross - basic - hra - conv - med, "other_allowance": 0, "fixed_gross": gross,
            "pf_monthly": min(1800, round(basic * 0.12)), "pt_monthly": 200 if gross > 15000 else 0}


def employees(n: int = 16, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        first, last = FIRST[i % len(FIRST)], LAST[(i * 5) % len(LAST)]
        role, dept = ROLES[i % len(ROLES)]
        gross = GROSS[i % len(GROSS)]
        doj = f"20{rng.randint(18, 25)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        emp = {"emp_code": f"SFS{i + 1:03d}", "name": f"{first} {last}", "designation": role, "department": dept,
               "employment_type": "Payroll", "status": "Active", "pan": fake_pan(rng, last),
               "dob": f"19{rng.randint(62, 99)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
               "doj": doj, "residential_status": "Resident", "bank_name": "Demo Bank",
               "bank_account": f"5010{rng.randint(10 ** 9, 10 ** 10 - 1)}", "ifsc": "DEMO0001234",
               "incentive_eligible": 1 if dept in ("SALES", "DISPATCH") else 0,
               "regime_declared": None if i % 5 == 0 else ("old" if i % 4 == 1 else "new"),
               "_structure": split_gross(gross)}
        out.append(emp)
    # special cases used by the demonstration
    out[3]["pan"] = ""                      # missing PAN
    out[5]["doj"] = "2026-07-15"            # joined during the year
    out[7]["dor"] = "2026-12-31"            # resigning during the year
    out[7]["status"] = "Active"
    return out


def load(repo: Repository, start_year: int = 2026, history_until: int = 7, seed: int = 7,
         company: dict | None = None) -> int:
    """Create the demo company, employees and approved history up to ``history_until`` (FY index)."""
    rng = random.Random(seed)
    comp = dict(company or COMPANY)
    existing = repo.company_by_code(comp["code"])
    cid = existing["id"] if existing else repo.save_company({**comp, "current_fy": start_year},
                                                           reason="Demo data")
    for e in employees(seed=seed):
        st = e.pop("_structure")
        emp_id = repo.save_employee(cid, e, reason="Demo data")
        repo.save_structure(emp_id, f"{start_year}-04", st, reason="Demo data")
    for m in range(1, history_until + 1):
        run_id = repo.create_run(cid, start_year, m, status="draft", source="manual", notes="Demo history")
        ps.populate_from_master(repo, run_id)
        for row in repo.run_rows(run_id):
            vals = {k: row[k] for k in ps.MONTHLY_KEYS}
            if row["incentive_eligible"]:
                vals["incentives"] = Decimal(rng.choice([0, 5000, 12000, 25000, 40000]))
            vals["lwf"] = Decimal(10)
            # simple historical TDS approximation for the demo (as if deducted by the earlier process)
            gross = row["fixed_basic"] + row["fixed_hra"] + row["fixed_supplementary"]
            vals["tds_normal"] = Decimal(0 if gross < 90000 else int(gross * Decimal("0.08")))
            vals = ps.recompute_row(vals, ps.ProrationPolicy())
            repo.upsert_monthly(run_id, row["employee_id"], {k: vals[k] for k in ps.MONTHLY_KEYS}, log=False)
        repo.db.execute("UPDATE payroll_runs SET status='historical', notes='Demo history (approved earlier)' "
                        "WHERE id=?", (run_id,))
    return cid
