# LedgerLens

**AI assisted ledger scrutiny and audit analytics for Chartered Accountants**

Capstone Project submitted for **AI for Chartered Accountants, Level 2 (AICA Level 2)**
The Institute of Chartered Accountants of India

| | |
| --- | --- |
| Participant | Praveen P K, ACA |
| Membership number | 272896 |
| Batch | 124 |
| Demonstration video | *(paste your unlisted YouTube or Google Drive link here)* |

---

## 1. The problem this solves

A statutory audit, a tax audit or a monthly Virtual CFO review begins the same way
every time. Somebody exports the day book, opens it in Excel, sorts it a few
different ways and hunts for the entries that look wrong. On a file of thirty
thousand vouchers that hunt takes two days of a qualified person's time, it is
never the same twice, and it depends entirely on which sort order happened to be
tried.

The entries a Chartered Accountant is looking for are not random. They follow
known patterns: cash paid above the section 40A(3) ceiling, payments split to stay
under a limit, an invoice paid twice, a party crossing a TDS threshold with no
deduction behind it, a round-figure provision passed on 31 March. Each of those is
a rule that can be written down once and then applied to every client file.

LedgerLens writes them down. It reads the ledger export, applies ten scrutiny
rules and a Benford first digit test, scores the file for risk, and hands back the
few dozen vouchers that deserve a human eye, with the statutory reference and the
audit procedure against each one. The AI layer then drafts the note to management
and the query list that normally take an hour to write.

What the tool does not do is form a conclusion. It narrows a day book down to a
working sample. The judgement on every observation stays with the auditor, and the
report says so on its face.

## 2. What it produces

Run it once and you get four things:

1. **`output/findings.json`** - the complete machine-readable result, which the
   dashboard and the automation layer both read.
2. **`output/scrutiny_report.md`** - the scrutiny report that goes into the audit
   file, with the observations, the voucher samples, the Benford table and the
   ratio analysis.
3. **A dashboard** at `web/index.html` - risk score, the findings with a voucher
   drill-down, charts, and a print-to-PDF button. It installs as a progressive web
   app and runs with no internet connection.
4. **Drafted correspondence** in `output/ai/` - a note to management, an audit
   query list and a plain English risk summary, either written by the model or
   saved as a ready prompt to paste into the ICAI AI Agent.

## 3. Where each day of the course went into this

| Day | Module | How it is used here |
| --- | --- | --- |
| 1 | AI agents, prompt engineering | The drafting layer in `src/ledgerlens/ai_notes.py` carries a role-bound system prompt and three task prompts, each constrained to the figures in the findings so that nothing is invented |
| 2 | ICAI AI Agent, connectors, MCP | The engine runs with no API key at all and writes its prompts out for pasting into the ICAI AI Agent. `docs/MCP_TALLY_SETUP.md` covers pulling the ledger straight out of TallyPrime through the Tally MCP extension |
| 2 | Offline LLMs, LM Studio | Point `LEDGERLENS_API_BASE` at LM Studio on `http://localhost:1234/v1` and the drafting happens on the laptop, so client data never leaves it |
| 3 | Python fundamentals | The whole engine: loader, ten rules, Benford test, ratio analysis, report writer, command line interface |
| 4 | Full stack and PWA | The dashboard, with a web manifest and a service worker, installable from the browser and working offline |
| 4 | Deployment | Deployable as a static site. Pair it with Supabase if findings need to be stored across engagements, as set out in `docs/ARCHITECTURE.md` |
| 5 | Workflow automation with n8n | `automation/n8n_monthly_scrutiny.json` runs the engine on the second of every month, gates on the risk score and mails the partner only when the file needs attention |
| 5 | Agentic AI and MCP | The findings file is written so that Claude, connected to the same folder, can be asked to read it and answer follow-up questions on the engagement |

## 4. Running it

### Requirements

Python 3.10 or later. One dependency, pandas.

```bash
git clone https://github.com/YOUR-USERNAME/LedgerLens.git
cd LedgerLens
pip install -r requirements.txt
```

### The demonstration run

```bash
python tools/make_sample_data.py
PYTHONPATH=src python -m ledgerlens.cli --client "Demo Manufacturing Pvt Ltd"
```

On Windows, use `set PYTHONPATH=src` on the line before, or install the package
with `pip install -e .`.

The run prints each observation as it is raised, writes the findings and the
report into `output/`, and copies the findings into `web/data/` for the dashboard.

### The quickest way to open it

Double-click **`Run LedgerLens.bat`**. It checks Python, installs the one
dependency the first time, runs the scrutiny, rebuilds the dashboard and opens it
in your browser.

To look at the last result without running anything, double-click
**`LedgerLens Dashboard.html`**. That file carries the stylesheet, the script and
the scrutiny output inside it, so it opens on any machine with nothing installed,
which also makes it the file to send to a partner or a client.

### Opening the live dashboard

The `web` folder holds the dashboard proper, which reads the findings file fresh.
A browser will not fetch a local JSON file from `file://`, so serve the folder:

```bash
cd web
python -m http.server 8000
```

Then open `http://localhost:8000`. The **Print or save as PDF** button produces the
report for the audit file, and the browser offers to install the dashboard as an
app.

### Running it on a real client file, the easy way

Double-click **`Scrutinise a Ledger.bat`**. It opens a file picker, asks whether
you also have a trial balance, asks for the client name, runs the scrutiny and
opens the dashboard. You can also drag a ledger file straight onto that `.bat`
file and drop it, which skips the picker.

### Running it on a real client file, from the command line

```bash
PYTHONPATH=src python -m ledgerlens.cli \
  --ledger "C:/Audit/ABC Ltd/daybook_fy2025_26.xlsx" \
  --trial-balance "C:/Audit/ABC Ltd/trial_balance.csv" \
  --client "ABC Industries Private Limited"
```

The loader accepts CSV and Excel, and maps the column headings that Tally, Zoho
and hand-made working files normally carry. The minimum the file needs is a date,
an amount, a ledger name and a party name. See `docs/ARCHITECTURE.md` for the full
list of headings recognised.

A real export is rarely a clean table. The loader finds the heading row for
itself, so the company name, the report title and the period that Tally writes
above the table are skipped, blank spacer rows are dropped, and unnamed spacer
columns are ignored. It reports how many title rows it skipped so the entry count
can be reconciled against the source.

### Turning the AI drafting on

```bash
# a local model through LM Studio, nothing leaves the laptop
export LEDGERLENS_API_BASE="http://localhost:1234/v1"
export LEDGERLENS_MODEL="qwen2.5-7b-instruct"

# or any OpenAI compatible endpoint
export LEDGERLENS_API_BASE="https://api.openai.com/v1"
export LEDGERLENS_MODEL="gpt-4o-mini"
export LEDGERLENS_API_KEY="sk-..."
```

With no endpoint configured the engine writes the prompts to
`output/ai/*.prompt.txt` instead, ready to paste into the ICAI AI Agent, Claude or
ChatGPT. Only the aggregated findings go into the prompt, never the ledger itself.

## 5. The rule set

| Code | Observation | Severity | Reference |
| --- | --- | --- | --- |
| R01 | Round sum entries | Medium | SA 240 |
| R02 | Journals passed in the last week of the year | High | SA 330, SA 240 |
| R03 | Cash payments above Rs 10,000 | High | Section 40A(3) |
| R04 | Payments split to stay below the cash limit | High | Section 40A(3), section 269ST |
| R05 | Possible duplicate payments | High | SA 315 |
| R06 | TDS thresholds crossed with no deduction traced | High | Sections 194C, 194J |
| R07 | Material entries dated on a Sunday | Low | SA 240 |
| R08 | Material entries without a narration | Low | Section 128, Companies Act 2013 |
| R09 | Large value parties with almost no transaction history | Medium | SA 240, SA 550 |
| R10 | Funds paid out and received back at the same figure | Medium | SA 240 |

Every threshold sits at the top of `src/ledgerlens/rules.py` and can be tuned for
an engagement without touching the rule logic. A new rule is a single function
added to the `RULES` list.

### The risk score

The score is the weighted proportion of entries that a rule picks up, with a high
severity entry counting for its full value, a medium for 0.6 and a low for 0.25. A
file where nothing is flagged scores zero. Below 30 is read as low risk, 30 to 59
as moderate, and 60 and above as high, each with a suggested audit response.

## 6. How it is put together

```
LedgerLens/
├── src/ledgerlens/
│   ├── loader.py      reads and normalises the ledger, whatever the export
│   ├── rules.py       the ten scrutiny rules and the thresholds behind them
│   ├── benford.py     first digit test with per-digit z statistics
│   ├── ratios.py      Schedule III ratios from the trial balance
│   ├── report.py      risk scoring, Indian number formatting, report writer
│   ├── ai_notes.py    prompt construction and the optional model call
│   └── cli.py         command line entry point
├── web/               the progressive web app dashboard, no libraries needed
├── automation/        the n8n workflow for the monthly run
├── data/              the demonstration ledger and trial balance
├── docs/              architecture, Tally MCP setup, prompt library, video script
└── tools/             the sample data generator
```

Full detail is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## 7. Confidentiality

The engine runs on the machine it is installed on. Nothing is sent anywhere unless
a remote model endpoint is configured, and even then only the aggregated findings
go out, never the ledger. For client work, run the drafting through LM Studio on
the laptop. The demonstration in the video uses a fictitious company and
synthetic data generated by `tools/make_sample_data.py`.

## 8. What it cannot do

It reads the data placed before it and cannot confirm that the data is complete.
It does not read the supporting documents, so it cannot tell a genuine round
figure from a made up one. A rule that fires is a question, not an answer, and a
rule that stays silent is not assurance. The tool expresses no opinion and is not
a substitute for the procedures required by the Standards on Auditing.

## 9. Licence

MIT. See [LICENSE](LICENSE).
