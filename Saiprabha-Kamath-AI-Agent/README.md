\# AI Agent: Calendar and Email Assistant with Human Approval

AICA Level 2 Capstone Project by Saiprabha Kamath



Video demo: https://drive.google.com/file/d/1_rCvvQWBKwhha1qghle0NoIKwFJFTW5h/view?usp=drive_link



Windows installer: installer/AIAgent-Setup.exe (about 75 MB). Backup download: https://drive.google.com/file/d/1D-L59xrNKIvLtLhAmwR1-5DLQMAs3A47/view?usp=drive_link



\## What it does

You type a request in plain English. Google Gemini works out what you want and

proposes an action. Nothing is created or sent until a human clicks Approve.

Every decision is saved in an approval log.



\## How it is built

\- AI engine: Gemini returns the action in a fixed format.

\- Approval gate: code, not the AI, enforces approval. Each approval is single-use.

\- Tools: Google Calendar (check, create) and Gmail (draft, send).

\- Screen: a web page (Streamlit) with Approve and Reject buttons.

\- Packaged as a Windows installer with PyInstaller and Inno Setup.



\## Folders

\- installer/  Windows installer (AIAgent-Setup.exe)

\- source/  code, build files, requirements.txt

\- docs/  project document, handover note, screenshots



\## Run from source (Python 3.13)

&#x20;   pip install -r source/requirements.txt

&#x20;   python -m streamlit run source/web_app.py



You need a free Gemini key (aistudio.google.com/apikey) and a Google

credentials.json. On first run, the app asks for both.



\## Not included, by design

API keys, Google credentials, login tokens and the author's approval log.

