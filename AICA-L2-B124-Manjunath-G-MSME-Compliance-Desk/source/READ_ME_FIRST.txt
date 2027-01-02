MSME COMPLIANCE DESK - VERSION 5.2 (dashboard, any-format upload, templates and reminders)

EASY WAY: WINDOWS APP, NO PYTHON NEEDED (Windows 10 or 11, 64-bit)
1. Double-click MSME_Compliance_Desk_Setup.exe and press Install.
2. Open MSME Compliance Desk from the desktop. Create your login the first time.
If Windows says it protected your PC, press More info, then Run anyway. It says this because the
file has no paid publisher's certificate. Do it only if you got the file from someone you trust.
To remove the app, use Windows Settings > Apps. Your client data is not removed.

OTHER WAY: FROM THE PYTHON FILES
1. Open CMD and run once:
   py -m pip install customtkinter pandas openpyxl python-docx reportlab pdfplumber
2. Open IDLE. File > Open > app.py. Press F5.
Keep all .py files together in one folder. Only app.py is opened.
Both ways use the same login and the same client data.

HOW TO USE IT
Start with Quick_guide.pdf (2 pages). How_to_use.pdf has every screen with pictures.
In the app, press Download quick guide on the Clients page, or Help on any page.

COMING FROM AN EARLIER VERSION
Close the app and run the new setup. Log in with the same user name. Your clients are still there.

THE PRACTICE FILES
For a practice client, Add files and Add certificates open the folder that holds its files. In the
Python version they are the folders whose names begin with dummy_data.

TEST 1: CLIENT WITH BILL-WISE RECORDS
1. Clients page > Practice client > Client who keeps bill-wise records in Tally. If you already
   made Demo Components Pvt Ltd in an earlier test, press No to start with a fresh copy.
2. The Dashboard opens. Press Home. It shows 33 bills, 14,04,000.00 unpaid and 26 vendors pending.
3. Open vendors > Add certificates. Select all the PDFs in the certificates folder (Ctrl+A),
   Load, check the list, then accept. 23 vendors are updated and 3 stay pending.
4. File 21 is a scan, which the app cannot read. Open Udaya Electricals, Add evidence, choose
   file 21, set MSME status to Verified and Save.
5. Open Yash Fasteners, More options, Join another ledger, choose Yash Fasteners (Old), type a
   reason. You now have 25 vendors with 1 pending.
6. Compare with the sheet "Vendors (Stage 2)" in dummy_data\Expected_Answers.xlsx.

TEST 2: CLIENT WITHOUT BILL REFERENCES
1. Clients page > Practice client > Small client without bill references. If it
   is already there, press No to start with a fresh copy.
2. Press Home. It shows 10 bills and 1,15,000.00 unpaid. Compare with Expected_Answers.xlsx in the folder
   dummy_data_2_no_bills.
3. Payments > double-click Balaji Oils 45,000. Clear all, click the bill of 45,000, type 45000,
   Set, type a reason, Save. The bill of 20-Jan-2026 is now cleared and 60,000 of 01-Dec-2025
   is unpaid.

All names, PANs, GSTINs and certificates in the dummy data are made up.

TEST 3: TAX RESULT (do Test 1 first, including steps 4 and 5)
1. Open Tax result. Choose FY 2025-26 at the top right.
   Disallowed 7,98,000.00. Interest 57,861.13. Another 75,000.00 is possible (Orchid Chemicals,
   which is still pending).
2. Choose Tax Year 2026-27. Brought forward 7,98,000.00, disallowed 2,07,000.00, allowed
   3,25,000.00, carried forward 6,80,000.00, interest 1,33,115.66.
3. Double-click a vendor, then a bill, to see the due date, payments and interest month by month.
   Compare with the sheets "Tax FY 2025-26" and "Tax Year 2026-27" in Expected_Answers.xlsx.
4. Open Dues. The amounts due and overdue depend on today's date. Press What-if, type an amount
   and watch the figures change. Nothing is saved.
5. Tax result > Rules > Run self-test. It should show 33 of 33 passed.

TEST 4: REPORTS (do Test 1 first, including steps 4 and 5)
1. Open Reports. Choose FY 2025-26 at the top right.
2. View "Tax audit working and observations". Clause 22(i) 57,861.13, 22(ii) 17,64,000.00,
   22(iii)(a) 3,72,000.00 and 22(iii)(b) 7,98,000.00.
3. View "Trade payables ageing". MSME 12,87,000.00, Others 5,65,000.00, difference with Tally 0.00.
4. Press Reasons beside "MSME-1, October to March". 14 suppliers are listed. Select all, choose a
   reason, Save, Close. Press MCA file. The totals are 1,75,000 paid after 45 days and 11,07,000
   unpaid beyond 45 days.
5. View "Do the filings agree?". Every check says Agrees. Then choose Why they differ.
6. Press Lock year. The app says what is still needed. Fill Year details, press Save and mark as
   reviewed, and lock. Now open Bills, bill PM/1601, Tax working, Change treatment, and try to
   change it. The app refuses and names the bill.
7. Type "give me MSME-1 download" in the Ask box at the top.
8. Press Download all. 28 files are made. The clause 26 files are not made for this year, as
   nothing was brought forward.
Compare with the sheet "Reports (Stage 4)" in Expected_Answers.xlsx.

TEST 5: EXCEL, CSV AND PDF FILES, DASHBOARD AND REMINDERS
1. Clients page > Practice client > Client with only Excel, CSV and PDF files.
   Press Home. It shows 9 bills and 1,29,800.00 unpaid.
2. Vendors > Add certificates. Select the 4 PDFs in dummy_data_3_excel\certificates, Load, accept.
   Tax result for FY 2025-26 shows 1,39,000.00 disallowed and 60,000.00 more possible.
   For Tax Year 2026-27, 1,39,000.00 is allowed on payment and nothing is carried forward.
   Compare with Expected_Answers.xlsx in the folder dummy_data_3_excel.
3. Add files > choose 3_Purchase_Register_2025-26.csv in that folder again > Check columns. Look at the
   left and right sides, press Looks right, then Load. Nothing is added twice: still 9 bills.
4. Add files > Excel templates > Save all. Open the "All in one workbook" in Excel and look at its
   Example sheet. Fill a few lines, and load it in a new client of your own.
5. Open the Dashboard of Demo Components Pvt Ltd (Test 1). Click the Overdue bar, a vendor's bar and
   a month. Press Show all. Move the slider. Press Dark look.
6. Reminders > type your firm name > Write draft. Type your own e-mail address and press
   Approve and open e-mail. Your e-mail program opens with the message. Send it to yourself or close it.
   Then try WhatsApp with your own mobile number.
The amounts due and overdue depend on today's date.

WHERE YOUR DATA IS
In the folder MSMEDesk_Data inside your Windows user folder (C:\Users\your name).
It is not on the internet. It is not encrypted, so turn on Windows BitLocker.
Use "Backup and restore" on the Clients page. Backups are not encrypted either.
New stages of the app will use the same data folder.

FORGOT THE PASSWORD
Close the app and rename common.db in MSMEDesk_Data to common_old.db. Start the app and create
a new login. Your clients appear again. This also shows that the login only stops casual
access, which is why BitLocker matters.

IF SOMETHING FAILS
Send a screenshot of the message. Your Tally data is never changed by this app.
