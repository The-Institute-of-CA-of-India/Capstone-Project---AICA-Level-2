# Project summary: CA Compliance Desk

CA Vijay Choudhary · AICA Level 2, Batch 82, CoE Jaipur

## Problem statement

A small practice must not miss GST, TDS, PF, ESI, ROC and accounting deadlines for many
clients. A Google Sheet with scripts lost data, had no "filed" state, ignored overdue work and
kept portal passwords in plain text.

## Approach

Built in five phases with Claude Code. Each phase was planned, built, tested and approved
before the next one began.

1. Plan, database design, logins, owner and staff roles
2. Clients, compliance rules, automatic due dates, Today screen
3. Reminders, message templates, daily job
4. Payments ledger, encrypted vault, audit log
5. Import from the Sheet, backups, deployment

## How it works

Client → compliances → due dates generated → Today screen → WhatsApp reminder → marked filed.
A scheduled job runs every morning. The owner sees payments and logins; staff do not, and the
database enforces that.

## Going live

The app was deployed and used with the practice's own data. Problems found with real data and
fixed during migration:

- the master tab was out of date, so clients had to be built from the other tabs
- a month name in a status cell meant "filed up to that month"
- QRMP clients needed quarterly, not monthly, returns
- some usernames were in columns named only as an ID and would have been lost

## Results

- One screen for overdue work, upcoming work and outstanding fees
- No manual typing of due dates
- Portal passwords encrypted, and each reveal recorded
- Automated unit and database permission tests

## What I learned

- Real spreadsheet data is messier than the specification; check before importing
- Ask for a check-only run first, then apply
- Keep keys and client data out of anything that is uploaded

## Next steps

PMT-06 challan tracking, staff accounts, official WhatsApp Business API, a month of running
beside the old Sheet.
