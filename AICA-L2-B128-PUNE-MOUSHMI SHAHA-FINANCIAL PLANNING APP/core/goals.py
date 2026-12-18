"""
Goal-based planning, emergency fund, life cover and health cover.

Goals are stored in client["goals"] (a list of dicts); insurance-need inputs in
client["protection"]. Every function here is pure maths so the Goals screen and the
PDF report always show identical numbers.
"""
from __future__ import annotations

import math
import uuid
from typing import Any

from core import calculations as c
from core.formatting import inr
from data.clients import age_from_dob, totals

GOAL_TYPES = ["Retirement", "Child Education", "Child Marriage", "House", "Car",
              "Vacation", "Emergency Fund", "Custom"]

DEFAULT_YEARS = {"Child Education": 10, "Child Marriage": 18, "House": 7, "Car": 3,
                 "Vacation": 1, "Emergency Fund": 1, "Custom": 5}
DEFAULT_COST = {"Child Education": 2500000, "Child Marriage": 2000000, "House": 5000000,
                "Car": 1000000, "Vacation": 300000, "Custom": 500000}


# ======================================================================
# Defaults
# ======================================================================

def default_return(years: float, a: dict[str, Any]) -> float:
    """Expected return by horizon: <3 yrs debt, 3-5 yrs hybrid, >5 yrs equity."""
    if years < 3:
        return float(a.get("debt_return", 7.0))
    if years <= 5:
        return float(a.get("hybrid_return", 10.0))
    return float(a.get("equity_return", 12.0))


def monthly_living_expense(client: dict[str, Any]) -> float:
    """Monthly expenses excluding EMIs (loans end; living costs continue)."""
    return sum(float(r.get("amount") or 0)
               for r in client.get("cashflow", {}).get("expenses", [])
               if r.get("type") != "EMIs")


def liquid_savings(client: dict[str, Any]) -> float:
    return sum(float(a.get("value") or 0)
               for a in client.get("assets", {}).get("other_assets", [])
               if a.get("type") == "Bank balance")


def new_goal(goal_type: str, client: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """A new goal with sensible defaults taken from the profile and assumptions."""
    infl = float(a.get("goal_inflation", {}).get(goal_type, a.get("general_inflation", 6)))
    g: dict[str, Any] = {
        "id": uuid.uuid4().hex[:8], "type": goal_type, "name": goal_type,
        "cost": DEFAULT_COST.get(goal_type, 500000),
        "years": DEFAULT_YEARS.get(goal_type, 5), "inflation": infl,
        "existing": 0.0, "stepup": 0.0, "notes": "",
    }
    if goal_type == "Retirement":
        age = age_from_dob(client.get("personal", {}).get("dob", "")) or 35
        ret = int(a.get("retirement_age", 60))
        g.update({
            "cur_age": age, "ret_age": max(ret, age + 1),
            "life_exp": max(int(a.get("life_expectancy", 85)), max(ret, age + 1) + 1),
            "expense": round(monthly_living_expense(client)) or 50000,
            "pre_inflation": infl, "post_inflation": infl,
            "post_return": float(a.get("post_retirement_return", 8.0)),
        })
        g["years"] = g["ret_age"] - g["cur_age"]
    elif goal_type == "Emergency Fund":
        months = int(a.get("emergency_months", 6))
        g.update({"months": months, "inflation": 0.0,
                  "cost": round(monthly_living_expense(client) * months
                                + sum(float(l.get("emi") or 0) for l in
                                      client.get("assets", {}).get("loans", [])) * months),
                  "existing": round(liquid_savings(client))})
        g["name"] = f"Emergency Fund ({months} months)"
    g["rate"] = default_return(g["years"], a)
    return g


# ======================================================================
# Goal results
# ======================================================================

def compute_goal(g: dict[str, Any]) -> dict[str, Any]:
    """Figures for one goal. Raises CalcError for impossible inputs."""
    rate, step = float(g.get("rate", 0)), float(g.get("stepup", 0) or 0)
    existing = float(g.get("existing", 0) or 0)
    if g.get("type") == "Retirement":
        plan = c.retirement_plan(int(g["cur_age"]), int(g["ret_age"]), int(g["life_exp"]),
                                 float(g["expense"]), float(g["pre_inflation"]),
                                 float(g["post_inflation"]), rate, float(g["post_return"]),
                                 existing, step)
        return {"years": plan["years_to_retire"], "future_cost": plan["corpus"],
                "existing_fv": plan["existing_fv"], "shortfall": plan["shortfall"],
                "sip": plan["sip"], "stepup_sip": plan["stepup_sip"],
                "lumpsum": plan["lumpsum"],
                "expense_at_retirement": plan["expense_at_retirement"],
                "years_in_retirement": plan["years_in_retirement"]}
    years = int(g.get("years", 1))
    if years < 1:
        raise c.CalcError("Years to goal must be at least 1.")
    cost = float(g.get("cost", 0) or 0)
    if cost <= 0:
        raise c.CalcError("Please enter the goal's cost today.")
    fut = c.inflate(cost, float(g.get("inflation", 0)), years)
    ex_fv = c.fv_lumpsum(existing, rate, years)
    short = max(0.0, fut - ex_fv)
    sip = c.sip_for_target(short, rate, years * 12)
    return {"years": years, "future_cost": fut, "existing_fv": ex_fv, "shortfall": short,
            "sip": sip,
            "stepup_sip": c.stepup_sip_for_target(short, step, rate, years) if step else sip,
            "lumpsum": c.pv_lumpsum(short, rate, years)}


def goals_summary(client: dict[str, Any], goals: list[dict[str, Any]]) -> dict[str, Any]:
    """Total SIP needed vs monthly surplus, with a warning when it is not enough."""
    rows, total_sip, total_step, total_lump = [], 0.0, 0.0, 0.0
    for g in goals:
        try:
            r = compute_goal(g)
        except c.CalcError as exc:
            rows.append({"goal": g, "error": str(exc)})
            continue
        rows.append({"goal": g, "result": r})
        total_sip += r["sip"]
        total_step += r["stepup_sip"]
        total_lump += r["lumpsum"]
    t = totals(client)
    surplus = t["surplus"]
    gap = surplus - total_sip
    if not goals:
        status, message = "none", "No goals added yet."
    elif surplus <= 0:
        status = "bad"
        message = (f"The client has no monthly surplus (income minus expenses is "
                   f"{inr(surplus)}). Expenses must be reduced or income increased before "
                   "starting SIPs.")
    elif gap < 0:
        status = "bad"
        message = ("Monthly surplus is NOT enough for all goals. Consider: extending goal "
                   "timelines, reducing goal amounts, a yearly step-up SIP, using existing "
                   "investments as lumpsum, or prioritising the most important goals.")
    elif gap < 0.1 * surplus:
        status = "tight"
        message = "Surplus covers all goals, but with very little margin left."
    else:
        status = "ok"
        message = "Monthly surplus is sufficient for all goals."
    return {"rows": rows, "total_sip": total_sip, "total_stepup_sip": total_step,
            "total_lumpsum": total_lump, "surplus": surplus, "gap": gap,
            "existing_sips": t["existing_sips"], "status": status, "message": message}


# ======================================================================
# Life cover
# ======================================================================

def default_life_inputs(client: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    age = age_from_dob(client.get("personal", {}).get("dob", "")) or 35
    ret_age = int(a.get("retirement_age", 60))
    return {"method": "Expense replacement", "family_share": 70.0, "support_years": 20,
            "inflation": float(a.get("general_inflation", 6.0)),
            "return": float(a.get("debt_return", 7.0)) + 1.0,
            "include_loans": True, "include_goals": True, "less_investments": True,
            "consumption": 30.0, "income_growth": 5.0, "discount": 8.0,
            "ret_age": max(ret_age, age + 1)}


def earning_income(client: dict[str, Any]) -> float:
    """Monthly income that stops on death (salary, business, other – not rent)."""
    return sum(float(r.get("amount") or 0)
               for r in client.get("cashflow", {}).get("income", [])
               if r.get("type") != "Rental")


def life_cover(client: dict[str, Any], goals: list[dict[str, Any]],
               p: dict[str, Any]) -> dict[str, Any]:
    """Life cover need by two methods, minus existing cover."""
    t = totals(client)
    age = age_from_dob(client.get("personal", {}).get("dob", "")) or 35

    # 1. Expense replacement (needs based)
    annual = monthly_living_expense(client) * 12 * float(p["family_share"]) / 100
    expenses_pv = c.annuity_due_pv(annual, float(p["inflation"]), float(p["return"]),
                                   int(p["support_years"]))
    loans = t["loans"] if p.get("include_loans") else 0.0
    goal_needs = 0.0
    if p.get("include_goals"):
        for g in goals:
            if g.get("type") in ("Child Education", "Child Marriage"):
                try:
                    goal_needs += compute_goal(g)["lumpsum"]
                except c.CalcError:
                    pass
    assets = (t["investments_value"] + liquid_savings(client)) if p.get("less_investments") \
        else 0.0
    expense_need = max(0.0, expenses_pv + loans + goal_needs - assets)

    # 2. Human Life Value (income method)
    years = max(0, int(p["ret_age"]) - age)
    net_income = earning_income(client) * 12 * (1 - float(p["consumption"]) / 100)
    hlv = c.annuity_due_pv(net_income, float(p["income_growth"]), float(p["discount"]), years)

    need = expense_need if p.get("method") == "Expense replacement" else hlv
    existing = t["life_cover"]
    gap = max(0.0, need - existing)
    return {
        "annual_family_expense": annual, "expenses_pv": expenses_pv, "loans": loans,
        "goal_needs": goal_needs, "assets": assets, "expense_need": expense_need,
        "hlv_years": years, "net_income": net_income, "hlv": hlv,
        "method": p.get("method"), "need": need, "existing": existing, "gap": gap,
        "suggested_term": math.ceil(gap / 500000) * 500000 if gap > 0 else 0.0,
    }


# ======================================================================
# Health cover
# ======================================================================

def default_health_inputs(client: dict[str, Any]) -> dict[str, Any]:
    deps = client.get("personal", {}).get("dependents", [])
    family = 1 + sum(1 for d in deps if d.get("relation") in ("Spouse", "Son", "Daughter"))
    parents = any(d.get("relation") in ("Father", "Mother") for d in deps)
    ages = [age_from_dob(client.get("personal", {}).get("dob", "")) or 35]
    ages += [int(d.get("age") or 0) for d in deps]
    return {"members": family, "metro": True, "oldest_age": max(ages),
            "parents": parents, "override": 0.0}


def health_cover(client: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
    """Suggested health cover by simple, visible rules (advisor can override)."""
    base = 1000000.0 if p.get("metro") else 500000.0
    notes = [f"Base cover {'₹10 lakh (metro city)' if p.get('metro') else '₹5 lakh'}"]
    if int(p.get("members", 1)) >= 3:
        base *= 1.5
        notes.append("+50% for a family of 3 or more")
    if int(p.get("oldest_age", 0)) > 45:
        base += 500000
        notes.append("+₹5 lakh as the oldest member is above 45")
    if p.get("parents"):
        base += 1000000
        notes.append("+₹10 lakh (separate policy advised) for dependent parents")
    recommended = float(p.get("override") or 0) or base
    if p.get("override"):
        notes.append("Amount set by advisor")
    existing = totals(client)["health_cover"]
    return {"rule_amount": base, "recommended": recommended, "existing": existing,
            "gap": max(0.0, recommended - existing), "notes": notes}
