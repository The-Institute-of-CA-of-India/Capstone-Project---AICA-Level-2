# Project Summary: ANA SmartLedger

**AI-Powered Ledger Scrutiny & Financial Exception Reporting**
Individual capstone project, ICAI AICA Level 2 · Developed by Arora Nakul & Associates (aroranakul.com)

## 1. The business problem

Ledger scrutiny is a core, recurring activity in a Chartered Accountancy practice. It is done during statutory and tax
audits, internal audits, finalisation of accounts, GST reconciliations and due-diligence reviews. A typical SME general
ledger contains thousands of entries a year. The reviewer has to identify entries such as:

- duplicate bookings
- entries without narrations or voucher references
- unusually large or round-sum payments
- weekend postings
- personal expenses booked to the business
- negative or two-sided postings
- entries dated outside the period

The work is repetitive, depends on the individual reviewer, and is hard to document consistently. Under time pressure,
coverage is often reduced to sampling.

## 2. The traditional manual approach

1. Export the ledger from the accounting software to Excel.
2. Apply filters, sorts and ad-hoc formulas (COUNTIFS for duplicates, WEEKDAY for weekends, and so on) for each test.
3. Scan narrations manually for personal or unusual items.
4. Copy suspicious entries into a working-paper sheet, and type observations and client queries by hand.
5. Prepare a summary for the engagement partner.

Weaknesses of this approach:

- Formulas have to be rebuilt for every client.
- Tests are inconsistent from one staff member to another.
- The same transaction is often counted more than once when it falls under several observations.
- Thresholds are not documented.
- Considerable time goes into drafting queries and summaries.

## 3. The proposed AI-enabled solution

ANA SmartLedger is a lightweight desktop web application, built with Python and Streamlit, that:

- Accepts any Excel or CSV ledger through **flexible column mapping**.
- Runs **ten deterministic, configurable tests** in Python. Each finding gets a unique ID, a transaction reference, a
  risk rating, a reason and a recommended verification procedure.
- Computes all metrics in Python. These include **unique financial exposure**, where a transaction is counted once
  however many flags it carries.
- Optionally sends a **masked, minimal** exception register to **Google Gemini or OpenAI** (selected in the sidebar),
  with the user's explicit consent. Temporary API errors are retried a limited number of times.
  The model drafts an executive summary, observations, accounting implications, procedures, client queries and
  corrective actions.
- Lets the reviewer mark each finding as Pending, Accepted for further verification, Rejected or Resolved, with remarks.
- Produces a **five-sheet Excel workbook** and a **branded PDF report**. Both clearly separate deterministic findings
  from AI-assisted interpretation.

## 4. End-to-end workflow

| # | Stage | Performed by | Output |
|---|---|---|---|
| 1 | Upload | User | Ledger loaded; columns mapped |
| 2 | Validate | Python | Clean dataset; excluded-row warnings |
| 3 | Analyse | Python rules | Exception register, KPIs, charts |
| 4 | AI Review | Gemini or OpenAI (optional) + reviewer | Draft interpretation; hallucination-guard warnings; reviewer sign-off |
| 5 | Export | Python | Excel workbook and PDF report |

This is a **sequential AI-assisted workflow** with a human in the loop. It is not an autonomous agent or a multi-agent
system.

## 5. Technologies used

- Python 3.10+, Streamlit, Pandas, OpenPyXL, Plotly, ReportLab, python-dotenv, pytest.
- The Google Gen AI SDK (`google-genai`) and the OpenAI SDK (`openai`), both used with structured JSON output.
  The provider is selectable, which avoids dependence on a single vendor.
- No database, no authentication, no cloud hosting and no GPU. It runs on a standard Windows 11 laptop.

## 6. Practical benefits

> **Estimated, not measured.** The benefits below are expected qualitative and indicative benefits. No measured time
> savings are claimed. Use the benchmarking procedure in section 6.1 to produce measured results.

- **Consistency:** the same ten tests are applied, with documented thresholds, on every engagement.
- **Full-population testing:** every transaction is tested, rather than a sample.
- **Faster documentation:** the exception register, client queries and methodology are produced automatically.
- **Better prioritisation:** risk ranking and de-duplicated exposure focus attention on material items.
- **Audit trail:** reviewer status and remarks are exported with the working paper.

### 6.1 Simple benchmarking procedure (to produce measured results)

1. Select 2–3 real ledgers of different sizes (for example 500, 2,000 and 10,000 rows), anonymised.
2. **Manual run:** a staff member performs the ten tests in Excel and drafts the summary and queries. Record the time
   taken (T_manual) and the list of exceptions found.
3. **Tool run:** a different staff member of similar experience uses ANA SmartLedger, including the review of every
   High-risk finding. Record the time taken (T_tool) and the exceptions found.
4. Compare: time saved = T_manual − T_tool. Also compare coverage (exceptions found by one method but not the other)
   and false positives (findings rejected on review).
5. Report the results as **measured**, with the sample size stated. Do not extrapolate beyond the ledgers tested.

| Ledger | Rows | T_manual (min) | T_tool (min) | Exceptions manual | Exceptions tool | False positives |
|---|---|---|---|---|---|---|
| A | | | | | | |
| B | | | | | | |

## 7. Responsible AI safeguards

- The LLM never calculates. Every number comes from Python.
- The system prompt forbids invented values, IDs, statutory references and accounting standards.
- Party names are masked, and PAN, GSTIN, e-mail, phone, IFSC and account numbers are scrubbed. Narrations are
  excluded by default.
- The exact payload is shown, and explicit consent is required before transmission.
- A post-response hallucination guard flags unknown finding IDs, figures that were not in the input, and statutory
  citations.
- The offline mode is always labelled *"NOT AI-generated"*.
- Every finding passes through human review, and the AI content needs reviewer sign-off.
- Data is held only in session memory. Nothing is written to disk, and API keys come from environment variables.

See `Responsible_AI_Framework.md`.

## 8. Limitations

- The rules are heuristic indicators and will produce some false positives and false negatives.
- Duplicate detection needs an exact match. Near-duplicates (for example ±1 day or a different party spelling) are not
  caught.
- Personal-expense detection depends on keywords and on the quality of narrations.
- The tool works on a single ledger extract and does not reconcile with bank statements, GST returns or source
  documents.
- AI output quality depends on the model. It is advisory only and is sent a sample of up to 100 findings.
- The tool is not a substitute for audit procedures, sampling methodology or professional judgement.

## 9. Potential enterprise applications

- Pre-audit ledger health checks for statutory and tax audit clients.
- Monthly close review in the finance teams of SMEs.
- Internal audit continuous-monitoring pilots.
- Due diligence: rapid scrutiny of a target's expense ledgers.
- Training junior staff on what to look for in ledger scrutiny.
- Extending the same pattern to other areas: GST input-credit registers, payroll or fixed-asset registers.
