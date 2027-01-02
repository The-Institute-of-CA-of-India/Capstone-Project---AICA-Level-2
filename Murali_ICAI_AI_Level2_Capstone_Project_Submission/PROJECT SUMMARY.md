# MigrateSure: project summary
AICA Level 2 individual capstone. Name: Murali Krishnan S  Membership no.: 211598 (SIRC -Chennai)
AICA-L2-B124-CHENGALPATTU-Online-19,20 Dec 26 Offline-21,22,23 Dec 2026

## Problem
Data problems in legacy system extracts surface late in an ERP migration, during test loads or after go-live.

## Solution
An offline, rule-based tool that checks masters, trial balance, ledger mapping and open invoices,
explains each error, tracks what was cleared and produces a sign-off report.

## Features
- 52 rules with severity, reason and suggested fix
- Matching on legacy account code and name, with account type as a safeguard
- Downloadable rule list; suggested accounts for unmapped ledgers (never applied automatically)
- Sign-off report for the Oracle tab; legacy code cross-reference in both sign-off reports
- Compare tab shows which files were used in each run
- Upload messages that explain wrong or Oracle-only files
- Column and ledger mapping that can be saved
- Readiness status, correction file, run comparison
- Sign-off report in Excel and Word with control totals and file fingerprints
- Prototype New ERP layout, only when no High error remains
- Oracle example: segmented account combinations, balancing by business unit, Fusion and EBS journal load layouts

- GSTIN check digit validation (mod-36), added as an improvement prompt

## How AI was used
The problem originated from my experience with legacy ERP migrations as part of business transformation programmes.
I used AI to refine the problem statement and develop the application through iterative prompting.
AI also assisted in generating synthetic test data and writing the application code.
I personally reviewed the outputs, tested functionality, and refined features based on test results.
The application runs independently, without making any AI or internet calls.

## Limits
- Prototype; not an official import template. No direct link to any ERP system.
- The GSTIN check digit test cannot confirm that a registration exists or is active.
- Name matching can miss duplicates with very different spellings.
- One trial balance row per ledger. INR only.

## Future scope
Layouts for specific ERP products, inventory and fixed assets, direct imports.


## Demo Video Link
https://drive.google.com/file/d/1O-4EVcjcA3iVBEluwyErGPk1twMt6PJq/view?usp=sharing

