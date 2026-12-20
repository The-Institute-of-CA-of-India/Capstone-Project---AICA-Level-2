# Tax Rule Verification Register

**Purpose.** This register records every statutory parameter used by the tax engine, where the value comes from, and its verification status. The application blocks TDS computation for a year until a CA records approval of that year's configuration file in **Tax Configuration** (approval is stored together with the file's SHA-256 fingerprint).

**Status key**

| Code | Meaning |
|---|---|
| **V-P** | Verified against primary law text by the CA. **No entry has this status yet.** |
| **V-S** | Agrees with secondary sources (professional commentary or news reports of the Finance Act or Budget). Awaits primary verification |
| **TBV** | To be verified. The section number or treatment is uncertain |

Compiled on 15 December 2026 by the development team. No primary-source (Gazette) verification has been done by the developer.

## A. FY 2025-26 – Income-tax Act, 1961 as amended by the Finance Act, 2025 (`tax_configs/FY_2025_26.json`)

| # | Parameter | Value in configuration | Statutory reference | Status |
|---|---|---|---|---|
| A1 | New regime slabs | 0–4 L nil; 4–8 L 5%; 8–12 L 10%; 12–16 L 15%; 16–20 L 20%; 20–24 L 25%; above 24 L 30% | s.115BAC(1A) | V-S |
| A2 | New regime standard deduction | ₹75,000 | s.16(ia) | V-S |
| A3 | New regime rebate | Total income ≤ ₹12,00,000; maximum ₹60,000; marginal relief above ₹12 L | s.87A | V-S |
| A4 | Old regime slabs | 0–2.5 L nil; 2.5–5 L 5%; 5–10 L 20%; above 10 L 30%. Senior 3 L, super-senior 5 L exemption limits | First Schedule Part III | V-S |
| A5 | Old regime standard deduction | ₹50,000 | s.16(ia) | V-S |
| A6 | Old regime rebate | Total income ≤ ₹5,00,000; maximum ₹12,500 | s.87A | V-S |
| A7 | Surcharge – new regime | 10% > ₹50 L; 15% > ₹1 Cr; 25% > ₹2 Cr (maximum 25%) | First Schedule | V-S |
| A8 | Surcharge – old regime | 10% / 15% / 25% / 37% at ₹50 L / 1 Cr / 2 Cr / 5 Cr | First Schedule | V-S |
| A9 | Marginal relief on surcharge | Tax + surcharge ≤ tax at threshold + income above threshold | First Schedule proviso | V-S |
| A10 | Health & education cess | 4% | Finance Act | V-S |
| A11 | 80C / 80CCD(1B) / 80D | ₹1,50,000 / ₹50,000 / ₹25,000 (₹50,000 senior) for self and parents (old regime only) | ss.80C, 80CCD(1B), 80D | V-S |
| A12 | 80CCD(2) employer NPS | 14% of salary (new regime), 10% (old regime) | s.80CCD(2) | V-S |
| A13 | House-property loss set-off | ₹2,00,000 (old regime) | s.71(3A); s.192(2B) | V-S |
| A14 | Professional tax | Deductible up to ₹2,500 (old regime) | s.16(iii) | V-S |
| A15 | HRA exemption | Least of three limbs; 50% metro / 40% other | s.10(13A), Rule 2A | V-S |
| A16 | PAN not furnished | Higher of the average rate or 20% (no cess on the higher-rate figure) | s.206AA | TBV – treatment where there is no tax liability (see C3) |
| A17 | Rounding | Total income and tax to nearest ₹10 | ss.288A, 288B | V-S |
| A18 | Default regime | New regime unless the employee opts out | s.115BAC(1A) | V-S |

## B. Tax year 2026-27 – Income-tax Act, 2025 (`tax_configs/TY_2026_27.json`)

The Income-tax Act, 2025 replaces the 1961 Act from 1 April 2026. Secondary reports on Budget 2026 (Finance Act, 2026) state that:

- the new-regime slab rates, the ₹12 lakh rebate threshold and the ₹75,000 standard deduction are unchanged from FY 2025-26;
- TDS on salary falls under **section 392** of the 2025 Act.

The configuration therefore carries the FY 2025-26 values forward.

| # | Parameter | Value | Reference in configuration | Status |
|---|---|---|---|---|
| B1 | Salary TDS section | s.392, Income-tax Act 2025 | `salary_tds_section` | V-S |
| B2 | New regime slabs, standard deduction, rebate | Same as A1–A3 | Section of the 2025 Act corresponding to s.115BAC / 87A / 16(ia) | V-S (values); **TBV (section numbers)** |
| B3 | Old regime slabs, deductions, limits | Same as A4–A6 and A11–A15 | Corresponding provisions | **TBV** – carried forward; continued availability of each deduction to be confirmed |
| B4 | Surcharge, cess | Same as A7–A10 | Finance Act 2026 | V-S |
| B5 | PAN not furnished | Same as A16 | Provision corresponding to s.206AA | **TBV** |
| B6 | Rounding | Same as A17 | Corresponding provisions | **TBV** |

**Secondary sources consulted (15 December 2026)** – web reports and professional commentary on Budget 2026 and the Income-tax Act, 2025, published by:

- ksmg.co
- fundraksha.com
- businesstoday.in
- zeebiz.com
- storyboard18.com
- latestly.com
- oneindia.com

These are secondary sources. They do not replace the Gazette text of the Income-tax Act, 2025 and the Finance Act, 2026.

## C. Open interpretation points for the CA

| # | Point | Current treatment | Decision needed |
|---|---|---|---|
| C1 | Marginal relief on the new-regime rebate just above ₹12 L | Tax limited to income above ₹12 L | Confirm the corresponding 2025-Act provision |
| C2 | Allocation of tax on incentives | Configurable: spread (default) or incremental in the month paid (the CA workbook's practice) | Choose per client |
| C3 | Missing PAN with nil tax liability | No TDS; flagged | Confirm treatment |
| C4 | Employer NPS limit base ("salary" = basic + DA) | Basic is used as the proxy | Confirm the salary definition per client |
| C5 | Perquisite valuation | Entered value used | Valuation rules are outside Phase 1 |
| C6 | Employer PF / ESI wage bases in the client sheet (implied ₹25,000 PF ceiling; ESI tested on basic) | Amounts accepted as entered | Client's statutory adviser to review (see document 01, C-3 and C-4) |
| C7 | Whether rent paid entered annually covers only the period of employment | Taken as declared | Confirm in the declaration process |

## D. Approval record
Approval is recorded inside the application, so that the configuration's SHA-256 fingerprint is bound to the approval. The audit trail keeps the approver, date and remarks.

| Year | Config version | Approved by | Date | Remarks |
|---|---|---|---|---|
| FY2025-26 | 1.0.0 | *pending* | | |
| TY2026-27 | 1.0.0 | *pending* | | |
