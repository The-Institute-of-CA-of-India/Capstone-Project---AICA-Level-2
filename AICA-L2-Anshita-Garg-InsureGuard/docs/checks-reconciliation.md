# Reconciliation: web pages against `db/checks.sql`

Run on 3 December 2026. The pages were shown as at **31 Mar 2026** (`INSUREGUARD_AS_OF`), with the live Supabase data: 12 policies, 60 premium rows, 120 claims.

**Method.**
- **Screen values:** read from the running app, from the visible tiles and tables and the chart accessibility labels, which list each data point.
- **SQL values:** `db/checks.sql` run word for word on a copy of the live tables, in PGlite (Postgres) with `db/schema.sql`.
- **Rows marked *(derived)*:** checked by arithmetic on the SQL results, because no `checks.sql` query returns that figure directly.

Amounts are in INR crore (Cr).

## Result

| Area | Values compared | Before the fix | After the fix |
| --- | --- | --- | --- |
| /dashboard | 13 | 13 match | 13 match |
| /premium | 9 | 9 match | 9 match |
| /claims | 12 | **10 match, 2 mismatches** | 12 match |

Both mismatches were errors in `checks.sql`, not in the app (see [Causes](#causes)).

## /dashboard

| Chart / tile | On screen | SQL (`checks.sql`) | Match |
| --- | --- | --- | --- |
| Active policies | 12 | (1) FY2025-26 `policies` = 12 | Yes |
| Total sum insured, FY2025-26 | ₹1,34,044 Cr, +5.1% | (1) 134,044.15 Cr; vs 127,596.18 = +5.05% | Yes |
| Annual premium, FY2025-26 | ₹223.58 Cr, +1.5% | (1) 223.58 Cr; vs 220.27 = +1.50% | Yes |
| Sum insured sparkline | 1,11,750 / 1,16,814 / 1,21,891 / 1,27,596 / 1,34,044 | (1) 111,750.00 / 116,814.34 / 121,891.31 / 127,596.18 / 134,044.15 | Yes (all 5) |
| Premium sparkline | 167.60 / 197.23 / 212.33 / 220.27 / 223.58 | (1) the same five values | Yes (all 5) |
| Policies-with-premium sparkline | 12 in every FY | (1) `policies` = 12 in every FY | Yes |
| Open claims | 10 claims, ₹563.30 Cr outstanding | (4) 0 + 2 + 1 + 7 = 10; 0 + 31.94 + 313.03 + 218.33 = 563.30 | Yes |
| Outstanding sparkline (by FY of loss) | 0.00 / 0.00 / 14.94 / 111.92 / 7.71 / 5.88 / 6.09 / 71.77 / 0.00 / 344.97 | (2) `outstanding_cr`, same ten values | Yes (all 10) |
| Claims paid, 10 years | ₹1,367 Cr | (2) sum of `paid_cr` = 1,366.96 | Yes |
| Paid sparkline | 44.70 / 355.43 / 20.41 / 108.90 / 413.85 / 134.81 / 57.39 / 129.94 / 22.77 / 78.76 | (2) `paid_cr`, same ten values | Yes (all 10) |
| Premium by class (donut), total | ₹223.58 Cr (slices add to 223.58) | (1) FY2025-26 223.58 | Yes (total); per-class split not in `checks.sql` |
| Premium share by insurer | 77.45 + 45.56 + 39.32 + 31.40 + 29.84 = 223.57 | (1) 223.58 | Yes (rounding of five figures); per-insurer split not in `checks.sql` |
| Expiring within 90 days (8), expiring table | 8 policies; 9 within 120 days | — | Not covered by `checks.sql` |

## /premium

| Chart | On screen | SQL (`checks.sql`) | Match |
| --- | --- | --- | --- |
| Premium by class by FY, totals | 167.60 / 197.23 / 212.33 / 220.27 / 223.58 | (1) `premium_cr`, same | Yes (all 5) |
| Sum insured vs premium (bars) | 1,11,750 / 1,16,814 / 1,21,891 / 1,27,596 / 1,34,044 | (1) `sum_insured_cr` | Yes (all 5) |
| Sum insured vs premium (line) | 167.60 … 223.58 | (1) `premium_cr` | Yes (all 5) |
| Premium CAGR | +7.5% | *(derived)* (223.58 / 167.60)^¼ − 1 = 7.47% | Yes |
| Sum insured CAGR | +4.7% | *(derived)* (134,044.15 / 111,750.00)^¼ − 1 = 4.65% | Yes |
| Premium FY2025-26 / from FY2021-22 | ₹223.58 Cr from ₹167.60 Cr | (1) | Yes |
| Sum insured FY2025-26 / from FY2021-22 | ₹1,34,044 Cr from ₹1,11,750 Cr | (1) | Yes |
| Rate on line FY2025-26 | 0.167% | *(derived)* 223.58 / 134,044.15 = 0.1668% | Yes |
| Year-on-year heatmap, Total row | +17.7% / +7.7% / +3.7% / +1.5% | *(derived from (1))* +17.68% / +7.66% / +3.74% / +1.50% | Yes; per-class cells and the rate-on-line chart are not in `checks.sql` |

## /claims

| Chart | On screen | SQL (`checks.sql`) | Match |
| --- | --- | --- | --- |
| KPI: claims | 120 | (2) sum of `claim_count` = 120 | Yes |
| KPI: total incurred | ₹1,930 Cr | (2) sum of `incurred_cr` = 1,930.28 | Yes |
| KPI: paid | ₹1,367 Cr | (2) 1,366.96 | Yes |
| KPI: outstanding | ₹563.30 Cr | (4) 563.30 | Yes |
| KPI: largest loss | ₹377.61 Cr, CLM/2025-26/OFF/006 | (5) row 1: CLM/2025-26/OFF/006, 377.61 | Yes |
| Paid and outstanding by FY of loss | ten FYs, paid and outstanding | (2) `paid_cr`, `outstanding_cr` | Yes (all 20 values) |
| Incurred by cause, total | causes add to 1,930.26 | (2) 1,930.28 | Yes (rounding); per-cause split not in `checks.sql` |
| Top 10 large losses | OFF/006, OFF/008, MH/010, OFF/010, OFF/011, EAR/002, MH/009, OFF/009, CGL/005, MH/002, with paid and outstanding | (5) same ten claims, same order, same paid and outstanding | Yes (all 10 rows) |
| Claim count vs severity: counts | 10 / 11 / 11 / 12 / 12 / 12 / 12 / 13 / 13 / 14 | (2) `claim_count` | Yes (all 10); average severity is not in `checks.sql` |
| Open-claim ageing | 0 / **2** / **1** / **7** claims; ₹0 / 31.94 / 313.03 / 218.33 Cr | **Before:** (4) 0 / **0** / **2** / **8**; ₹0 / 0 / 31.94 / 531.36 Cr. **After:** 0 / 2 / 1 / 7; ₹0 / 31.94 / 313.03 / 218.33 Cr | **No → Yes** |
| Loss ratio, FY2021-22 | **83.9%** | **Before:** (3) **84.0%**. **After:** 83.9% | **No → Yes** |
| Loss ratio, FY2022-23 to FY2025-26 | 32.2% / 95.0% / 10.3% / 189.5% | (3) the same | Yes |
| Claims register | 120 rows | (2) 120 | Yes |

## Causes

**Financial-year boundaries were checked first and are not the cause.**
- The app's `fyOf()` (`apps/web/lib/fy.ts`) and the database's `fy_label()` agree on every day from 2015 to 2028 (5,114 dates).
- They also agree on all 316 distinct claim dates, including the 9 claims within a week of 31 March or 1 April.
- The per-FY claim counts on screen equal query (2)'s counts in all ten years.

**1. Loss ratio FY2021-22: 83.9% on screen, 84.0% in SQL.** Double rounding in `checks.sql`.
- Query (3) took `v_loss_ratio_by_year.loss_ratio`, which the view stores rounded to 4 decimal places.
- The true ratio is 140.70 / 167.60 = 0.839483. The view stores 0.8395. `round(0.8395 × 100, 1)` = 84.0.
- The app divides the unrounded figures and shows 83.9%, which is correct.
- **Fix:** query (3) now calculates `round(incurred / premium * 100, 1)` from the view's unrounded `incurred` and `premium`.

**2. Open-claim ageing: different buckets.** The query measured ages to a different date.
- Query (4) used `current_date` (3 Dec 2026). The app measures age to its as-at date, 31 Mar 2026: the data snapshot set in `INSUREGUARD_AS_OF`.
- Eight months later, every claim sits in an older bucket. For example, CLM/2025-26/OFF/012 is 99 days old at 31 Mar 2026 and 347 days old today.
- The totals (10 claims, ₹563.30 Cr) were the same; only the split changed.
- **Fix:** query (4) now uses `date '2026-03-31'`, with a comment that it must equal `INSUREGUARD_AS_OF`. Like the app, it also leaves out claims with a loss after that date.

## Also fixed

- **Timestamps in `fyOf()` (latent, no screen value affected).**
  - Before: a timestamp string was labelled by its UTC calendar date. A Supabase `timestamptz` for 1 April 00:30 IST arrives as `2026-03-31T19:00:00+00:00`, and was put in the previous financial year. `Date` objects used the server's local time zone.
  - After: plain `YYYY-MM-DD` dates are still read as written. Timestamps and `Date` objects are converted to the calendar date in India first.
  - Every current caller passes plain dates (`date_of_loss`, the as-at date), so no figure changed. The earlier SQL cross-checks all still pass: dashboard 65, premium 44, claims 87, policies 50, renewals 44.
- **Chart labels:** "1 claims" is now "1 claim" in the cause and ageing charts.
