# Build PayClock: MSME payment intelligence for Chartered Accountants

## 1. Your role and the goal
Act as a senior full-stack developer who also understands Indian direct tax and audit. Build **PayClock** from scratch. It turns a purchase register into decisions: which micro and small supplier bills to pay, by when, how much tax deduction is at risk, and what interest is building up.

Users: Chartered Accountants, audit teams and finance managers.
Purpose: an individual capstone project for ICAI AICA Level-2, so it must be professional, explainable and demonstrable in a short video. Use fictitious data only.

## 2. Before writing code
1. Search official and reliable sources to verify every rule in section 4, including the current RBI Bank Rate, Section 37(2)(g) of the Income-tax Act, 2025, the MSMED Act, 2006 and any later amendments, and the current tax audit reporting requirement.
2. Tell me where a source differs from this prompt, or where you could only rely on secondary sources. Do not silently choose.
3. Then give a short plan and build without further questions unless a choice changes the tax result.

## 3. Technology
- One self-contained file, `PayClock.html`, that opens by double-click in Chrome or Edge.
- Works offline: no server, login, API key or CDN. Add a Content Security Policy that blocks network requests.
- Plain HTML, CSS and JavaScript. Bundle ExcelJS inside the file for Excel import and export, with its licence.
- Keep source in separate files (rules engine, data and import, Excel export, interface, styles) with a small Node build script.
- The rules engine must be pure functions, testable with Node.
- Escape all imported text before displaying it. Keep data in memory only.
- Calculations are rule-based. Do not add an AI model inside the app.

## 4. Business rules
**Tax year:** 1 April to 31 March, derived from the "as of" date.

**Acceptance date:** objection-removed date if given, else acceptance or delivery date, else invoice date (flag this).

**Time limit:** written agreed credit days, capped at 45. With no written agreement, 15 days. Due date = acceptance date + limit.

**Coverage**
- Covered: micro or small enterprise with a Udyam number.
- Excluded: medium or non-MSME suppliers, and traders.
- Excluded with a review flag: Udyam registration dated after the supply.
- Unconfirmed (report separately): category unknown or Udyam number missing.

**Deductible share of each bill:** 0 for capital purchases or zero amount; otherwise (invoice amount including GST minus GST claimed as input tax credit) / invoice amount.

**Deduction at risk:** outstanding amount x deductible share, for covered bills accepted in the tax year whose due date falls on or before 31 March. It means "disallowed if still unpaid on 31 March".

**Watch list:** bills of the year that fall due after 31 March.

**Late but paid within the same tax year:** allowable in that year; interest still applies.

**Earlier-year dues:** bills accepted and overdue before this tax year, paid during it, are shown as "deduction released". Ask the user to confirm they were disallowed earlier.

**Interest:** compound, monthly rests, at three times the RBI Bank Rate, from the due date to the payment date or the as-of date. Full months use annual rate/12; the broken period uses days/365. Use the rate in force at the start of each period. It is not deductible. Label it an estimate.

**Bank Rate table (editable in the app, verify first):** 6 Jun 2025: 5.75%; 5 Dec 2025: 5.50%; 7 Oct 2026: 5.75%; 4 Dec 2026: 6.25%.

**Tax effect:** deduction at risk x user-selected effective tax rate (default 25.168%). Describe it as a timing effect.

**Statuses:** Not covered, Paid on time, Paid late, Overdue, Due within 7 days, Not yet due.

## 5. Input
Columns: Vendor name*, PAN, Udyam number, Udyam registration date, MSME category, Activity (Manufacturing/Service/Trading), Invoice number*, Invoice date*, Acceptance date, Objection removed date, Agreed credit days, Invoice amount including GST*, GST amount, ITC claimed (Yes/No), Expense type (Revenue/Capital), Payment date, Paid amount. (* required)

- Accept .xlsx and .csv. Match common column names automatically and let the user correct the mapping.
- Read text dates as day-month-year. Reject unreadable rows with the row number and reason; never guess.
- One payment per row. A payment date with a blank paid amount means paid in full.
- Offer a blank Excel template.

## 6. Screens
Top bar: as-of date, tax rate, Import, Template, Demo data, Audit working paper, Print.

1. **Overview:** headline amount at risk and days to 31 March; cards for payable to micro and small, overdue, at risk, interest; ageing chart; exposure by vendor; weekly due-date timeline to year end; plain-language insights.
2. **Bill register:** search, status filter; clicking a bill shows the full rule trail.
3. **Pay planner:** the user enters available cash. Rank bills by deduction protected per rupee, then covered before unconfirmed, then oldest due date. Allow part payment. Exclude suspected duplicates. Compare with "oldest first" and show the difference.
4. **Vendors and letters:** coverage and totals per vendor; draft Udyam confirmation request and statement of outstanding invoices, with copy and download.
5. **Data health:** duplicates, missing Udyam, credit period above 45 days, missing acceptance date, payment before invoice, bad PAN, zero amount, rejected rows.
6. **Rules:** all assumptions and the editable Bank Rate table.

Design: dark navy sidebar, white cards, teal accent, Indian number format (lakh and crore), responsive down to phone width, clean printing. It should look like a commercial finance product.

## 7. Audit working paper (Excel)
Sheets: Summary, Computation, Payment Plan, Exceptions, Assumptions.
Computation and Summary use live formulas for limit days, due date, outstanding, deductible share, amount at risk and totals. Guard against division by zero. State which columns are fixed values. Leave "Prepared by" and "Reviewed by" lines.

## 8. Demo data
A fictitious manufacturing company with about 25 bills and 10 vendors, dated around today, covering: overdue, not yet due, part paid, paid late, medium enterprise, trader, missing Udyam, capital purchase, credit period above 45 days, no written agreement, a duplicate invoice, an earlier-year bill paid this year, and some bills without ITC so that the planner beats "oldest first".

## 9. Tests and acceptance criteria
Write automated tests for every rule, including these:
- Accepted 1 Nov 2026 with no agreement: due 16 Nov 2026.
- Same bill with 90 agreed days: limit 45, due 16 Dec 2026.
- Invoice 1,18,000 with GST 18,000 claimed: 1,00,000 at risk; 50,000 if 59,000 is unpaid.
- Interest on 1,00,000 at a 6.25% Bank Rate: 1,562.50 for one month, 3,149.41 for two.
- The planner matches a brute-force search on a small case.

Also verify in a real browser: no console errors and no network requests; export the demo register, re-import it and get the same totals; recalculate the working paper in a spreadsheet engine and match the app.

## 10. Deliver
A ZIP with PayClock.html, source, build script, tests, demo register, blank template, sample working paper, screenshots, README, a 2 to 3 page project summary (Word, with blanks for name, membership number and batch.

Finally, tell me plainly what you tested, what you did not, and which legal points I must verify as a CA.

