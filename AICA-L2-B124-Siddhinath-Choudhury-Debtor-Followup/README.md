# AI Debtor Follow-up

An n8n workflow that finds overdue invoices, uses AI to read why the customer has not paid, and prepares an Outlook draft for the sales owner. A person checks and sends it.

AICA Level 2 capstone project by **CA Siddhinath Choudhury**. Batch: **B124, Chengalpattu**. Video: https://youtu.be/RTcTBJun0bE

![Workflow run](docs/images/workflow.png)

*Live n8n run with Gemini 3.5 Flash and dummy data: 10 invoices in, 6 drafts out, 4 held back.*

## The problem

In the dummy list, 7 of 10 invoices are overdue: Rs 8,78,500. The two oldest, Rs 3,72,600, are not simple delays. One customer received damaged goods and the other says the rate is wrong. Another payment reminder will not solve either.

## How it works

1. **Rules decide.** Each invoice becomes DRAFT, FIX or SKIP, based on status, due date, amount and email.
2. **AI reads.** Gemini reads the last remark and picks one reason: PROMISED, DISPUTE, NO REPLY or OTHER. It also suggests a next step.
3. **Code checks the AI.** If the answer is not usable, a fixed rule is used instead.
4. **A person sends.** The workflow only creates drafts. It has no send step.

## Try it

| What | How | Login needed |
|---|---|---|
| Dashboard | Open `dashboard/index.html` in a browser | None |
| Python check | `pip install -r python/requirements.txt`, then `python python/verify.py` | None |
| AI demo | Import `workflows/1_DEMO_Workflow.json` in n8n and add a Gemini key | Google AI Studio |
| Full version | Import `workflows/2_LIVE_Workflow.json` in n8n | Google AI Studio, Microsoft |

![Dashboard](docs/images/dashboard.png)

The dashboard shows one follow-up at a time, so the user is not faced with a long list. A jar fills as follow-ups are finished. Four colour palettes are built in, and all pass a text contrast check of at least 4.5 to 1.

## Course learning used

| Day | Module | Where it is used |
|---|---|---|
| 1 | Prompt engineering, confidentiality | The Gemini prompt. Separate name, amount and email fields are not sent to AI |
| 2 | Data visualisation | Ageing chart on the dashboard |
| 3 | Python | `python/verify.py` repeats the rules as a second check |
| 4 | Web app | `dashboard/index.html` |
| 5 | AI-driven workflow automation | The n8n workflows |

## Tests

| Test | Result |
|---|---|
| 10 dummy invoices | 6 DRAFT, 1 FIX, 3 SKIP. Excel, Python and n8n agree |
| 9 messy rows (wrong dates, text in amount, bad email) | Each got the expected decision |
| Gemini 3.5 Flash reads 6 remarks (live run, 28 Dec 2026) | All 6 reasons match the answer key |
| Unusable AI answer, and AI call failed | Fixed rule used, draft still made |

The answer key is in the `Check` sheet of `data/Dummy_Invoices.xlsx`. Six dummy remarks are a small sample, so a person still checks every draft. The messy-row, AI-failure, Excel and Outlook tests used n8n 2.50.20 with local stand-ins, not live accounts.

## Limits

- Running it twice creates the drafts twice.
- The last remark goes to Gemini as written. Do not use real client remarks without approval.
- Part payments are not handled.

All names and figures are fictional. Built with help from Claude, an AI assistant.
