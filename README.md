# PayClock - MSME payment intelligence
Shows which supplier bills to pay, by when, and how much tax deduction is at risk under
Section 37(2)(g) of the Income-tax Act, 2025.

## Run
Double-click **PayClock.html** (Chrome or Edge). No installation, internet or API key.
It opens with fictitious demo data.

## Use your own data
Click **Template**, fill it in, then **Import Excel / CSV**. Columns from other exports can be matched
on screen. One payment per invoice row. Dates: real Excel dates or day-month-year.

## Screens
Overview · Bill register (click a bill for the rule trail) · Pay planner · Vendors and letters ·
Data health · Rules and Bank Rate table. **Audit working paper** exports Excel with formulas.

## Rules implemented
Section 15 MSMED Act time limits (15 days, or agreed period up to 45); micro and small only; traders
and medium enterprises excluded; disallowance of amounts unpaid at year end; GST claimed as ITC and
capital purchases left out; interest at three times Bank Rate with monthly rests (not deductible).
See the Rules screen for all assumptions. Verify law and rates before relying on results.

## For developers
`node --test tests/*.test.js` runs the tests. `node build.js` rebuilds PayClock.html (needs `npm install exceljs`).
PayClock.html bundles ExcelJS (MIT licence, see THIRD_PARTY_LICENSE.txt).
