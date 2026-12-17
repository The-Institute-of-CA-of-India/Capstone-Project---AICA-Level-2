# MARK AI — MARK AND ASSOCIATE LLP
AICA Level 2 capstone | Individual submission | Author: CA Mohammad Rafiq Bepari

## Objective
Support client-initiated discovery of CA services, classify enquiries, generate preliminary document checklists and track internal compliance work. Google discovery is a proposed deployment channel, not an implemented or guaranteed ranking feature.

## Run locally
Install Python 3.10+ and open a terminal in this folder.
```sh
python -m venv .venv
```
Windows PowerShell: `.venv\Scripts\Activate.ps1` (or use `.venv\Scripts\python.exe` directly). macOS/Linux: `source .venv/bin/activate`.
```sh
python -m pip install -r requirements.txt
python seed_demo.py
python -m streamlit run app.py
```
Open the local URL printed by Streamlit. No API key is needed for the keyword-based demo. To demonstrate actual generative AI, set your own API key in the terminal before launching. PowerShell: `$env:OPENAI_API_KEY="your-key"`. macOS/Linux: `export OPENAI_API_KEY="your-key"`. API usage may incur charges. Never commit the key. Optional OPENAI_MODEL overrides the default gpt-4.1-mini.

## Architecture
Streamlit interface -> OpenAI classification (or clearly labelled keyword fallback) -> service-specific checklist -> SQLite enquiry record -> staff status dashboard. Separate AI invoice text extraction demonstrates structured output. All checklist and status decisions require professional review.

## Demonstration tests
1. Enter a fictional salary/ITR enquiry; confirm classification and checklist.
2. Save with a fictional name and consent; verify dashboard record.
3. Change status and verify persistence after refresh.
4. With an API key, extract the supplied fictional invoice and compare total 11800 and GST 1800 to source text.
5. Without an API key, verify fallback classification and extraction configuration notice.
6. Verify no database or API credentials are included in GitHub upload.
These are manual acceptance tests, not claims of completed live testing.

## Limitations and safeguards
Local prototype only: no authentication, role separation, secure client document storage, live Google integration, statutory deadline engine, automatic email sending or government portal filing. Do not expose publicly or use real client data. Before production, implement access control, encryption, consent/retention policies, audit logs and professional review; verify applicable ICAI ethics and privacy requirements. No advertising or ranking promises. Internal target dates are not legal deadlines. AI output may be inaccurate.

## Files
app.py — application; seed_demo.py — fictional records; requirements.txt — dependencies; .gitignore — excludes local credentials and database.
