# Tax Update Desk

AICA Level 2 (Batch 113) capstone project of CA Charandeep S Hora, C S Hora & Co, Chartered Accountants.

## Purpose
A single dashboard for Income Tax (CBDT) and GST (CBIC) updates, for staff learning and client communication.

## Main features
- Income Tax download tool (`new tool/tax-update-desk`) and import of the documents it collected
- Manual upload for GST and other sources (GST collection is still under development)
- AI draft summaries using a free Google AI Studio key, approved by a person before client use
- Client email and WhatsApp message preparation, with recorded consent
- Team email digests, two-step sign-in and encrypted backups

## Setup (Windows, Python 3.10 or later, internet needed for installation)
Keep the two folders `TaxUpdateDesk` and `new tool` side by side. Extract to a short path such as `C:\TD`.

In the `TaxUpdateDesk` folder:
1. Double-click `1-SETUP.bat` and create an Admin user.
2. Double-click `GO-LIVE.bat` to remove sample data and switch on import.
3. Double-click `CHECK-NOW.bat` to import the collected Income Tax documents.
4. Double-click `2-START.bat`. The dashboard opens at http://127.0.0.1:8000.
5. Set up two-step sign-in with any authenticator app.

## Collected data
`new tool/tax-update-desk/IncomeTaxNotifications` holds official documents downloaded from the Income Tax Department website, with `manifest.csv`. The data is a snapshot (1 April 2026 to 4 December 2026). Press releases were not collected and are uploaded manually. The dashboard shows an alert when the download list is over 48 hours old.

To collect afresh, see `new tool/tax-update-desk/TAX-UPDATE-DOWNLOADER.md`.

## Tests
Run `TaxUpdateDesk/RUN-TESTS.bat`.

## Confidentiality
No passwords, keys, database or client data are included. Sample clients are fictitious.
