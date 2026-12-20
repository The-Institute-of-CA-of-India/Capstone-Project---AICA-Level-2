# Payroll and TDS Computation Methodology

This document describes exactly what the code in `core/payroll_engine.py`, `core/tax_engine.py` and `core/tds_engine.py` does. All arithmetic uses Python `Decimal`. All statutory numbers come from the approved year configuration (`tax_configs/*.json`).

## 1. Monthly salary (payroll engine)

| Step | Rule | Configurable |
|---|---|---|
| Validation | Month days > 0; 0 ≤ paid days ≤ month days. Anything else is rejected | – |
| Earned component | `fixed component × paid days ÷ month days`, rounded per component (default nearest rupee) | Method `per_component` or `prorate_gross`; rounding nearest/up/down/none; each component can be switched to "not prorated" (e.g. a fixed conveyance) |
| `prorate_gross` | The prorated gross is rounded once. Components are rounded individually, and the last prorated component absorbs the rounding difference, so the components add up exactly | – |
| Additional earnings | Holiday payment, subsistence, incentives, commission, bonus, arrears, overtime, other. These are added as entered | – |
| Earned gross | Earned components + additional earnings | – |
| Deductions (non-TDS) | PF, VPF, ESI, LWF, professional tax, advance, loan, other. **Entered or imported as given; not computed in Phase 1** | – |
| Net pay | Earned gross − (non-TDS deductions + TDS on salary + TDS on incentives) | – |
| Taxable salary of the month | Earned gross + taxable perquisites + employer NPS contribution | – |

Leave without pay is recorded for information. Proration is always driven by **paid days**. Negative earnings or deductions are accepted with a warning so that recoveries can be investigated.

## 2. Annual taxable salary (projection)

For the payroll month *m* of year *Y* (April = 1 … March = 12), each month *i* is classified as follows:

| Month | Source | `kind` |
|---|---|---|
| *i* < *m* inside employment | Approved or historical payroll of that month. The latest approved version wins over a historical one | `actual` |
| *i* < *m* with no record received (e.g. a client taken on mid-year) | Depends on the company setting *Earlier months not received* (below). By default, assumed equal to the full-month salary of the first month received after it | `assumed` (or `missing` under the strict option) |
| *i* = *m* | Salary computed for the month under review | `current` |
| *i* > *m* inside employment | Salary structure applicable to month *i*, including approved future revisions | `projected` |
| outside DOJ–DOR | Nil | `not employed` |

Irregular pay in projected months depends on the method chosen per company:

- `actual_only` (default): nil.
- `ytd_average`: the average irregular pay per month so far.
- `declared`: the employee's declared expected incentives, spread evenly.

The annual salary used for tax is the sum of all twelve rows plus the previous-employer salary declared for the year. Actual history is always used where it exists. A salary is repeated only for months not received (by default) and for future months, and each such month is shown as `assumed` or `projected`.

### Earlier months not received (company setting)
| Option | Salary of those months | TDS of those months | Effect on this month's TDS |
|---|---|---|---|
| **Assume first salary; TDS taken as deducted** (default) | Full-month regular salary of the first month received after them: the fixed components before proration, without incentives or arrears. The joining month is prorated from the date of joining | Taken as already deducted at (annual tax excluding this month's irregular pay) ÷ months of employment in the year | Monthly TDS = annual tax ÷ 12 for a full-year employee |
| Assume first salary; recover over remaining months | Same | Nil | The whole year's tax is recovered over the remaining months |
| Treat as nil | Nil, flagged "No approved payroll found …" | Nil | Only actual history counts |

The salary of the first month received therefore continues for the whole year unless the client changes it. The current month's fixed salary applies from this month onwards, and an approved salary-structure revision dated later applies from its effective month. Each assumption is flagged in the TDS flags column. Importing actual history (Historical Register) replaces the assumption the next time TDS is computed.

Worked example (tested: `test_new_client_first_month_assumed_for_whole_year`): new client taken on in December, salary ₹1,35,000 a month, new regime, PAN available. The year is 12 × 1,35,000 = 16,20,000; total income 15,45,000; tax 1,11,750 + cess 4,470 = **1,16,220**. Monthly share is 1,16,220 ÷ 12 = 9,685, and April–November are taken as 8 × 9,685 = 77,480 deducted. December TDS = (1,16,220 − 77,480) ÷ 4 = **9,685**. Under the catch-up option it is 1,16,220 ÷ 4 = 29,055.

A CA receiving a client's first package has no history of its own. The `.payroll` package therefore also carries the client's paid months of the year (statuses *approved received* or *historical*). These are stored on the CA side as *historical* months only where the CA has no approved record of its own. A month the CA has approved always takes precedence.

## 3. Annual tax (tax engine)

The steps are recorded line by line (`TaxResult.steps`) and shown in the computation screen and exports:

1. Gross salary, including perquisites, employer NPS and previous-employer salary.
2. Less exemptions. Old regime only: HRA exemption is the least of (actual HRA received; rent paid − 10% of basic; 50% or 40% of basic for metro or non-metro). Other exemptions are taken as declared.
3. Less standard deduction (regime-specific amount), and professional tax (old regime, up to its configured limit).
4. Income from salary + house property (old regime: self-occupied interest as a loss, set off up to its configured limit) + other income declared.
5. Less Chapter VI-A:
   - Old regime: 80C (including employee PF/VPF when chosen) up to its limit, 80CCD(1B), 80D self and parents (normal or senior limits), and other VI-A.
   - Both regimes: 80CCD(2) employer NPS, limited to the configured % of salary (basic is used as the proxy).
6. Total income rounded to the nearest ₹10.
7. Tax on slabs. The slab table is chosen by age category, using age on 31 March (old regime: normal / senior / super-senior).
8. Rebate (residents only): if total income ≤ the limit, rebate = min(tax, maximum rebate).
   - New regime marginal relief: tax after rebate is limited to (total income − rebate limit).
9. Surcharge at the configured bands, with marginal relief. Tax plus surcharge may not exceed the tax at the threshold plus the income above the threshold.
10. Health & education cess on tax plus surcharge.
11. Relief u/s 89 (entered).
12. Total tax rounded to the nearest ₹10.
13. **PAN not available** (and tax is payable): liability is the higher of the computed tax and the configured minimum rate × total income. No cess is added to the higher-rate figure where the configuration says so. Where no tax is payable, nothing is deducted. The application flags this case for CA review, because the treatment of nil-liability cases is an interpretation the CA must confirm.

## 4. Monthly TDS (TDS engine)

Notation:

- *T* = annual tax with this month's irregular pay;
- *T₀* = annual tax without this month's irregular pay;
- *P* = TDS deducted in earlier months of the year (from approved history);
- *E* = previous-employer TDS;
- *n* = remaining pay periods, including the current month and ending at the resignation month if earlier.

```
remaining      R  = max(0, T  − P − E)
remaining excl R₀ = max(0, T₀ − P − E)
incremental tax on irregular pay = max(0, T − T₀)
```

| Allocation | TDS on incentives | TDS on salary |
|---|---|---|
| `spread` (default) | round((R − R₀) ÷ n) | round(R ÷ n) − TDS on incentives |
| `incremental` (the CA workbook's practice) | round(R − R₀), deducted fully in the month paid | round(R₀ ÷ n) |

Rules:

- Monthly TDS is never negative. If *P* + *E* > *T*, the excess is reported, TDS is nil and the CA reviews it. No automatic refund is made.
- **Final period (n = 1):** TDS = R exactly, so the year-end deduction reconciles with the annual liability to the rupee.
- **Short-deduction alert:** raised if TDS so far is below the time-proportionate share of *T* by more than max(₹5,000, 10% of *T*). The shortfall is recovered automatically through *R ÷ n*.
- **Regime:** the employee's intimation is used. Without one, the configuration's default regime applies and an alert is raised.
- **CA override:** the final TDS may be overridden with a mandatory reason. The system value is kept alongside it and in the audit trail. Recomputation preserves the override.

### Worked example (tested: `tests/test_tds_engine.py`)

Monthly salary ₹1,50,000 (basic 75,000), new regime, TY 2026-27 configuration.

| Item | Computation | Amount |
|---|---|---|
| Annual salary | 12 × 1,50,000 | 18,00,000 |
| Total income | 18,00,000 − 75,000 | 17,25,000 |
| Tax | 0 + 20,000 + 40,000 + 60,000 + 1,25,000 × 20% | 1,45,000 |
| Cess 4% | | 5,800 |
| **Annual tax** | | **1,50,800** |
| April TDS | 1,50,800 ÷ 12 | 12,567 |
| November TDS (7 months × 12,567 deducted) | (1,50,800 − 87,969) ÷ 5 | 12,566 |
| November with a ₹1,00,000 incentive | *T* = 1,71,600; incremental 20,800 | |
| – spread | incentive 20,800 ÷ 5 = 4,160; salary 16,726 − 4,160 | 4,160 + 12,566 |
| – incremental | incentive 20,800; salary 62,831 ÷ 5 | 20,800 + 12,566 |
| March (11 × 12,567 deducted) | 1,50,800 − 1,38,237 | 12,563 → year total exactly 1,50,800 |

## 5. Rounding summary

| Item | Rounding |
|---|---|
| Earned components | Company policy (default nearest rupee) |
| Total income, total tax | Nearest ₹10 (configuration) |
| Monthly TDS | Nearest rupee (company setting: nearest / up / down). The final month absorbs all differences |

## 6. Known limitations

- Perquisite valuation, s.89 relief (Form 10E) and the house-property computation are taken as entered or declared.
- The 80CCD(2) limit uses basic salary as a proxy for "salary"; dearness allowance is not modelled separately.
- Employer contributions to PF, NPS and superannuation above the aggregate limit (configured at ₹7,50,000) are **flagged** for CA review when the employer NPS alone exceeds the limit. The taxable excess (and the accretion on it) is not computed.
- Special-rate income is accepted but taxed only as declared. Salary TDS does not normally include it.
- For tax year 2026-27, section references in the 2025 Act still need CA confirmation (see document 08).
