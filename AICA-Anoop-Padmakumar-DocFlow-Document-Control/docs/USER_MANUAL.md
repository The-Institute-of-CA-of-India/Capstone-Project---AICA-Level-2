# User manual

## 1. Starting
Double-click `DocFlow.exe` (or run `streamlit run app.py`). Your browser opens on the login screen.
Use the **Demo mode** box to sign in as any sample user, or type a username and password.

## 2. Roles in the sample data

| Role | Sample user (name in the list) | What they do |
|---|---|---|
| Document controller | Document Controller 1 / 2 | Registers documents, verifies the invoice against the GRN, resolves rejected documents |
| Stores | Stores Officer | Links the GRN scan and GRN amount to the invoice |
| Division coordinator | Civil / Electrical / Mechanical / SIP / Admin Coordinator | Approves invoices above 500 and up to 1,000 OMR for their division |
| Division manager | Civil / Electrical / ... Manager | Approves invoices above 1,000 OMR; can also act on the coordinator tier |
| Accounts | Accountant 1 / 2 | Books the invoice, chooses the payment route, records payment |
| Procurement | Procurement Officer | Receives rejected documents, follows up with suppliers (sees all documents, read only) |
| Finance head | Finance Head | Super user: sees everything, edits workflows and approval limits |
| Management | General Manager | Sees everything (read only) |

## 3. Screens

| Menu | Purpose |
|---|---|
| My work | Documents waiting for you, with days waiting; notifications |
| Register document | DC only: type, supplier, amount, scan; desk checks; optional GRN scan; refuse at the desk |
| Search | Find by serial, supplier, invoice, PO, GRN, voucher; click a row to open |
| Status board | What is open, where and with whom, how long |
| Ageing | Documents waiting longer than N days, by person and by position |
| Unpaid | Everything not yet paid |
| History | Documents you have handled |
| Workflows | Approval route and amount limits; preview matrix; save as a new version |
| Audit trail | Integrity check of the audit log and the latest entries |

## 4. A document's life

1. **Register** (Document control): upload the scan, key the details, tick the desk checks. A serial number such as `DOC-2026-000012` is issued and a QR label can be printed.
2. **Stores**: attach the GRN scan, key GRN number and amount. Skipped when DC already holds the GRN.
3. **Document control verify**: tick the checks. If invoice and GRN amounts differ you must return the document or record why the difference is accepted.
4. **Approval by amount**: up to 500 OMR no division approval; above 500 up to 1,000 Division coordinator; above 1,000 Division manager. Limits are set in **Workflows**.
5. **Accounts**: tick, choose *pending PDC*, *pending payment* or *already paid*.
6. **Payment**: when paid, key the Cheque No / Bank Trf Reference and date; the document completes.

The coloured chips under the title show the route: green done, blue now, red rejected, struck-through not needed for this amount.

## 5. Return and reject
- **Return** sends the document back to an earlier person (for example Stores) with a mandatory reason.
- **Reject** needs a category, a reason and a destination (Procurement, Accounts, Division, Document control). The holder then *resubmits*, *closes* or *reassigns* it.

## 6. Changing approval limits
Finance Head, **Workflows**, enter *above* and *up to* figures per step (blank = every amount), check the matrix,
**Save as a new version**. New documents use the new version; documents already in flight keep theirs.
A blank invoice amount takes the strictest route.

## 7. Good to know
- You see only the documents your role allows. A "not in your queue" message is the control working.
- The same person cannot both prepare and approve a document (maker-checker).
- Nothing is deleted: corrections and rejections are recorded in the audit trail.
