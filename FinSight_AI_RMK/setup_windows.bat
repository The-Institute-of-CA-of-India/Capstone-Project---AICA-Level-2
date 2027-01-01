@echo off
cd /d "%~dp0"
echo FinSight AI - create virtual environment and install dependencies
if not exist ".venv\Scripts\python.exe" (
 where py >nul 2>nul
 if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
)
if not exist ".venv\Scripts\python.exe" (
 echo Python 3.11 or 3.12 is recommended. Install Python and try again.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
 echo Dependency installation failed. Check Internet access and Python version.
 pause
 exit /b 1
)
echo Setup complete. Run run_finsight.bat or run_with_gemini.bat.
pause
