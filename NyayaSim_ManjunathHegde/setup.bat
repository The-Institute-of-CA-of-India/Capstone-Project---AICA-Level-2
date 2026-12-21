@echo off
setlocal EnableDelayedExpansion
title NyayaSim - Setup
cd /d "%~dp0"
echo.
echo  =========================================================
echo     NYAYASIM - AI-Powered Virtual Income Tax Appellate Tribunal
echo     Setup  ^|  Developed by CA Manjunath M. Hegde
echo  =========================================================
echo.

REM ---- 1. Find a compatible Python (3.10 to 3.13 preferred) ----
set "PY="
for %%V in (3.12 3.11 3.13 3.10) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo  [ERROR] Python 3.10 or later was not found.
    echo          Please install Python 3.11 or 3.12 from https://www.python.org/downloads/
    echo          and tick "Add python.exe to PATH" during installation. Then run setup.bat again.
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%I in ('!PY! -c "import sys; print(sys.version.split()[0])"') do set "PYVER=%%I"
echo  [1/5] Using Python !PYVER!  (!PY!)

REM ---- 2. Create the virtual environment ----
if not exist ".venv\Scripts\python.exe" (
    echo  [2/5] Creating virtual environment in .venv ...
    !PY! -m venv .venv
    if errorlevel 1 (
        echo  [ERROR] Could not create the virtual environment.
        pause
        exit /b 1
    )
) else (
    echo  [2/5] Virtual environment already exists.
)

REM ---- 3. Install packages ----
echo  [3/5] Installing required packages (this can take a few minutes) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo  [ERROR] Package installation failed. Please check your internet connection
    echo          and run setup.bat again. If it persists, copy the red error text above.
    pause
    exit /b 1
)

REM ---- 4. Generate the fictional demonstration documents ----
echo  [4/5] Preparing the fictional demonstration documents ...
".venv\Scripts\python.exe" demo_case.py
if errorlevel 1 (
    echo  [ERROR] The demonstration documents could not be generated.
    pause
    exit /b 1
)

REM ---- 5. Quick self-check ----
echo  [5/5] Checking that all modules load ...
".venv\Scripts\python.exe" -c "import ai_engine, document_processor, hearing_engine, report_generator, demo_case; print('       All modules loaded successfully.')"
if errorlevel 1 (
    echo  [ERROR] A module failed to load. Please see the message above.
    pause
    exit /b 1
)

echo.
echo  =========================================================
echo     SETUP COMPLETED SUCCESSFULLY
echo     Next: double-click run.bat to start NyayaSim.
echo  =========================================================
echo.
pause
