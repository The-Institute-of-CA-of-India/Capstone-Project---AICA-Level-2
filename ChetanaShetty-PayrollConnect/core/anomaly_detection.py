"""Explainable payroll anomaly detection.

Two clearly separated layers:

1. **Rule-based checks** (method = 'rule'): compare each employee's current month with the
   employee's own history (median of earlier approved months) using configurable thresholds.
2. **Statistical model** (method = 'statistical'): an Isolation Forest (scikit-learn) trained on
   the company's historical employee-months. Used only when enough history exists
   (``MIN_TRAINING_ROWS``). Every statistical flag is explained by the features that deviate
   most from the employee's (or company's) normal pattern, expressed as robust z-scores.

Neither layer changes any figure: anomalies are advisory and go to the CA review screen.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from statistics import median

from .money import D, ZERO

MIN_TRAINING_ROWS = 40
FEATURES = ["earned_gross", "irregular", "deductions", "tds", "net_pay", "paid_ratio"]
FEATURE_LABELS = {"earned_gross": "earned gross", "irregular": "incentive/bonus/arrears", "deductions":
                  "deductions (excl. TDS)", "tds": "TDS", "net_pay": "net salary", "paid_ratio": "paid-days ratio"}


@dataclass
class Settings:
    salary_increase_pct: float = 25.0
    incentive_multiple: float = 3.0
    tds_change_pct: float = 50.0
    tds_change_min: float = 5000.0
    deduction_multiple: float = 2.0
    net_change_pct: float = 30.0
    contamination: float = 0.05


def features_of(row: dict) -> dict:
    irregular = sum((D(row.get(k)) for k in ("incentives", "commission", "bonus", "arrears")), ZERO)
    tds = D(row.get("tds_normal")) + D(row.get("tds_incentive"))
    deductions = D(row.get("total_deductions")) - tds
    days = D(row.get("month_days")) or Decimal(30)
    return {"earned_gross": float(D(row.get("earned_gross"))), "irregular": float(irregular),
            "deductions": float(deductions), "tds": float(tds), "net_pay": float(D(row.get("net_pay"))),
            "paid_ratio": float(D(row.get("paid_days")) / days)}


def _pct(new: float, old: float) -> float:
    return (new - old) / old * 100 if old else 0.0


def rule_checks(current: list[dict], history: dict[int, list[dict]], settings: Settings | None = None) -> list[dict]:
    """current: rows of the month; history: employee_id -> list of earlier rows (oldest first)."""
    s = settings or Settings()
    out: list[dict] = []
    add = lambda row, kind, sev, text: out.append({"employee_id": row.get("employee_id"), "kind": kind,
                                                   "severity": sev, "method": "rule", "score": None,
                                                   "explanation": f"{row.get('emp_code')}: {text}"})
    by_pan: dict = {}
    by_bank: dict = {}
    for row in current:
        f = features_of(row)
        hist = [features_of(h) for h in history.get(row.get("employee_id"), [])]
        status = row.get("emp_status") or row.get("status")
        if status == "Inactive" and f["earned_gross"] > 0:
            add(row, "inactive_paid", "high", "salary is being paid to an inactive employee.")
        if f["earned_gross"] == 0 and status == "Active":
            add(row, "zero_salary", "medium", "zero salary for an active employee.")
        # pan_key / bank_key: decrypted values supplied by the caller (never stored by this module)
        if row.get("pan_key"):
            by_pan.setdefault(("PAN", row["pan_key"].upper()), []).append(row)
        if row.get("bank_key"):
            by_bank.setdefault(("bank account", row["bank_key"]), []).append(row)
        if not hist:
            continue
        med = {k: median(h[k] for h in hist) for k in FEATURES}
        regular_now = f["earned_gross"] - f["irregular"]
        regular_med = med["earned_gross"] - med["irregular"]
        if regular_med and _pct(regular_now, regular_med) >= s.salary_increase_pct and f["paid_ratio"] >= 0.99:
            add(row, "salary_increase", "medium",
                f"regular salary {regular_now:,.0f} is {_pct(regular_now, regular_med):.0f}% above the usual "
                f"{regular_med:,.0f} (median of {len(hist)} earlier month(s)).")
        if f["irregular"] > 0:
            base = max(med["irregular"], 1.0)
            ref = max(regular_med, 1.0)
            if f["irregular"] > s.incentive_multiple * max(base, ref * 0.5):
                add(row, "high_incentive", "medium",
                    f"incentive/bonus {f['irregular']:,.0f} is unusually high compared with the usual "
                    f"{med['irregular']:,.0f} and regular salary {regular_med:,.0f}.")
        if (abs(f["tds"] - med["tds"]) >= s.tds_change_min and
                (med["tds"] == 0 or abs(_pct(f["tds"], med["tds"])) >= s.tds_change_pct)):
            add(row, "tds_fluctuation", "low",
                f"TDS {f['tds']:,.0f} differs significantly from the usual {med['tds']:,.0f}.")
        if med["deductions"] > 0 and f["deductions"] > s.deduction_multiple * med["deductions"]:
            add(row, "abnormal_deduction", "medium",
                f"deductions {f['deductions']:,.0f} are more than {s.deduction_multiple:g}x the usual "
                f"{med['deductions']:,.0f}.")
        if med["net_pay"] and abs(_pct(f["net_pay"], med["net_pay"])) >= s.net_change_pct:
            add(row, "net_change", "low",
                f"net salary changed by {_pct(f['net_pay'], med['net_pay']):.0f}% "
                f"({med['net_pay']:,.0f} -> {f['net_pay']:,.0f}).")
    for key, rows in list(by_pan.items()) + list(by_bank.items()):
        if len(rows) > 1:
            codes = ", ".join(r.get("emp_code") for r in rows)
            what = key[0]
            for r in rows:
                add(r, "possible_duplicate", "high", f"same {what} as {codes} - possible duplicate employee.")
    return out


def statistical_checks(current: list[dict], training: list[dict], settings: Settings | None = None) -> list[dict]:
    """Isolation Forest over historical employee-months. Returns [] when history is insufficient."""
    s = settings or Settings()
    if len(training) < MIN_TRAINING_ROWS or not current:
        return []
    try:
        import numpy as np
        from sklearn.ensemble import IsolationForest
    except ImportError:
        return []
    X = np.array([[features_of(r)[k] for k in FEATURES] for r in training], dtype=float)
    Y = np.array([[features_of(r)[k] for k in FEATURES] for r in current], dtype=float)
    model = IsolationForest(n_estimators=200, contamination=s.contamination, random_state=42)
    model.fit(X)
    pred = model.predict(Y)
    scores = model.score_samples(Y)
    med = np.median(X, axis=0)
    mad = np.median(np.abs(X - med), axis=0) * 1.4826
    mad[mad == 0] = np.where(np.std(X, axis=0)[mad == 0] > 0, np.std(X, axis=0)[mad == 0], 1.0)
    out = []
    for row, p, sc, y in zip(current, pred, scores, Y):
        if p != -1:
            continue
        z = (y - med) / mad
        order = np.argsort(-np.abs(z))[:2]
        reasons = [f"{FEATURE_LABELS[FEATURES[i]]} {y[i]:,.2f} vs typical {med[i]:,.2f} (robust z = {z[i]:+.1f})"
                   for i in order]
        out.append({"employee_id": row.get("employee_id"), "kind": "statistical_outlier",
                    "severity": "medium" if sc < -0.6 else "low", "method": "statistical",
                    "score": float(-sc),
                    "explanation": f"{row.get('emp_code')}: Isolation Forest outlier (score {-sc:.2f}) - "
                                   + "; ".join(reasons) + "."})
    return out


def detect(current: list[dict], history: dict[int, list[dict]], settings: Settings | None = None) -> dict:
    training = [r for rows in history.values() for r in rows]
    rules = rule_checks(current, history, settings)
    stats = statistical_checks(current, training, settings)
    return {"items": rules + stats, "model_used": len(training) >= MIN_TRAINING_ROWS,
            "training_rows": len(training)}
