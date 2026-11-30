[Build me a simple personal expense tracker that I can use every day. It should record my expenses, summarize them, and compare my spending against monthly budgets I set. I'm one person managing my own money, not a business, so keep it simple and quick to use.

## Context
- Currency: Indian Rupees (₹), with Indian number formatting (e.g. ₹1,25,000).
- I'll mostly add expenses on my phone, so it must work well on small screens.
- Adding an expense should take under 10 seconds.

## Core features

### 1. Recording expenses
Each expense has:
- Amount (required, positive number, up to 2 decimals)
- Date (required, defaults to today)
- Category (required, picked from a list)
- Payment method: UPI, Cash, Debit Card, Credit Card, Net Banking, Other
- Note (optional, short text such as "Dinner with friends")
- Recurring flag (optional, for fixed monthly costs such as rent or subscriptions)

I need to be able to edit and delete expenses, and to undo a delete.

Default categories, which I can rename, add to or delete:
Rent/Housing, Groceries, Food & Dining, Transport/Fuel, Utilities (electricity, water, gas), Mobile & Internet, Shopping, Health & Medical, Entertainment & Subscriptions, Travel, Education, Personal Care, Gifts & Donations, Insurance, EMIs/Loans, Investments/Savings, Miscellaneous.

### 2. Budgets
- I set a monthly budget for each category, plus an overall monthly budget.
- Budgets carry forward to the next month automatically until I change them.
- I can set a different budget for a specific month (e.g. a higher Travel budget in December).
- A category with no budget is still tracked, just shown as "No budget set".

### 3. Summaries
Dashboard for the selected month (defaults to the current month):
- Total spent, total budget, remaining amount, and % of budget used
- Days left in the month, and the average daily spend still available ("You can spend ₹X/day for the rest of the month")
- Projected month-end spend based on my pace so far
- Top 5 categories by spend
- Breakdown by payment method
- The 5 largest single expenses this month

Other views:
- Month-over-month comparison: this month against last month, and against my 3-month average, for each category
- Yearly view: total spend per month for the last 12 months
- Expense list I can filter by date range, category and payment method, and search by note text

### 4. Budget comparison (the most important part)
For each category, show: Budget | Spent | Remaining | % Used, with a progress bar.
Colour the status:
- Green: under 75% used
- Amber: 75–100% used
- Red: over budget (show by how much, e.g. "₹1,200 over")
Also flag pace problems, for example: "You've used 80% of your Food budget but only 50% of the month has passed."
At the top, give a plain-language summary such as: "You're ₹3,400 under budget overall. Food & Dining and Shopping are over; everything else is on track."

### 5. Charts
- Bar chart: budget vs actual for each category
- Donut chart: share of spend by category
- Line chart: cumulative spend through the month against an ideal straight-line budget pace
- Bar chart: monthly totals for the last 12 months
Keep the charts clean and readable, with labelled axes and ₹ values on hover.

### 6. Data and backup
- Save all data in the browser (localStorage) so it's still there next time I open the tool. Wrap storage in try/catch and show a clear message if saving fails.
- Export all expenses to CSV, and the full data (expenses, categories, budgets) to JSON as a backup.
- Import from a JSON backup, and from a CSV with columns: date, amount, category, payment_method, note. Show a preview before importing and skip duplicates.
- A "Reset all data" option that asks me to confirm first.

## Technical requirements
- One self-contained HTML file (HTML + CSS + JavaScript) that runs in any modern browser with no server, no login and no build step.
- A charting library from a CDN (e.g. Chart.js) is fine; otherwise use no frameworks.
- Responsive layout, mobile-first.
- Use whole paise (integers) for money in calculations to avoid rounding errors.
- Store dates as YYYY-MM-DD; show them as DD MMM YYYY (e.g. 29 Nov 2026).
- Keep the code clean and well commented, with each data structure defined once at the top.

## Design
- Minimal and calm, with plenty of white space and one accent colour.
- A large, always-visible "+ Add expense" button.
- Tabs or a bottom nav: Dashboard | Add | Expenses | Budgets | Reports.
- Dark mode toggle.
- Friendly empty states, e.g. "No expenses yet. Add your first one."

## Sample data
Pre-load about 40 realistic sample expenses across the current and previous month, with sample budgets, so I can see how everything looks. Include a "Clear sample data" button.

## Validation and edge cases
- Reject zero or negative amounts and future dates more than 1 day ahead (with a clear message).
- Handle months with no data, categories with spending but no budget, and deleted categories (move their expenses to Miscellaneous after asking me).
- Make sure totals always match the sum of the individual expenses.

## Acceptance checklist
Before finishing, confirm that:
1. I can add, edit and delete an expense, and the dashboard updates instantly.
2. Budget vs actual numbers are correct for every category and overall.
3. Over-budget and pace warnings appear correctly.
4. Data survives a page refresh.
5. CSV/JSON export and import work in both directions.
6. It looks good on a 375px-wide phone screen and on desktop.

Once it's built, give me a short guide (5–6 lines) on how to use it.]
