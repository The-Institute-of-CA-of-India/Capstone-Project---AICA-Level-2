# Capstone Project Report
## GST Return Filing Tracker — automating client-wise GST compliance monitoring for a CA firm

**ICAI AI Training (Level 2) — Capstone Project**
**Submitted by:** CA Vipin Jain (FCA, LLB) · V. Rawal & Co., Chartered Accountants, New Delhi
**Year:** 2026

---

## 1. Problem statement

A practising CA firm files GST returns for a portfolio of clients of different kinds — monthly filers, quarterly (QRMP) filers and composition dealers. Every return period the firm must know, for every client:

1. which returns are due and by when (due dates differ by filer type and, for QRMP GSTR-3B, by State);
2. whether each return has been filed, and on what date;
3. which returns are close to the due date and still not filed, and which are already overdue.

Today this is done manually: searching each GSTIN on the GST portal, typing a captcha, opening the filing table, noting dates in Excel, and re-checking due dates and extensions. It is slow, repetitive and error-prone. Missed returns lead to late fee, interest, blocking of GSTR-1/e-way bills and client dissatisfaction.

## 2. Objectives

- Maintain one client master that **segregates monthly, quarterly (QRMP) and composition** clients.
- **Trace the filing status of every return for every period**, with the **date of filing**.
- **Highlight returns nearing the due date and still not filed**, and overdue returns.
- **Read the data from the GST portal** with the least manual effort, without bypassing any security control.
- Give the firm a **colour-coded view and an Excel report** usable by partners and staff.

## 3. Solution overview

Two deliverables share one compliance engine:

| Deliverable | Technology | Purpose |
|---|---|---|
| Desktop application `GST_Return_Tracker.py` | Python, PyQt5 (GUI), Playwright (browser automation), openpyxl (Excel) | Full tracker with dashboard, return grid, client master, portal check, settings, Excel report |
| Chrome extension "GST Practice Helper" | JavaScript, Chrome Manifest V3 | Same tracker inside the browser, plus GSTIN checker and quick links |

### Main screens (desktop app)

- **Dashboard** — six colour cards (overdue, not yet checked, due soon, pending, type not set, client count) and a prioritised action list.
- **Return Grid** — clients grouped as Monthly / QRMP / Composition; one cell per month with the filing date; financial years from 2017-18.
- **Clients** — client master with legal name, trade name, location, GSTIN status and return type read from the portal.
- **Portal Check** — reads the public Search Taxpayer page client after client; the user types only the captcha and presses Enter.
- **Settings** — alert window, tracking period, notified due-date extensions, backup/restore.

## 4. Design

```mermaid
flowchart TB
    subgraph Input
      A[Paste / Excel import of GSTINs]
      P[GST portal — Search Taxpayer<br/>user types captcha]
    end
    subgraph Processing
      R[Portal reader<br/>fills GSTIN · waits for result · reads profile,<br/>return-filing frequency and filing tables for each FY]
      E[Compliance engine<br/>due dates · extensions · status codes ·<br/>sequential-filing inference · 3-year limit]
    end
    subgraph Output
      D[Dashboard & action list]
      G[Colour-coded return grid]
      X[Excel report]
    end
    A --> S[(Local JSON data)]
    P --> R --> S --> E
    E --> D & G & X
```

### Compliance rules implemented

| Return | Filer | Due date |
|---|---|---|
| GSTR-1 | Monthly / QRMP | 11th of next month / 13th after the quarter |
| GSTR-3B | Monthly / QRMP | 20th of next month / 22nd or 24th after the quarter (by State) |
| CMP-08 | Composition | 18th after the quarter |
| GSTR-4 | Composition | 30 June after the FY (30 April up to FY 2023-24) |

Additional rules:
- **Notified extensions** are applied by return, period and filer type (e.g. N/N 01/2026-CT for March 2026 GSTR-3B).
- **Status codes:** filed, filed late, due soon, pending, past due (not yet verified), overdue (verified not filed), period not over.
- An overdue return is shown **red only when a portal check made after the due date covered that period** — otherwise it is shown as "not yet checked", avoiding false alarms.
- **Sequential filing (Sec. 37(4), 39(10); from October 2022):** the portal's search table lists only the latest 10 returns of a year, so April and May are not displayed; when a later return is filed the earlier months are marked "filed, date not shown" (✓*).
- **Time limit:** returns of tax periods from July 2025 cannot be filed after three years from the due date — flagged when approaching.

## 5. Use of AI in this project

The project was built using **AI-assisted software development**: the requirements were described in plain language to a generative-AI coding assistant (Claude, by Anthropic), which produced the code; every version was then run by me on real work, and the problems found were fed back as new prompts. The AI was used for:

- **Requirement → design → code:** turning a CA's description of the compliance problem into a working application, without a dedicated programmer.
- **Domain encoding:** translating GST law (due dates, QRMP state groups, composition returns, sequential filing, time limits) into rules, with the dates verified against published sources.
- **Debugging from field feedback:** each issue reported from actual use was diagnosed and fixed, for example:

| Issue found in use | Cause | Fix |
|---|---|---|
| Captcha needed for every client | Page reloaded between clients | Search on the same page; later a public mode where the cursor waits in the captcha box and Enter starts the search |
| Login interrupted | Login wrongly detected from a hidden "Logout" link | Stricter login detection; no time limit |
| App closed after fetching | QRMP client's monthly IFF shown as a quarter name | Fixed label; global error handler so the app never closes on an error |
| FY drop-down ignored | Grid tied to the "track from" setting | Grid and portal check follow the selected FY; years from 2017-18 |
| April/May missing | Portal shows only the latest 10 returns | Sequential-filing inference (✓*) |
| Composition dealers missing | Only GSTR-1/3B modelled | CMP-08 and GSTR-4 added with their own group |

- **Testing aids:** mock versions of the portal pages were generated to test the automation safely without loading the live portal.

The application itself is deterministic and rule-based — appropriate for statutory compliance, where every result must be explainable. AI was the means of building it quickly and correctly; see section 9 for AI features that can be added to the product itself.

## 6. Responsible use and data protection

- The captcha is **always typed by a person**; the software does not read, solve or bypass it.
- No GST portal password is requested or stored. Client data is kept **only on the firm's computer**; the Git repository excludes all data files.
- Searches are made one at a time at human pace, using the portal's own public function.
- All sample data and screenshots in this repository use dummy GSTINs.

## 7. Testing

- **Unit tests** (`tests/test_engine.py`) for GSTIN check digit, due dates for all return types, extensions, status codes, period parsing, portal-table parsing and sequential-filing inference — all passing.
- **End-to-end tests** of the portal reader against mock portal pages covering: correct and wrong captcha, invalid GSTIN, a slow (40-second) login, filing tables spread over several financial years, paginated and 10-row tables, composition taxpayer pages, a QRMP client with a monthly IFF, and repeated runs in one browser session.
- **User acceptance** on the firm's own client list, which produced the field fixes listed in section 5.

## 8. Limitations

- The portal's Search Taxpayer table shows only the latest 10 returns of a year; dates of the earliest months are inferred, not read.
- The portal page layout may change; the reader is written to find fields by their labels, but a major redesign would need an update.
- Due dates and extensions before FY 2021-22 (pre-QRMP quarterly GSTR-1, quarterly GSTR-4) are not fully built in.
- Filing status is as on the date of the portal check.

## 9. Future scope

- **Late fee and interest calculator** for pending returns, with separate rates for nil and non-nil returns.
- **Automatic reminders** to clients and staff (email / WhatsApp) for returns due within *n* days.
- **AI features inside the product:** a natural-language assistant ("which QRMP clients in Delhi have not filed October GSTR-1?"), AI-drafted reminder letters, and risk scoring of clients who often file late.
- **GSP / API integration** through an authorised GST Suvidha Provider for fully automatic status updates without a captcha.
- Shared multi-user database for the whole firm.

## 10. Conclusion

The GST Return Filing Tracker converts a repetitive, error-prone monthly exercise into a guided routine: the firm sees at a glance which client's which return is filed, when, and what is at risk — with the GST portal as the source of truth. The project shows how a practising Chartered Accountant can use generative AI to build a working, law-aware compliance tool for the profession.
