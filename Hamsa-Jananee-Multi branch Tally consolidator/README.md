# Multi-Branch Tally Report Consolidator

**AICA Level 2 – Capstone Project**
**By:** CA Hamsa Jananee

A Windows desktop app that combines Tally reports exported from several branches into one Excel report, with every entry traceable to its branch.

## Links

- **Demo video:** https://drive.google.com/file/d/1FD-hm01_QNBqj4EGoB8Haalt4kXzMMXM/view?usp=sharing
- **Download the app (.exe):** https://drive.google.com/file/d/1QEVFkr7wNP3wFcmdfWmJvgN0mhZZnKGA/view?usp=sharing

The app is shared by link because it is larger than GitHub's 25 MB limit for website uploads.

## The problem

When each branch keeps its own Tally data, consolidating it by hand means copying many Excel files together. Ledger names and column headings differ between branches, group totals can be counted twice, and inter-branch entries must be matched one by one.

## What the app does

| Report | What it gives |
|---|---|
| **Line by line** | Every entry of every branch in one list, with branch totals |
| **Summary** | One line for each party, with a column for each branch |
| **Trial balance** | Ledgers from all branches grouped under common report heads |
| **Inter-branch reconciliation** | Debits in one branch matched with credits in another, with differences highlighted |

Other features:

- Handles up to 30 branches
- Leaves out Tally group heads in a trial balance, so that amounts are not counted twice
- Compares each trial balance with the Grand Total printed by Tally, and warns if they differ
- Uses a mapping file to bring different ledger names and column headings together
- Lets the user accept, reject or undo suggested matches in the reconciliation
- Saves the result as a formatted Excel file

## How to run it

**Option 1 – Use the app:** download the `.exe` from the link above and double-click it. Python is not needed.

**Option 2 – Run the Python code:** install Python 3, then run these commands in this folder:

```
pip install pandas openpyxl
python consolidate_app.py
```

To build the `.exe` again, run `pip install pyinstaller` and then double-click `Make exe.bat`.

## How to use it

1. Open the page of the report you need.
2. Click **Upload several files** and choose one `.xlsx` file for each branch (at least two).
3. If needed, click **Upload mapping** and choose the mapping file.
4. Click **Consolidate** to see the result.
5. Click **Download Excel** to save it.

## Try it with the test files

The files are in the `Tally test files` folder.

| Page in the app | Files to upload | Mapping file |
|---|---|---|
| Line by line | `Purchase Register` or `Purchase Register Columnar` | `Test_Mapping.xlsx` (optional, for the columnar files) |
| Summary | `Purchase Register` or `Purchase Register Columnar` | `Test_Mapping.xlsx` (optional, for the columnar files) |
| Trial balance | `Trial Balance` | `Test_Mapping.xlsx` |
| Reconciliation | `Inter - Branch` | Not used |

### Expected result of the reconciliation

Of the 173 entries in the four test files, 170 are matched and 3 are shown as **Unmatched**:

- **JV-KOY-027 (₹26,700), 2 entries:** deliberately kept as a credit in both Branch 1 and Branch 2, to show how the app finds an entry posted on the wrong side.
- **JV-KOY-015 (₹12,500), 1 entry:** recorded in Branch 1 but not in Branch 2, to show how the app finds a missing entry.

## Files in this project

| File or folder | Purpose |
|---|---|
| `consolidate_app.py` | The complete source code |
| `Make exe.bat` | Builds the `.exe` from the source code |
| `Tally test files` | Sample branch files and the mapping file |
| `README.md` | This note |

## Built with

Python, pandas, openpyxl, Tkinter and PyInstaller.

## Good to know

- Input files must be in `.xlsx` format, and the app reads the first sheet of each file.
- Entries matched by amount alone are marked **Check**, and need the user's review.
- The report heads in the mapping file are examples. Review them before using the app for real accounts.

## Data used

The test files contain sample data for demonstration only.
