# OmniBooks – video script (presenter on camera + screen recording)

**Length:** about 7 minutes (a 3-minute cut is at the end). **Format:** you on camera for the opening and closing, screen recording of the demo company in between with your voice over it.

## Before recording

- Start **OmniBooks DEMO company** (Start menu, or `OmniBooks DEMO.bat`) and log in once as `admin / welcome123`, then log out so the recording starts at the login screen.
- Open the demo in a clean, maximised window; switch the app to light mode; close other windows and notifications.
- Have `data_demo\sample_pos_export.csv` on the Desktop for the import step.
- Keep the Licence screen already activated with the presentation key (it is), so the top-right pill reads *Licensed*.
- Record screen at 1080p; speak slowly; pause two seconds after each click so the viewer can read the screen.
- Words in *[square brackets]* are stage directions, not spoken.

---

## 0:00 – 0:40 · Opening *(you on camera)*

"Hello, I am CA Noor, a Chartered Accountant practising in Muscat. This is my capstone project for the ICAI AI for Chartered Accountants programme, Level 2. It is called **OmniBooks**: a complete set of books for a small business in Oman that lives on the owner's own laptop.

Every sale and every purchase posts to a proper double-entry ledger. From that ledger the software builds the Oman VAT return, the profit and loss, the balance sheet and the cash flow, with every figure traceable to the document behind it. It needs no internet, keeps the data on the customer's computer, and after a thirty-day free trial it is sold as a subscription priced per user.

I built it entirely with Claude, from plain-language prompts, without writing code by hand. Let me show you."

## 0:40 – 1:10 · The problem *(you on camera, or a slide)*

"Most small businesses in Oman keep their books like this: the till total goes into a notebook or a WhatsApp message, bills pile up in a drawer, nobody knows the profit, and at the end of the quarter the external accountant gets a bag of paper, rebuilds everything in Excel and files a VAT return that nobody can trace. OmniBooks replaces that with data entered once, at source, and a VAT return that reconciles to the ledger."

## 1:10 – 1:40 · Login and dashboard *(screen)*

*[Login screen visible. Type admin / welcome123.]*
"This is the demo company, a fictional restaurant. Log in as the administrator."

*[Dashboard loads.]*
"The dashboard shows the owner what matters every day: sales today, revenue and profit this month, cash and bank, what customers owe and what we owe suppliers, the VAT payable so far in the current quarter, and a compliance health score built from twelve live exception checks. The fourteen-day sales chart and the top items come straight from the POS import."

## 1:40 – 2:30 · Import POS sales *(screen)*

*[Click Import POS sales. Choose sample_pos_export.csv. Click Check file.]*
"Every morning the cashier imports the file exported by the POS. Nothing is saved yet: the program checks it first. It counts the receipts, confirms the same file or the same receipt number was never imported before, flags any gap in the receipt sequence, and splits every VAT-inclusive total into net and VAT at five over a hundred and five.

*[Point at the preview totals.]* Totals by payment method, warnings, and only then do we click Confirm. *[Do not confirm; the demo already has these receipts. Say:]* In the demo these receipts are already posted, so I will leave it here."

## 2:30 – 3:20 · A supplier invoice and the approval *(screen)*

*[New supplier invoice. Pick Lulu Spices & Grocery, type an invoice number and today's date, one line: 5040 Spices & grocery, net 85.000, VAT code SR.]*
"A supplier bill: supplier, invoice number, one line per expense account. VAT left blank calculates five percent. The photo of the bill is attached here. Input VAT is claimed only because this supplier has a VATIN on file; without one, the VAT becomes a cost and an exception is raised.

*[Save & post. Then open Approvals.]* Larger entries by a data-entry user wait here for a manager. Maker and checker are separate; nobody can approve their own entry."

## 3:20 – 4:20 · The VAT return *(screen)*

*[VAT returns. Open the current quarter.]*
"This is the part an accountant cares about. The return working is laid out in the seven sections of the Oman Tax Authority form. The green bar says the working agrees with the ledger accounts for output and input VAT. *[Click a figure in section 1.]* Click any figure and you see every transaction behind it, with the document, the party and the VATIN.

After the return is submitted on the OTA portal you enter the acknowledgement number and lock the period. Nothing can be posted into a locked period; corrections go into the current period as adjustments. The VAT audit file exports one row per VAT-relevant line for any query."

## 4:20 – 5:00 · Controls and reports *(screen)*

*[Exceptions.]* "Twelve rules run live on all the data: duplicates, VAT not five percent of net, input VAT without a tax invoice, numbering gaps, days without sales, cash variances, VAT before registration, bank lines unmatched, and a return that does not tie. Each one is fixed or reviewed with an explanation."

*[Audit log, click Verify whole chain.]* "Every change is logged with before and after values, and each entry carries a hash of the previous one, so tampering is detectable. Nothing is ever deleted; documents are voided with a reason and reversed."

*[All reports → Profit & Loss, then Balance sheet; click PDF on one.]* "P&L with a comparison period, balance sheet, cash flow, trial balance, ledgers and ageing, all to Excel or PDF with the company's logo. *[Dashboard → Accountant pack.]* And one click gives the external accountant or auditor every statement in a single zip."

## 5:00 – 5:40 · Roles and setup *(screen)*

*[Admin → Roles & permissions, open Cashier.]* "Five built-in roles. The cashier sees sales, purchases and cash counts, and nothing else; the manager approves and pays; the accountant files VAT; the administrator manages users, settings, licence and backup. Any custom role is a matter of ticking modules."

*[Company setup.]* "Setting up a new business takes three minutes: company details, the kind of business, which loads a ready chart of accounts, and the VAT details. Presets exist for restaurants, retail, trading, services, contracting and general business."

## 5:40 – 6:20 · Licence and support *(screen)*

*[Licence screen.]* "Commercially: thirty days free, then a subscription per authorised user. The customer sends this Installation ID, I issue a key signed with a private key that the software does not contain, they paste it, and it works offline. *[Admin → Support access.]* There is no hidden master password. If a customer needs help, their administrator generates a one-time code, I sign a token valid for a few hours, and every action I take is recorded in the audit log under 'support'."

## 6:20 – 7:00 · How it was built, and close *(you on camera)*

"How was this built? With six structured prompts to Claude: role, outcome, constraints and the proof I wanted. The first prompt, on day three of the course, was a real restaurant client's brief. Then: make it universal and sellable; add roles, a modern interface and a licensing model. When I proposed pre-printing a hundred licence keys per plan and a developer master login, Claude argued against both and proposed signed keys and one-time support tokens, which is what you saw. Thirty-four automated tests run on every build.

OmniBooks is on GitHub with the installer, the source code, the manual and an evaluation key, so you can try it yourself. Thank you for watching."

*[End card: OmniBooks · CA Noor · noor36399@gmail.com · GitHub link.]*

---

## 3-minute cut

Use 0:00–0:40 (opening), 1:10–1:40 (dashboard), 3:20–4:20 (VAT return), the exceptions half of 4:20–5:00, and 6:20–7:00 (close).

## Captions to overlay (optional)

- "Double-entry ledger · every figure traceable"
- "VAT = gross × 5/105 per receipt · duplicates and gaps caught before posting"
- "Return ties to the ledger · file & lock"
- "12 exception rules · hash-chained audit log · no deletions"
- "5 roles + custom roles · 3-minute setup · 6 business presets"
- "30-day trial · per-user licence · offline signed keys · no master password"
- "Built with Claude · 34 automated tests"
