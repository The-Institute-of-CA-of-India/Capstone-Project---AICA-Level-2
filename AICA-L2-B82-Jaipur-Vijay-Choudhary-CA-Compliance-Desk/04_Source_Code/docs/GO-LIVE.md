# Go-live guide

Do the parts in order. Nothing here changes your Google Sheet.

## Part 1. Supabase

Follow **Set up** in the [README](../README.md): create the project in Mumbai, run all
six SQL files, turn off sign-ups, add an SMTP sender, change the two email templates.

**Plan to pay for it.** The free plan pauses an unused project and has no automatic
backups. Check current prices on supabase.com.

## Part 2. Try it on your computer first

1. Fill `.env.local` (see `.env.example`), including `VAULT_KEY`.
2. Run `npm install`, then `npm run create-owner -- you@example.com "Your Name"`, then `npm run dev`.
3. With one **made-up** client, check on the real project:
   - add a staff account and confirm they see no Payments, Logins or Audit log;
   - save, view and delete a made-up portal login;
   - add a bill and a receipt;
   - run `npm run daily` and check the result says `200`;
   - run `npm run backup`.
4. Delete the made-up client before importing. A client with bills cannot be deleted
   until its ledger entries are removed.

## Part 3. Put it online (Vercel)

Vercel's free Hobby plan is for non-commercial use, so a practice needs a paid plan.

1. Create an account at vercel.com.
2. In the project folder run:

   ```powershell
   npx vercel
   ```

   `.vercelignore` keeps your CSVs, backups and `.env` files from being uploaded.
3. In Vercel > Project > Settings > Environment Variables, add `NEXT_PUBLIC_SUPABASE_URL`,
   `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `CRON_SECRET` and
   `VAULT_KEY`. `VAULT_KEY` must be the **same** value you used on your computer.
4. Publish:

   ```powershell
   npx vercel --prod
   ```

5. In Supabase > Authentication > URL Configuration, set the Site URL to the new address.
6. Open `supabase/schedule-daily-job.sql`, put your address and `CRON_SECRET` into a copy
   in the SQL Editor, and run it. Do not save the real values into the file.
7. Next morning, check that Today shows no "daily job" warning.

## Part 4. Install on phones

- **Android (Chrome):** open the address, then menu (⋮) > **Add to Home screen** > **Install**.
- **iPhone (Safari):** open the address, then Share > **Add to Home Screen**.

Then send one reminder to **your own** number and check the Hindi text and emoji in WhatsApp.

## Part 5. Import the Sheet

Import on a weekday early in a month. A "DONE" in the Sheet is taken to mean the filing
that falls due **in the month you run the import**.

1. First make a copy of the Google Sheet (File > Make a copy), as your untouched record.
2. Export each tab (File > Download > Comma-separated values): clintes, GST, PF, ESI, TDS,
   ROC, Accounting, Payment Reminder, Calendar. Put the files in an `import` folder inside
   the project. Keep the downloaded names.
3. Check without changing anything:

   ```powershell
   npm run import
   ```

4. Read `import/import-report.txt`. Check the row counts, the "Compliances to switch on"
   counts (a client gets a compliance because the tab lists them) and every skipped line.
   Fix the Sheet and export again, or use `import/mapping.json` (below).
5. Create the records:

   ```powershell
   npm run import -- --apply
   ```

   If it stops part way, fix the cause and run `npm run import -- --apply --resume`.
6. Only if you want portal logins in the vault, as a separate step. The first command only
   counts them:

   ```powershell
   npm run import:vault
   ```

   ```powershell
   npm run import:vault -- --apply
   ```

7. **Delete the CSV files**: the `import` folder, the copies in Downloads, then empty the
   Recycle Bin. They contain every password in plain text.

Afterwards, in the app:

- compare **Payments > total outstanding** with the Sheet's total net due;
- open ten clients and compare mobile number, compliances and this month's status;
- items due earlier this month that were not "DONE" show as overdue. Mark the ones you
  did file;
- filings imported as done show the import day as the filed date;
- set ROC dates for any client the report names;
- map client types under **More > Rules** so new clients get compliances automatically.

### mapping.json (only if the report asks)

```json
{
  "aliases": { "Name as spelt in the GST tab": "Name as spelt in clintes" },
  "headerRow": { "PF": 2 },
  "columns": { "Payment Reminder": { "netDue": "Exact heading text" } },
  "monthNameMeans": "filed"
}
```

Column keys: `firm`, `proprietor`, `type`, `mobile`, `email`, `gstin`, `pan`, `scheme`,
`enrol`, `billDate`, `billAmount`, `receipt`, `opening`, `netDue`, and compliance codes
(`GSTR1`, `GSTR3B`, `PF`, `ESI`, `TDS_PAYMENT`, `TDS_RETURN`, `ROC`, `ACCOUNTING`).
Set `monthNameMeans` only if a month name in a status cell always means one thing.

## Part 6. One month side by side

Clients must never get two messages, so **from day 1 the app is the only sender**.
Before that day, turn off the Apps Script triggers that send or prepare messages
(Apps Script > Triggers). Keep the script itself so you can turn it back on.

| When | Do |
|---|---|
| Day 1 | Import. Turn off the sending triggers. Staff start using the app |
| Every day | Mark filings in the app, and also type the status in the Sheet |
| Every receipt | Enter it in both |
| Weekly | Compare filed items and total outstanding. Write down each difference and why. Run `npm run backup` |
| Around each due date (7, 11, 15, 20, 30) | Check nothing due in the Sheet is missing from the app |
| Month end | Raise next month's bills in the app and compare with the Sheet |

Retire the old scripts only when all of these are true:

- two weekly checks in a row show no unexplained difference;
- a full set of monthly due dates (7th to 30th) has passed with nothing missed;
- the daily job ran every day;
- you have made a backup and kept `VAULT_KEY` somewhere safe and separate.

Then delete the Apps Script triggers, delete the password columns from the Sheet and its
copies, **change the portal passwords** (old versions of the Sheet still show them), and
keep the Sheet read-only.

If something goes badly wrong during the month, turn the triggers back on and carry on in
the Sheet, which you have kept up to date.

## Backups

```powershell
npm run backup
```

This saves every table to `backups/<date and time>/data.json`. Do it weekly and copy the
folder somewhere off this computer, kept private. Portal logins stay encrypted in it.
It does **not** include `VAULT_KEY` or the login accounts, and is no substitute for
Supabase's own daily backups on a paid plan.

To recover data into the **same** project:

```powershell
npm run backup -- --restore backups/FOLDER-NAME
```

This writes `restore.sql`. It **replaces all app data** with the backup. Run it in the
Supabase SQL Editor. Take a fresh backup first.
