# Apex Offline Payroll Suite (India)

## 1. Offline Installation (Air-Gapped / Local PC)
1. Install Python 3.10+ on the target Windows/macOS/Linux PC.
2. Install dependencies once (or from local `.whl` wheelhouse folder for 100% offline setup):
   ```bash
   pip install -r requirements.txt
   ```
3. Copy your master Excel files (`Sample_A_Attendance_In_Out.xlsx`, `Sample_B_Salary_Structure.xlsx`, `Sample_C_Leave_and_Statutory_Register.xlsx`, `Sample F_Employee_Salary_Slip_Master.xlsx`) into `sample_data/`.

## 2. Offline Hardware-Bound License Generation
- Run `python generate_license.py` to generate a license key tied to the client's **Company Name**, **Local PC Machine ID**, and **Expiry Date**.
- Admin users can also generate new keys inside the dashboard under **Admin Control Panel**.

## 3. Role-Based Access Control (SQLite Local Auth)
- **Admin Login:** `admin` / `Admin@123` (Full payroll execution + User/Admin creation + License Key Generator)
- **User Login:** `payroll_user` / `User@123` (Payroll processing, PDF generation, Email dispatch, Financial report export)

## 4. Three-Stage Execution Workflow
1. **Upload Sample A & Select Month -> Click `RUN COMPLETE PAYROLL`**: Computes prorated earnings, overtime, EPF (12% EE / 3.67% ER + 8.33% EPS + 1% Admin), ESIC (0.75% EE / 3.25% ER), Maharashtra Professional Tax, TDS, and 4.81% Gratuity Provision, and saves Sample D PDF payslips locally to `output_payslips/`.
2. **Click `RUN EMAIL DISPATCH`**: Automatically emails every employee's PDF payslip via local/LAN SMTP relay (or saves ready-to-send `.eml` packets in `local_mail_outbox/` when completely offline).
3. **Click `RUN FINANCIAL DATA`**: Exports the Sample E multi-sheet Excel & CSV payroll register and statutory challan summary to `output_reports/`.
