# Prompt log – how the application was built with an AI coding agent

Tool: Claude (Anthropic), used as a coding agent. The author supplied the domain knowledge, the marksheet, the accounting definitions and the design decisions; the agent wrote, ran and corrected the code. Below are the substantive prompts and what each iteration changed. Routine "fix this error" exchanges are omitted.

## Iteration 0 – topic selection
> "I need to submit an AICA Level-2 capstone. Read the submission instructions and the repository of earlier projects and suggest innovative topics that are not already covered."
Outcome: analysis of 1,048 existing submissions by theme (GST 36, audit trackers 43, MIS 15, co-operative banks 0). Candidate list produced; "Sahakar Audit Grade" chosen because the audit-classification marksheet is (a) a statutory obligation for every UCB auditor in Maharashtra, (b) mixed computed / evidence / judgement content, and (c) absent from the repository.

## Iteration 1 – the judgement problem
> "Several parameters in the marksheet need the auditor's own judgement and cannot be derived from the trial balance. How can this be automated?"
Outcome: the three-tier design. Judgement is not automated; the tool enforces a written rationale and runs consistency checks between computed ratios and judgement marks.

## Iteration 2 – framework from the real marksheet
> "Here are two auditors' marksheets (the bank names must be replaced). Encode the full marksheet as a configuration file: components, parameters, bands, marks, weights, grade bands; tag each line item as computed, evidence or judgement."
Outcome: `config/build_framework.py` → `framework_camelsc_ucb_2005.json`, 136 parameters, each component verified to total 100, weights verified to total 1.0. Two typographical errors in the source sheet (band "3-1.4", a sub-item at 3 marks making a section total 101) were identified and annotated rather than silently corrected.

## Iteration 3 – ratio engine with workings
> "Compute every Tier-1 metric from a standard input schema. Each metric must carry its formula and the numerator/denominator so that it can be printed in the working papers. Use standard definitions (NIM on average earning assets; cost-income on NII plus non-interest income; cost of management excluding interest, provisions and depreciation)."
Outcome: `engine/inputs.py`, `engine/ratios.py`. Band selection with linear interpolation inside range bands and a 'better = higher/lower' direction per metric: `engine/scoring.py`.

## Iteration 4 – application
> "Build a Streamlit app: inputs by group / Excel template / trial-balance upload with editable keyword mapping; Tier-1 table with override-with-reason; Tier-2 forms with optional AI proposals from uploaded documents; Tier-3 forms that refuse to save without a rationale; composite with what-if; consistency checks; audit trail; Excel and Word exports; session save/load."
Outcome: `app.py` plus `engine/tb_mapper.py`, `engine/ai_assist.py`, `engine/export_excel.py`, `engine/report_docx.py`, `engine/session_store.py`.

## Iteration 5 – AI prompts for evidence reading
> "The model must use only the documents supplied, return null when the evidence is absent, never infer compliance from silence, and cite document, page and a quote of at most 20 words for every proposal. Output strict JSON."
Outcome: system prompt in `engine/ai_assist.py`; proposals are written into the forms as pre-filled values marked "AI proposal" and become final only when the auditor saves.

## Iteration 6 – testing and demo
> "Create a fictional demo bank with two years of figures, sample minutes consistent with the marks, and sample auditor marks for every evidence and judgement item; run the whole flow headlessly; write unit tests for framework integrity, banding, grade boundaries and the checks."
Outcome: `demo/`, `tests/test_engine.py` (6 tests passing), screenshots in `07_Test_Evidence`. Demo tuned so that the composite lands clearly in class B and one consistency flag fires.

## Iteration 7 – corrections after first walk-through
> "Narrative on the Reports tab went stale after loading the demo; Tier-1 table too wide; Word tables ignored column widths; default component for Tier 2 should be Co-operation."
Outcome: fixed; narrative now refreshes when marks change unless the auditor has edited it.

## Iteration 8 – regulatory hardening (v0.2)
> "Minimum CRAR must come from the bank's RBI tier and the balance-sheet date, not a default. Missing inputs must never score. Band boundaries must follow the marksheet wording exactly. Net NPA per the RBI definition. Approval stages with a DRAFT watermark. Verify every AI citation in code. Excel totals as formulas."
Outcome: regulatory tables with sources, tier-wise MRL schedule, strict data semantics, per-band inclusivity with edge tests, approval workflow, citation verification, formula-linked workbook, validation master.

## Iteration 9 – adversarial testing (v0.3)
> "Attack it: provisions above gross NPA, tier 2.5, an invalid date, a fabricated citation on a non-existent file, approving a blank engagement by calling the engine directly, renaming the bank after approval, PCA values exactly at 6%, 9%, 12%, 250 and 400 bps."
Outcome: PCA thresholds corrected to the circular's wording (>= / <) with applicability (tier, effective date, AID) reported separately; statutory minimum separated from any scoring benchmark (which needs a reason and reference); strict date and tier validation; financial-relationship validation module; no silent zero defaults; no document fallback in citation checks, year and page affect status, valid zero marks pass; engine-level approval enforcement with membership number, snapshot covering all material data, re-validation of imported approvals, mandatory reopen reason; flag explanations fingerprinted to the facts; one privacy gateway with consent and payload preview for every AI call; stress scenarios report liquidity shortfall; Excel MAX(0, SUM), reconciliation rows, protection, hyperlinks; 66 tests.

## Iteration 10 – release hardening (v1.0)
> "Preserve the architecture, all 136 parameters, the scoring, the UI, the sample data and the reports. Make approval genuinely engine-level: recompute everything, reject a fabricated readiness checklist, validate imported marks, build exports from validated results. Identify the framework and regulatory tables by full SHA-256 and invalidate approvals when they change. Make AI citations structured — document id, SHA-256, page or paragraph, verbatim quote, period — verified against a document registry; treat documents as untrusted. Reject negative, fractional, non-numeric and infinite inputs without crashing and without clamping. Make every AI call two-stage: prepare and show the complete payload, then confirm. Default to a demonstration mode whose reports say DEMONSTRATION ONLY — NOT FOR STATUTORY USE, and gate professional mode behind CA validation. Add a Windows launcher with dependency checks, pytest in requirements, a valid default model id with a picker. Add a regression test for each issue, run the suite, do a Streamlit smoke test, disclose that live API calls were not tested, regenerate the sample outputs and package v1.0."
Outcome: `engine/approval.py` (assess / approve_engagement / approved_assessment / validate_session_structure), `engine/validation.normalise_inputs`, `InvalidMark`, `engine/modes.py` + `config/validation_status.json`, document registry and structured-citation verifier in `engine/ai_assist.py`, two-stage gateway in the UI, `launch.bat` / `launch.sh`, `tools/generate_sample_outputs.py`, 13 new tests (79 total, all passing), documentation refreshed. Live AI API calls remain untested in the development environment.

## Iteration 11 – maintenance patch (v1.0.1)
> "Do not redesign, change scope or add features. Correct only: imported decisions bypassing the mandatory training deduction (O_DED_TRAINING = false raised the sample from 68.96 to 71.96); every accepted AI-based decision must have a corresponding verified or confirmed suggestion with matching document hash, evidence period and valid proposed marks; evidence stating FY 2024-25 with a September 2025 AGM date must not auto-verify for FY 2025-26 — require confirmation where ambiguous; enforce professional-use restrictions and approval verification inside the export functions without trusting supplied booleans or mode arguments; validate the financial-year format and its consistency with the balance-sheet date and reject malformed decisions / non-numeric proposed marks gracefully; re-check consent immediately before every external AI call, make the payload preview read-only and discard stale payloads; preserve all tests and add regression tests; regenerate the outputs (rating must stay 68.96 / 69 / B)."
Outcome: `component_scores` reads deductions from the metric only and the structure validator rejects deduction entries; `ai_decision_problems` + `ai_linkage` readiness item; `period_evidence` with explicit-FY / full-date / calendar-overlap rules; `build_workbook(session)` / `build_report(session)` via `fresh_assessment`; `validate_identity` + sanitised assessment; `ai_assist.transmission_check` / `transmit` gate; 6 regression tests (85 total, all passing); sample outputs regenerated and reconciled at 68.96 → 69 → B. Live AI API calls still not exercised. Re-issued the same day after the demonstration build exposed a status-mapping slip (dates-only mismatch reported as 'needs confirmation'); fixed with an explicit flag and a further assertion in the regression test.

## Division of work
* Author: problem definition, marksheet interpretation, formulae and definitions, tier assignment of all 136 items, consistency-check rules, acceptance of every design choice, review of outputs against the hand-prepared marksheets.
* AI agent: code generation, test execution, screenshot checks, documentation drafting.
