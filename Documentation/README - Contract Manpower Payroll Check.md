# Contract Manpower Payroll Check

**K M Swadia & Company, Chartered Accountants**

A Windows program that checks the monthly payroll of contract workers, from the biometric punch to the PF and ESIC challan.

| Item | Detail |
|---|---|
| Program | `Contract Manpower Payroll Check.exe` |
| Source code | `Contract_Manpower_Payroll_Check.py` (one file, Python and PyQt6) |
| Tested on | Windows 11 |
| Installation | None for the EXE. Double-click to open |
| Internet | Not needed for the EXE, also not for scanned papers |
| Reports | Excel for every stage, PDF for Stages 2 and 3 |

## 1. What it checks

```text
Biometric punches ──► Attendance sheet ──► Wage sheet ──► PF and ESIC challans
          └──── Stage 1 ────┘                └─ Stage 2 ─┘
                                             └────────── Stage 3 ──────────┘
```

| Stage | Question it answers | Files needed |
|---|---|---|
| 1. Biometric and attendance | Did the worker punch on each day marked present, and for how many hours? | Biometric report, attendance sheet |
| 2. Wages under Labour Codes | Are the 50% add-back, PF, ESIC, overtime and totals correct? | Wage sheet of each contractor |
| 3. PF and ESIC payment | Was the amount deducted from each worker paid to the department by the due date? | Wage sheet, PF and ESIC worker lists, payment receipts |

Each stage can be used alone.

> **Not checked:** the program does not compare days in the attendance sheet with days paid in the wage sheet. Compare these by hand. See section 8.

## 2. Quick start

1. Double-click `Contract Manpower Payroll Check.exe`. The Home page opens.
2. Open a stage from its tab or its card.
3. Add the files with **Choose files**, or drag them onto the window.
4. Look at the settings. The defaults suit most cases, except the shift hours in Stage 1.
5. Press **Compare** (Stage 1) or **Check** (Stages 2 and 3).
6. Open the lists on the left. The number beside each list is the number of entries to look at.
7. Press **Save Excel report** or **Save PDF report**.

To practise, use the folder `Sample test data Nov-2026`. Its `Answer key.xlsx` lists the 9 deviations that the program must find.

## 3. Files it can read

| Paper | Format | What must be in it |
|---|---|---|
| Biometric report | Excel, CSV, PDF with text | User ID, punch time, IN or OUT. Take the report up to one day after month end if there are night shifts |
| Attendance sheet | Excel, CSV | Name, ID No. and one column for each day, with codes (P, A, WO and so on) or hours |
| Wage sheet | Excel, CSV | Name, Basic (or Basic + DA) and Gross in one heading row. Also rates, days, overtime, PF, ESIC and deductions where available |
| PF worker list | PDF, scan, Excel, CSV, ECR text | Return statement (ECR) with UAN, name and employee share |
| PF receipt | PDF, scan | Payment confirmation receipt with TRRN and payment date |
| ESIC worker list | PDF, scan, Excel, CSV | Contribution history with IP number, name, wages and contribution |
| ESIC receipt | PDF, scan | Challan receipt with the submitted date and amount |

Your files are only read. They are never changed or sent anywhere. The program has no database: files and settings are forgotten when it is closed, so save the reports first.

## 4. Stage 1: Biometric and attendance

**Settings:** shift hours for a full day (default 12), tolerance (default 15 minutes), and different shift hours by contractor.

**How punches are read**

- A valid punch is an IN followed by an OUT within 20 hours.
- A night shift belongs to the date of its IN punch.
- An OUT before 12 noon without an IN closes the previous day's shift.
- If the IN is repeated within 30 minutes, the first IN is used.
- An OUT within 5 minutes of the IN does not end the shift.
- Punches refused by the device are left out.

**How attendance is read**

- Present: P, P/WO and OD. Half shift: HD. Not present: A, A/WO, L, WO and blank.
- If the sheet has codes only, attendance hours are shift hours for each present day. If it has hours, those hours are used.

| Result | Meaning |
|---|---|
| Matched | Present in attendance, with a valid IN and OUT |
| In attendance, no punch | Marked present, but no punch on that day |
| Punch, not in attendance | Worked as per punch, but not marked present |
| In attendance, only one punch | Hours cannot be proved |
| Short hours / Excess hours | Punch hours differ from attendance hours by more than the tolerance |

## 5. Stage 2: Wages under the Labour Codes

**Settings:** employer PF in the 50% test (default: counted), tolerance (default Rs 1), days for the ESIC ceiling test (default 26), treatment of each allowance, PF basis and contractor names.

**Rules applied**

| Rule | Treatment |
|---|---|
| Wages | Basic + DA + retaining allowance |
| 50% rule | If excluded payments are more than 50% of total remuneration, the amount above 50% is added back to wages |
| Counted in the 50% test | Overtime, allowances and employer PF |
| PF, employee | 12% of wages under the Code, nearest rupee. Ceiling Rs 15,000, and Rs 25,000 from 17-09-2026 |
| ESIC | Employee 0.75%, employer 3.25%, next higher rupee. Ceiling Rs 21,000 a month |
| Gross | Basic, DA, allowances and overtime. A wage rate (P/D) column is not added |
| Total deduction | PF, ESIC, professional tax, loans and advances, and other deduction columns in the sheet |
| Overtime | Not less than twice the normal rate |
| Deductions | Not more than 50% of wages |

Attendance bonus and special allowance are treated as excluded from wages but counted in the 50% test. The law is not fully settled on these two. Change them under **Components** if your view is different.

| Result | Meaning |
|---|---|
| Add back | Excluded payments are above 50% |
| PF or ESIC short | Less was deducted than is due |
| PF or ESIC excess | More was deducted than is due |
| Overtime below double rate | Overtime paid is less than twice the normal rate |
| Gross, deductions or net differ | The total in the sheet is not the sum of its parts |

## 6. Stage 3: PF and ESIC payment

**Settings:** wage month, due dates, tolerance (default Rs 1), and which challan belongs to which contractor.

1. Press **Use stage 2 files** to take the wage sheets already added, or choose them again.
2. Add all PF and ESIC papers together. The program finds out what each paper is.

**Rules applied**

- The due date is the 15th of the next month. Extensions for Dec-2025 and Sep-2026 (PF) are built in. Change the date if the department extends it again.
- The payment date comes from the receipt. A challan without a receipt is not proof of payment.
- A challan with more workers or a higher amount is accepted, because it can cover other sites.
- Names are matched in any word order, with initials, spaces and common spelling differences ignored. If two workers have the same name, the amount decides.
- A part name or a close spelling is accepted only if the amount or gross wage agrees. Doubtful names are shown to you.

| Result | Meaning |
|---|---|
| Paid in time | In the worker list, and paid on or before the due date |
| Paid late | Paid after the due date. The days late are shown |
| Short paid | Less than the amount deducted |
| Not in challan | The name is not in the worker list |
| Nil in challan | The name is there, with no contribution |
| Check name | A likely name was found, but it needs your decision |
| Challan not given / Payment not proved | The papers or the receipt were not added |

## 7. Reports

| Report | Contents |
|---|---|
| Stage 1 Excel | Summary, punch match, working hours and single punches, by day and by worker |
| Stage 2 Excel and PDF | Summary, contractor summary, deviations, 50% rule, PF, ESIC, wage sheet check |
| Stage 3 Excel and PDF | Summary, contractor summary, deviations, PF, ESIC, name matching, challans, other names in challans |

Each report has the firm logo. The Summary sheet states the rules used.

## 8. Limits

- **Attendance days and paid days are not compared.** If a contractor pays for more days than the attendance sheet shows, no stage reports it.
- Minimum wage rates, professional tax slabs, labour welfare fund, bonus, gratuity and licences are not checked.
- Contractor invoices and bank payments are not checked.
- All PF members are taken as pension (EPS) members.
- Scans are read by text recognition. Check their figures against the paper.
- The result is as reliable as the files given. A deviation is a question for the contractor, not a finding by itself.

## 9. If something goes wrong

| Problem | What to do |
|---|---|
| Windows or the antivirus shows a warning | The EXE has no digital signature. Ask your IT team to approve it. Do not switch off the antivirus |
| "Not a wage sheet" | Check that Name, Basic and Gross are in one heading row |
| Gross has no values | Open the file in Excel, save it and add it again |
| Many "Short hours" | Check the shift hours. The default is 12 |
| Only IN on the last day of the month | Take the biometric report up to one day after month end |
| Challan joined to the wrong contractor | Stage 3, Files and settings, Challans: **By contractor** |
| Worker shown under "Check name" | Open **Name matching**, double-click the worker and choose the name |
| Any other error | See the file `Contract_Manpower_errors.log` in the Windows temporary folder (`%TEMP%`) |

## 10. For the technical team

Run from source. Missing libraries are installed automatically.

```powershell
python Contract_Manpower_Payroll_Check.py
```

Check without opening the window. Join several files with `|`.

```powershell
python Contract_Manpower_Payroll_Check.py --stage1 "punches.xlsx" "attendance.xlsx" "out.xlsx"
```

```powershell
python Contract_Manpower_Payroll_Check.py --stage2 "wages.xlsx" "out.xlsx" "out.pdf"
```

```powershell
python Contract_Manpower_Payroll_Check.py --stage3 "wages.xlsx|pf list.pdf|pf receipt.pdf" "out.xlsx" "out.pdf"
```

Build the EXE. The folder `tessdata` must be beside the source file.

```powershell
python -m PyInstaller --onefile --windowed --name "Contract Manpower Payroll Check" --add-data "tessdata;tessdata" Contract_Manpower_Payroll_Check.py
```

Libraries: PyQt6, openpyxl, xlrd, Pillow, pymupdf and reportlab. After any change, run the sample data again: exactly the 9 deviations of the answer key must be found.

---

*Rules as verified in December 2026 and January 2027. Labour Code rules, ceilings and due dates change. Confirm the current position before relying on a result.*
