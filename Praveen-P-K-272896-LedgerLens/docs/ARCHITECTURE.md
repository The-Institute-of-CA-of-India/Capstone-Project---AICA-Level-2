# Architecture

## The shape of the thing

LedgerLens is four layers, and each one can be used without the others.

```
  Ledger export                 Trial balance
  (CSV / Excel / Tally MCP)     (CSV / Excel)
        |                             |
        v                             v
  +-----------------------------------------------+
  |  1. Data layer        loader.py                |
  |     column mapping, date parsing, typing       |
  +-----------------------------------------------+
        |
        v
  +-----------------------------------------------+
  |  2. Analytical layer                           |
  |     rules.py     ten scrutiny rules            |
  |     benford.py   first digit test              |
  |     ratios.py    Schedule III ratios           |
  |     report.py    risk score, report writer     |
  +-----------------------------------------------+
        |
        +--> output/findings.json
        +--> output/scrutiny_report.md
        |
        v
  +-----------------------+   +-----------------------+
  |  3. Presentation      |   |  4. AI layer          |
  |     web/ dashboard    |   |     ai_notes.py       |
  |     PWA, offline      |   |     local or remote   |
  +-----------------------+   +-----------------------+
                                        |
                                        v
                              output/ai/*.md or *.prompt.txt
```

`findings.json` is the contract between the layers. Anything that can read JSON
can sit on top of the engine, which is how the n8n workflow and the dashboard both
work without knowing anything about the Python.

## 1. Data layer

`loader.py` exists because no two ledger exports look alike. Tally writes
`Vch No.`, Zoho writes `Invoice Number`, and the article clerk's working file
writes `voucher no`. The loader maps all of them onto one internal schema before a
single rule runs.

**Internal schema:** `date`, `voucher_no`, `voucher_type`, `ledger`, `party`,
`debit`, `credit`, `narration`, `mode`, plus the derived `amount`,
`abs_amount` and `row_id`.

**Headings recognised**

| Internal | Accepted headings |
| --- | --- |
| `date` | date, voucher date, vch date, dt, transaction date |
| `voucher_no` | voucher no, vch no, voucher number, vno |
| `voucher_type` | voucher type, vch type, type |
| `ledger` | ledger, ledger name, account, account head, group |
| `party` | party, party name, particulars, party ledger, name |
| `debit` | debit, dr, debit amount, dr amount |
| `credit` | credit, cr, credit amount, cr amount |
| `narration` | narration, remarks, description, note |
| `mode` | mode, payment mode, instrument, method |

Matching ignores case, underscores and extra spaces. A single signed `amount`
column is accepted in place of separate debit and credit columns, positive for
debit. A missing optional column is filled with a blank rather than refused, so a
file carrying only the four essentials still runs.

**Date parsing** deserves a note, because it is where this kind of tool usually
breaks. An ISO date such as `2025-04-13` is silently misread when day-first
parsing is forced on it, and a day-first date such as `13-04-2025` is misread the
other way. The loader reads the column as ISO first and retries only the rows that
fail, in the day-first form, so a file with both styles in it still loads. Rows
with a date that cannot be read at all are dropped, and the entry count printed by
the command line is the count after that, which is what the auditor should
reconcile against the source.

## 2. Analytical layer

### Rules

Each rule is a function taking the normalised frame and returning a `Finding` or
`None`. A `Finding` carries the code, the title, the severity, the statutory or
auditing reference, why the matter signifies, the procedure suggested, the count
and value involved, and the largest twenty five vouchers behind it.

Thresholds live in constants at the top of `rules.py`:

| Constant | Default | What it governs |
| --- | --- | --- |
| `CASH_PAYMENT_LIMIT` | 10,000 | Section 40A(3) ceiling |
| `CASH_RECEIPT_LIMIT` | 2,00,000 | Section 269ST |
| `TDS_194C_AGGREGATE` | 1,00,000 | Annual contract aggregate |
| `TDS_194J_AGGREGATE` | 50,000 | Professional services aggregate |
| `ROUND_SUM_MULTIPLE` | 50,000 | What counts as a round figure |
| `MATERIALITY_FLOOR` | 25,000 | Below this, entries are ignored as noise |
| `DUPLICATE_WINDOW_DAYS` | 7 | Window for a repeat payment |
| `NEAR_THRESHOLD_BAND` | 0.10 | How close to a limit counts as close |

Set the materiality floor from the engagement's performance materiality rather
than leaving it at the default, otherwise a large company's file raises hundreds
of low value observations.

A rule that throws is caught, reported on the console and skipped, so one bad rule
on an odd file cannot stop the scrutiny.

**Adding a rule.** Write a function returning `Finding | None`, build the finding
with the `_finding` helper so the voucher serialisation stays consistent, and
append the function to `RULES`. Nothing else needs touching; the report, the
dashboard and the risk score pick it up on the next run.

### Benford test

The leading digit of a large set of naturally occurring accounting amounts follows
`log10(1 + 1/d)`. The module reports the observed and expected frequency for each
digit, a per-digit z statistic against a two tailed five per cent critical value of
1.96, and Nigrini's mean absolute deviation bands for overall conformity. Below a
hundred amounts the test is reported as not applicable rather than reported badly.

The result is a sampling instruction, not a finding. Where a digit is flagged, draw
an additional sample from amounts beginning with that digit.

### Ratios

`ratios.py` computes the ten ratios a company has to disclose under Schedule III
to the Companies Act, 2013, by matching trial balance ledger names against keyword
groups. The output carries the figures behind each ratio as well as the ratio, so
the working can go straight into the notes to accounts. The working capital cycle
in days is computed alongside.

Ledger names outside the keyword groups are simply not picked up, so a client with
an unusual chart of accounts needs the groups in `GROUPS` extended. A ratio whose
denominator is zero is reported as `n.a.` rather than as an error.

### Risk score

```
weighted = sum(severity_weight * entry_count for each finding)
score    = min(100, round(weighted / total_entries * 100))
```

with weights of 1.0 for high, 0.6 for medium and 0.25 for low. One entry picked up
by three rules counts three times, which is intentional: an entry that trips
several rules deserves more weight than one that trips a single rule.

## 3. Presentation layer

A single HTML file, one stylesheet and one script, with no external library and no
build step. Charts are drawn as inline SVG, which means the dashboard opens on a
laptop with no internet connection, matters on a branch network and matters more at
a client's office.

- Colours come from a palette checked for colour vision deficiency separation and
  contrast in both light and dark mode.
- Identity is never carried by colour alone: every chart has either a legend or
  direct labels, every severity pill carries its name beside the colour, and a
  data table view sits behind a toggle for anyone using a screen reader or
  printing in monochrome.
- The service worker caches the shell on install and serves the findings
  network-first, so a fresh run always shows while an offline open still works.
- Print styles open every finding and drop the controls, so **Print or save as
  PDF** produces the report for the audit file.

## 4. AI layer

Two routes, both optional.

**Route one, an endpoint.** Set `LEDGERLENS_API_BASE` and `LEDGERLENS_MODEL`. Any
OpenAI compatible endpoint works, which includes LM Studio serving a local model
on `http://localhost:1234/v1`. For client work this is the route to use, because
the model runs on the laptop and nothing leaves it.

**Route two, no endpoint.** The module writes each prompt to
`output/ai/<task>.prompt.txt` with its system instruction, ready to paste into the
ICAI AI Agent, Claude or ChatGPT.

Three tasks are defined: a note to management, an audit query list, and a plain
English risk summary for a director. Each prompt is constrained to the JSON
findings and instructed not to invent a figure, not to call anything fraud or a
disallowance as settled fact, and to write in plain professional English.

Whichever route is taken, only the aggregated findings go into the prompt. The
ledger itself never does.

## Extending it

**Reading from Tally directly.** `docs/MCP_TALLY_SETUP.md` sets out connecting
TallyPrime to Claude through the Tally MCP extension, and exporting the day book
to the folder the engine reads. The same ODBC port can be read by a Python script
if the export is to be fully unattended.

**Storing findings across engagements.** Add a Supabase table keyed on client and
period, and post `findings.json` to it from the n8n workflow after the engine
runs. The dashboard then takes a client and period selector and reads from
Supabase instead of the local file. The rest of the engine is unaffected, which is
the point of keeping `findings.json` as the contract.

**Firm wide rollout.** One copy of the n8n workflow per client, with only the
engagement settings node changing. The partner receives a mail on the second of
every month, but only for the files that scored thirty or above.
