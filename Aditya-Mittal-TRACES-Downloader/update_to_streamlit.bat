@echo off
REM One-time update after switching to the browser (Streamlit) interface: installs Streamlit into the app's .venv
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
echo.
echo Done. Start the app with run.bat - it opens in your web browser.
pause
