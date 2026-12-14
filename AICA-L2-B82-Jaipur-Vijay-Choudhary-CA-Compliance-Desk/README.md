# CA Compliance Desk

**AICA Level 2 capstone project · Batch 82 · CoE Jaipur**
**Participant:** CA Vijay Choudhary · Vijay Choudhary & Associates, Jaipur

A mobile-first, installable web app that runs the compliance calendar of a small CA practice:
what is due, who has to be reminded, what has been filed and which fees are outstanding.

**Video walkthrough:** https://youtu.be/3AddGSNWvCw

## The problem

The office tracked everything in one Google Sheet with an Apps Script:

- the script wiped cells containing words such as "due" or "tds", and overwrote filing status
- there was no "filed" state, so alerts continued after filing, and overdue work was ignored
- clients were matched by name text, so a spelling difference broke the link
- WhatsApp messages were typed by hand and went stale
- portal passwords sat in plain text in a shared Sheet

## What the app does

| Area | What it does |
|---|---|
| Today | Overdue, due soon, outstanding fees; mark a filing done with date and ARN |
| Due dates | Generated 12 months ahead from editable rules, including quarterly QRMP returns |
| Reminders | Editable Hindi and English templates, sent by click-to-send WhatsApp links |
| Payments (owner) | Bill and receipt ledger, outstanding per client |
| Vault (owner) | Portal logins encrypted with AES-256-GCM; password needed to reveal; every reveal logged |
| Roles | Owner and staff, enforced in the database with row-level security |
| Daily job | 9:00 AM India time: new due dates and the day's reminder queue |
| Migration | CSV import from the old Sheet with a check-only report first; passwords in a separate step |

## Technology

Next.js, React, TypeScript, Tailwind CSS, Supabase (PostgreSQL, authentication, row-level
security), Zod, Vitest, Playwright. Built with Claude Code.

## Folder guide

| Folder | Contents |
|---|---|
| `01_Project_Summary` | Problem, approach, how it works, results |
| `02_Prompts` | The prompt that started the project, and how the work was directed |
| `03_Screenshots` | Screens with made-up demo data |
| `04_Source_Code` | The application, database migrations and tests |
| `07_Video` | Script of the video walkthrough |

## Run the demo (made-up data, no database account needed)

Needs Node.js 22 or newer.

```powershell
cd 04_Source_Code
npm install
npx tsx tests/e2e/demo.mts
```

Open <http://localhost:3100>. Demo sign-in: `owner@example.test` or `staff@example.test`,
password `invented-test-pass`. These exist only inside the local demo.

Setup against a real database is in [`04_Source_Code/README.md`](04_Source_Code/README.md).

## Data protection

This repository contains no client data, portal passwords or keys. All names and numbers in
tests, demo and screenshots are made up.

## Limits

- WhatsApp messages are sent by the user, one tap each; there is no automatic sending.
- The QRMP monthly tax challan (PMT-06) is not tracked yet.
- Returns that fell due before a client was added are not back-filled.
- Due dates are editable rules. A CA should confirm them before relying on them.
