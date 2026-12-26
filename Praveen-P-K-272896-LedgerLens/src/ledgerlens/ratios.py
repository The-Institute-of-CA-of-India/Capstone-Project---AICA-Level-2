"""Ratio analysis from a trial balance.

The ratios chosen are the ones a company has to disclose under Schedule III to
the Companies Act, 2013, so the output doubles as a working for the notes to
accounts.
"""

from __future__ import annotations

import pandas as pd

GROUPS: dict[str, list[str]] = {
    "current_assets": [
        "inventories",
        "trade receivables",
        "cash & bank",
        "cash and bank",
        "short term loans",
        "other current assets",
    ],
    "current_liabilities": [
        "trade payables",
        "short term borrowings",
        "other current liabilities",
        "short term provisions",
    ],
    "inventory": ["inventories", "stock"],
    "receivables": ["trade receivables", "sundry debtors"],
    "payables": ["trade payables", "sundry creditors"],
    "equity": ["share capital", "reserves", "surplus"],
    "debt": ["long term borrowings", "short term borrowings"],
    "revenue": ["revenue from operations", "sales"],
    "other_income": ["other income"],
    "purchases": ["cost of materials", "purchases", "cost of goods"],
    "finance_cost": ["finance cost", "interest"],
    "depreciation": ["depreciation", "amortisation"],
    "expenses": [
        "cost of materials",
        "purchases",
        "employee benefit",
        "finance cost",
        "depreciation",
        "other expenses",
        "changes in inventories",
    ],
    "fixed_assets": ["property plant", "fixed asset", "tangible", "intangible"],
}


def _total(frame: pd.DataFrame, keys: list[str], side: str) -> float:
    names = frame["ledger"].str.lower()
    mask = names.apply(lambda n: any(k in n for k in keys))
    return float(frame.loc[mask, side].sum())


def _safe(numerator: float, denominator: float) -> float | None:
    if not denominator:
        return None
    return round(numerator / denominator, 2)


def compute_ratios(trial_balance: pd.DataFrame) -> dict:
    """Return the Schedule III ratios along with the figures behind them."""
    tb = trial_balance

    current_assets = _total(tb, GROUPS["current_assets"], "debit")
    current_liabilities = _total(tb, GROUPS["current_liabilities"], "credit")
    inventory = _total(tb, GROUPS["inventory"], "debit")
    receivables = _total(tb, GROUPS["receivables"], "debit")
    payables = _total(tb, GROUPS["payables"], "credit")
    equity = _total(tb, GROUPS["equity"], "credit")
    debt = _total(tb, GROUPS["debt"], "credit")
    revenue = _total(tb, GROUPS["revenue"], "credit")
    other_income = _total(tb, GROUPS["other_income"], "credit")
    purchases = _total(tb, GROUPS["purchases"], "debit")
    finance_cost = _total(tb, GROUPS["finance_cost"], "debit")
    depreciation = _total(tb, GROUPS["depreciation"], "debit")
    expenses = _total(tb, GROUPS["expenses"], "debit")
    fixed_assets = _total(tb, GROUPS["fixed_assets"], "debit")

    total_income = revenue + other_income
    profit_before_tax = total_income - expenses
    ebit = profit_before_tax + finance_cost
    ebitda = ebit + depreciation
    capital_employed = equity + debt

    ratios = [
        {
            "name": "Current ratio",
            "value": _safe(current_assets, current_liabilities),
            "unit": "times",
            "basis": "Current assets / Current liabilities",
            "comment": "Below 1 means short term dues exceed short term assets.",
        },
        {
            "name": "Debt equity ratio",
            "value": _safe(debt, equity),
            "unit": "times",
            "basis": "Total borrowings / Shareholders funds",
            "comment": "Above 2 is generally treated as highly geared by lenders.",
        },
        {
            "name": "Debt service coverage",
            "value": _safe(ebitda, finance_cost),
            "unit": "times",
            "basis": "Earnings before interest, tax and depreciation / Finance cost",
            "comment": "Lenders normally look for 1.5 times or better.",
        },
        {
            "name": "Return on equity",
            "value": _safe(profit_before_tax * 100, equity),
            "unit": "per cent",
            "basis": "Profit before tax / Shareholders funds",
            "comment": "Read along with the gearing, since debt lifts this ratio.",
        },
        {
            "name": "Inventory turnover",
            "value": _safe(purchases, inventory),
            "unit": "times",
            "basis": "Cost of materials consumed / Closing inventory",
            "comment": "A fall points to slow moving or obsolete stock.",
        },
        {
            "name": "Trade receivable turnover",
            "value": _safe(revenue, receivables),
            "unit": "times",
            "basis": "Revenue from operations / Trade receivables",
            "comment": "Convert to days to compare against the credit policy.",
        },
        {
            "name": "Trade payable turnover",
            "value": _safe(purchases, payables),
            "unit": "times",
            "basis": "Purchases / Trade payables",
            "comment": "A sharp fall can signal a stretched working capital cycle.",
        },
        {
            "name": "Net capital turnover",
            "value": _safe(revenue, current_assets - current_liabilities),
            "unit": "times",
            "basis": "Revenue / Working capital",
            "comment": "Negative working capital makes this ratio meaningless.",
        },
        {
            "name": "Net profit ratio",
            "value": _safe(profit_before_tax * 100, revenue),
            "unit": "per cent",
            "basis": "Profit before tax / Revenue from operations",
            "comment": "Compare with the preceding year and with the industry.",
        },
        {
            "name": "Return on capital employed",
            "value": _safe(ebit * 100, capital_employed),
            "unit": "per cent",
            "basis": "Earnings before interest and tax / Capital employed",
            "comment": "Should at least exceed the average cost of borrowing.",
        },
    ]

    days = {
        "Receivable days": _safe(receivables * 365, revenue),
        "Inventory days": _safe(inventory * 365, purchases),
        "Payable days": _safe(payables * 365, purchases),
    }
    if all(v is not None for v in days.values()):
        days["Working capital cycle (days)"] = round(
            days["Receivable days"] + days["Inventory days"] - days["Payable days"], 2
        )

    return {
        "figures": {
            "Revenue from operations": revenue,
            "Total income": total_income,
            "Total expenses": expenses,
            "Profit before tax": profit_before_tax,
            "EBITDA": ebitda,
            "Shareholders funds": equity,
            "Total borrowings": debt,
            "Current assets": current_assets,
            "Current liabilities": current_liabilities,
            "Fixed assets": fixed_assets,
        },
        "ratios": ratios,
        "cycle": days,
    }
