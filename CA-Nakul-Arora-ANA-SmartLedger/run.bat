@echo off
REM ============================================================
REM  ANA SmartLedger - Windows launcher
REM  Arora Nakul ^& Associates - aroranakul.com
REM ============================================================
title ANA SmartLedger
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found. Install Python 3.10+ from https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" during installation.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment - first run only...
    python -m venv .venv
    if errorlevel 1 ( echo [ERROR] Could not create virtual environment. & pause & exit /b 1 )
)

call ".venv\Scripts\activate.bat"

if not exist ".venv\installed-1.0.1.flag" (
    echo Installing dependencies - this takes a few minutes the first time...
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    if errorlevel 1 ( echo [ERROR] Dependency installation failed. Check your internet connection. & pause & exit /b 1 )
    echo installed> ".venv\installed-1.0.1.flag"
)

if not exist ".env" (
    echo.
    echo [INFO] No .env file found - the app will start in OFFLINE mode.
    echo        To enable Gemini: copy .env.example to .env and add your GEMINI_API_KEY.
    echo.
)

if /I "%~1"=="test" (
    python -m pytest -v
    pause
    exit /b
)

echo Starting ANA SmartLedger at http://localhost:8501 ...
python -m streamlit run app.py --server.port 8501 --browser.gatherUsageStats false
pause
