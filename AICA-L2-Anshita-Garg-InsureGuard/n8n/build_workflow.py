"""Build n8n/renewal-alerts.workflow.json from the tested SQL and Code files.

    python n8n/build_workflow.py

The SQL (n8n/sql/*.sql) and the Code node script (n8n/code/build_email.js) are
the sources; this script places them in the workflow so the import file never
drifts from what was tested. The output holds no credentials: after import,
pick a Postgres credential on the two database nodes and an SMTP credential
on the email node.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(rel: str) -> str:
    return (HERE / rel).read_text(encoding="utf-8").strip() + "\n"


def node(id_: str, name: str, type_: str, version: float, position: list[int], parameters: dict, **extra) -> dict:
    return {"parameters": parameters, "id": id_, "name": name, "type": type_, "typeVersion": version, "position": position, **extra}


CONFIG = [
    ("alertTo", "risk-cell@example.com", "Address that receives renewal alerts"),
    ("alertFrom", "insureguard-alerts@example.com", "Sender address (must be allowed by your SMTP account)"),
    ("appUrl", "http://localhost:3000", "InsureGuard web app, for links in the email (blank = no links)"),
    ("thresholds", "120,90,60,30", "Days before expiry that trigger an alert"),
    ("asOf", "", "Blank = today in India. Set YYYY-MM-DD to test, e.g. 2026-03-01"),
]

nodes = [
    node(
        "6f0b8a52-0c1e-4c2a-9a51-1d2b3c4d5e01", "Daily 08:00 IST", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 300],
        {"rule": {"interval": [{"field": "days", "daysInterval": 1, "triggerAtHour": 8, "triggerAtMinute": 0}]}},
    ),
    node(
        "6f0b8a52-0c1e-4c2a-9a51-1d2b3c4d5e02", "Config", "n8n-nodes-base.set", 3.4, [220, 300],
        {
            "mode": "manual",
            "assignments": {
                "assignments": [
                    {"id": f"cfg-{key}", "name": key, "value": value, "type": "string"} for key, value, _ in CONFIG
                ]
            },
            "includeOtherFields": False,
            "options": {},
        },
        notes="Edit these values. " + " | ".join(f"{k}: {why}" for k, _, why in CONFIG),
        notesInFlow=False,
    ),
    node(
        "6f0b8a52-0c1e-4c2a-9a51-1d2b3c4d5e03", "Find due renewals", "n8n-nodes-base.postgres", 2.5, [440, 300],
        {
            "operation": "executeQuery",
            "query": read("sql/find_due_renewals.sql"),
            "options": {"queryReplacement": "={{ [ $json.asOf, $json.thresholds ] }}"},
        },
        notes="Postgres credential: your Supabase database (Project Settings > Database > Connection string).",
    ),
    node(
        "6f0b8a52-0c1e-4c2a-9a51-1d2b3c4d5e04", "Build email", "n8n-nodes-base.code", 2, [660, 300],
        {"mode": "runOnceForAllItems", "language": "javaScript", "jsCode": read("code/build_email.js")},
    ),
    node(
        "6f0b8a52-0c1e-4c2a-9a51-1d2b3c4d5e05", "Send renewal email", "n8n-nodes-base.emailSend", 2.1, [880, 300],
        {
            "fromEmail": "={{ $json.from }}",
            "toEmail": "={{ $json.to }}",
            "subject": "={{ $json.subject }}",
            "emailFormat": "both",
            "text": "={{ $json.text }}",
            "html": "={{ $json.html }}",
            "options": {"appendAttribution": False},
        },
        retryOnFail=True,
        maxTries=3,
        waitBetweenTries=5000,
        notes="SMTP credential. For Gmail, swap in the Gmail node (Send) with the same To, Subject and HTML message.",
    ),
    node(
        "6f0b8a52-0c1e-4c2a-9a51-1d2b3c4d5e06", "Record alert", "n8n-nodes-base.postgres", 2.5, [1100, 300],
        {
            "operation": "executeQuery",
            "query": read("sql/record_alert.sql"),
            "options": {
                "queryReplacement": "={{ [ $('Build email').item.json.policyId, $('Build email').item.json.alertType, $('Build email').item.json.dueDate ] }}"
            },
        },
        notes="Same Postgres credential as Find due renewals. Runs only for emails that were sent.",
    ),
    node(
        "6f0b8a52-0c1e-4c2a-9a51-1d2b3c4d5e07", "Read me", "n8n-nodes-base.stickyNote", 1, [-40, 20],
        {
            "width": 1180,
            "height": 220,
            "content": (
                "## InsureGuard renewal alerts\n"
                "Every day at 08:00 IST (workflow time zone Asia/Kolkata), emails one alert per active policy whose expiry "
                "is exactly 120, 90, 60 or 30 days away, unless that alert was already sent, then records it in `alerts`.\n\n"
                "**Before activating:** 1) set a Postgres credential (your Supabase database) on *Find due renewals* and "
                "*Record alert*; 2) set an SMTP credential on *Send renewal email*; 3) edit *Config* (alertTo, alertFrom, appUrl). "
                "To test with the synthetic data, set Config `asOf` to `2026-03-01` and run once. See n8n/README.md."
            ),
        },
    ),
]

connections = {
    "Daily 08:00 IST": {"main": [[{"node": "Config", "type": "main", "index": 0}]]},
    "Config": {"main": [[{"node": "Find due renewals", "type": "main", "index": 0}]]},
    "Find due renewals": {"main": [[{"node": "Build email", "type": "main", "index": 0}]]},
    "Build email": {"main": [[{"node": "Send renewal email", "type": "main", "index": 0}]]},
    "Send renewal email": {"main": [[{"node": "Record alert", "type": "main", "index": 0}]]},
}

workflow = {
    "name": "InsureGuard - Renewal alerts (120/90/60/30 days)",
    "nodes": nodes,
    "connections": connections,
    "active": False,
    "settings": {"executionOrder": "v1", "timezone": "Asia/Kolkata", "saveManualExecutions": True},
    "pinData": {},
    "tags": [],
}

out = HERE / "renewal-alerts.workflow.json"
out.write_text(json.dumps(workflow, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote", out.relative_to(HERE.parent))
