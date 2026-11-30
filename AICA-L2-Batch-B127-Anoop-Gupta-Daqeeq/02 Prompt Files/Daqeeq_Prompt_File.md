# Daqeeq: Prompt File

AICA Level 2 Capstone. The program was designed and built through a conversation with Claude (Anthropic), acting as a senior Python developer and CFO adviser. The author set the business problem, the rules, every design decision and every test; Claude wrote and tested the code. Below are the author's key prompts in order, grouped by build stage, with what each produced.

## Stage 1: Idea, blueprint and feasibility

| # | Prompt (author) | What it produced |
|---|---|---|
| 1 | "Give me idea for my AICA level 2 capstone project, I want to have unique problem and solution for GCC region problem." | Shortlist of GCC-specific problems; Oman Fawtara master data readiness selected |
| 2 | "Fawtara option seems good. Share the blue print of project and give the detailed project plan and generate a report through SFA model (suitability, feasibility, and acceptability) before creating final project program." | Blueprint, project plan and SFA report (score 4.21 / 5) |
| 3 | "Act as seasoned CFO as well as Senior Python Developer. Start build the project considering it will helpful for business conglomerate as well as SME operated at tally or zoho etc. And keep the data security at paramount as corporates in gulf as well as Oman laws are strict on data privacy. Scenario 1 - having 30,000 + customer master for multi-entity business group and master build over the two decades so anomaly will be high and all anomaly to be categorised error type wise so that it can be worked upon easily." | Offline engine, error catalogue by category, 30,000-record synthetic master with ground truth, PDPL controls |
| 4 | "Going forward use the below rules while creating any excel workbook: 1. whenever produce any result, give the formula and links to validate and review the data. 2. create the excel sheet with basic settings for a printable version (orientation, margins, page number, file save folder address)." | House rules applied to every Excel output: live formulas, review links, print-ready set-up |

## Stage 2: Desktop application

| # | Prompt (author) | What it produced |
|---|---|---|
| 5 | "Create an exe file using python and create a tab to check the VAT number link with OTA website so that VAT validation can be done within same exe file. Create in modern UI with a good thumbnail." | PySide6 desktop app, embedded OTA VAT lookup, icon |
| 6 | "VAT Check tab, add a translate feature also as many times company name appears as arabic and we dont know what is english name for that." | Offline Arabic-to-English name helper |
| 7 | "Add few more relevant tab or section in this program." / "I want to edit this LOV (owner)." | Dashboard, Findings, Duplicates, Auto-Fix, Progress, Settings with editable owner list |

## Stage 3: Version 2.0 (official OTA rules)

| # | Prompt (author) | What it produced |
|---|---|---|
| 8 | "The program needs to be screen resolution adaptive." / "After click on run analysis the program goes outside screen." | Screen-fitted window, scrollable pages, reflowing tiles |
| 9 | "Whole testing is done for customer, how about vendor data testing?" | Vendor module (IBAN, reverse charge, WHT, shared-IBAN fraud flag), customer-vendor cross-check |
| 10 | "Check whether those information will be useful for this program." (OTA PINT OM resource packs supplied) | Checks aligned to PINT OM 1.0.1 rules and code lists; offline e-invoice XML validator using the OTA's own validation files |
| 11 | "The top bar color is bit light, do some modern color UI and give an option to change the theme color." / "Guide tour after every time app launch." | Six themes, coloured title bar, guided tour with opt-out |

## Stage 4: Version 3.0 / 3.1 (controls and governance)

| # | Prompt (author) | What it produced |
|---|---|---|
| 12 | "Under duplicates section, can we add additional upload file feature with balance amounts ... the code having balance will be survivor ... one party having 4-5 codes by either space in name or dot in name or as company or LLC." | Balances file for survivor choice; multi-code clusters including names with notes |
| 13 | "Do you think any other relevant tab we can add here for program enhancement?" | New Party Check, Action Tracker, Go-live Checklist; grouped sidebar |
| 14 | "How this program will check the new party code, if it doesn't have its own memory?" / "Foreign vendor intermediary bank account details are also mandatory." | Encrypted local reference index; vendor IBAN fraud check; intermediary bank and SWIFT checks |
| 15 | "Give me suggestion or options for new name of this program." | Renamed Daqeeq; approach Detect, Analyse, Qualify, Eliminate, Ensure, Quantify |
| 16 | "Then give reminder or notification before app close." / "Keep i button near to action button." / "Add column mapping screen." | Unexported-work reminder, info buttons on decision buttons, column mapping remembered per ERP export |
| 17 | "Error catalogue in About tab ... hide and show." / "Present in effective way ... Objective or any appealing word." | Collapsible grouped catalogue; "Our approach" panel |

## Stage 5: Version 3.2 (group policy, patches, real-laptop testing)

| # | Prompt (author) | What it produced |
|---|---|---|
| 18 | "While running the program first time to a laptop, it takes huge time to run the sample file customer master 30K.csv and still running." | Duplicate search about 3.5x faster with identical results; "Step x of 5" progress with a timer; screens fill twice as fast |
| 19 | "Customer master needs to be maintained as unique and one for all entity ... same customer code appears in all entity then no problem, but different customer codes and same name then there is a problem." | Group-wide duplicate rules (CR-33): same code across entities accepted; same name, VAT or CR on different codes flagged; "possible duplicate, check CR" (DUP-04); survivor by balance, recent activity, completeness and main entity; answer keys updated to the policy |
| 20 | "Can we create an add-in or patch to add in existing exe rather than generating the whole new exe after all CR?" | Sealed patch files (CR-34): RSA-signed manifest, checked at install and every start, Install / Remove patch in Settings, Make Patch.bat |
| 21 | "Can you develop refresh button for deleting old memory in analysis runs - can I select and delete the input in analysis run?" | Progress tab: tick and delete runs, clear history, show runs for one file (CR-35) |
| 22 | "Names overlap - can we wrap text." / "Keep layout settings and resolution settings as same ... either wrap or create a short text without changing the button size. If required, update i button definition." | Short VAT Check labels with fuller (i) explanations; layout unchanged (CR-36) |
| 23 | "Don't keep in memory by your own. I will share my observations and then your response will generate, and then I will confirm whether to keep in memory as change request." | Governance of the AI: observations recorded as change requests only after the author confirms |

## Prompting practices used

- **Role prompting:** "Act as seasoned CFO as well as Senior Python Developer."
- **Constraint first:** data privacy and Oman law stated before any code was written.
- **Scenario-based specification:** a concrete 30,000-record, 20-year, multi-entity scenario.
- **Standing rules:** Excel formula and print rules set once and applied to every output.
- **Observe, then build:** change requests collected one by one, best solution proposed, and nothing built until the author said "create".
- **Human in control of the AI:** the AI proposes, the author confirms; one decision with a large effect on reported results (whether duplicates count in readiness) was put to the author before release.
- **Evidence over claims:** every release tested against synthetic data with a known answer key (recall and precision reported).
