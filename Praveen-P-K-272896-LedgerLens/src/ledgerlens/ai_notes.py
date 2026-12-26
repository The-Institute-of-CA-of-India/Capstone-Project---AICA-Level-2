"""The AI layer.

The rules give the facts. This module turns those facts into the paragraphs a
Chartered Accountant actually sends: a note to management, a query list for the
client, and a plain English explanation of the risk score.

Two routes are supported, and both are offline friendly:

1. An OpenAI compatible endpoint, which also covers LM Studio running a local
   model on the laptop. Set LEDGERLENS_API_BASE and LEDGERLENS_MODEL, and
   LEDGERLENS_API_KEY where the endpoint needs one.
2. No endpoint at all. The module then writes the prompt to a file so it can be
   pasted into the ICAI AI Agent, Claude or ChatGPT by hand.

Client data never leaves the machine unless a remote endpoint is configured.
Only the aggregated findings are sent, never the full ledger.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

SYSTEM_PROMPT = """You are assisting a Chartered Accountant in practice in India.
You are given the output of an automated ledger scrutiny: a risk score, a set of
observations, and the statutory reference behind each one.

Write in plain professional English, in flowing sentences, without em dashes and
without bullet lists unless a list is genuinely clearer. Use Indian numbering
(lakh and crore) when a figure is quoted. Refer to the relevant section or
Standard on Auditing by name where the observation cites one.

Never state that something is fraud, a violation or a disallowance as settled
fact. The engine has seen the entries and nothing else, so write about what needs
to be examined and what the consequence would be if the position is confirmed.
Do not invent any figure that is not in the data given to you."""

TASKS = {
    "management_note": (
        "Draft a note addressed to the management of {client}, running to four or "
        "five short paragraphs. Open with the scope and the period covered. Set out "
        "the matters that need their attention, taking the high severity "
        "observations first. Close by asking for the documents the audit team needs."
    ),
    "query_list": (
        "Draft the audit query list for {client} as a numbered list. Each query "
        "should name the observation it arises from, say precisely what document or "
        "explanation is being called for, and leave a blank space for the client's "
        "reply. Keep each query to two sentences."
    ),
    "risk_summary": (
        "Explain the risk score for {client} in a single paragraph that a "
        "non-accountant director would follow. Say what drove the score up and what "
        "the audit team now intends to do about it."
    ),
}


def build_prompt(summary: dict, task: str = "management_note") -> str:
    """Build the user prompt for a given task from the scrutiny summary."""
    if task not in TASKS:
        raise ValueError(f"Unknown task '{task}'. Choose from: {', '.join(TASKS)}")

    meta, risk = summary["meta"], summary["risk"]
    payload = {
        "client": meta["client_name"],
        "period": f"{meta['period_from']} to {meta['period_to']}",
        "entries_examined": meta["total_entries"],
        "value_examined": meta["total_value"],
        "entries_flagged": meta["flagged_entries"],
        "risk_score": risk["score"],
        "risk_band": risk["band"],
        "observations": [
            {
                "code": f["code"],
                "title": f["title"],
                "severity": f["severity"],
                "statutory_reference": f["basis"],
                "entries": f["count"],
                "value": f["value"],
                "concern": f["why_it_matters"],
                "procedure": f["suggested_action"],
            }
            for f in summary["findings"]
        ],
        "benford_conformity": summary["benford"].get("conformity"),
    }
    if summary.get("ratios"):
        payload["key_ratios"] = {
            r["name"]: r["value"] for r in summary["ratios"]["ratios"] if r["value"] is not None
        }

    instruction = TASKS[task].format(client=meta["client_name"])
    return (
        f"{instruction}\n\n"
        "Here is the scrutiny output in JSON. Use only these figures.\n\n"
        f"```json\n{json.dumps(payload, indent=2)}\n```"
    )


def call_model(prompt: str, timeout: int = 120) -> str | None:
    """Send the prompt to an OpenAI compatible endpoint, if one is configured."""
    api_base = os.environ.get("LEDGERLENS_API_BASE")
    model = os.environ.get("LEDGERLENS_MODEL")
    if not api_base or not model:
        return None

    api_key = os.environ.get("LEDGERLENS_API_KEY", "not-required")
    request = urllib.request.Request(
        url=f"{api_base.rstrip('/')}/chat/completions",
        data=json.dumps(
            {
                "model": model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            }
        ).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        return body["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, KeyError, json.JSONDecodeError, TimeoutError) as exc:
        print(f"  ! the model endpoint could not be reached: {exc}")
        return None


def generate_notes(summary: dict, output_dir: Path) -> dict[str, str]:
    """Produce each note, either from the model or as a prompt file to paste."""
    output_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, str] = {}

    for task in TASKS:
        prompt = build_prompt(summary, task)
        answer = call_model(prompt)
        if answer:
            target = output_dir / f"{task}.md"
            target.write_text(answer, encoding="utf-8")
            results[task] = f"written by the model to {target.name}"
        else:
            target = output_dir / f"{task}.prompt.txt"
            target.write_text(
                f"SYSTEM INSTRUCTION\n{'-' * 60}\n{SYSTEM_PROMPT}\n\n"
                f"PROMPT\n{'-' * 60}\n{prompt}\n",
                encoding="utf-8",
            )
            results[task] = f"prompt saved to {target.name} for pasting into an AI tool"

    return results
