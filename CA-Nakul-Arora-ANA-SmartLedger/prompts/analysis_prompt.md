TASK
Interpret the ledger-scrutiny exception register below and prepare draft working-paper content for review by a Chartered Accountant.

OUTPUT FORMAT
Return one JSON object with exactly these keys:
{
  "executive_summary": "One paragraph of 80-150 words summarising the scrutiny outcome using only the computed_metrics given.",
  "observations": ["3 to 6 professional observations, each referencing relevant finding_id values or categories"],
  "accounting_implications": ["2 to 5 potential accounting implications, in general terms, each conditional on verification"],
  "verification_procedures": ["3 to 6 recommended verification procedures"],
  "client_queries": [{"finding_ids": ["EXC-0001"], "query": "A polite, specific query to the client"}],
  "corrective_actions": ["2 to 5 suggested corrective actions, each expressly subject to verification"]
}
Provide 3 to 8 client_queries, prioritising High-risk findings.

REMINDERS
- Do not compute or estimate any number. Quote figures exactly as supplied.
- Do not cite any statute, section, standard or rule.
- Findings are indicators, not conclusions.
- Use only finding_id values that appear in the input.

INPUT (structured exception register, masked):
{payload_json}
