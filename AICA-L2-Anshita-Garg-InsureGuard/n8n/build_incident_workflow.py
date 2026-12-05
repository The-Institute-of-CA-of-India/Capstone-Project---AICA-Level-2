"""Build n8n/incident-intake.workflow.json from the tested SQL and Code files.

    python n8n/build_incident_workflow.py

Sources: n8n/sql/match_incident_policy.sql, n8n/sql/insert_draft_claim.sql and
n8n/code/{sample_incident_email,normalise_email,build_draft_claim}.js. The
output holds no credentials: after import, pick an IMAP credential on the
trigger, a Postgres credential on the two database nodes and an SMTP
credential on the two email nodes.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(rel: str) -> str:
    return (HERE / rel).read_text(encoding="utf-8").strip() + "\n"


def node(id_: str, name: str, type_: str, version: float, position: list[int], parameters: dict, **extra) -> dict:
    return {"parameters": parameters, "id": id_, "name": name, "type": type_, "typeVersion": version, "position": position, **extra}


def uid(n: int) -> str:
    return f"8a1c4e20-5b7d-4f3a-9c61-2e4d6f80a1{n:02d}"


CONFIG = [
    ("reviewTo", "risk-cell@example.com", "YOUR address: every email from this workflow goes here, never to an insurer"),
    ("reviewFrom", "insureguard-alerts@example.com", "Sender (must be allowed by your SMTP account)"),
    ("aiApiUrl", "http://127.0.0.1:8000", "InsureGuard AI API (services/ai-api). Use 127.0.0.1, not localhost: n8n may resolve localhost to IPv6 ::1, where the API does not listen"),
    ("appUrl", "http://localhost:3000", "InsureGuard web app, for links (blank = no links)"),
    ("subjectFilter", "incident", "Only emails whose subject contains one of these words (comma-separated; blank = all)"),
    ("defaultNotificationDays", "", "Used only if a policy has no notification period recorded (blank = ask a person)"),
    ("asOf", "", "Blank = today in India. YYYY-MM-DD to test the days-left wording"),
]

MAIL = {
    "fromEmail": "={{ $json.from }}",
    "toEmail": "={{ $json.to }}",
    "subject": "={{ $json.subject }}",
    "emailFormat": "both",
    "text": "={{ $json.text }}",
    "html": "={{ $json.html }}",
    "options": {"appendAttribution": False},
}
APPROVAL_MAIL = {k: v.replace("$json.", "$('Build draft claim').item.json.") if isinstance(v, str) else v for k, v in MAIL.items()}

nodes = [
    node(uid(1), "Incident email received", "n8n-nodes-base.emailReadImap", 2, [0, 200],
         {"mailbox": "INBOX", "postProcessAction": "read", "downloadAttachments": False, "format": "simple",
          "options": {"customEmailConfig": "[\"UNSEEN\"]"}},
         notes="IMAP credential: the mailbox that receives incident reports. Reads unread mail and marks it read."),
    node(uid(2), "Test: run with sample", "n8n-nodes-base.manualTrigger", 1, [0, 420], {}),
    node(uid(3), "Sample incident email", "n8n-nodes-base.code", 2, [220, 420],
         {"mode": "runOnceForAllItems", "language": "javaScript", "jsCode": read("code/sample_incident_email.js")}),
    node(uid(4), "Config", "n8n-nodes-base.set", 3.4, [440, 300],
         {
             "mode": "manual",
             "assignments": {"assignments": [{"id": f"cfg-{k}", "name": k, "value": v, "type": "string"} for k, v, _ in CONFIG]},
             "includeOtherFields": True,
             "include": "all",
             "options": {},
         },
         notes="Edit these values. " + " | ".join(f"{k}: {why}" for k, _, why in CONFIG)),
    node(uid(5), "Prepare email", "n8n-nodes-base.code", 2, [660, 300],
         {"mode": "runOnceForAllItems", "language": "javaScript", "jsCode": read("code/normalise_email.js")}),
    node(uid(6), "Extract incident (AI API)", "n8n-nodes-base.httpRequest", 4.2, [880, 300],
         {
             "method": "POST",
             "url": "={{ $('Config').first().json.aiApiUrl.replace(/\\/+$/, '') }}/extract-incident",
             "sendBody": True,
             "contentType": "json",
             "specifyBody": "json",
             "jsonBody": "={{ JSON.stringify($json) }}",
             "options": {"timeout": 180000},
         },
         retryOnFail=True, maxTries=2, waitBetweenTries=5000,
         notes="POST /extract-incident. Start the AI API first (see services/ai-api/README.md). No credential needed locally."),
    node(uid(7), "Match policy", "n8n-nodes-base.postgres", 2.5, [1100, 300],
         {
             "operation": "executeQuery",
             "query": read("sql/match_incident_policy.sql"),
             "options": {"queryReplacement": "={{ [ ($json.policy_reference || {}).value || '', ($json.date_of_loss || {}).value || '', $('Prepare email').item.json.message_id ] }}"},
         },
         notes="Postgres credential: your Supabase database. Always returns one row (matched or not)."),
    node(uid(8), "Build draft claim", "n8n-nodes-base.code", 2, [1320, 300],
         {"mode": "runOnceForAllItems", "language": "javaScript", "jsCode": read("code/build_draft_claim.js")},
         notes="Deadline = date of loss + notification days. All emails go to Config.reviewTo only."),
    node(uid(9), "Ready to save?", "n8n-nodes-base.if", 2.2, [1540, 300],
         {
             "conditions": {
                 "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
                 "conditions": [{"id": "cond-ready", "leftValue": "={{ $json.ready }}", "rightValue": "",
                                 "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                 "combinator": "and",
             },
             "options": {},
         }),
    node(uid(10), "Save draft claim", "n8n-nodes-base.postgres", 2.5, [1760, 200],
         {
             "operation": "executeQuery",
             "query": read("sql/insert_draft_claim.sql"),
             "options": {"queryReplacement": (
                 "={{ [ $json.claimNo, $json.policyId, $json.dateOfLoss, $json.cause, $json.location, $json.description, "
                 "$json.estimatedLoss, $json.notificationDays, $json.notificationBasis, $json.notificationDeadline, "
                 "$json.sourceRef, $json.aiExtraction ] }}"
             )},
         },
         notes="Same Postgres credential. Inserts status 'draft'; an email already saved returns no row, so no second email."),
    node(uid(11), "Email draft for approval", "n8n-nodes-base.emailSend", 2.1, [1980, 200], APPROVAL_MAIL,
         retryOnFail=True, maxTries=3, waitBetweenTries=5000,
         notes="SMTP credential. Goes to Config.reviewTo only. The intimation inside is a draft: you send it yourself."),
    node(uid(12), "Email: needs manual review", "n8n-nodes-base.emailSend", 2.1, [1760, 420], MAIL,
         retryOnFail=True, maxTries=3, waitBetweenTries=5000,
         notes="SMTP credential. No policy match, no date of loss, or no notification period: nothing is saved."),
    node(uid(13), "Read me", "n8n-nodes-base.stickyNote", 1, [-40, -120],
         {
             "width": 2200,
             "height": 280,
             "content": (
                 "## InsureGuard incident intake (draft claims)\n"
                 "Incident email -> AI API `POST /extract-incident` (date of loss, location, cause, description, estimated loss, each with its source text) "
                 "-> match the policy number in Supabase -> deadline = date of loss + the policy's notification days -> insert a claim with status **draft** "
                 "-> email YOU a draft intimation to approve.\n\n"
                 "**It never emails an insurer or broker.** Every email goes to Config `reviewTo`; you send the intimation yourself after checking it.\n\n"
                 "**Before use:** run db/migrations/003_draft_claims.sql; start the AI API; set credentials: IMAP on *Incident email received*, Postgres on "
                 "*Match policy* and *Save draft claim*, SMTP on both email nodes; edit *Config*. To test without a mailbox, click *Execute workflow* on "
                 "*Test: run with sample*. See n8n/README.md."
             ),
         }),
]

connections = {
    "Incident email received": {"main": [[{"node": "Config", "type": "main", "index": 0}]]},
    "Test: run with sample": {"main": [[{"node": "Sample incident email", "type": "main", "index": 0}]]},
    "Sample incident email": {"main": [[{"node": "Config", "type": "main", "index": 0}]]},
    "Config": {"main": [[{"node": "Prepare email", "type": "main", "index": 0}]]},
    "Prepare email": {"main": [[{"node": "Extract incident (AI API)", "type": "main", "index": 0}]]},
    "Extract incident (AI API)": {"main": [[{"node": "Match policy", "type": "main", "index": 0}]]},
    "Match policy": {"main": [[{"node": "Build draft claim", "type": "main", "index": 0}]]},
    "Build draft claim": {"main": [[{"node": "Ready to save?", "type": "main", "index": 0}]]},
    "Ready to save?": {"main": [
        [{"node": "Save draft claim", "type": "main", "index": 0}],
        [{"node": "Email: needs manual review", "type": "main", "index": 0}],
    ]},
    "Save draft claim": {"main": [[{"node": "Email draft for approval", "type": "main", "index": 0}]]},
}

workflow = {
    "name": "InsureGuard - Incident intake (draft claims for approval)",
    "nodes": nodes,
    "connections": connections,
    "active": False,
    "settings": {"executionOrder": "v1", "timezone": "Asia/Kolkata", "saveManualExecutions": True},
    "pinData": {},
    "tags": [],
}

out = HERE / "incident-intake.workflow.json"
out.write_text(json.dumps(workflow, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote", out.relative_to(HERE.parent))
