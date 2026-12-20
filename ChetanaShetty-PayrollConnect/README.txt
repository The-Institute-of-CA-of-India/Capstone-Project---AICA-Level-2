Project Title: Payroll Connect - Intelligent Payroll & Tax Compliance System
Participant Name: CA Chetana Shetty
Membership Number: 158416
Batch / Location: Batch No. 123, Goa
Email ID: chetanashetty87@rediffmail.com

Purpose of the project:
  Monthly payroll between an employer and its CA is usually e-mailed as plain
  Excel, re-typed at every step, and TDS is often estimated as "salary x 12".
  Payroll Connect is a pair of Windows desktop apps that moves the payroll
  between employer and CA as an encrypted file, so each figure is entered
  once. The CA app projects each employee's annual salary from actual pay,
  computes monthly TDS by CA-approved rules, flags unusual entries and returns
  the approved payroll. AI assists with reading each employer's Excel layout
  and spotting anomalies; it never calculates tax, and no data leaves the PC.

Tools used:
  Python 3.15, PySide6 (desktop screens), SQLite (local database),
  cryptography (AES-256-GCM, X25519, Ed25519, scrypt), openpyxl and xlrd
  (Excel), ReportLab (PDF payslips and reports), scikit-learn (Isolation
  Forest anomaly check), pydantic, pytest (82 automated tests), PyInstaller
  (Windows .exe). Development assistant: Claude Code (Anthropic).

Files included (folder ChetanaShetty-PayrollConnect):
  01_Payroll_Connect_Capstone_Project Report.pdf  - project report
  02_Payroll_Connect_Capstone.pptx                - presentation (19 slides)
  README.md                                       - full technical description
  README.txt                                      - this file
  Payroll_Client.py, Payroll_CA.py and folders    - complete source code
  tests\                                          - 82 automated tests
  documentation\                                  - documents 01-12 (SRS, design,
                                                    user manuals, testing report)
  docs\screenshots\                               - screenshots (synthetic data)
  sample_data\                                    - synthetic sample input files

  Windows apps (too large for this repository; download from the Release):
  <https://github.com/aicachetana/Capstone-Project---AICA-Level-2/releases/tag/PayrollConnectv1.0>
    Payroll_Client_v1.0.zip                       - Client app (run Payroll_Client.exe)
    Payroll_CA_v1.0.zip                           - CA app (run Payroll_CA.exe)

Steps to review or run the project:
  1. Download and extract the two ZIPs from the Release link above. Open the
     app folder (Payroll_Client or Payroll_CA) and double-click the
     .exe. Keep the .exe next to its "_internal" folder. No Python is needed.
     If Windows shows "Windows protected your PC": More info > Run anyway.
  2. On first start, create the administrator account. Demo login:
       Username: admin      Password: Demo@2026   (same for both apps)
  3. Client app: Settings > General > Load synthetic demo data
     (fictitious company Business Solutions Pvt Ltd, 16 employees).
  4. Client app: Monthly Salary > November > Prepare / open month; edit an
     incentive and see gross and net update.
  5. Client app: Submit Payroll to CA > Submit selected to CA...
     File password: Sunrise@2026. Save the .payroll file.
  6. CA app: Tax Configuration > Approve the year (once).
  7. CA app: Import Client Payroll > Open .payroll package... > Sunrise@2026
     > Import. TDS is computed automatically.
  8. CA app: Payroll Review & TDS and Annual Tax Computation > Finalise >
     Import Client Payroll > Export approved package...
  9. Client app: Import Approved Payroll > Reports (payslips, bank payout).
  To run from source instead: pip install -r requirements.txt, then
  python Payroll_Client.py / python Payroll_CA.py (see README.md).

Sample input file:
  Folder sample_data\
  (all names, PANs and bank numbers are fictitious):
    Business Solutions_Salary_Sheet_Nov_2026.xlsx    - employer's own salary sheet
                                            (Import from Excel > Monthly salary sheet)
    Business Solutions_Salary_Template_Dec_2026.xlsx - filled Excel template
                                            (Monthly Salary > Import filled template...)
    Business Solutions_Employee_Master.csv           - employee master
                                            (Import from Excel > Employee master only)

Expected output:
  - Client app: encrypted .payroll file for the CA.
  - CA app: monthly TDS for every employee, with each employee's annual tax
    computation (actual + current + projected months) and old vs new regime
    comparison; anomaly flags with reasons; encrypted .approvedpayroll file.
  - Client app after import: payslips (PDF), bank payout file (Excel / NEFT
    CSV) and salary sheet (Excel).
  - Tests: 80 passed, 2 skipped on a clean copy (the 2 need confidential
    workbooks that are not included). Each .exe passes its 7-step self-test.

Video link: <https://youtu.be/TSclvWX8IlM>

Note: this is a tested prototype, not a production system. The demo
credentials above protect only synthetic data and must never be used for
real client payroll.
