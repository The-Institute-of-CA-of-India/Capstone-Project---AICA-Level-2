# Change record: version 0.2 to 0.3 (23 December 2026)

The original package in the `Project` folder is unchanged. Its profit, variance, ageing and working capital figures agreed with the control totals and are the same in this version.

## Errors found and corrected

| # | What version 0.2 did | Risk | Now |
|---|---|---|---|
| 1 | Read a formula with no saved result as blank, and therefore as zero | Understated figures, no message | File refused, cells listed |
| 2 | Trusted the sheet size stated in the file; a wrong size cut off rows and columns | Missing data, no message | Actual cells are read |
| 3 | Ignored an unmapped actuals column holding amounts | A new division could be left out of profit | Amount shown as a warning; a Total column must agree |
| 4 | Calculated indicators only for main group codes MGP001 to MGP011 | With any other coding, Gross Profit and ratios were nil | Groups recognised by name, then code |
| 5 | Showed a file total but had nothing to compare it with | Completeness not proven | ERP control total can be entered; a mismatch blocks publishing |
| 6 | Erased credit limits and other fields when a master file omitted those columns | Loss of master data | Existing values kept |
| 7 | Deleted the audit trail on reset, with no production protection | Loss of evidence | Audit trail kept and append-only; production reset needs an unlock file |
| 8 | Backed up the database without the original workbooks | Incomplete recovery | One ZIP with both; restore tested |
| 9 | Exported percentages to Excel as text | Could not be used in calculations | Exported as numbers |
| 10 | Allowed unlimited password attempts | Password guessing | Five failures pause the username for 15 minutes |
| 11 | Asked for consent without showing what would be sent | Uninformed approval | Exact figures shown first |
| 12 | Displayed AI figures without checking them | Invented numbers accepted as fact | Each figure compared with the evidence and flagged |

## Added

- Claude through n8n in place of OpenAI. The former default model, gpt-4.1-mini, is due to be withdrawn on 14 January 2027 ([OpenAI notice](https://developers.openai.com/api/docs/deprecations)).
- Automatic library installation on first start.
- An Impact column (Adverse or Favourable), because a positive variance is adverse under the agreed convention.
- LC, MDR, no due date, zero credit limit and grade highlights in receivables; document types in payables.
- Fuller rule-based insights, prior-year demonstration data for growth, and a deliberately faulty file for demonstrating validation.

## Version 0.3.1

- Accepts an n8n Cloud address in its exact secure form as well as n8n on the same computer, because the candidate's n8n account is in n8n Cloud. Users are told when figures pass through it. The original brief asked for a local webhook only.
- When Claude does not answer, the screen states the likely cause: token, unpublished workflow, API key or time limit.
- Correction to the setup guide: n8n does not apply the workflow file's "do not save runs" settings on import, so runs were being saved, including the webhook token. The guide now has a manual step to switch this off and delete saved runs.

## Version 0.3.2

- The management brief opens in a popup window: headline figures calculated by Python, the figure check, then Summary, Observations, Next actions and Limitations. Figures that cannot be traced are highlighted in the text.
- **Export to Excel** saves the brief, its evidence and the rule-based insights. It makes no second Claude call. The brief is held in memory for one hour, only for the signed-in session that created it, and each export is recorded in the audit trail.
- FinSight adds a fixed layout instruction to the question, so the typed question is now limited to 600 characters. The n8n workflow is unchanged.

## Version 0.3.3

- When Claude answers, the evidence table is no longer displayed on the page or in the popup. The figures can still be reviewed before approval and in the Excel export. The table remains on screen when only the rule-based insights are shown.
- When the reporting date is not a month-end, the popup and the Excel export state that the budget covers the whole month while actuals stop earlier, and Claude is told the same. The calculation is unchanged. The typed question is now limited to 500 characters.

## Version 0.3.4

- When the reporting date is not a month-end, Financial MIS, Overview, the brief and the Excel exports show two variances: against the full month's budget, as before, and against a budget that counts the last month by calendar days. The second is an estimate, because income and costs do not arise evenly. This was the candidate's decision.
- The by-days figures are calculated and shown by FinSight only. They are not sent to Claude.

## Points in the brief to confirm

1. **Net Departmental Costs** is not defined. The program uses all groups from Other Income to Departmental Costs Allocated, which includes Finance Cost and Income Tax.
2. **Variance as Budget minus Actual** is the reverse of common practice. The Impact column prevents misreading.
3. **A mid-month actual is compared with the full month's budget**, so it looks adverse. From version 0.3.4 an estimate by days is shown beside it. Month-end dates give the fair comparison.
4. **Codes must be unique across companies.** If two companies use the same division or customer code for different things, the later master upload overwrites the earlier one.
5. **Reports cover one company at a time.** There is no group consolidation or intercompany elimination.
6. **Changing a division's business unit restates past reports**, because the current master is always used.

## Known limitations

Local, single-computer prototype. No encryption at rest, HTTPS or company sign-in. January to December financial years only. The AI figure check can match a wrong number by coincidence and does not test the reasoning.
