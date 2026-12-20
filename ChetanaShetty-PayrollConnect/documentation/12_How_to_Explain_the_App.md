# How to Explain Payroll Connect (viva / presentation notes)

A one-page story of the application, in the order you would demonstrate it. Use the synthetic demo company (Business Solutions Pvt Ltd) for every demonstration.

## 1. The problem in one sentence
Every month a client sends its salary sheet to the CA, the CA works out TDS in a separate workbook, and the figures travel back and forth by e-mail in plain Excel. Payroll Connect gives both sides one consistent, encrypted, calculated record.

## 2. Two applications, one data format
| | Client app (Payroll_Client.exe) | CA app (Payroll_CA.exe) |
|---|---|---|
| Who uses it | Employer's HR / accounts | The CA's office, for many clients |
| Main job | Enter or import the month's salary | Calculate TDS, check, finalise |
| Sends | `.payroll` file to the CA | `.approvedpayroll` file back to the client |
| Produces | Payslips, bank payout file | Tax computation, TDS summary, reports |

```mermaid
flowchart LR
  A[Client: Monthly Salary<br/>Prepare month or Excel template] --> B[Submit Payroll to CA<br/>encrypted .payroll file]
  B --> C[CA: Import Client Payroll<br/>TDS computed automatically]
  C --> D[CA: check, edit, Finalise]
  D --> E[Export approved package<br/>.approvedpayroll file]
  E --> F[Client: Import Approved Payroll]
  F --> G[Reports: payslips, bank file]
```

## 3. Simple mode and Full mode
- **Simple mode (default)** is for day-to-day use: fewer buttons, edit and delete freely, no reasons to type, no approve-lock-reopen cycle, an Excel template for data entry, and a file password instead of the key-card exchange.
- **Full mode** shows the controls a professional review needs: versions that are never overwritten, approval and locking, a reason for every change, the audit-trail screen, digital signatures.
- **Same engine underneath.** Switching mode changes the screens, not the calculation. Changes made in Simple mode are still written to the tamper-evident audit trail.
- **Why both:** a small employer wants simplicity; a CA firm needs evidence of who changed what. One setting serves both.

## 4. How TDS is calculated (what to say)
1. Salary actually paid in earlier months of the year (from history) **+** this month **+** projection of the current salary for the remaining months = estimated annual salary.
2. Annual tax is computed under the chosen regime using the **year's tax configuration, which the CA must approve** before it is used.
3. Monthly TDS = (annual tax − TDS already deducted) ÷ remaining months. It is never negative. Tax caused by an incentive can be spread or deducted in the month paid (setting).
4. For a client taken on mid-year, earlier months not received are assumed equal to the first salary received (setting).
5. The calculation is deterministic code with fixed rules. No AI model calculates tax.

Details and worked examples: `06_Payroll_Computation_Methodology.md`.

## 5. Where "intelligence" is used (and where it is not)
| Feature | Method |
|---|---|
| Column mapping when importing a client's own sheet | Synonym dictionary + text similarity; the confirmed mapping is remembered per client and per FIXED / EARNED group |
| Anomaly check | Rules plus an Isolation Forest model on the client's own history (local, no internet) |
| Review summary | Fixed templates over the computed figures |
| TDS | Ordinary deterministic code – **never** an AI model |

No payroll data is sent to any external AI service.

## 6. Security in plain words
| Concern | What the app does |
|---|---|
| Files sent by e-mail | Always encrypted (AES-256-GCM). With key cards: only the CA can open them and the sender is verified by digital signature. Without key cards: a file password agreed by phone |
| PAN and bank numbers in the database | Encrypted; masked on screen; never written into the Excel template |
| Passwords | Stored only as scrypt hashes. A remembered file password is kept encrypted, never in plain text |
| Changes | Every change is logged; the log is hash-chained so tampering is detected |
| Executables | Data files are JSON, never executable |

## 7. Five-minute demonstration script
1. **Client app › Settings › Load synthetic demo data.**
2. **Monthly Salary**: November › Prepare / open month › change an incentive in a cell (gross and net update at once).
3. **Download Excel template**, change a paid-days figure in Excel, **Import filled template** – no mapping needed.
4. **Submit Payroll to CA** with a file password.
5. **CA app › Import Client Payroll** › same password › TDS is already computed.
6. **Payroll Review & TDS**: show the annual tax and flags; open **Annual Tax Computation** for one employee (actual + projected months, regime comparison).
7. Edit one figure – TDS recalculates; **Finalise**; **Export approved package**.
8. **Client app › Import Approved Payroll › Reports › Payslips / Bank payout.**
9. Optionally switch to **Full mode** to show versions, approvals and the audit trail with *Verify integrity*.

## 8. Questions you may be asked
| Question | Short answer |
|---|---|
| Why not ×12 of the current salary? | Actual months already paid are used; only the remaining months are projected, so mid-year changes and joiners are handled correctly |
| What if rates change next year? | Rates are in a year-wise configuration file that the CA must review and approve in the app; no code change |
| Can the client change data after the CA finalises? | In Simple mode, yes – the month becomes a draft and must be sent and finalised again. In Full mode a correction becomes a new version and the approved one is kept |
| Is a file password as safe as key cards? | The encryption is equally strong, but there is no signature proving who sent the file, so the password must be agreed privately. Key cards (Full security) remove that weakness |
| Is it production-ready? | No. It is a capstone prototype; it needs verification of the tax configurations against the official text, parallel-run user testing and a security review (see `07_Testing_Report.md`) |
| What is not covered? | Automatic PF / ESI / PT / LWF computation and Form 16 are outside this version |
