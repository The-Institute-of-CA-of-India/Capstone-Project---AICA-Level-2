# Society Bill Generator (AI-assisted)

**AICA Level 2 Capstone Project** · Participant: CA Mitali Durgesh Talwadker · Membership No: 133107

A web app for co-operative housing societies. The treasurer enters each flat's details once. The app then calculates the yearly maintenance bill for every flat and produces a print-ready **PDF bill** in the society's own format. AI (Google Gemini) checks the bills before they are issued, answers questions about the dues, and drafts payment reminders.

> All data in this repository is **dummy data**. No real society, member or bank details are included.

---

## The problem

Many societies prepare bills in spreadsheets. Each year, the treasurer has to:

- work out service charges, maintenance and sinking fund, parking, subletting and interest for every flat
- carry forward arrears and adjust deposits
- type remarks that explain every adjustment
- check the bills for mistakes before issuing them, and chase defaulters

When this is done by hand, errors creep in. For example, an "Others" amount may not match its remark, or the interest may not be exactly the stated rate.

## The solution

| Feature | What it does |
|---|---|
| **Society & Rates** | Society name, registration number, address, bank details, bill dates and yearly rates, all editable on screen |
| **Flats** | Add or edit flats with area, parking slots, subletting, previous balance, payments received (one row per instalment), deposits, other charges and credits. Bulk import from CSV |
| **Payments (receipt register)** | Record each payment the day it arrives: date, amount, mode (cheque / NEFT / UPI / cash) and reference. Receipt numbers are given automatically (R-001/2026-27), a receipt PDF is produced, and the collection status of every bill (fully paid / part paid / not paid, balance due) is shown. Export the register as CSV |
| **Cancel receipt (internal control)** | A wrong receipt cannot be deleted. It is cancelled with a reason and date, stays in the register marked CANCELLED, stops counting as money received, and its number is never used again, so the receipt series has no repeats or unexplained gaps |
| **Automatic calculation** | Service charges, Maintenance & Sinking Fund (area × rate), parking, subletting, interest on arrears and late payments, deposit adjustments, net amount due |
| **PDF bills** | One A4 bill per flat in the society's format, with the amount in words (lakh/crore). Download a single bill or all bills as one PDF |
| **Remarks generated from the figures** | Each "Other" charge, credit, advance and the interest working is written into Remarks, so the remarks always match the amounts |
| **Dashboard** | Totals billed, arrears, net due, dues by wing, payment behaviour, highest dues |
| **AI bill check** | Built-in rule checks (no internet needed), then a Gemini review that flags anomalies, collection risks and actions for the committee |
| **Ask your data** | Questions in plain English, e.g. "Which flats have arrears above Rs 20,000?" |
| **AI payment reminders** | Gemini drafts reminders in English, Hindi, Marathi or Konkani, in a polite, formal or firm tone. Copy them to WhatsApp or open them in email |
| **AI committee summary** | A short summary of the year's billing for the managing committee meeting |
| **Carry forward** | Closes the year: net dues become next year's opening balance, deposit balances carry over, and the payments recorded during the year move into the new bills automatically |
| **Backup / restore** | Download all data as a JSON file and restore it later |

## Privacy by design

- All data is stored **only in the browser on your computer** (localStorage). There is no server or database.
- When AI is used, the app sends Gemini the flat numbers, amounts, billing dates and rates, payment status, the short descriptions typed for "Other charges", and any question the user types. Reminders also include the society's name. The member name, email and phone fields are never sent, so do not type personal details in descriptions or questions. In reminders, the AI writes `[MEMBER NAME]` and the app fills in the real name on your computer.
- The Gemini API key is stored only in your browser and is never included in backups.

## Billing rules used

| Item | Rule (all rates are yearly and editable) |
|---|---|
| Service charges | Fixed amount per flat (default ₹12,000) |
| Maintenance Fund | Area (sq ft) × rate (default ₹0.50) |
| Sinking Fund | Area (sq ft) × rate (default ₹0.50) |
| Parking | Garage slot ₹2,400 · Open car slot ₹2,400 · Two-wheeler ₹1,200 |
| Subletting | ₹6,000 if the flat is let out |
| Interest | 10% p.a. simple interest on arrears for the bill period, **plus** interest on each instalment received after the previous due date, for that instalment's own number of days late (instalments paid on time attract no interest) |
| Arrears | Amount due from previous bill − total of all instalments received against it |
| Adjustments | Credits and advances first, then parking deposit (against parking charges), maintenance & sinking deposit, overall deposit, other deposit |
| Net amount due | Current charges + arrears − adjustments |
| Balance outstanding | Net amount due − payments recorded against this bill on the Payments screen |

**The yearly cycle:** issue bills in April → record each payment on the Payments screen as it comes in (part payments allowed) → next April, click *Carry forward* → the new bills show "Payment received with thanks", reduce the arrears, and charge interest only on the late instalments.

If the bill period is shorter than a year (for example one quarter), the yearly rates are scaled automatically.

## How to run

**Option 1 (simplest):** double-click `index.html`. It opens in Chrome or Edge. An internet connection is needed for the PDF library and the AI features.

**Option 2 (local web server):**

```powershell
python -m http.server 8090
```

Then open http://localhost:8090 in your browser.

The app starts with 10 sample flats (dummy data). To use the AI features, get a free API key from [Google AI Studio](https://aistudio.google.com) → "Get API key". Paste it under **Society & Rates → AI settings**.

## Folder structure

```
society-bill-generator/
├── index.html              Screens (Dashboard, Society & Rates, Flats, Bills, Payments, AI Assistant)
├── css/style.css           Styling
├── js/calc.js              Billing rules, amount in words, sample data, rule-based checks
├── js/pdf.js               PDF bill layout (jsPDF)
├── js/ai.js                Gemini integration and prompts
├── js/app.js               Screen logic, storage, CSV import, payments register, carry forward
└── sample-data/sample-flats.csv   Example CSV for bulk import
```

## AICA Level 2 learning applied

| Module | How it is used in this project |
|---|---|
| Module 1: AI Agents & prompt engineering | Structured prompts with role, facts-only rules and output format for the review, Q&A, summary and reminders |
| Module 2: Claude, connectors & data governance | App developed with AI assistance (Claude). Data confidentiality built in: member names and contact details are kept out of AI requests |
| Module 3: Google AI Studio | Gemini API key and model from Google AI Studio power the AI features |
| Module 4: Data visualisation | Dashboard with KPIs and charts of dues by wing and payment behaviour |
| Module 7: Full-stack web app development | Complete browser app: front end, local data storage, PDF generation, CSV import/export |
| Module 9: AI-driven workflow automation | The billing cycle is automated inside the app: one click produces all the bills, carry forward moves payments and balances into the next year, and AI drafts a reminder for the selected flat (no n8n workflow is used) |

## Technology

HTML, CSS, JavaScript (no build step) · [jsPDF](https://github.com/parallax/jsPDF) for PDFs · Google Gemini API for AI features.

## Disclaimer

This is a learning project. Please verify the bills before issuing them. The AI output is advisory, and the managing committee remains responsible for the final bills.
