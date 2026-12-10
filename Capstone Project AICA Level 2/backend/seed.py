"""Seed templates and default demo workspace data."""

from copy import deepcopy
import json
from typing import Any
import uuid

from backend.auth import hash_password, utc_iso
from backend.database import get_connection
from backend.tax_engine import FINANCIAL_YEARS


SAMPLE_FAMILY: list[dict[str, Any]] = [
    {
        "id": "m1",
        "name": "Rajesh (Father - Trader)",
        "type": "individual",
        "age": 55,
        "selectedRegime": "auto",
        "salary": {"gross": 0, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        "houseProperty": {"selfLoanInterest": 0, "letOutRent": 360000, "municipalTaxes": 20000, "letOutLoanInterest": 0},
        "business": {"type": "44ad", "grossReceipts": 4000000, "declaredPercentage": 8, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 0, "ltcg112A": 0, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 35000, "depositInterest": 120000, "dividendIncome": 15000, "familyPension": 0, "otherIncome": 0},
        "deductions": {
            "sec80C": 150000,
            "sec80CCD1B": 0,
            "sec80CCD2": 0,
            "sec80DSelf": 25000,
            "sec80DParents": 0,
            "parentsAreSenior": True,
            "sec80E": 0,
            "sec80G": 0,
            "sec80Other": 0,
        },
    },
    {
        "id": "m2",
        "name": "Sunita (Mother - Salaried)",
        "type": "individual",
        "age": 51,
        "selectedRegime": "auto",
        "salary": {"gross": 1450000, "hraExempt": 120000, "ltaExempt": 0, "profTax": 2500},
        "houseProperty": {"selfLoanInterest": 150000, "letOutRent": 0, "municipalTaxes": 0, "letOutLoanInterest": 0},
        "business": {"type": "none", "grossReceipts": 0, "declaredPercentage": 0, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 0, "ltcg112A": 0, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 20000, "depositInterest": 40000, "dividendIncome": 10000, "familyPension": 0, "otherIncome": 0},
        "deductions": {
            "sec80C": 150000,
            "sec80CCD1B": 50000,
            "sec80CCD2": 50000,
            "sec80DSelf": 25000,
            "sec80DParents": 30000,
            "parentsAreSenior": True,
            "sec80E": 0,
            "sec80G": 10000,
            "sec80Other": 0,
        },
    },
    {
        "id": "m3",
        "name": "Aman (Son - IT Consultant)",
        "type": "individual",
        "age": 26,
        "selectedRegime": "auto",
        "salary": {"gross": 0, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        "houseProperty": {"selfLoanInterest": 0, "letOutRent": 0, "municipalTaxes": 0, "letOutLoanInterest": 0},
        "business": {"type": "44ada", "grossReceipts": 2200000, "declaredPercentage": 50, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 40000, "stcgNormal": 0, "ltcg112A": 60000, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 18000, "depositInterest": 30000, "dividendIncome": 8000, "familyPension": 0, "otherIncome": 0},
        "deductions": {
            "sec80C": 150000,
            "sec80CCD1B": 0,
            "sec80CCD2": 0,
            "sec80DSelf": 15000,
            "sec80DParents": 0,
            "parentsAreSenior": False,
            "sec80E": 0,
            "sec80G": 0,
            "sec80Other": 0,
        },
    },
    {
        "id": "m4",
        "name": "Sharma HUF / Elder",
        "type": "huf",
        "age": 45,
        "selectedRegime": "auto",
        "salary": {"gross": 0, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        "houseProperty": {"selfLoanInterest": 0, "letOutRent": 180000, "municipalTaxes": 12000, "letOutLoanInterest": 0},
        "business": {"type": "none", "grossReceipts": 0, "declaredPercentage": 0, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 50000, "ltcg112A": 0, "ltcgNormal": 150000},
        "otherSources": {"savingsInterest": 45000, "depositInterest": 320000, "dividendIncome": 25000, "familyPension": 0, "otherIncome": 0},
        "deductions": {
            "sec80C": 150000,
            "sec80CCD1B": 0,
            "sec80CCD2": 0,
            "sec80DSelf": 0,
            "sec80DParents": 0,
            "parentsAreSenior": True,
            "sec80E": 0,
            "sec80G": 15000,
            "sec80Other": 0,
        },
    },
]

VERMA_SENIOR_FAMILY: list[dict[str, Any]] = [
    {
        "id": "v1",
        "name": "Shri R.K. Verma (Super Senior)",
        "type": "individual",
        "age": 82,
        "selectedRegime": "auto",
        "salary": {"gross": 0, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        "houseProperty": {"selfLoanInterest": 0, "letOutRent": 240000, "municipalTaxes": 15000, "letOutLoanInterest": 0},
        "business": {"type": "none", "grossReceipts": 0, "declaredPercentage": 8, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 0, "ltcg112A": 0, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 25000, "depositInterest": 620000, "dividendIncome": 40000, "familyPension": 0, "otherIncome": 0},
        "deductions": {"sec80C": 150000, "sec80CCD1B": 0, "sec80CCD2": 0, "sec80DSelf": 50000, "sec80DParents": 0, "parentsAreSenior": True, "sec80E": 0, "sec80G": 20000, "sec80Other": 0},
    },
    {
        "id": "v2",
        "name": "Meena Verma (Senior Citizen)",
        "type": "individual",
        "age": 66,
        "selectedRegime": "auto",
        "salary": {"gross": 0, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        "houseProperty": {"selfLoanInterest": 0, "letOutRent": 0, "municipalTaxes": 0, "letOutLoanInterest": 0},
        "business": {"type": "none", "grossReceipts": 0, "declaredPercentage": 8, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 0, "ltcg112A": 0, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 22000, "depositInterest": 380000, "dividendIncome": 15000, "familyPension": 120000, "otherIncome": 0},
        "deductions": {"sec80C": 100000, "sec80CCD1B": 0, "sec80CCD2": 0, "sec80DSelf": 35000, "sec80DParents": 0, "parentsAreSenior": True, "sec80E": 0, "sec80G": 0, "sec80Other": 0},
    },
    {
        "id": "v3",
        "name": "Vikram Verma (Salaried Tech Lead)",
        "type": "individual",
        "age": 37,
        "selectedRegime": "auto",
        "salary": {"gross": 2400000, "hraExempt": 240000, "ltaExempt": 0, "profTax": 2500},
        "houseProperty": {"selfLoanInterest": 200000, "letOutRent": 0, "municipalTaxes": 0, "letOutLoanInterest": 0},
        "business": {"type": "none", "grossReceipts": 0, "declaredPercentage": 8, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 0, "ltcg112A": 0, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 18000, "depositInterest": 25000, "dividendIncome": 12000, "familyPension": 0, "otherIncome": 0},
        "deductions": {"sec80C": 150000, "sec80CCD1B": 50000, "sec80CCD2": 120000, "sec80DSelf": 25000, "sec80DParents": 50000, "parentsAreSenior": True, "sec80E": 0, "sec80G": 0, "sec80Other": 0},
    },
    {
        "id": "v4",
        "name": "Ananya Verma (Architect - 44ADA)",
        "type": "individual",
        "age": 34,
        "selectedRegime": "auto",
        "salary": {"gross": 0, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        "houseProperty": {"selfLoanInterest": 0, "letOutRent": 0, "municipalTaxes": 0, "letOutLoanInterest": 0},
        "business": {"type": "44ada", "grossReceipts": 3200000, "declaredPercentage": 50, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 0, "ltcg112A": 0, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 12000, "depositInterest": 45000, "dividendIncome": 5000, "familyPension": 0, "otherIncome": 0},
        "deductions": {"sec80C": 150000, "sec80CCD1B": 0, "sec80CCD2": 0, "sec80DSelf": 20000, "sec80DParents": 0, "parentsAreSenior": False, "sec80E": 0, "sec80G": 0, "sec80Other": 0},
    },
]

BLANK_FAMILY: list[dict[str, Any]] = [
    {
        "id": f"m{i}",
        "name": f"Family Member {i}",
        "type": "individual",
        "age": age,
        "selectedRegime": "auto",
        "salary": {"gross": 0, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        "houseProperty": {"selfLoanInterest": 0, "letOutRent": 0, "municipalTaxes": 0, "letOutLoanInterest": 0},
        "business": {"type": "none", "grossReceipts": 0, "declaredPercentage": 8, "expenses": 0, "heavyVehicles": 0, "otherVehicles": 0},
        "capitalGains": {"stcg111A": 0, "stcgNormal": 0, "ltcg112A": 0, "ltcgNormal": 0},
        "otherSources": {"savingsInterest": 0, "depositInterest": 0, "dividendIncome": 0, "familyPension": 0, "otherIncome": 0},
        "deductions": {
            "sec80C": 0,
            "sec80CCD1B": 0,
            "sec80CCD2": 0,
            "sec80DSelf": 0,
            "sec80DParents": 0,
            "parentsAreSenior": False,
            "sec80E": 0,
            "sec80G": 0,
            "sec80Other": 0,
        },
    }
    for i, age in enumerate([40, 38, 26, 22], start=1)
]


def save_plan_assessees(conn: Any, plan_id: str, assessees: list[dict[str, Any]]) -> None:
    """Replace all assessee rows for a plan in order."""
    now = utc_iso()
    conn.execute("DELETE FROM assessees WHERE plan_id = ?", (plan_id,))
    for idx, item in enumerate(assessees):
        assessee_id = str(item.get("id") or f"m_{uuid.uuid4().hex[:8]}")
        normalized = {**item, "id": assessee_id}
        conn.execute(
            """
            INSERT INTO assessees (id, plan_id, sort_order, name, type, age, selected_regime, data_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assessee_id,
                plan_id,
                idx,
                normalized.get("name") or f"Member {idx + 1}",
                normalized.get("type") or "individual",
                int(normalized.get("age") or 30),
                normalized.get("selectedRegime") or "auto",
                json.dumps(normalized),
                now,
            ),
        )


def create_plan_with_assessees(
    conn: Any,
    user_id: str,
    title: str,
    client_code: str,
    fy: str,
    notes: str,
    assessees: list[dict[str, Any]],
) -> str:
    """Create a family plan and persist its assessees."""
    resolved_fy = fy if fy in FINANCIAL_YEARS else "2026-27"
    ay = FINANCIAL_YEARS[resolved_fy]["ay"]
    plan_id = f"plan_{uuid.uuid4().hex[:12]}"
    now = utc_iso()

    conn.execute(
        """
        INSERT INTO family_plans (id, user_id, title, client_code, fy, ay, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (plan_id, user_id, title, client_code, resolved_fy, ay, notes, now, now),
    )
    save_plan_assessees(conn, plan_id, assessees)
    return plan_id


def ensure_demo_seeded() -> None:
    """Seed a demo CA account and two client family plans on first launch."""
    demo_email = "demo@bharattaxplanner.in"
    with get_connection() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()
        if existing:
            return

        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        pw_hash, salt = hash_password("Demo@1234")
        now = utc_iso()
        conn.execute(
            """
            INSERT INTO users (id, email, full_name, role, password_hash, salt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, demo_email, "CA Vineeta Mantri (Demo)", "ca", pw_hash, salt, now),
        )

        create_plan_with_assessees(
            conn=conn,
            user_id=user_id,
            title="Sharma Family — Multi-Source Mix",
            client_code="CL-SHARMA-01",
            fy="2026-27",
            notes="Pre-loaded 4-member family demonstrating 44AD trader, salaried employee, 44ADA consultant, and HUF.",
            assessees=deepcopy(SAMPLE_FAMILY),
        )
        create_plan_with_assessees(
            conn=conn,
            user_id=user_id,
            title="Verma Household — Senior & Salaried Mix",
            client_code="CL-VERMA-02",
            fy="2026-27",
            notes="Includes Super Senior (82 yrs), Senior Citizen (66 yrs) with family pension, Salaried Tech Lead, and 44ADA Architect.",
            assessees=deepcopy(VERMA_SENIOR_FAMILY),
        )
