# Capstone Presentation Outline (about 15 minutes)

All screenshots and demonstrations use the synthetic company "Business Solutions Pvt Ltd (DEMO)". The real workbooks are never shown.

| # | Slide | Content | Visual |
|---|---|---|---|
| 1 | Title | Payroll Connect – Intelligent Payroll & Tax Compliance System. CA Chetana Shetty, M.No. 158416, Batch No. 123, Goa. ICAI AICA Level 2 Capstone | Logo |
| 2 | The problem | Salary sheets e-mailed in Excel; TDS projected as "current month × 12"; incentives taxed ad hoc; no version control; PAN and bank details in clear text | Before/after sketch of the current process |
| 3 | Objectives | One controlled monthly cycle between client and CA; deterministic, explainable TDS; security by default; local AI only | 4 icons |
| 4 | Solution overview | Two Windows apps, encrypted `.payroll` exchange, approval and locking | Sequence diagram from doc 03 |
| 5 | Client application | Prepare month → yellow input cells → validate → submit | `client_03_Monthly_Salary.png` |
| 6 | CA application | Verify package → compute TDS → anomalies → approve & lock → return | `ca_06_Payroll_Review_and_TDS.png` |
| 7 | TDS methodology | Actual history + current + projected structure; (annual tax − TDS so far) ÷ remaining months; incentive TDS separated | Worked example table from doc 06 |
| 8 | Tax computation screen | Step-by-step computation and old vs new comparison | `ca_07_Annual_Tax_Computation.png`, `ca_07b_Tax_Computation_detail.png` |
| 9 | Statutory configuration | Year-wise JSON, fingerprint, CA approval gate; FY 2025-26 (1961 Act) and TY 2026-27 (2025 Act, s.392) | `ca_09_Tax_Configuration.png` |
| 10 | AI features (local) | Anomaly detection (rules + Isolation Forest) with explanations; column mapping with confidence; review summary; alerts. No data leaves the PC; no AI in tax computation | `ca_06b_Anomalies.png` |
| 11 | Security and controls | Encryption, signatures, roles, idle lock, hash-chained audit, versioning, encrypted backup | Table from doc 03 §4 |
| 12 | Testing | 67 automated tests, 30 scenarios mapped; reconciliation with real workbooks (aggregates only); ₹5 rounding difference explained | Doc 07 tables |
| 13 | Live demo (3 min) | Client: prepare November, add an incentive, submit. CA: import, compute, show incentive TDS, approve, export. Client: import approved, payslip | Apps |
| 14 | Limitations and next phase | Not production-ready; TY 2026-27 rates from secondary sources pending Gazette verification; Phase 2: PF/ESI/PT/LWF, Form 16, 24Q | Bullets |
| 15 | Thank you / Q&A | Contact | – |

## Demo preparation checklist
- [ ] Fresh data folders: set `PAYROLLCONNECT_HOME` to a demo folder for each app.
- [ ] Client app: Settings › Load demo data. Import the CA key card.
- [ ] CA app: approve the TY 2026-27 configuration *for the demo only*, with the remark "demo – not verified".
- [ ] Keep a pre-made `.payroll` file as a fallback.
- [ ] Close every other window. Never open the real workbooks on the projector.
