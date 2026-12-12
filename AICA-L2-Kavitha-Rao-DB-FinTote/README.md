# FinTote

Created by **Kavitha Rao D B (Mys)**.

**Try it:** https://kavitharaodb.github.io/FinTote/

## Demo video

▶ **Video:** [Watch the FinTote demo (Google Drive)](https://drive.google.com/file/d/1V1ay9rFrbU0TASF4zLvL_ZJTp2B6ziFi/view?usp=sharing)

A simple everyday money tracker for your phone.
It's small (about 150 KB), works offline, and keeps your data only on your phone.

## How to use it

1. **Date:** set to today. Change it only if you need to.
2. **Item:** type a few letters, for example `f`, and tap a suggestion such as **Food**. You can also type any word of your own.
3. **Money:** enter the amount.
4. **Expense / Earning:** Expense is selected by default. Tap **Earning** for income.
5. **Paid by:** UPI by default. One tap to change to Net Banking, Debit Card, Credit Card or Cash.
6. **Essential / Optional / Luxury:** the app picks one by itself from the item. Tap to change it, and the app remembers your choice for that word.
7. Tap **Save**.

The app classifies each entry by itself, on four levels:

1. **Class:** Essential, Optional or Luxury
2. **Broad:** Household, Housing & Bills, Personal, Commute, Health, Education, Leisure, Financial, Gifts & Giving, Others
3. **Category:** for example Food, Fuel, Rent or Beauty & Grooming
4. **Item:** what you typed

For example, "food order" becomes Optional › Household › Food › Food order. Earnings (Salary, Interest & Dividend, Rental Income, Capital Gains, Other Income) and Investment (SIP / MF, RD, FD, Stocks / Bonds, PPF, Other Investment) have no class. The word list in `dict.js` has about 1,000 everyday expense types. If a category is wrong, open **Report**, tap the entry and change it. In Report, tap a broad group to see its categories. The app remembers the change for that word.

**Report** has Daily, Monthly, Yearly, Mid Term (3 to 5 years) and Long Term (5 to 10 years) views. It covers Earnings, Spent (split into Essential, Optional and Luxury), Investment, and Surplus / Deficit. **Share report** sends the summary and a CSV file (which opens in Excel) by email, WhatsApp or any other app. **Download CSV** and **Download Excel** save the period's entries as a file on the phone or laptop. The Excel file also opens in Google Sheets.

**Recurring** tab: enter the item, amount, start date, Repeats (Weekly, Monthly, Quarterly or Yearly), Paid by, and Expense or Earning. The app adds the entry on each due date. **Stop** ends it; past entries stay.

**Settings** has the currency, your repeating entries, **Back up now**, **Download backup file** and **Restore from backup**, the **PIN lock**, and a button to delete all data.

**PIN lock:** set a 4-digit PIN on first launch or later in Settings. The app asks for it when it opens, and again after a minute in the background. A forgotten PIN can't be recovered. The only option is to delete the data on that phone and restore from a backup.

**Backup:** data lives only on the phone. The main screen shows a reminder when there's no backup or the last one is 7 or more days old. **Back up now** creates a CSV file. On phones it opens the share menu, so you can save it to Google Drive or email it to yourself.

## Install on your phone

Open the app link in your phone's browser: `https://<github-username>.github.io/fintote/`

- **Android (Chrome):** tap the ⋮ menu, then **Add to Home screen** (or **Install app**).
- **iPhone (Safari):** tap the **Share** button, then **Add to Home Screen**.

FinTote then opens from your home screen like any other app, and it works without internet.

> Your data stays in this browser on this phone. Back up weekly. If you change phones, back up on the old one and use **Restore from backup** on the new one.

## Run your own copy

1. Fork or download this repository.
2. In the repository's **Settings → Pages**, set the source to **Deploy from a branch**, pick the `main` branch and the `/ (root)` folder, and save.
3. After about a minute, your link is `https://<your-username>.github.io/fintote/`.

There's no build step, server or account. It's plain HTML, CSS and JavaScript.

## Files

| File | What it is |
|---|---|
| `index.html` | The screens |
| `style.css` | The look |
| `app.js` | How the app works |
| `dict.js` | The word list used to classify entries (edit it to add words) |
| `sw.js` | Lets the app work offline |
| `manifest.webmanifest`, `icons/` | Lets the phone install it as an app |

When you change any file, also change `VERSION` in `sw.js` so that phones pick up the update.

## Licence

Copyright © 2026 Kavitha Rao D B (Mys). Released under the [MIT License](LICENSE). Copies and modified versions must keep this copyright notice and the licence text.
