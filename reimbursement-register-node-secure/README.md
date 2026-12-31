# Reimbursement Register

A standalone staff expenditure reimbursement web application built with Node.js, vanilla JavaScript and a persistent JSON backend. It supports employee, approver and administrator roles, bill uploads, reimbursement calculations, approval workflow, reports and live updates using Server-Sent Events.

## Run locally

Requirements: Node.js 20 or newer.

```bash
npm start
```

Open `http://localhost:3000` in a browser.

The first run creates `data/db.json` and `data/uploads/`. These contain application data and uploaded bills and should be protected in production.

## First-time setup and logins

There are no pre-created usernames or passwords.

1. Start the application and open it in your browser.
2. Click **First-time setup: Create administrator**.
3. Create your own administrator email and password.
4. Sign in as the administrator.
5. Open **Employees**.
6. Use **Create login** to create an administrator, approver or employee login.
7. Use **Add employee** when you want to create a new employee record and an employee login together.

Administrator accounts have full rights. Approver department and grade scope can be configured when creating an approver login.

## Included functionality

- Email/password login with employee, approver and administrator roles
- Employee and dependant master data
- Telephone, medical, laptop, mobile, education, travel and LTC claim types
- Editable Grade A and Grade B sample limits
- April–March financial-year calculations
- Per-month, per-trip, repeat-year and LTC-block periods
- Eligible amount and excess amount calculation
- Duplicate bill-number, future-date and invalid-amount validation
- PDF/JPG/PNG uploads up to 10 MB per file
- Private-by-route document access checks
- Pending, approved and rejected claims
- Rejection reasons and audit history
- Department/grade approver assignment model
- Balances and progress indicators
- Annual statements and CSV export
- Real-time dashboard refresh through Server-Sent Events
- Automated calculation tests and API smoke checks

## Production hardening

For production deployment, place the app behind HTTPS, use a managed database and object storage, replace the demo credentials, add password reset and email verification, move session storage to a durable store, and configure regular backups. The included JSON store is suitable for a prototype or a small single-server deployment, not a multi-instance production deployment.
