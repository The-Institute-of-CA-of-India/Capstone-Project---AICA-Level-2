[README.md](https://github.com/user-attachments/files/36200355/README.md)
# ITC Guard – AI-assisted GST input tax credit reconciliation

**AICA Level 2 – Individual Capstone Project**
**Submitted by:** CA Sri Nayana · Membership no. 250085 · AICA Level 2 Batch 116, [Centre]

**Video presentation:** (https://drive.google.com/file/d/1WCrWnZeY3HuxIZ5c5dfxxEtqhZkEkskE/view?usp=sharing)

---

## What it does

ITC Guard reconciles a monthly GST input tax credit claim end to end:

**Purchase register (books) → IMS → GSTR-2B → ITC eligibility → GSTR-3B Table 4**

- **IMS Reco:** books vs IMS, suggested IMS actions with reasons, and a check that GSTR-2B reflects every action.
- **GSTR 2B Reco:** claims ITC only where the document is in books and in GSTR-2B (lower of the two). Reverse charge is claimed as per books. Eligibility (Sec 17(5), Rules 42/43, receipt) and Rules 37 / 37A reversals and reclaims are applied.
- **GSTR-3B:** builds Table 4 as per CBIC Circular 170/02/2022, with a bridge from books and a line-by-line tie-out.
- **Follow-up:** drafts vendor emails and carries open items to next month; keeps an audit trail.

The AI suggests; the Chartered Accountant decides every uncertain item. The tool runs offline, never logs in to the GST portal and never sends email.

## Files

| File | Contents |
|---|---|
| `ITC_Guard_AICA_Capstone_Submission.zip` | Complete submission: Project Summary Document (Word and PDF), 13 prompt files, example files (October and November 2026 dummy data, app outputs, screenshots), executable files (single-file HTML app and Python app), supporting documents (Excel templates, test log, test results, user guide) |
| `ITC_Guard_Project_Summary.pdf` | Project Summary Document (also inside the ZIP) |

## How to run

1. Download and unzip `ITC_Guard_AICA_Capstone_Submission.zip`.
2. **Quickest:** open `04_Executables/ITC_Guard.html` in Chrome or Edge, click **Try a sample month**, and choose **November 2026**.
3. **Python desktop app:** open `04_Executables/ITC_Guard_Python_App` and double-click `run_itc_guard.bat` (Python 3.11+ needed; packages install on the first run).

## Results on dummy data (GSTR-3B Table 4(C), net ITC)

| Month | IGST | CGST | SGST |
|---|---:|---:|---:|
| October 2026 | 81,000 | 19,080 | 19,080 |
| November 2026 | 32,400 | 48,000 | 48,000 |

- Both months equal an independent calculation, and the bridge from books has nil difference.
- End-to-end test: 57 of 57 checks passed. Automated tests: 17 of 17 passed.

## Technology

Python, NiceGUI, SQLite, openpyxl, XlsxWriter, AG Grid, Apache ECharts; a single-file HTML / JavaScript version; tested with pytest and Playwright. Built with Claude (Anthropic) as the AI assistant.

All data in this project is dummy data.
