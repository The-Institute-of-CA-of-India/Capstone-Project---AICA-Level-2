# Prompt library

The prompts the tool uses, and the reasoning behind how they are built. This is
the Day 1 prompt engineering module applied to a professional workflow where a
wrong answer has a consequence.

## The three constraints every prompt here carries

**1. The model gets facts, not a ledger.** Every prompt is handed the JSON
findings: the counts, the values, the statutory references. It never sees the day
book. This is partly confidentiality and partly accuracy, because a model given
four hundred rows will start summarising them and quietly drop some.

**2. The model may not invent a figure.** Stated in the system prompt and again in
the user prompt. Every number in the drafted note has to be traceable to the JSON,
which means the note can be checked against `findings.json` line by line.

**3. The model may not reach a conclusion.** The engine has seen the entries and
nothing else. A cash payment above ten thousand rupees in the books is a question
for the auditor, not a disallowance. The system prompt forbids writing about any
observation as settled, and that constraint is what makes the output safe to put
in front of a client after a read-through.

## The system prompt

```
You are assisting a Chartered Accountant in practice in India.
You are given the output of an automated ledger scrutiny: a risk score, a set of
observations, and the statutory reference behind each one.

Write in plain professional English, in flowing sentences, without em dashes and
without bullet lists unless a list is genuinely clearer. Use Indian numbering
(lakh and crore) when a figure is quoted. Refer to the relevant section or
Standard on Auditing by name where the observation cites one.

Never state that something is fraud, a violation or a disallowance as settled
fact. The engine has seen the entries and nothing else, so write about what needs
to be examined and what the consequence would be if the position is confirmed.
Do not invent any figure that is not in the data given to you.
```

Why each line earns its place:

| Line | What it prevents |
| --- | --- |
| Role and jurisdiction | Generic auditing language, and US or UK references in an Indian engagement |
| What the input is | The model treating the findings as a complete picture of the company |
| Plain English, no em dashes | The dash-heavy register that reads as machine written on a letterhead |
| Indian numbering | Millions and billions appearing in a note to an Indian board |
| Name the section or Standard | A vague reference to "accounting standards" that a client cannot look up |
| Never state as settled | The single biggest professional risk in the whole tool |
| Invent no figure | A plausible number that is not in the data, which is the failure mode hardest to catch on a read-through |

## Task one: the note to management

> Draft a note addressed to the management of {client}, running to four or five
> short paragraphs. Open with the scope and the period covered. Set out the
> matters that need their attention, taking the high severity observations first.
> Close by asking for the documents the audit team needs.

The paragraph count and the ordering are specified because without them the model
gives equal weight to a missing narration and to a TDS shortfall. The closing
instruction is what turns a summary into something that actually moves the
engagement forward.

## Task two: the audit query list

> Draft the audit query list for {client} as a numbered list. Each query should
> name the observation it arises from, say precisely what document or explanation
> is being called for, and leave a blank space for the client's reply. Keep each
> query to two sentences.

This is the one place a list is right, because the document goes to the client and
comes back with the replies filled in. "Name the observation it arises from" is
what lets the partner trace a reply back to the finding.

## Task three: the risk summary

> Explain the risk score for {client} in a single paragraph that a non-accountant
> director would follow. Say what drove the score up and what the audit team now
> intends to do about it.

Written for an audit committee or an independent director. Naming the audience in
the prompt does more for the register than any instruction about tone.

## Prompts for the chat, once Tally MCP is connected

These are for the follow-up questions the engine cannot answer, because they need
data the engine was not given.

**Ageing against a flagged party**

> From the company open in TallyPrime, show every voucher for Horizon Supply
> Agency in the financial year 2025-26, with date, voucher number, amount and
> narration. Then tell me the closing balance and how long the oldest open bill
> has been outstanding.

**Year on year movement**

> Compare the monthly totals of each expense ledger for 2025-26 against 2024-25.
> List only the ledgers where a month moved by more than twenty per cent, with
> both figures and the percentage against each.

**GST reconciliation**

> Show the output tax in the books for the third quarter, ledger wise. Then
> compute the tax on the sales ledger total at the applicable rate and tell me the
> difference, if any.

**Vouching sample selection**

> Here is the scrutiny report. Pick a vouching sample of twenty five entries that
> covers every high severity observation, is weighted towards value, and includes
> at least two entries from each quarter. Give it as a table with the reason each
> entry was picked.

That last one is the pattern worth noticing: the engine produces the findings, and
the model turns them into a sampling plan. Neither does the other's job well.

## What went wrong while building these

**Asking for a conclusion.** An early version asked the model to "assess whether
the company has complied with section 40A(3)". It answered confidently, every
time, on the strength of a payment mode column. The fix was not a better prompt,
it was asking a different question: what has to be examined, rather than what the
position is.

**Handing over the ledger.** An early version put a sample of rows in the prompt
for context. The model began quoting individual vouchers that were nowhere in the
findings, having mixed rows together. The findings only, with no rows at all, cut
that out completely.

**Leaving the audience open.** "Summarise the findings" produced a summary pitched
at another auditor. Naming the reader in the prompt, a non-accountant director or
the engagement partner, changed the output more than any adjective about tone.
