# Daqeeq: Fawtara Master Data Control

**AICA Level 2 Capstone Project: Project Summary Document**

| | |
|---|---|
| Participant | Anoop Gupta, ICAI Membership No. 406481 |
| Role | Chief Financial Officer, business group in Oman |
| Project | Daqeeq: Fawtara Master Data Control, version 3.2.0 |
| Type | Individual project; Windows desktop application (Python) |
| Submitted | November 2026 |

## 1. The problem

Oman's e-invoicing programme, Fawtara, becomes mandatory on 1 April 2027 for taxpayers with annual supplies above OMR 5 million, and on 1 October 2027 for all other VAT-registered taxpayers (Tax Authority Decision 189/2026). Every e-invoice is validated by the Oman Tax Authority (OTA) against the PINT OM rules before it is accepted.

An e-invoice takes the buyer's and seller's VAT number, legal name, full address, zone and identifiers straight from the customer, supplier and company master data. In a business group that has built its masters over twenty years, across several companies and ERPs, with no central master data control, the masters are full of gaps: missing VAT numbers, wrong formats, missing address lines, the same party under four or five codes, dormant records still active, foreign suppliers without bank or tax details.

One bad master record fails every invoice that uses it. Finding and fixing these records by hand across 30,000+ customers and thousands of suppliers is slow, inconsistent and impossible to track. SMEs on Tally or Zoho have the same problem on a smaller scale.

## 2. The solution

Daqeeq is an offline Windows application that reads customer, supplier and own-company masters exported from SAP or any other ERP, checks every record against the official OTA PINT OM 1.0.1 rules, and turns the result into a ranked, owner-assigned clean-up plan. It then keeps the masters clean after go-live.

| Step | What Daqeeq does |
|---|---|
| Detect | 45 checks in 9 categories, each linked to the official OTA rule |
| Analyse | Findings by error type, severity and owner team; readiness score; effort to go-live |
| Qualify | Assisted VAT number verification on the OTA page; offline e-invoice XML validation with the OTA's own validation files |
| Eliminate | One record per party for the whole group: duplicate codes found within and across entities (same name, VAT or CR number), "check CR" where only the CR differs, survivor by balance, recent activity and completeness; safe auto-fixes; dormant records blocked, not cleaned |
| Ensure | New Party Check stops errors and supplier-bank fraud before a code is created |
| Quantify | Progress between runs, Action Tracker per team, Go-live Checklist, one-page steering committee PDF |

## 3. Who it is for

- **Business groups:** 30,000+ customers, thousands of suppliers, several entities and ERPs. Cross-entity duplicates, customer-vendor cross-check, intercompany codes.
- **SMEs:** Tally, Zoho Books or Excel exports run as they are; column names are recognised or mapped once.

## 4. How it was built

The application was designed by the author and built with Claude (Anthropic) as an AI pair programmer, using the techniques from the AICA Level 2 course: role prompting, constraint-first specification, scenario-based requirements, standing rules, and iterative change requests tested against data with a known answer. The full prompt log is in the Prompt File.

| Component | Technology |
|---|---|
| Engine | Python 3, pandas, rapidfuzz (fuzzy matching), openpyxl (Excel with live formulas) |
| Desktop app | PySide6 (Qt), QtWebEngine for the OTA lookup page |
| E-invoice validation | Saxon-HE running the OTA PINT OM 1.0.1 validation files |
| Reports | Excel with formulas and print set-up; PDF via ReportLab |
| Packaging | PyInstaller single-file Windows executable; sealed patch files (RSA-signed) for later updates without a new exe |

Five releases were built from 36 change requests raised by the author while testing: v0.5 (engine and app), v2.0 (official OTA rules, vendor module, XML validator), v3.0 (New Party Check, Action Tracker, Go-live Checklist, balances, column mapping), v3.1 (display fixes and About redesign) and v3.2 (group-wide duplicate rules, sealed patches, run-history clean-up, 3.5x faster duplicate search with live progress). The final executable was built on the author's own laptop by an AI agent (Claude desktop app) with the author's permission.

## 5. Results

Measured on synthetic masters where every planted error is recorded in an answer key (as of 25 November 2026):

| Measure | Customer master | Vendor master |
|---|---|---|
| Records / entities | 30,653 / 6 | 6,216 / 6 |
| Findings | 52,710 | 9,451 |
| Dormant records to block instead of fix | 17,698 | 3,637 |
| In-use records to fix before go-live | 1,785 | 325 |
| Duplicate clusters (group-wide) | 4,547 | 821 |
| Readiness (in-use records with no Critical or High finding, duplicates included) | 49.7% | 54.6% |
| Detection recall / precision | 97.4% / 98.0% | 100% / 99.9% |
| Run time (build machine; a typical laptop takes 1 to 3 minutes for 30,000 records) | about 25 seconds | about 6 seconds |

Other results: all 61 official OTA example invoices accepted and every deliberately broken invoice rejected on the expected rule; customer-vendor cross-check 365 pairs, 46 to review; 49 engine tests and 104 end-to-end screen checks passed.

**CFO insights built in:** 58% of the customer master is dormant; blocking those records instead of cleaning them cuts the clean-up workload by more than half. And under a one-record-per-party group policy, about 15% of customers sit under a different code in each entity: 4,547 duplicate clusters, which is why readiness falls to 49.7% until they are merged, while only 1,785 in-use records must be fixed before go-live.

## 6. Data protection

Built to support Oman's Personal Data Protection Law (Royal Decree 6/2022) and its Executive Regulations (Ministerial Decision 34/2024): local processing with network access blocked during runs; data minimisation; masked and pseudonymised outputs; an encrypted minimal reference copy for New Party Check; a metadata-only audit log; and counts-only steering outputs.

## 7. Limitations and next steps

- Rules are from the OTA development release dated 12 August 2026; they must be replaced with the production release before go-live.
- Daqeeq checks format and consistency; it does not confirm OTA registration (the VAT Check tab supports that manually).
- Accuracy is measured on synthetic data; a pilot on a masked real extract with the AR and AP task forces is the next step.
- Possible extensions: direct ERP connectors, multi-user Action Tracker, Arabic interface; future fixes ship as sealed patches.

## 8. Submission contents

| Folder | Contents |
|---|---|
| 01 Project Summary Document | This document |
| 02 Prompt Files | Prompt log by build stage |
| 03 Example Files | Synthetic masters, test packs with answer keys, sample outputs |
| 04 Executable | Release package Daqeeq-3_2_0.zip (Daqeeq.exe, READ ME FIRST, licence, manual), plus the build kit and Make Patch.bat |
| 05 Supporting Documents | User manual, test script, data protection, accuracy, screenshots, licence, interactive pitch deck, speaker script |
| Video Link.txt | Presentation video link |
