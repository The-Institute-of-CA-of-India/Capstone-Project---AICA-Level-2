"""Built-in calculation self-tests (Help > Run Calculation Tests).

The first three are the required reference figures; the rest cross-check that the
year-wise tables, reverse calculations and formatting agree with the formulas.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core import calculations as c
from core.formatting import inr, lakh_crore


@dataclass
class TestResult:
    name: str
    expected: str
    actual: str
    passed: bool


def _num(name: str, expected: float, actual: float, tol: float = 1.0,
         as_inr: bool = True) -> TestResult:
    f = inr if as_inr else (lambda x: f"{x:.4f}")
    return TestResult(name, f(expected), f(actual), abs(actual - expected) <= tol)


def run_all() -> list[TestResult]:
    results: list[TestResult] = []

    def safe(name: str, fn) -> None:  # one failing test must not stop the others
        try:
            results.append(fn())
        except Exception as exc:  # pragma: no cover - reported in the dialog
            results.append(TestResult(name, "-", f"Error: {exc}", False))

    # ---- Required reference figures -------------------------------------
    safe("Lumpsum ₹1,00,000 @12% for 10 yrs",
         lambda: _num("Lumpsum ₹1,00,000 @12% for 10 yrs", 310585,
                      round(c.fv_lumpsum(100000, 12, 10))))
    safe("SIP ₹10,000/month @12% for 10 yrs",
         lambda: _num("SIP ₹10,000/month @12% for 10 yrs", 2323391,
                      round(c.fv_sip(10000, 12, 120))))
    safe("EMI on ₹10,00,000 @9% for 20 yrs",
         lambda: _num("EMI on ₹10,00,000 @9% for 20 yrs", 8997,
                      round(c.emi(1000000, 9, 240))))

    # ---- Consistency checks ------------------------------------------
    safe("SIP year-wise table matches formula", lambda: _num(
        "SIP year-wise table matches formula", c.fv_sip(10000, 12, 120),
        c.calc_sip({"amount": 10000, "rate": 12, "years": 10}).rows[-1][4]))
    safe("Lumpsum year-wise table matches formula", lambda: _num(
        "Lumpsum year-wise table matches formula", c.fv_lumpsum(100000, 12, 10),
        c.calc_lumpsum({"amount": 100000, "rate": 12, "years": 10}).rows[-1][3]))
    safe("Step-up SIP with 0% step-up = normal SIP", lambda: _num(
        "Step-up SIP with 0% step-up = normal SIP", c.fv_sip(10000, 12, 120),
        c.fv_stepup_sip(10000, 0, 12, 10)))
    safe("Goal SIP reaches the target", lambda: _num(
        "Goal SIP reaches the target", 5000000,
        c.fv_sip(c.sip_for_target(5000000, 11, 180), 11, 180)))
    safe("Step-up goal SIP reaches the target", lambda: _num(
        "Step-up goal SIP reaches the target", 5000000,
        c.fv_stepup_sip(c.stepup_sip_for_target(5000000, 10, 11, 15), 10, 11, 15)))
    safe("Loan fully repaid at end of schedule", lambda: _num(
        "Loan fully repaid at end of schedule", 0,
        c.calc_emi({"principal": 1000000, "rate": 9, "years": 20}).rows[-1][5]))
    safe("CAGR: ₹1 lakh doubling in 6 yrs", lambda: _num(
        "CAGR: ₹1 lakh doubling in 6 yrs", (2 ** (1 / 6) - 1) * 100,
        c.cagr(100000, 200000, 6), tol=1e-6, as_inr=False))
    safe("XIRR: ₹1,00,000 → ₹1,21,000 in 2 yrs", lambda: _num(
        "XIRR: ₹1,00,000 → ₹1,21,000 in 2 yrs",
        ((121000 / 100000) ** (365 / 731) - 1) * 100,
        c.xirr([(date(2020, 1, 1), -100000), (date(2022, 1, 1), 121000)]),
        tol=1e-4, as_inr=False))

    def swp() -> TestResult:
        r = c.calc_swp({"corpus": 1000000, "withdrawal": 10000, "rate": 0,
                        "increase": 0, "years": 30})
        lasts = dict((s[0], s[1]) for s in r.summary)["Corpus lasts"]
        return TestResult("SWP: ₹10 lakh at ₹10,000/month, 0% return",
                          "8 years 4 months", lasts, lasts == "8 years 4 months")
    safe("SWP", swp)

    def retirement() -> TestResult:
        r = c.calc_retirement({"cur_age": 35, "ret_age": 60, "life_exp": 85,
                               "expense": 50000, "pre_inflation": 6, "post_inflation": 6,
                               "rate": 12, "post_return": 8, "existing": 500000})
        end = r.rows[-1][5]
        return TestResult("Retirement corpus lasts exactly till life expectancy",
                          inr(0), inr(end), abs(end) < 5)
    safe("Retirement", retirement)

    safe("Indian format ₹ 12,34,567", lambda: TestResult(
        "Indian format ₹ 12,34,567", "₹ 12,34,567", inr(1234567),
        inr(1234567) == "₹ 12,34,567"))
    safe("Crore display", lambda: TestResult(
        "Crore display", "1.23 Crore", lakh_crore(12345678),
        lakh_crore(12345678) == "1.23 Crore"))
    return results


if __name__ == "__main__":
    for t in run_all():
        print(("PASS" if t.passed else "FAIL"), t.name, "| expected", t.expected,
              "| got", t.actual)
