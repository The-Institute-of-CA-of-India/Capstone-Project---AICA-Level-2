# User guide

## Quick start

1. Open `index.html` in Chrome or Edge, from the same folder each time. Tap **Clear sample data** when you are ready to use your own.
2. Tap **+ Add expense**, enter the amount, pick a category and tap **Save expense**.
3. In **Expenses**, search, filter, **Edit** or **Delete**. **Undo** is available for 10 seconds after deleting.
4. In **Budgets**, tap **Set budget** or **Edit**, then apply it to that month only or from that month onwards.
5. **Dashboard** shows what you can spend per day. **Reports** shows trends and exports to Excel.
6. Back up often: **Reports → Full backup (JSON)**.

## Budget colours

| Colour | Meaning |
|---|---|
| Green | Under 75% used |
| Amber | 75% to 100% used |
| Red | Over budget, showing by how much |

## Categories

Open **Budgets → Manage categories** to add, rename or delete. Deleting a category asks first and moves its expenses to Miscellaneous.

## Backup and restore

- **Full backup (JSON)** saves expenses, categories and budgets.
- **Expenses (CSV)** saves expenses only.
- **Import** shows a preview first and skips duplicates.
- CSV columns: `date, amount, category, payment_method, note`. Dates as `YYYY-MM-DD` or `DD-MM-YYYY`.
- To restore an exact copy: check that your backup file is there, **Reset all data**, then **Import JSON backup**.

## If you see "Your browser is blocking storage"

Open the file in a normal Chrome or Edge window, not a preview panel, and allow sites to save data on your device.
