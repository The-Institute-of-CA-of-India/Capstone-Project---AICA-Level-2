# OpenTally

OpenTally is an accounting and inventory application for Indian businesses.
It works with the same steps that a user follows in TallyPrime.

> **Copyright.** © 2026 CA Chetan Gupta. All rights reserved.
> This software is proprietary. Do not copy or use it without written permission.
> See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).

> **Status.** This is an early version. Some reports and screens work. Others are not built yet.
> Section 3 lists what works and what does not.

OpenTally is not made by Tally Solutions Pvt. Ltd. It does not use Tally source code, icons or data formats.

---

## 1. Purpose

Use OpenTally to keep books for a small business. You can:

- Create a company and its ledgers.
- Record vouchers (sales, purchase, payment, receipt and others).
- Track stock items.
- View reports: Day Book, Trial Balance, Balance Sheet, Profit and Loss, Stock Summary, Bills Receivable and Payable.
- Ask an AI assistant questions about your books. The AI can also make changes, but only after you approve them.

---

## 2. Screens

The figures below use **fictional data** (company "Demo Traders"). No real company data is shown.

### 2.1 Gateway

The Gateway is the start screen. Use the keyboard keys shown on the screen.

![Gateway](docs/screenshots/01-gateway.png)

### 2.2 Create a company

![Create a company](docs/screenshots/02-create-company.png)

### 2.3 Chart of accounts

![Chart of accounts](docs/screenshots/03-chart.png)

### 2.4 Day Book

![Day Book](docs/screenshots/04-day-book.png)

### 2.5 Balance Sheet

![Balance Sheet](docs/screenshots/05-balance-sheet.png)

### 2.6 Profit and Loss

![Profit and Loss](docs/screenshots/06-profit-and-loss.png)

### 2.7 Bills Receivable and Payable

![Bills](docs/screenshots/07-bills.png)

### 2.8 AI setup

Connect an AI provider here. Enter a base URL and an API key. Test the connection before you use the chat.

![AI setup](docs/screenshots/08-ai-setup.png)

### 2.9 AI chat

Type a question in plain language. The AI reads your books and answers.

![AI chat](docs/screenshots/09-ai-chat.png)

### 2.10 AI approval

If the AI wants to change your books, a dialogue appears. Read the change. Then click **Approve** or **Reject**.
The default choice is **Reject**. The AI cannot change your books without your approval.

![AI approval](docs/screenshots/10-ai-approval.png)

### 2.11 AI result

![AI result](docs/screenshots/11-ai-done.png)

### 2.12 Day Book after the change

![Day Book after the change](docs/screenshots/12-day-book-after.png)

### 2.13 Help

![Help](docs/screenshots/13-help.png)

The raw screenshots, without numbers, are in `docs/screenshots/raw/`.

---

## 3. What works and what does not

| Area | State |
|---|---|
| Money, GST rate calculation, Indian number format | Works. Tested. |
| Voucher checks (debit equals credit, valid dates, valid ledgers) | Works. Tested. |
| Reports: Trial Balance, Balance Sheet, Profit and Loss, Day Book, Ledger, Stock Summary, Bills | Works. Tested. |
| Company folders, ledger groups, masters, audit log | Works. Tested. |
| Vouchers: 9 types, numbering by year, change and reverse | Works. Tested. |
| Bill-wise tracking with due dates and ageing | Works. Tested. |
| Desktop application (Windows, Electron) | Works. Smoke and journey tested. |
| AI assistant (your own API key, or built-in offline planner) | Works. Tested. |
| Tally XML import | Preview and reconcile only. Import is not built. |
| GST returns, payroll, banking, cost centres, budgets, many currencies | **Not built.** |

Do not rely on OpenTally for statutory filings.

---

## 4. Before you start

You need:

- Windows 10 or Windows 11.
- Node.js version 22.19 or later. Install it from https://nodejs.org.
- An internet connection, for the first install only.
- An AI API key. This is optional. The app works without it.

---

## 5. Install and run (Windows)

1. Open a Command Prompt or PowerShell window.
2. Go to the project folder.
3. Run the launcher:

```powershell
run.bat
```

The launcher checks Node.js, installs the packages, builds the app and starts it.

Other launcher modes:

| Command | What it does |
|---|---|
| `run.bat` | Builds and starts the app. This is the default. |
| `run.bat test` | Checks types and runs the tests. |
| `run.bat smoke` | Starts the app without a window and checks that it works. |
| `run.bat diagnose` | Checks your computer. Prints a report. |
| `run.bat repair` | Installs the packages again and builds again. |
| `run.bat --rebuild` | Deletes `node_modules` and installs again. |
| `run.bat --yes` | Runs without pauses. Use this in scripts. |

---

## 6. Install and run (command line, any system)

```sh
npm ci                     # install the exact versions in package-lock.json
npm test                   # run the tests
npm run typecheck          # check TypeScript types
npm run desktop:start      # build the desktop app and start it
npm run desktop:smoke      # start the app without a window and check it
npm run desktop:screenshot # save a screenshot to Target/screenshots/shell.png
npm run desktop:journey    # run the full screen check (builds a separate test bundle)
```

Run the tally preview on an exported Tally XML file (read only):

```sh
npm run tally:preview -- "C:/path/to/export.xml"
```

---

## 7. Set up the AI assistant

The AI is optional. Choose one of two ways.

### Option A: Enter the key in the app

1. Open the app.
2. Click **AI: Setup** in the top menu.
3. Choose the API format. Use **OpenAI-compatible** or **Anthropic-compatible**.
4. Enter the base URL.
5. Enter the API key.
6. Click **Test credentials**.
7. Choose a model.
8. Click **Connect & ping**.

The chat button turns on after a model answers.

### Option B: Use a `.env` file (development only)

1. Copy `.env.example` to `.env`.
2. Open `.env`. Set `AI_BaseURL` and `AI_APIKey`.
3. Start the app. The base URL and key fill in automatically.

Do not share your `.env` file. It is listed in `.gitignore`.

### How the app protects your key

- The key stays in the main process of the app.
- The app stores the key with Windows secure storage (Electron `safeStorage`) when it is available.
- If secure storage is not available, the key stays in memory only. The app shows a message.
- The key is sent only to the base URL you entered.

### Without an AI key

The chat uses a built-in offline planner. It uses the same actions as the app. It does not call an external service.

---

## 8. Repository layout

```
packages/core              money, vouchers, posting rules, reports
packages/store             SQLite database, migrations, company folders, audit log
packages/tally-xml         Tally XML reader (read only)
apps/desktop               Electron application, screens, AI assistant
tools/cli                  command line tools
docs/                      documentation, screenshots, presentation
```

---

## 9. Documents

| File | What it contains |
|---|---|
| `docs/screenshots/` | Annotated screenshots (fictional data) |
| `docs/presentation/OpenTally-Overview.pptx` | Project overview and how-to slides |
| `docs/ARCHITECTURE.md` | Layers and rules |
| `docs/DATA_MODEL.md` | Tables and checks |
| `docs/FEATURE_INVENTORY.md` | Feature list with honest status |
| `docs/USER_FLOWS.md` | Main user steps |
| `docs/API_SPECIFICATION.md` | Tally XML format |
| `docs/IMPLEMENTATION_PLAN.md` | Milestones |

---

## 10. Licence

Proprietary. All rights reserved. See [LICENSE](LICENSE).

Owner: **CA Chetan Gupta**. Website: https://cgaca.in/

---

© 2026 CA Chetan Gupta. All rights reserved. Do not copy or use without written permission.
