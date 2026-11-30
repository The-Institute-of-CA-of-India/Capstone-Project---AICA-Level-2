# Daqeeq (دقيق): Fawtara Master Data Control

**AICA Level 2 Capstone Project**
Presenter: CA Anoop Gupta · ICAI Membership No. 406481 · AICA-L2-B127, Muscat, Oman
Version: 3.2.0 · Submission date: November 2026

## What it is

Daqeeq is an offline Windows desktop tool that scores every customer, supplier and own-entity master record against the Oman Tax Authority's PINT OM e-invoicing rules (Fawtara) before go-live. It produces a ranked clean-up list for the AR, AP and Tax teams, finds duplicate codes for one party anywhere in the group with a merge plan, stops bad records at creation with a New Party Check, and gives the steering committee a one-page report. All data shown in this submission is synthetic.

## Folder contents

| Folder | What it holds |
|---|---|
| 01 Project Summary | Project Summary Document (PDF and Markdown) |
| 02 Prompt Files | Prompt log: the prompts used with Claude, by stage, and what each produced |
| 03 Example Files | Input sample data (customer 30k, vendor 6k, own entities, Tally and Zoho exports, test packs with answer keys) and output examples (Excel reports, steering PDF, New Party Check evidence PDF, cross-check, e-invoice check) |
| 04 Executable | `Download Daqeeq.exe.txt` with the link to the ready-to-run release `Daqeeq-3_2_0.zip` (about 290 MB, above GitHub's 100 MB file limit), plus the full source with the one-click build (`Make Release Package.bat`) and patch (`Make Patch.bat`) scripts |
| 05 Supporting Documents | User Manual (PDF and Markdown), READ ME FIRST, licence terms, test script, accuracy and data protection notes, screenshots, interactive pitch deck (HTML), speaker script (PDF) and teleprompter text |
| Video Link.txt | Link to the presentation video |

## How to run

**Quick start:** download `Daqeeq-3_2_0.zip` from the link in `04 Executable\Download Daqeeq.exe.txt`, extract it, then double-click `Daqeeq.exe` (Windows 10/11, nothing to install). If SmartScreen appears, click "More info", then "Run anyway". Drop any file from `03 Example Files\Input sample data` and compare with the expected results in `05 Supporting Documents\TEST_SCRIPT.md`.

**To rebuild from source:** extract this zip to a short folder such as `C:\AICA` (deep paths hit the Windows 260-character limit), open `04 Executable\source` and double-click `Make Release Package.bat`. It uses Python 3.13 (installing it with winget if needed), builds `Daqeeq.exe` and creates `Daqeeq-3_2_0.zip`.

The pitch deck opens in any browser: `05 Supporting Documents\Daqeeq_Pitch_Deck.html` (→ ← to navigate, N for speaker notes, F for full screen).

## Key results (synthetic data, as of 25-Nov-2026)

| Measure | Result |
|---|---|
| Customer master 30,653 records, 6 entities | 52,710 findings · 1,785 in-use records to fix before go-live · 17,698 dormant to block · 4,547 duplicate clusters · readiness 49.7% |
| Vendor master 6,216 records | 9,451 findings · 325 to fix before go-live · 821 duplicate clusters · readiness 54.6% |
| Detection accuracy (customer) | recall 97.4% · precision 98.0% |
| Detection accuracy (vendor) | recall 100% · precision 99.9% |
| OTA official example invoices | 61 of 61 accepted by the offline XML validator |
| Automated tests | 49 engine tests · 104 screen checks |

Readiness = in-use records with no Critical or High finding. From version 3.2 it applies the group policy of one record per party for all companies, so customers held under a different code in each entity count as not ready until merged.

## What is new in 3.2

- One record per party for the whole group: duplicate codes found within and across entities by name, VAT or CR number; "possible duplicate, check CR" where only the CR differs; survivor by open balance, recent activity, completeness and main entity.
- Sealed patch files: later fixes ship as a small signed `.dqp` installed from Settings, instead of a new exe.
- Progress tab: delete selected runs, clear history, show runs for one file.
- VAT Check: short button labels with fuller (i) explanations.
- About 3.5x faster duplicate search, with step-by-step progress and a timer.

## Disclaimer

Daqeeq is an independent tool and is not affiliated with or endorsed by the Oman Tax Authority. Rule files are from the OTA development release (12-Aug-2026); replace them with the production release before go-live.
