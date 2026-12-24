# Addendum to the development brief: version 0.3

`Development_Prompt.md` is kept exactly as first written. This addendum records the candidate's later instruction of 23 December 2026, which prevails where the two differ:

> I need you to modify the same so that it can be presented for AICA Level2 certification and need you to rebuild the project, if required using python, with all libraries installed by default and the program shall connect to Claude through n8n using webhook.

How it was applied:

1. **Claude replaces OpenAI.** Where the original brief says OpenAI, read Claude (Anthropic API). The path is unchanged: FinSight, then an authenticated n8n webhook (on the same computer, or in n8n Cloud from version 0.3.1), then the AI service, then back. The API key stays in n8n.
2. **Libraries install by default.** The start file creates a private Python environment on first run and installs every library from the bundled `wheels` folder, so no separate installation step or internet connection is needed on 64-bit Windows with Python 3.12, 3.13 or 3.14.
3. **Rebuild only where required.** The calculation engine agreed with its control totals, so it was kept. Imports, reset, backup, AI controls, the launcher and the workflow were rebuilt or strengthened. `01_Project/Change_Record_v0.3.md` lists the changes.

The runtime prompt in `Runtime_AI_Prompt.md` is unchanged and is the exact system instruction in the n8n Code node.
