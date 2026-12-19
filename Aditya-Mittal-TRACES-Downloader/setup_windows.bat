@echo off
REM One-time setup on a Windows 10/11 PC (Python 3.10+ from python.org must be installed,
REM with "Add python.exe to PATH" ticked).
cd /d "%~dp0"
python -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :err
REM Google Chrome is used by default; this also fetches a fallback Chromium.
python -m playwright install chromium
python main.py --template "%USERPROFILE%\Documents\Client_Credentials.xlsx"
echo.
echo Setup complete. A blank client master was saved to Documents\Client_Credentials.xlsx
echo Start the program with run.bat
pause
exit /b 0
:err
echo Setup failed - see messages above.
pause
exit /b 1
