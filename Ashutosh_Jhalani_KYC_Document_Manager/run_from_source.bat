@echo off
REM Runs the app without building an .exe (after build_exe.bat has created .venv once).
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
  call .venv\Scripts\activate.bat
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)
python run_kyc_manager.py %*
