# GST Compliance Suite for CAs

**AICA Level 2 - Individual Capstone Project**
**Author:** Deepak Ahuja, Chartered Accountant - Ahuja Deepak & Associates
**Demo video:** https://drive.google.com/file/d/1DJaazCCZFF3Tdtpt978SRwF52yvvVaVb/view?usp=sharing

A Python web app that reconciles **GSTR-2B against the purchase register**, checks the data for errors *before* trusting the result, scores vendors by risk, drafts follow-up messages, and produces PDF, Word and Excel reports. It also reads vendor invoice images with AI vision.

> **Dummy data only.** All sample data is fictional. Do not upload confidential client data to this app or to any AI tool.

---

## The problem
Matching GSTR-2B with the books is a monthly task for every CA firm. It is manual, slow, and ITC is lost when mismatches go unnoticed. Typing invoices from photos and PDFs adds errors. This app does the matching in seconds, flags what needs attention, and prepares the vendor follow-ups.

## Design choice: AI where it helps, plain code where accuracy matters
| Step | Done by | Why |
|---|---|---|
| Matching, ITC totals, sanity checks, risk score | Plain Python | Exact, repeatable and auditable - the same input always gives the same answer |
| Reading invoice images | Gemini vision | Genuinely hard to do without AI |
| Polishing vendor messages (optional) | Gemini | Tone only; amounts and invoice numbers are kept unchanged |

## Features
**1. Reconciliation**
- Upload Purchase Register and GSTR-2B (Excel). Matches on GSTIN + normalised invoice number (`INV/001`, `inv-001`, `INV 001` all match).
- **Any purchase-register layout:** GSTR-2B has the fixed GST-portal format, but a purchase register can come from Tally, Busy, Marg or Excel in any layout. Choose "map columns", pick which column holds each item (the app guesses), skip title rows with the heading-row number, and save it as a named template for next time. A single combined GST column is split into CGST+SGST (same state) or IGST.
- Four result buckets: Matched, Missing in 2B (ITC at risk), Missing in books, Value mismatch.
- Interactive screen: KPI cards, match-rate bar, charts, vendor/status/search filters, colour-coded table, click a row for details, CSV downloads.
- **Period on demand:** reconcile All data, a single Month, a Quarter, a Financial year (Apr-Mar) or a Custom date range. Filtering is by invoice date.
- **One or many GSTINs:** type the GSTIN of the files, or use a `Recipient GSTIN` column to hold several registrations in one file. Reconcile one, some or all at once; a "By GSTIN" table shows each registration separately and the total.
- **Client-wise saving:** create a client with its GSTINs, save the uploaded files to that client, and next time just pick the client and a period, with no re-upload. New uploads are merged without duplicates (newer wins). Each result can also be saved to the client's history. Data stays on the local computer (`~/GST-Compliance-Suite-Data/<client>/`, change with the `GST_SUITE_DATA` environment variable).
- Settings: fallback state code, tax tolerance (Rs), optional strict GSTIN checksum.

**2. Sanity checks (14 checks, run before the reconciliation is trusted)**
- *Errors:* blank fields, invalid GSTIN format or state code, duplicate invoices, IGST together with CGST/SGST, CGST not equal to SGST, invalid or future dates.
- *Warnings:* unusual tax rate, invoice number over 16 characters or with illegal characters, negative values, possible duplicates, wrong tax head for the client's state, probable invoice-number typos (same vendor and tax, different number), date differences between books and 2B.
- *Info:* one GSTIN with several vendor names.

**3. Vendor risk and follow-up**
- Explainable 0-100 risk score (High / Medium / Low), interactive vendor table and detail panel.
- Ready email and WhatsApp drafts, one-click "Open in email / WhatsApp", optional Gemini polish.
- Follow-up tracker (Not sent / Sent / Replied / Resolved) and a bulk Excel of all follow-ups.

**4. Invoice Reader (AI vision)**
- Upload an invoice image or PDF; Gemini extracts GSTIN, invoice number, date, taxable value and taxes into an editable row. Review it, then add it to the purchase register and the reconciliation updates.

**5. Reports**
- Professional **PDF**, **Word** and **Excel** reports (each also carries the uploaded purchase register and GSTR-2B used) with summary, exceptions, vendor risk and the sanity-check findings. Amounts use Indian digit grouping.

## Course modules used
| Module | Used for |
|---|---|
| Module 1 - AI agents and prompt engineering | Prompt design for invoice extraction and message polishing; AI-assisted development |
| Module 3 - Computer Vision / Google AI Studio | Gemini vision for invoice reading (API key from Google AI Studio) |
| Module 6 - Python fundamentals | Whole application: pandas, openpyxl, python-docx, reportlab |
| Module 7 - Web app development and local hosting | Streamlit web app run locally; `launcher.py` that self-installs libraries |
| Data confidentiality and governance (Module 2) | Dummy data only, warning banner, optional AI features |

## How to run
Requires Python 3.10+ on Windows.
```
python launcher.py
```
On the first run the launcher installs any missing libraries automatically (internet needed once), then opens the app in your browser. To build a standalone `.exe`, run `build_exe.bat` (the exe does not install anything).

Manual alternative: `pip install -r requirements.txt` then `streamlit run app.py`.

**Gemini key (optional):** needed only for the Invoice Reader and message polishing. Get a free key from aistudio.google.com and paste it into the sidebar. Everything else works without it.

## Try it with the sample data (`sample-data/`)
1. **Clean demo:** upload `Purchase_Register_Nov2026_DUMMY.xlsx` and `GSTR-2B_Nov2026_DUMMY.xlsx`.
   Expected: 33 matched, 3 missing in 2B (ITC at risk about Rs 70,290), 2 missing in books, 2 value mismatches, all sanity checks passed.
2. **Error demo:** replace the purchase register with `Purchase_Register_Nov2026_WITH_ERRORS.xlsx`.
   Expected: 6 errors and 10 warnings (invalid GSTIN, duplicate invoice, future date, IGST with CGST/SGST, CGST not equal to SGST, odd tax rate, invoice-number typos and more). Test Logistics Pvt Ltd scores High risk.
3. **Periods, many GSTINs and client saving:** create a client, upload `Purchase_Register_MultiGSTIN_DUMMY.xlsx` and `GSTR-2B_MultiGSTIN_DUMMY.xlsx` (2 GSTINs, Mar to Dec 2026). All data: 56 matched, 8 / 8 / 8 exceptions. Month Nov 2026: 14 matched, 2 / 2 / 2. FY 2026-27: 42 matched, 6 / 6 / 6. Click "Save uploaded files to this client", reload the page, pick the client, and the same results appear from saved data.
4. **Different register format:** upload `Purchase_Register_DifferentFormat_Tally_DUMMY.xlsx` (title rows, `Supplier GST No`, `Bill No`, one combined `GST Amount` column), choose "map columns", set Heading row number = 4, and you get the same result as the clean demo. Save it as a template.
5. **Invoice Reader:** upload `Sample_Invoice_1.png`, extract, add to the register, and "Missing in 2B" rises by one.

## Project structure
```
launcher.py      first-run installer + app starter
app.py           Streamlit interface (4 tabs)
recon.py         reconciliation engine (single and multi-GSTIN) and vendor risk score
mapping.py       column mapping + saved templates for any purchase-register layout
scope.py         period options (month / quarter / FY / custom) and GSTIN filtering
store.py         client-wise local storage of data and results
checks.py        14 data sanity checks
ai.py            Gemini vision and message polishing (auto-recovers if a model is retired)
report.py        PDF / Word / Excel report builders
sample-data/     fictional test files
build_exe.bat    optional Windows exe build
```

## Limitations
- Matching is on GSTIN + invoice number; it does not yet auto-resolve credit/debit notes or amendments.
- Added invoices live in the browser session only.
- The AI extraction can misread a character, so the row is shown editable for review before it is added.
- Prepared for learning and demonstration; verify against the GST portal before any filing or ITC decision.

*Built as part of the ICAI AI for Chartered Accountants Level 2 course.*
