PAYROLL CONNECT - Intelligent Payroll & Tax Compliance System
=============================================================

Developer : CA Chetana Shetty, M.No. 158416, Batch No. 123, Goa
Project   : ICAI AICA Level 2 Capstone Project
Platform  : Windows 10 / 11

Two desktop applications:
  Payroll_Client.exe - used by the employer: salary entry, Excel import,
                       encrypted .payroll file to the CA, payslips, bank file
  Payroll_CA.exe     - used by the CA: opens client files, computes TDS,
                       reviews, finalises and returns the approved payroll

Status: a tested prototype, not production-ready. All data shown in the
demonstration is synthetic (fictitious company Business Solutions Pvt Ltd).


1. RUNNING THE APPS
-------------------
Option A - ready-made programs (no Python needed)
  1. Extract each ZIP (Payroll_Client.zip, Payroll_CA.zip) to a fixed folder,
     for example C:\Payroll Connect\. Do not run the app from inside the ZIP.
  2. Open the extracted folder and double-click Payroll_Client.exe or
     Payroll_CA.exe. Keep the .exe next to its "_internal" folder; copying
     the .exe on its own gives a "Failed to load Python DLL" error.
     To make a desktop icon: right-click the .exe > Send to > Desktop
     (create shortcut).
  3. Windows may show "Windows protected your PC" because the app is not
     code-signed: click More info > Run anyway.

Option B - from the source code (Python 3.11 or later)
  1. pip install -r requirements.txt
  2. python Payroll_Client.py      (Client app)
     python Payroll_CA.py          (CA app)


2. DEMO LOGIN FOR EVALUATORS
----------------------------
Neither app has a built-in password. On first start on any computer, each
app asks you to create its administrator account. Please use:

                     Client app          CA app
  Username           admin               admin
  Password           Demo@2026           Demo@2026

  File password used when the payroll file goes from the Client app to the
  CA app and back:   Sunrise@2026

These demo credentials protect only the synthetic demonstration data.
Never use them for real client payroll.


3. FIVE-MINUTE DEMONSTRATION
----------------------------
  1. Client app: Settings > General > Load synthetic demo data
     (company Business Solutions Pvt Ltd, 16 fictitious employees, April-October history).
  2. Client app: Monthly Salary > November > Prepare / open month.
     Edit an incentive: gross and net update at once.
  3. Client app: Submit Payroll to CA > select November >
     Submit selected to CA... > file password Sunrise@2026 > save the
     .payroll file.
  4. CA app: Tax Configuration > review and Approve the year (once).
  5. CA app: Import Client Payroll > Open .payroll package... >
     password Sunrise@2026 > Import. TDS is computed automatically.
  6. CA app: Payroll Review & TDS > check figures; Annual Tax Computation
     shows each employee's working and the old vs new regime comparison;
     then Finalise.
  7. CA app: Import Client Payroll > Export approved package... >
     save the .approvedpayroll file.
  8. Client app: Import Approved Payroll > open the file > Reports
     (payslips, bank payout, salary sheet).


4. WHERE DATA IS KEPT
---------------------
  %LOCALAPPDATA%\PayrollConnect\client\  and  %LOCALAPPDATA%\PayrollConnect\ca\
  Nothing is stored in the program folder, and nothing is sent over the
  internet or to any external AI service.


5. MORE INFORMATION
-------------------
  README.md                     full description, tests and build steps
  documentation\04 and 05       user manuals (Client app, CA app)
  documentation\07              testing report
