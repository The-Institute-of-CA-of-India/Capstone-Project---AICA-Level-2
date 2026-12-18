"""Product Master (database/products.json) and default asset-allocation rules.

All rates, returns and tax notes below are only STARTING values, marked "verify".
They are editable in Settings > Product Master; nothing is hard-coded elsewhere.
"""
from __future__ import annotations

import copy
import uuid
from typing import Any

from data.storage import Storage

ASSET_CLASSES = ["Equity", "Debt", "Hybrid", "Gold", "Other"]
PRODUCT_CLASSES = ASSET_CLASSES + ["Insurance"]
RISK_LEVELS = ["Low", "Low to Moderate", "Moderate", "Moderately High", "High", "Very High"]
LIQUIDITY = ["High", "Medium", "Low"]
HORIZONS = ["Short", "Medium", "Long"]          # <3 yrs, 3-5 yrs, >5 yrs
RESIDENTIAL = ["Resident", "NRI", "OCI"]
REQUIREMENTS = ["", "Girl child below 10", "Age 60+", "Salaried", "Old tax regime"]
CATEGORY_ORDER = ["Conservative", "Moderately Conservative", "Moderate",
                  "Moderately Aggressive", "Aggressive"]

EQUITY_TAX = ("Equity taxation: STCG if sold within 1 year, LTCG above the yearly "
              "exemption limit – verify current rates")
DEBT_TAX = "Gains taxed at the investor's slab rate – verify current rules"


def _p(name: str, cls: str, risk: str, rmin: float, rmax: float, lock: str, liq: str,
       tax: str, min_inv: float, horizons: list[str], min_cat: str = "Conservative",
       residential: list[str] | None = None, requires: str = "",
       goal_types: list[str] | None = None, priority: int = 5, notes: str = "",
       min_age: int = 0, max_age: int = 0) -> dict[str, Any]:
    return {
        "id": "", "name": name, "asset_class": cls, "risk_level": risk,
        "return_min": rmin, "return_max": rmax, "lock_in": lock, "liquidity": liq,
        "tax": tax, "min_investment": min_inv, "horizons": horizons,
        "min_category": min_cat, "residential": residential or list(RESIDENTIAL),
        "requires": requires, "goal_types": goal_types or [], "min_age": min_age,
        "max_age": max_age, "priority": priority, "active": True, "notes": notes,
    }


RES = ["Resident"]
DEFAULT_PRODUCTS: list[dict[str, Any]] = [
    # ---------------- Equity
    _p("Flexi Cap Fund", "Equity", "Very High", 11, 13, "None", "High", EQUITY_TAX, 500,
       ["Long"], "Moderately Conservative", priority=1),
    _p("Large Cap Fund", "Equity", "Very High", 10, 12, "None", "High", EQUITY_TAX, 500,
       ["Long"], priority=2),
    _p("Index Fund (Nifty 50)", "Equity", "Very High", 10, 12, "None", "High", EQUITY_TAX,
       500, ["Long"], priority=3, notes="Low cost; follows the market index"),
    _p("Mid Cap Fund", "Equity", "Very High", 12, 15, "None", "High", EQUITY_TAX, 500,
       ["Long"], "Moderate", priority=4),
    _p("Small Cap Fund", "Equity", "Very High", 13, 16, "None", "High", EQUITY_TAX, 500,
       ["Long"], "Moderately Aggressive", priority=5,
       notes="Highest volatility; keep to a small share"),
    _p("ELSS (Tax Saver) Fund", "Equity", "Very High", 11, 13, "3 years", "Low",
       EQUITY_TAX + "; Sec 80C deduction under the old regime", 500, ["Long"],
       "Moderately Conservative", requires="Old tax regime", priority=6),
    # ---------------- Debt
    _p("Liquid Fund", "Debt", "Low to Moderate", 6, 7, "None", "High", DEBT_TAX, 500,
       ["Short"], priority=1, notes="Good for emergency fund; money usually next day"),
    _p("Ultra Short Duration Fund", "Debt", "Low to Moderate", 6.5, 7.5, "None", "High",
       DEBT_TAX, 500, ["Short"], priority=2),
    _p("Short Duration Fund", "Debt", "Moderate", 7, 8, "None", "High", DEBT_TAX, 500,
       ["Medium"], priority=1),
    _p("Corporate Bond Fund", "Debt", "Moderate", 7, 8, "None", "High", DEBT_TAX, 500,
       ["Medium", "Long"], priority=2),
    _p("Gilt Fund", "Debt", "Moderate", 7, 8.5, "None", "High", DEBT_TAX, 500, ["Long"],
       priority=5, notes="Government securities; prices move with interest rates"),
    _p("PPF", "Debt", "Low", 7, 7.5, "15 years (partial withdrawal from year 7)", "Low",
       "EEE – tax-free interest; Sec 80C under the old regime. Verify current rate",
       500, ["Long"], residential=RES, priority=1,
       notes="Max ₹1.5 lakh per year. NRIs cannot open a new account"),
    _p("EPF / VPF", "Debt", "Low", 8, 8.5, "Till retirement / job change rules", "Low",
       "Tax-free within limits – verify current rate", 500, ["Long"], requires="Salaried",
       goal_types=["Retirement"], priority=2),
    _p("NPS (National Pension System)", "Debt", "Moderately High", 8, 10,
       "Till age 60", "Low", "Extra deduction u/s 80CCD(1B) under the old regime; part of "
       "maturity tax-free – verify", 1000, ["Long"], residential=["Resident", "NRI"],
       goal_types=["Retirement"], priority=3, min_age=18, max_age=70,
       notes="Mix of equity and debt; annuity compulsory on part of corpus"),
    _p("Sukanya Samriddhi Yojana", "Debt", "Low", 8, 8.5,
       "Till the girl turns 21 (partial at 18)", "Low",
       "EEE – tax-free; Sec 80C under the old regime. Verify current rate", 250, ["Long"],
       residential=RES, requires="Girl child below 10",
       goal_types=["Child Education", "Child Marriage"], priority=1),
    _p("Senior Citizens' Savings Scheme (SCSS)", "Debt", "Low", 8, 8.5, "5 years", "Low",
       "Interest taxable; Sec 80C on deposit (old regime). Verify current rate", 1000,
       ["Medium", "Long"], residential=RES, requires="Age 60+", priority=1,
       notes="Quarterly interest; upper limit applies"),
    _p("Post Office Schemes (NSC / TD / MIS)", "Debt", "Low", 7, 7.7, "1 to 5 years",
       "Low", "Interest taxable (NSC: 80C under old regime). Verify current rates", 1000,
       ["Medium"], residential=RES, priority=3),
    _p("Bank Fixed Deposit", "Debt", "Low", 6.5, 7.5, "7 days to 10 years", "Medium",
       "Interest taxed at slab rate; TDS applies", 1000, ["Short", "Medium"], priority=3,
       notes="NRIs use NRE / NRO deposits"),
    _p("RBI Floating Rate Savings Bonds", "Debt", "Low", 8, 8.1, "7 years", "Low",
       "Interest taxable. Verify current rate", 1000, ["Long"], residential=RES,
       priority=4),
    # ---------------- Hybrid
    _p("Arbitrage Fund", "Hybrid", "Low", 6, 7.5, "None", "High", EQUITY_TAX, 500,
       ["Short"], priority=1, notes="Debt-like returns with equity taxation"),
    _p("Balanced Advantage Fund", "Hybrid", "Moderately High", 9, 11, "None", "High",
       EQUITY_TAX, 500, ["Medium", "Long"], priority=1),
    _p("Multi Asset Allocation Fund", "Hybrid", "High", 9, 12, "None", "High",
       "Depends on equity share – verify", 500, ["Medium", "Long"], priority=2),
    _p("Aggressive Hybrid Fund", "Hybrid", "Very High", 10, 12, "None", "High",
       EQUITY_TAX, 500, ["Long"], "Moderately Conservative", priority=3),
    # ---------------- Gold / Other
    _p("Gold ETF / Gold Fund", "Gold", "High", 7, 9, "None", "High",
       "Taxed as per current rules for gold funds – verify", 500, ["Medium", "Long"],
       priority=1, notes="Hedge against inflation and rupee weakness"),
    _p("REIT / InvIT", "Other", "Moderately High", 7, 10, "None (listed units)", "Medium",
       "Distribution partly taxable – verify", 10000, ["Long"], "Moderate", priority=1),
    # ---------------- Insurance
    _p("Term Insurance", "Insurance", "Low", 0, 0, "Policy term", "Low",
       "Premium: Sec 80C under the old regime", 0, HORIZONS, priority=1,
       notes="Pure life cover – no maturity value"),
    _p("Health Insurance (Family Floater / Super Top-up)", "Insurance", "Low", 0, 0,
       "1 year (renewable)", "Low", "Premium: Sec 80D (old regime)", 0, HORIZONS,
       priority=2),
]

# Allocation % by horizon -> risk category -> asset class (each row adds to 100)
DEFAULT_ALLOCATION: dict[str, dict[str, dict[str, float]]] = {
    "Short": {
        "Conservative": {"Equity": 0, "Debt": 100, "Hybrid": 0, "Gold": 0, "Other": 0},
        "Moderately Conservative": {"Equity": 0, "Debt": 90, "Hybrid": 10, "Gold": 0,
                                    "Other": 0},
        "Moderate": {"Equity": 0, "Debt": 80, "Hybrid": 20, "Gold": 0, "Other": 0},
        "Moderately Aggressive": {"Equity": 0, "Debt": 70, "Hybrid": 30, "Gold": 0,
                                  "Other": 0},
        "Aggressive": {"Equity": 0, "Debt": 70, "Hybrid": 30, "Gold": 0, "Other": 0},
    },
    "Medium": {
        "Conservative": {"Equity": 0, "Debt": 70, "Hybrid": 30, "Gold": 0, "Other": 0},
        "Moderately Conservative": {"Equity": 0, "Debt": 50, "Hybrid": 40, "Gold": 10,
                                    "Other": 0},
        "Moderate": {"Equity": 20, "Debt": 30, "Hybrid": 40, "Gold": 10, "Other": 0},
        "Moderately Aggressive": {"Equity": 30, "Debt": 20, "Hybrid": 40, "Gold": 10,
                                  "Other": 0},
        "Aggressive": {"Equity": 40, "Debt": 10, "Hybrid": 40, "Gold": 10, "Other": 0},
    },
    "Long": {
        "Conservative": {"Equity": 20, "Debt": 60, "Hybrid": 10, "Gold": 10, "Other": 0},
        "Moderately Conservative": {"Equity": 35, "Debt": 45, "Hybrid": 10, "Gold": 10,
                                    "Other": 0},
        "Moderate": {"Equity": 50, "Debt": 30, "Hybrid": 10, "Gold": 10, "Other": 0},
        "Moderately Aggressive": {"Equity": 65, "Debt": 15, "Hybrid": 10, "Gold": 10,
                                  "Other": 0},
        "Aggressive": {"Equity": 75, "Debt": 5, "Hybrid": 10, "Gold": 5, "Other": 5},
    },
}


def default_products() -> list[dict[str, Any]]:
    items = copy.deepcopy(DEFAULT_PRODUCTS)
    for p in items:
        p["id"] = uuid.uuid4().hex[:8]
    return items


def product_label(p: dict[str, Any]) -> str:
    return f"{p['asset_class']} – {p['name']}"


class ProductStore:
    """Read / write the Product Master and allocation rules."""

    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    def load(self) -> list[dict[str, Any]]:
        """Products; seeds the default list the first time (empty file)."""
        data = self.storage.load("products")
        items = data.get("products") or []
        if not items and not data.get("seeded"):
            items = default_products()
            self.storage.save("products", {"products": items, "seeded": True})
        for p in items:   # fill any field added in a later version
            for k, v in _p("", "Other", "Low", 0, 0, "", "High", "", 0, []).items():
                p.setdefault(k, copy.deepcopy(v))
        return items

    def save(self, products: list[dict[str, Any]]) -> None:
        for p in products:
            if not p.get("id"):
                p["id"] = uuid.uuid4().hex[:8]
        self.storage.save("products", {"products": products, "seeded": True})

    def reset(self) -> list[dict[str, Any]]:
        items = default_products()
        self.save(items)
        return items

    # ---- allocation rules live in settings.json
    def allocation_rules(self) -> dict[str, dict[str, dict[str, float]]]:
        rules = self.storage.load_settings().get("allocation_rules") or {}
        merged = copy.deepcopy(DEFAULT_ALLOCATION)
        for h, cats in rules.items():
            for cat, alloc in cats.items():
                if h in merged and cat in merged[h]:
                    merged[h][cat].update({k: float(v) for k, v in alloc.items()
                                           if k in ASSET_CLASSES})
        return merged

    def save_allocation_rules(self, rules: dict[str, Any]) -> None:
        s = self.storage.load_settings()
        s["allocation_rules"] = rules
        self.storage.save_settings(s)
