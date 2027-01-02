# Prompt file: Contract Manpower Payroll Check

Use these prompts with an AI coding assistant that can write files and run programs, such as Claude Code.

| Prompt | Use it to |
|---|---|
| A. Master prompt | Build the whole tool again from the start |
| B. Sample data | Make a linked test set with planted deviations |
| C. Test and EXE | Test the program, build the EXE and correct errors |
| D. Change request | Ask for a change later, without breaking what works |
| E. Monthly review note | Turn the saved reports into an audit note |

**How to use**

1. Open the assistant in an empty project folder. Put your firm logo and the sample papers in it.
2. Replace the words in `[square brackets]`.
3. Give prompt A, then B, then C. For a simpler start, ask for one stage at a time and test each.
4. Do not paste real names, UAN, IP numbers or bank details into a chat. Use made-up data.

The results will not be identical each time, because an AI writes the code afresh. Accept a build only when it passes the acceptance test in prompt C.

---

## A. Master prompt

```text
ROLE
Act as a senior Python developer who knows Indian payroll and internal audit of contract labour.

TASK
Build a Windows desktop program, "Contract Manpower Payroll Check", for [K M Swadia & Company, Chartered
Accountants]. It verifies payroll prepared by contractors. It does not prepare payroll.
Deliver ONE Python file with a PyQt6 screen, and one EXE made from it.

USERS
Audit staff who know payroll but not software. Keep it simple: few screens, plain words, sensible defaults.
No database, no login, no risk ratings. Files are only read. Nothing is sent to the internet.

TECHNICAL
- Python, PyQt6, openpyxl, xlrd, Pillow, pymupdf, reportlab. Install missing libraries automatically when run as .py.
- Read files in a background thread. Show errors in plain words and write details to a log file.
- Find columns by their headings, not by position. Headings can be on two rows, and names can differ between contractors.
- Read scanned PDF and pictures with OCR. Bundle the OCR language file in the EXE.
- Give each stage a command line mode without a window, for testing:
  --stage1 punches attendance out.xlsx   --stage2 wages out.xlsx out.pdf   --stage3 "files joined with |" out.xlsx out.pdf

SCREEN
- Firm logo at top left of the window and on every report. Take the colours from the logo.
- Tabs: Home, Stage 1, Stage 2, Stage 3. Home has one card for each stage with month, workers and number of deviations.
- Each stage: a left menu with the count beside each list, a files and settings page, and list pages with search and
  filters by contractor and result. Green = in order, amber = look at it, red = deviation.
- Add files by button or drag and drop. Several files can be added.

STAGE 1: BIOMETRIC AGAINST ATTENDANCE
Inputs: biometric IN/OUT report (Excel, CSV, PDF) and attendance sheet (Excel, CSV) with codes or hours for each day.
Settings: shift hours (default 12), tolerance (default 15 minutes), different shift hours by contractor.
Rules:
- Valid punch = an IN followed by an OUT within 20 hours. A night shift belongs to the date of its IN.
- OUT before 12 noon without an IN closes the previous day. IN repeated within 30 minutes: use the first IN.
  OUT within 5 minutes of IN does not end the shift. Ignore the same punch repeated within 60 seconds, and refused punches.
- Present: P, P/WO, OD. Half: HD. Not present: A, A/WO, L, WO, PH, blank. Report unknown codes.
- Match by ID. If the ID is not found, match by name only when exactly one person has that name.
Outputs: (1) daily punch match: matched, in attendance without punch, punch without attendance, only one punch;
(2) punch hours against attendance hours; (3) days with a single punch; (4) IDs not in the attendance sheet.
Each by day and by worker. Save in Excel.

STAGE 2: WAGE SHEET UNDER THE LABOUR CODES (in force from 21-11-2025)
Input: contractor-wise, worker-wise wage sheets (Excel, CSV). One file for each contractor, or one for all.
Rules:
- Wages = Basic + DA + retaining allowance. Excluded payments = overtime, allowances and employer PF.
- 50% rule: if excluded payments are more than 50% of total remuneration, add the excess back to wages.
  Employer PF depends on wages and wages on employer PF, so solve them together.
- Attendance bonus and special allowance: excluded from wages, counted in the 50% test. Let the user change each component.
- PF employee 12%, nearest rupee. Ceiling 15,000, and 25,000 from 17-09-2026 (split September 2026 as 16/30 and 14/30).
  PF basis for each contractor: actual wages (default) or limited to the ceiling.
- ESIC employee 0.75% and employer 3.25%, next higher rupee. Ceiling 21,000 on wages under the Code. A worker who
  crosses it stays covered to the end of the contribution period (April to September, October to March).
- Gross = Basic + DA + allowances + overtime. Never add a column named "Wage Rate (P/D)".
- Total deduction = PF + ESIC + professional tax + loans and advances + other deduction columns in the sheet.
- Overtime not below double rate. Deductions not above 50% of wages. Payable days = present + holiday + leave.
Outputs: dashboard, 50% rule, PF, ESIC, wage sheet arithmetic, all deviations with the reason in words, contractor
summary. Save in Excel and PDF. State the rules used in the report.

STAGE 3: PF AND ESIC PAID, WORKER BY WORKER, IN TIME
Inputs: wage sheets (offer those already added in Stage 2), PF return statement (ECR), PF payment receipt,
ESIC contribution history, ESIC challan receipt. PDF, scan, Excel or ECR text, in any order.
Rules:
- Compare the amount deducted from each worker with the employee share in the worker list.
- Due date = 15th of the next month for PF and ESIC. Let the user change it. Keep a table of official extensions.
- The payment date comes from the receipt. A challan without a receipt is not proof of payment.
- A challan may have more workers and a higher amount. This is NOT a deviation.
- Match names carefully: ignore word order, initials, spaces, titles and common spelling differences. When names are
  equal, the amount decides. Accept a part name or close spelling only if the amount or gross also agrees.
  Show doubtful names to the user to decide. Never pass them silently.
- If a list could not be read fully, say so. Do not report its workers as missing.
Results: paid in time, paid late (days), short paid, nil in challan, not in challan, check name, challan not given,
payment not proved. Save in Excel and PDF.

QUALITY
- Check every result by an independent recount that does not use the program's own code.
- Take screenshots of every page and correct cut-off text, overlaps and unclear words.
- Verify the law from official sources before coding. Tell me what you could not confirm.
- Tell me plainly what the program does not check.
```

---

## B. Sample data prompt

```text
Make one linked set of made-up sample data for [November 2026]: biometric punches, attendance sheet, wage sheet, PF and
ESIC worker lists and payment receipts. Use 2 made-up contractors and 24 made-up workers, with day and night shifts.

Link the files: punches give attendance, attendance days give paid days, wages give PF and ESIC, and these go to the challans.
Plant exactly 3 deviations in each stage:
Stage 1: present without punch; only one punch; left early but marked for a full day.
Stage 2: 50% add-back not applied for PF; ESIC deducted on gross; overtime at single rate.
Stage 3: PF paid short; PF paid late in a supplementary return; worker missing from the ESIC list.

Also add, as cases that are NOT deviations: workers of other sites in the challans, names written in another way,
and one worker whose add-back is correct.
Use clearly false ID numbers. Mark every PDF "Sample for software testing. Not a genuine document."
Count everything again from the finished files with a separate script. Give me an answer key in Excel, with one line for
each deviation and one line for each worker from punch to challan.
```

---

## C. Test and EXE prompt

```text
Test the program and build the final EXE.

1. Run all three stages on the sample set. Exactly the 9 planted deviations must be found, and nothing else.
2. Build a one-file EXE without a console window. Bundle the OCR file. Give it an icon.
3. Run the EXE on the same files and compare its Excel reports with those of the .py file, cell by cell.
4. Open the EXE, take screenshots of every page and look at them.
5. If there is an error, take a screenshot, read it, find the cause, correct it and build again. Repeat until it works.
6. Do not switch off or go around the antivirus. If it blocks something, tell me.
7. Report what was tested, what was not tested, and what is still open.
```

**Acceptance test with the supplied set `Sample test data Nov-2026`**

| Stage | Worker | Must be found |
|---|---|---|
| 1 | SURESH B. VAGHELA | 10-11-2026, in attendance, no punch |
| 1 | KIRAN S. TADVI | 18-11-2026, only IN punch |
| 1 | BHARAT F. KATARA | 25-11-2026, 6.11 hours against 12 |
| 2 | NILESH O. PANDYA | PF 1,710 deducted, 1,898 due |
| 2 | PRAVIN J. MAKWANA | ESIC 181 deducted, 102 due |
| 2 | JITENDRA W. KHARADI | Overtime 5,063 paid, 10,125 due |
| 3 | ASHOK N. RATHWA | PF 1,710 deducted, 1,410 paid |
| 3 | MUKESH I. PAGI | PF paid 23-12-2026, 8 days late |
| 3 | DEEPAK V. MISHRA | ESIC 102 deducted, not in challan |

Control totals: 24 workers, gross wages 5,56,752, PF deducted 37,682, ESIC deducted 2,458.

---

## D. Change request prompt

```text
In Contract_Manpower_Payroll_Check.py, I want this change: [describe the change and the reason].
Example: [one worker, with the figures in the file and the result I expect].

Change only what is needed. Keep the screen and the other stages as they are.
Afterwards run the sample set again. The 9 deviations of the answer key must still be found, and any new result must be explained.
Then build the EXE again and tell me what you tested.
```

A change worth asking for: *"Compare the days marked present in the attendance sheet with the payable days in the wage sheet, for each worker, and report the differences with their amount in rupees."* The present program does not do this.

---

## E. Monthly review note prompt

```text
Act as an internal auditor. From the attached Excel reports of the three stages for [month], write a review note for the
HR and finance heads. Use only the figures in the reports.

For each contractor give: what was checked, each deviation with worker, amount and reason, what the contractor must do, and by when.
Separate three groups: amounts to recover or pay, statutory defaults, and papers not received.
Say that deviations are subject to the contractor's reply. Keep it within two pages. Use simple words.
```

Remove or mask names, UAN and IP numbers before giving reports to an AI service, unless your firm has approved that service for such data.
