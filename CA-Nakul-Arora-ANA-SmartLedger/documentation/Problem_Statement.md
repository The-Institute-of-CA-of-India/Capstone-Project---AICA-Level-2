# Problem Statement

## Context

Chartered Accountancy practices scrutinise client ledgers on almost every assurance and compliance engagement. The aim
is to identify entries that need further enquiry: possible errors, misclassifications, cut-off issues, personal
expenses and control weaknesses.

## Problem

Manual ledger scrutiny in a small or mid-sized CA practice has five problems:

1. **It is time-consuming.** Each test is performed with ad-hoc Excel filters and formulas, and these are rebuilt for
   every client.
2. **It is inconsistent.** Coverage and thresholds vary between staff members and are rarely documented.
3. **It is sample-based.** Time pressure leads to partial coverage of large ledgers.
4. **It is poorly quantified.** When one entry has several issues, it is often counted more than once, which overstates
   exposure.
5. **Documentation is laborious.** Observations, client queries and summaries are typed by hand.

## Objective

Build a simple, reliable tool that:

- tests 100% of a ledger extract against a defined set of configurable exception rules
- quantifies findings correctly, with de-duplicated exposure
- uses generative AI **only** to help interpret and document the findings, under privacy safeguards and with human
  review
- produces working-paper-ready Excel and PDF outputs

## Scope

**In scope:** a single ledger extract (Excel or CSV) with date, voucher number, ledger, party, narration, debit and
credit. Also in scope are ten rule-based tests, risk classification, AI-assisted interpretation, human review, and
report generation.

**Out of scope:** reconciliation with bank statements, GST returns or source documents; statutory compliance
determination; fraud detection; multi-user operation, databases or cloud hosting.

## Success criteria

- Every one of the deliberately planted exceptions in the synthetic test ledger is detected, with no unintended
  findings. This was achieved: 57 of 57, with 0 extra findings.
- No figure in any report comes from the LLM.
- No party name, voucher number or narration is transmitted to the AI unless the user authorises it, and in that case
  only in masked form.
- The application runs on a Windows 11 laptop with a single double-click launcher.
