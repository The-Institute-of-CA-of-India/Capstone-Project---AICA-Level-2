# Connect FinSight AI to Claude through n8n

FinSight sends a short summary of figures to n8n. n8n adds your Claude API key, calls Claude and returns the answer. FinSight never sees the key.

    FinSight  ->  n8n webhook (secret token)  ->  Claude API  ->  n8n  ->  FinSight

## Three different secrets

| Secret | Where it goes |
|---|---|
| Claude API key, created at https://platform.claude.com/ | Only in n8n, node **Claude API** |
| Webhook token, created by you in step 1 | n8n, node **FinSight local webhook**, and the FinSight start window |
| n8n API key | Not used by FinSight. Do not enter it anywhere |

A Claude.ai subscription (Pro, Max or Team) does not include API use. API calls are billed separately through the Claude Console. Set a spending limit there before testing.

## Which n8n

| Option | Use |
|---|---|
| n8n Cloud, `https://YOUR-ACCOUNT.app.n8n.cloud` | Simplest. Use fictional data: the figures also pass through n8n's servers |
| n8n on this computer | Preferred for company figures, once their use is approved. See the last section |

## 1. Create the webhook token

In Command Prompt:

    py -3 -c "import secrets; print(secrets.token_urlsafe(32))"

Treat it as a password. Keep it in your password manager.

## 2. Import the workflow

In n8n, create a new workflow, open its menu, choose **Import from File** and select `FinSight_n8n_Claude_Workflow.json`. Its name ends in **(Claude)**. If an earlier OpenAI version of this workflow exists, leave it unpublished, because both use the same webhook address.

## 3. Enter the two credentials

| Node | Credential type | Enter |
|---|---|---|
| **FinSight local webhook** | Header Auth, **new** credential | Name: `X-FinSight-Token`. Value: the token from step 1 |
| **Claude API** | Anthropic, **new** credential | API Key: your Claude API key. Leave the base URL as https://api.anthropic.com |

Never use the same credential in both nodes. Save the workflow.

## 4. Stop n8n from saving runs, then publish

n8n saves every run by default, in readable form: the figures sent, Claude's answer and the webhook token. **Importing the file does not switch this off.** Set it by hand:

1. In the workflow, open the **...** menu and choose **Settings**.
2. Set **Save failed production executions**, **Save successful production executions** and **Save manual executions** to **Do not save**. Leave **Save execution progress** off. Save.
3. Select **Publish** (called **Activate** in older versions).
4. Open the **Executions** tab. If it already lists runs, select and delete them.
5. After your first brief, check that **Executions** shows no new run. If it does, repeat these steps.

## 5. Switch it on in FinSight

1. Close FinSight if it is running. Double-click `02_Code\Start_FinSight_with_Claude.bat` and enter the token from step 1.
2. Sign in as Administrator. In **Administration**, set AI mode to **n8n + Claude**.
3. Enter the webhook URL and save:
   - n8n Cloud: `https://YOUR-ACCOUNT.app.n8n.cloud/webhook/finsight-brief`
   - This computer: `http://127.0.0.1:5678/webhook/finsight-brief`
4. Give the AI permission only to the users who need it.

FinSight accepts only these two forms of address.

## 6. Test with the fictional data

Load example files 1 to 8 first. Open **AI Insights**, choose company DEMO at 20/12/2026, open "Show the exact figures that would be sent", tick the approval and select **Generate management brief**.

The brief opens in a popup window. It works if the line under the title reads "Claude interpretation through n8n, answered by claude-opus-5-6" and a figure check is shown. Select **Export to Excel** to save a copy. The profit quoted should be 340,830 against a budget of 372,960.

## If there is no answer

FinSight shows its own rule-based insights, states the likely cause and never retries by itself.

| Message mentions | Check |
|---|---|
| Webhook token | The token is the same in FinSight and in the Header Auth credential |
| Webhook not found | The workflow is published and the address is correct |
| Workflow stopped | The Claude API key is valid, has credit and can use the model |
| Too long to answer | Try again, or lower the effort setting in **Validate and prepare**. n8n Cloud ends long requests |

With step 4 done, n8n keeps no record of past runs. To see the Claude error itself, open the workflow in n8n, select **Execute workflow**, set FinSight's address to `/webhook-test/finsight-brief`, and generate one brief. Then restore the `/webhook/` address.

## Model and cost

The workflow uses `claude-opus-5-6`. The model and its effort setting are in one line of the **Validate and prepare** node. At USD 4 per million input tokens and USD 20 per million output tokens, one brief is estimated at a few US cents. Check current prices before relying on this.

## Confidentiality

- Sent: scoped totals, reporting dates, currency, fixed group labels, the typed question and a fixed instruction on how to lay out the answer.
- Not sent: ledger lines, comments, document numbers, and customer, supplier or employee names and codes. Questions that appear to contain them are blocked. This check reduces the risk but cannot recognise every name.
- Totals are still commercially sensitive. Claude Opus 5.6 requires 30-day data retention by Anthropic. With n8n Cloud, n8n is a second outside processor. Obtain company approval, and review the terms of both, before using real figures.
- An n8n Cloud webhook can be reached from the internet. The token is its only protection. Unpublish the workflow when it is not in use, and replace the token if it may have been seen.
- n8n saves figures, answers and the webhook token unless you complete step 4. Do so before using any company figures.
- Never show the input or output of the **FinSight local webhook** node on screen or in a recording: the token is readable there. If it has been seen, create a new token and enter it in both places.

## What has been tested

- With Claude simulated: the workflow was run in n8n 2.50.19, called by the FinSight application itself.
- With the real Claude service: on 23 December 2026, five runs from FinSight on the candidate's Windows computer completed successfully in local n8n 2.50.19.
- Not tested: a call through n8n Cloud.

## To run n8n on this computer instead

With Docker Desktop running:

    docker run --rm -it --name finsight-n8n -p 127.0.0.1:5678:5678 -v finsight_n8n:/home/node/.n8n -e N8N_DIAGNOSTICS_ENABLED=false docker.n8n.io/n8nio/n8n

Open http://127.0.0.1:5678, create the owner account and follow steps 1 to 6.

References: [n8n webhook](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/), [Claude API](https://platform.claude.com/docs/en/api/messages)
