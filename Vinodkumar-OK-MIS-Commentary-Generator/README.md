# MIS Commentary Generator

**AICA Level 2 (ICAI): Individual Capstone Project**

Submitted by: CA Vinodkumar OK (Membership No. 219146), Batch 131, Doha

## What it does

A Python tool that reads a trial balance, builds the MIS (P&L, balance sheet, KPIs and variances) and writes Board-style management commentary with a hybrid AI engine.

**Rules engine** (offline, always available): accounting rules and thresholds turn computed facts into narrative and recommended actions.

**LLM engine** (optional): OpenAI, Google Gemini or Anthropic Claude rewrites the commentary from the same fact pack.

**Guardrail**: every number in the LLM draft is checked against the fact pack. If a number cannot be traced, the draft is rejected and the rules-engine text is used.

**Controls**: pre-run data checks (TB balances, mapping, suspense accounts), audit log and a human sign-off block.

Outputs: Excel MIS pack, Word commentary, PDF and PowerPoint Board pack. Sample data is a fictional Qatar trading company (Desert Pearl Trading W.L.L.) in QAR.

## Files in this folder

**MIS_Commentary_Generator_Tool.zip** contains the complete project: source code, desktop app, dummy trial balance, blank template, tests, sample outputs and a detailed README.md.

## How to run

Step 1: Download and extract MIS_Commentary_Generator_Tool.zip.

Step 2: First time only, double-click Install_Requirements.bat (or run: pip install -r requirements.txt).

Step 3: Double-click Start_MIS_Tool.bat to open the desktop app, or run: python mis_commentary.py --engine rules

Step 4: Choose the TB file, review the mapping, tick the outputs and click Generate reports.

The rules engine runs fully offline with no API key. An API key is needed only for the optional LLM engine and is never saved.

## Responsible AI

Only the aggregated fact pack is sent to an LLM, never account-level, customer or supplier data. Every run is logged in output/audit_log.jsonl. The commentary is a draft that a qualified accountant must review and sign off before issue. No passwords or API keys are included in this submission.
