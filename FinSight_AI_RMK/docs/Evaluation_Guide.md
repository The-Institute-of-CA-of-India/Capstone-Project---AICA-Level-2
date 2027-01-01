# Evaluator quick start
1. Extract the folder. On Windows install Python 3.11 or 3.12 and execute setup_windows.bat in the extracted directory, then run_finsight.bat.
2. Load the fictional sample; review validation, calculations, risk and what-if. The supplied data workbook and formula master are in data/.
3. AI review is optional. Enter your own authorized Gemini key via run_with_gemini.bat or the masked FinSight_Gemini_Connect.py utility (use the virtual-environment Python). Approve only after verifying the narrative. The offline note can also be reviewed and approved.
4. Export PDF/Excel; example outputs are in examples/. Run test_windows.bat. The included build_windows.bat can build an executable locally; do not assume an EXE has been supplied.
5. Optional n8n: import the original inactive template, or the credential-free reconstructed Gmail template. Configure Gmail OAuth on your n8n account, use an authorized recipient, map subject and message to the Code node fields subject and reportText, enable only that configured send node, and use the webhook test listener. Use the exact POST test URL in FinSight Export. The payload is approved JSON, not a binary PDF attachment.
6. View the PowerPoint in presentation/ and the separately submitted MP4 link.

## Project submission
ICAI AICA Level 2 handbook, p. 6 and Annexure D pp. 25–28: fork the target repository, upload this project folder, commit, create pull request. Submit the mandatory evaluation form with the requested project and video links. Video: unlisted YouTube or Google Drive MP4, with viewer access for anyone with the link. Do not upload raw recordings, API keys, session URLs or private client data to the public repository.
Target: https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2
Form: https://forms.gle/cucnBGn34bVHFaxt9
