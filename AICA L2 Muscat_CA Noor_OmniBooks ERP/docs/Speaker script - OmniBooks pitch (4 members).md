# OmniBooks pitch – speaker script for the four members

**Deck:** `OmniBooks-Interactive-Pitch-Deck.html` — ICAI Muscat (Oman) Chapter, AI for Chartered Accountants Level 2 theme (open in Edge or Chrome, press **F** for full screen, **N** shows these notes slide by slide, → / ← to move).
**Total time:** about 16 minutes (parts of 3–6 min) plus questions. Membership numbers appear under each name on the title and closing slides. Each part has a *hand-over line* so the next speaker starts smoothly.
**Before you start:** start *OmniBooks DEMO company* on the laptop (Start menu, or `OmniBooks DEMO.bat` from the portable zip) and log in once as `admin / welcome123`, so the **Live app (demo)** button in part 2 shows real screens. The presentation licence is already activated in the demo.

---

## Part 1 · Background — CA Anoop Gupta (3 min)

**Slide: Title (30 s)**
"Good morning. We are team Antigravity. Our second product is **OmniBooks** – a complete set of books for a small business in Oman that lives on the owner's own laptop. Every sale and purchase posts to a double-entry ledger, the VAT return is ready at the end of the quarter with every figure traceable, and a P&L, balance sheet and cash flow are available any day. It started as a bookkeeping tool for one restaurant client; today any small business can install it, try it free for thirty days and subscribe per user. Four of us will take you through it: I cover the background, Mukesh how we built it with Claude and the live walkthrough, Ranjith the features, and Noor the commercial pitch. Everything runs on this laptop; nothing is in the cloud."

**Slide: Part 1 divider (10 s)**
"Part one: where this comes from."

**Slide: A month and a quarter in a small business (90 s)** — *press ▶ Play the manual way, let it run, then ▶ Play with OmniBooks*
"This is how most small businesses work today. Every evening the till total goes into a notebook or a WhatsApp message. Bills pile up in a drawer. At month-end nobody knows the profit. At the end of the quarter the accountant receives a bag of paper and Excel files, rebuilds the books from scratch, asks a hundred questions, and the VAT return goes in at the last minute with figures nobody can trace. *(switch to OmniBooks)* The same timeline with OmniBooks: the POS file is imported each morning, bills are entered with a photo, the dashboard shows profit and VAT due every day, and the quarter closes with a return that reconciles to the ledger – filed and locked."

**Slide: Where OmniBooks came from (60 s)**
"On day three of this course Noor built Adaab Books for a real client – a Muscat restaurant that had just registered for VAT and whose receipts showed no VAT at all. It worked, and it was tied to that one business: its name, its logo, its chart of accounts. The brief for this project said: copy it, make it universal, make it sellable – thirty-day trial, then a subscription priced per user. Around the accounting core we added a setup wizard with business-type presets, roles and permissions, signed licence keys, a support model without a master password, a modern interface, a balance sheet and cash flow, and an installer. All of it with Claude, from plain-language prompts."

**Slide: Who it is for (45 s)**
"Who buys it: restaurants, cafes and shops with a POS and a few staff; trading, services, clinics, salons and small contractors with up to fifteen users; and accounting firms that keep books for many such clients – one installation per client, a viewer login for the auditor, an accountant pack in one click. The common thread: VAT-registered, a laptop at the counter, no appetite for dollar cloud subscriptions, and an accountant who wants clean books instead of a bag of paper."

**Hand-over:** "How did we build it in two days? Mukesh."

---

## Part 2 · Prompts & walkthrough — CA Mukesh Jafrani (5–6 min)

**Slide: Part 2 divider (10 s)**
"Part two: how we built it, and what it looks like."

**Slide: How we built it with Claude – the prompts (90 s)** — *click prompts 1, 2 and 4 while speaking*
"Six prompts built this product, and we wrote no code. Each follows the pattern this course taught: role, outcome, constraints, proof. Prompt zero, on day three, was the restaurant brief with the client's VAT certificate and a sample receipt. Prompt one asked for a copy made universal and sellable, with a trial and a per-user subscription. Prompt two was the big one: roles and permissions, a modern interface, features comparable to commercial ERPs – and two questions where Claude pushed back. We proposed pre-printing a hundred licence keys per plan; Claude argued a pre-printed key is only a password and proposed keys signed with a private key, bound to the customer's installation. We asked for a developer super-admin login; Claude refused a hidden master password and proposed one-time support tokens that the customer's administrator must authorise. We accepted both. Then packaging, and this deck. Every prompt came back as working software with tests."

**Slide: Walkthrough – using OmniBooks end to end (120 s)** — *press ▶ Play the walkthrough; it advances every 7 seconds through 12 real screens; speak over it, pause with the same button or step with ‹ ›*
"Let the product show itself. One: login – the customer's own name and logo once setup is done. Two: the setup wizard – company, business type, VAT details, in three minutes. Three: the dashboard – sales today, profit this month, cash and bank, receivables and payables, VAT due so far, a compliance score. Four: import the POS file – watch the console: receipts counted, duplicates none, one gap flagged, VAT back-calculated per receipt – nothing posts until Confirm. Five: a supplier invoice with lines and a photo. Six: gap-free tax invoices for credit customers. Seven: the VAT return working with the green tie-out. Eight: the P&L with comparison. Nine: exceptions – twelve rules. Ten: roles and permissions. Eleven: the licence screen with the Installation ID. Twelve: backup and restore."
*(If the demo is running on the laptop, click **Live app (demo)** at the end and show the real dashboard for twenty seconds.)*

**Slide: Key features at a glance (45 s)** — *the nine cards appear one by one*
"In one view, what you have just seen: a double-entry ledger behind every screen; the Oman VAT return working with drill-down, tie-out and file-and-lock; POS import with VAT back-calculation and gap detection; purchases with input-VAT rules and maker-checker approvals; financial statements and an accountant pack; roles and permissions with custom roles; a tamper-evident audit log and a compliance score; thirty-day trial and per-user keys that work offline; local by design with automatic backups and an office-network mode."

**Slide: Simulation – from receipts to the VAT return (75 s)** — *press ▶ Play*
"What happens inside. Left: six days of POS sales as the till reports them, VAT-inclusive, and five supplier bills. Watch each one post to the ledger in the middle: the till total is split into net and VAT at five over a hundred and five; a bill from a registered supplier posts its input VAT to the recoverable account; the cleaning supplier has no VATIN, so its VAT becomes a cost and exception E03 is raised; rent is out of scope. On the right the return fills itself: taxable sales and output VAT, recoverable input VAT, the net payable. The last line is the one an auditor cares about: the return agrees with the ledger – and the period can be filed and locked."

**Hand-over:** "Ranjith will take you through the features that make this sellable."

---

## Part 3 · Features — CA Ranjith (4 min)

**Slide: Part 3 divider (10 s)**
"Part three: features – and the four things every buyer asks about first."

**Slide: Feature map (60 s)** — *click three or four tiles*
"Ten capabilities, each with its real screen: sales and POS import, purchases and petty cash, tax invoices and customers, VAT returns, financial statements, controls and audit, roles and users, company setup and masters, licence and support, backup and the demo company."

**Slide: Roles and permissions (60 s)** — *click Cashier, then Manager, Accountant, Administrator*
"First question: my cashier must not see my profit. Five built-in roles. Click Cashier: sales, purchases and cash counts – nothing else, and the menu on the right shrinks to match. Manager adds approvals, payments, credit notes and reports. Accountant adds everything financial including VAT filing, the audit log and masters. Administrator adds users, settings, licence and backup. Viewer is read-only for the auditor. Any custom role can be built by ticking modules."

**Slide: One product, six kinds of business (60 s)** — *click the tabs*
"Second question: does it fit my business? The setup wizard asks what kind of business you are and loads the chart of accounts and sales channels. A restaurant gets food and beverage sales, meat, rice, dairy, gas. A shop gets purchases for resale and stock adjustments. A trader gets export sales, freight and customs. Services get service fees and subcontractors. Contractors get contract revenue, materials and equipment hire. The forty-four core accounts are always there, so VAT and statements work the same in every preset."

**Slide: Licensing, support access and control (75 s)** — *press ▶ Play the licence flow, then toggle the support switch*
"Third question: how does the licence work? Thirty days free from first run, recorded in three places so deleting the database does not reset it. The customer sends the Installation ID and the number of users; we issue a key signed with a private key the program does not contain; they paste it; it works offline; renewal is a new key. Fourth question, from IT: there is no master password. For support the administrator generates a one-time code, we sign a token valid for a few hours, the session is marked as support and audited, and the customer can revoke it. Toggle the switch."

**Slide: Delivered with the product (40 s)**
"A product is more than an exe. The customer receives the installer, a portable copy for a USB stick, a nineteen-page user manual with real screenshots, and a one-page quick start. Behind the counter: the vendor key tool and register, the credentials and activation sheet, the private signing key, thirty-four automated tests, and a demo company that rebuilds itself so it always shows the last ten weeks."

**Hand-over:** "What does it cost and what does it save? Noor."

---

## Part 4 · The pitch — CA Noor (3–4 min)

**Slide: Part 4 divider (10 s)**
"Part four: the money."

**Slide: Return on investment (75 s)** — *move the sliders to the audience's numbers*
"A typical small business: eight hours a week on books and VAT between the owner, a cashier and a part-time bookkeeper, at a blended six rials an hour, plus a hundred rials a quarter to an external accountant to rebuild the VAT return. OmniBooks removes about sixty percent of the hours – the data is entered once, at source – and the quarterly rebuild. Against three users at four rials each per month. Payback in weeks. The price per user is a slider too: give me your numbers."

**Slide: Plans and prices (60 s)** — *click the plans, change the price per user*
"One price per authorised user per month, billed yearly, every feature in every plan, thirty days free with no card. Starter for the owner alone; Business up to five users with ten percent off; Professional up to fifteen with twenty percent off; Enterprise on quotation. Four rials is our opening proposal – it is one line in the product. Compare with cloud accounting at fifteen to sixty dollars a month per organisation with data abroad, or one accountant-month in Oman at eight hundred to fifteen hundred rials."

**Slide: How a sale works – and the roadmap (45 s)**
"Selling is simple: install, try for thirty days, send the Installation ID and the number of users, pay, paste the key. Renewal or more users is a new key; every key is logged in the register. On the roadmap before we scale: a code-signed installer, inventory and stock, quotations and purchase orders, an Arabic interface and bilingual invoices, online activation and auto-update, and the Fawtara e-invoicing connector when the OTA publishes its specification."

**Slide: The ask (45 s)**
"What we are asking for today. Three pilot businesses – a restaurant, a shop and a services firm – for one VAT quarter each, run in parallel with their current accountant so we compare the return line by line. Introductions to two accounting firms that keep books for small clients. And your honest view on the price per user. In return: the trial, hands-on setup and POS mapping, and the first year free for the first pilot that converts."

**Slide: Thank you**
"Thank you. The installer, the manual, the demo company and this deck are in the ERP folder. Questions?"

---

## Likely questions and who answers

| Question | Answer | Who |
|---|---|---|
| Does it work with our POS? | Any POS that exports CSV with receipt number, date, item and amount; the column mapping is set once. Manual Z-report entry otherwise. | Mukesh |
| Where is the data? Is anything in the cloud? | On the customer's PC only – one SQLite file; automatic backups; a second copy to OneDrive or USB if they choose. Nothing is sent to the vendor. | Ranjith |
| How many users? | As many as the licence allows; only active accounts count. Five built-in roles plus custom roles. | Ranjith |
| Can several staff use it at once? | Several logins on one PC, or office-network mode so colleagues use their own browsers while the database stays on one PC. | Ranjith |
| What if the administrator forgets the password? | Another administrator resets it; if nobody can log in, the Installation ID plus a one-time reset token from the vendor. No master password. | Mukesh |
| Our business is not VAT-registered yet | Untick the VAT box in setup: plain invoices, no VAT anywhere; tick it on the effective date and the periods are created. | Ranjith |
| How was it tested? | 34 automated tests – ledger and VAT acceptance tests, licence tests, end-to-end tests through the web client; the built EXE runs a self-check. | Noor |
| Why these prices? | A fraction of an accountant-month; cheaper than dollar cloud subscriptions; the per-user price is a placeholder we want to validate today. | Noor |
| Can we try it? | Yes – 30 days, every feature, up to five users, no card; we onboard you. | Noor |
| What did Claude do and what did you do? | We specified outcomes, tested on realistic data, challenged the results, chose the licence model, the name, prices and roles. Claude wrote the code, tests, manual and this deck. | Anoop |

## Set-up checklist for presentation day

- Laptop charged; *OmniBooks DEMO company* running and signed in once at 127.0.0.1:5001 (admin / welcome123).
- Deck opened in Edge/Chrome, **F** for full screen; test **→** and the Play buttons once (timeline, walkthrough, VAT simulation, licence flow).
- Backup: the screenshots inside the deck work without the app; the installer, portable zip and PDF manual are on a USB stick.
