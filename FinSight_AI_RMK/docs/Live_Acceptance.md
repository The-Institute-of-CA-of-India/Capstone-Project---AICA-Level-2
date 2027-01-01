# Live acceptance and evidence
Participant: RMK | AICA Level 2 individual capstone

## Participant-reported Windows checks (30–31 December 2026)
- Extracted and installed the application; opened the GUI and loaded the fictional Zenith Precision Components sample.
- Observed the dashboard, 76 reconciliation checks, risk assessment and what-if estimates.
- Tested the Gemini API connection and received a narrative interpretation.
- Confirmed the CA review; exported approved management PDF and analysis Excel. The example files in this repository are the actual user-provided exports with the offline note.
- Imported the n8n workflow, received the approved JSON test payload and obtained Code node status accepted.
- Configured a Gmail send node with an authorized recipient and received the complete report text at the participant’s mailbox. The original email node template shipped inactive. The Gmail template is reconstructed for safe reuse without account details; it is not the actual cloud account export or a tested replacement.
- Recorded a face-and-screen demonstration, then reviewed the combined edited MP4 (15 minutes 13 seconds).

## Independent automated tests
22 unit and acceptance tests, including the 138 formula comparisons and 76 reconciliation checks on the supplied sample. External API/webhook calls are mocked. A Windows executable was not independently built or verified. See Test_Results.txt.

## Safety and reuse
No credentials, account-specific addresses, webhook token, internal account URL, venv or cloud workflow execution logs are included. Configure your own Gmail credential and recipient, and leave the workflow unpublished while using a temporary test listener and fictional data. For real deployments implement authenticated HTTPS, authorized recipients, access controls and professional review. The payload approval label records user confirmation and is not proof of an authenticated CA identity. Do not rely on AI commentary without review.
