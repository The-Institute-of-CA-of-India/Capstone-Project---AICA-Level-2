@echo off
setlocal EnableDelayedExpansion
title Sahakar Audit Grade v1.0.2 - launcher
cd /d "%~dp0"
echo ==========================================================
echo  Sahakar Audit Grade v1.0.2  (DEMONSTRATION MODE by default)
echo  AI-assisted CAMELSC audit classification workbench - UCBs
echo ==========================================================
echo.
rem ---- 1. Python present? ----------------------------------------------
set PY=
where py >nul 2>&1 && set PY=py -3
if "!PY!"=="" ( where python >nul 2>&1 && set PY=python )
if "!PY!"=="" (
  echo [ERROR] Python 3.11 or later was not found on PATH.
  echo         Install it from https://www.python.org/downloads/windows/ and tick "Add python.exe to PATH".
  pause & exit /b 1
)
rem ---- 2. Version >= 3.11? ---------------------------------------------
!PY! -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python 3.11 or later is required. Found:
  !PY! --version
  pause & exit /b 1
)
for /f "tokens=*" %%v in ('!PY! --version') do echo [OK] %%v
rem ---- 3. Virtual environment --------------------------------------------
if not exist ".venv\Scripts\python.exe" (
  echo [..] Creating virtual environment .venv
  !PY! -m venv .venv
  if errorlevel 1 ( echo [ERROR] Could not create the virtual environment. & pause & exit /b 1 )
)
set VPY=.venv\Scripts\python.exe
rem ---- 4. Dependencies ---------------------------------------------------
"%VPY%" -c "import streamlit, pandas, openpyxl, docx, pdfplumber, plotly, anthropic, pytest" >nul 2>&1
if errorlevel 1 (
  echo [..] Installing dependencies from requirements.txt - first run takes a few minutes
  "%VPY%" -m pip install --upgrade pip >nul
  "%VPY%" -m pip install -r requirements.txt
  if errorlevel 1 ( echo [ERROR] pip install failed. Check the internet connection / proxy and re-run. & pause & exit /b 1 )
) else ( echo [OK] Dependencies present )
rem ---- 5. Optional self-test ---------------------------------------------
if /i "%~1"=="--test" (
  echo [..] Running the regression test suite
  "%VPY%" -m pytest tests -q
  if errorlevel 1 ( echo [WARN] Some tests failed - see above. & pause )
)
rem ---- 6. Launch --------------------------------------------------------
echo [..] Starting Streamlit. The app opens at http://localhost:8501 - close this window to stop it.
echo      Data stays on this computer unless you supply an API key and confirm each AI transmission.
"%VPY%" -m streamlit run app.py --server.headless false --browser.gatherUsageStats false
pause
