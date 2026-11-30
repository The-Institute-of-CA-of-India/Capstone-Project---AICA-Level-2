# Presentation outline (10 to 12 slides)

| # | Slide | Content |
|---|---|---|
| 1 | Title | DocFlow: AI-assisted document control for supplier invoices; name, AICA Level 2 Capstone |
| 2 | The problem | Paper invoices lost or late, no visibility, paid without GRN match, no segregation of duties, no proof (use 3 numbers from your own experience) |
| 3 | The idea | One controlled workflow from desk to payment; approval limits as a setting |
| 4 | How AI built it | Claude as pair-programmer; author = requirements and testing; prompts table from `docs/PROMPTS.md` |
| 5 | Workflow | Register, Stores, DC verify, approval by amount, Accounts, Payment (use the route chips screenshot) |
| 6 | Approval by amount | The three-band table (up to 500 / 500 to 1,000 / above 1,000) and the Workflows screenshot |
| 7 | Controls | Maker-checker, GRN compulsory, amount variance, return and reject routing, audit hash chain |
| 8 | Management view | Status board, Ageing, Unpaid screenshots |
| 9 | Quality | 50 automated tests, tier boundary table (from `docs/TEST_RESULTS.md`) |
| 10 | Live demo | 5 minutes, see `docs/DEMO_SCRIPT.md` |
| 11 | Benefits and limits | Time saved, control gained; prototype limits (SQLite, one computer, no e-mail) |
| 12 | Close | What you learned about directing AI; invitation for feedback |
