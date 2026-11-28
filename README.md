# CA Office Fee Reminder & Management System

Clients, services, GST invoices, collections, automatic fee reminders, ledgers and MIS for a
Chartered Accountant's office.

**Stack:** Python 3.10+, Flask, SQLite, plain HTML/CSS/JavaScript (no build step, no CDN).

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python run.py --demo                 # try it with fictitious data
python run.py                        # the real (empty) office database
```

Open <http://127.0.0.1:8000>.

| Mode | Database | Sign-in | Messages |
|------|----------|---------|----------|
| Demo | `data/demo.db` | `admin`, `accountant` or `staff` / `Demo@12345` | simulated only |
| Live | `data/live.db` | you create the Super Admin on first visit | sent through your gateways |

First-time setup works only from the server computer. `python run.py create-admin` does the same
from the terminal; do this **before** putting the app behind a reverse proxy.

## First steps in live mode

1. **Firm Settings**: name, address, GSTIN, bank, UPI ID, logo, invoice prefix, payment terms.
   GST can be charged only once the firm GSTIN is entered; unregistered firms set GST % to 0.
2. **Services**: set default fees (they start at zero).
3. **Staff & Users**: add accountants and staff.
4. **Clients**: add clients, with opening balances for old dues.
5. **Assign services** with each client's fee, then generate invoices (singly or from Recurring Fees).
6. Configure a gateway, test a reminder on your own number, then switch on automatic reminders.

## Reminders

Default schedule: 7 and 3 days before the due date, on the due date, 3 and 7 days after, then every
15 days. Each can be changed in Settings; the repeat interval can also differ per invoice, and
reminders can be switched off per client or invoice. They stop when the invoice is paid.

* The app must be running (it checks every 5 minutes), or schedule `python run.py send-reminders`.
* Automatic reminders are **off** until you enable them.
* If the app was off, only the latest reminder from the past 3 days is sent, never a backlog.
* A failed automatic reminder is retried up to 3 times.
* **Click-to-WhatsApp** needs no setup: it opens a filled-in chat and you press Send. History records
  it as `manual`, which means the chat was opened, not that it was delivered.

### WhatsApp Business API
You need a Meta business account, a registered number, an access token and **approved message
templates**. WhatsApp does not allow free-text business-initiated messages. For each message type,
under Reminders > Message templates, enter the approved template name, its language code, and the
placeholders in the order of `{{1}}, {{2}}...`, e.g. `Client Name, Invoice Number, Outstanding Amount`.
The in-app message text is used for preview, SMS, email and click-to-WhatsApp, so keep it matching
your approved template. Check Meta's current Graph API version in Settings.

For delivery/read receipts set the webhook to `https://your-domain/webhooks/whatsapp` with your
verify token and app secret.

### SMS
Any HTTPS gateway that accepts a JSON POST. Adjust the URL, authentication header and body to your
provider's documentation. In India, sender and template registration (DLT) is required. A provider
needing a different request format needs a change in `app/gateways.py`.

### Email
SMTP with STARTTLS or SSL. Invoice or receipt PDFs are attached.

## Roles

| Action | Super Admin | Accountant | Staff |
|--------|:-:|:-:|:-:|
| View clients and invoices | all | all | assigned only |
| Add clients | ✔ | | |
| Edit clients | ✔ | | contact details (optional) |
| Services and fee assignment, next-year generation | ✔ | | |
| Generate invoices, record payments, reports | ✔ | ✔ | |
| Send reminders | ✔ | ✔ | assigned (optional) |
| Credit notes, cancellation, reversal | ✔ | | |
| Templates, users, settings, audit log, backup | ✔ | | |

## Accounting rules

* Money is stored in paise (no floating point balances).
* Outstanding = invoice total + debit notes − credit notes/write-offs − amount applied.
* Issued invoices are never edited or deleted: cancel (only if nothing is applied) or raise a note.
* Payments are never edited or deleted: reverse with a reason and record again.
* Money not applied to an invoice is held as advance. A credit note on a paid invoice returns the
  excess to advance.
* Recurring generation copies service records and fees only, so old dues are never billed twice.
* Same state as the firm: CGST + SGST; different state (from client GSTIN): IGST. Tick or untick
  on the invoice where the place of supply differs.

## Deployment

* Install `waitress` (in requirements) and keep the app on `127.0.0.1` behind an HTTPS reverse proxy
  (Nginx, Caddy, IIS). Start with `python run.py --https`.
* Behind a proxy, the audit log shows the proxy's IP address.
* Run **one** instance. SQLite suits a single office; many concurrent users or several servers would
  call for PostgreSQL.
* Use full-disk encryption: the database itself is not encrypted. Gateway credentials are.
* Backups: automatic daily copy in `data/backups` (14 kept), plus download/restore in Settings.
  Copy backups off the machine, and store `data/secret.key` separately and safely.

## Not included

* GST e-invoicing (IRN/QR from the government portal), GSTR filing, a separate field for TDS deducted by
  clients (ask your accountant how to record it; a write-off or "Other" mode payment each affect reports).
* Expense tracking, so no profit figure: reports cover billing and collection.
* Online payment gateway / automatic bank reconciliation.
* Two-factor sign-in.
* CSV import of existing clients.

Have the invoice format, numbering and GST treatment checked for your firm before issuing real
invoices.

## Tests

```bash
python -m pytest -q
```

Gateway tests use stand-ins; real WhatsApp, SMS and email delivery must be verified with your own
accounts.
