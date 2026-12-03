@echo off
REM ---------------------------------------------------------------
REM  GSTR-9 Table 8A Reconciliation - start (Python installation)
REM  First run creates a virtual environment and installs packages.
REM ---------------------------------------------------------------
cd /d "%~dp0"

echo %CD% | find /I "OneDrive" >nul
if not errorlevel 1 (
    echo.
    echo WARNING: this folder is inside OneDrive:
    echo   %CD%
    echo OneDrive can keep program files "online-only" and cause errors such as
    echo "DLL load failed". Please copy this folder to e.g. C:\GSTR9Recon and run it there.
    echo.
    pause
)

where python >nul 2>nul
if errorlevel 1 (
    echo Python 3.11+ was not found. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH", or use the packaged GSTR9_8A_Reconciliation.exe.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv || goto :error
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r requirements.txt || goto :error
) else (
    call .venv\Scripts\activate.bat
)

python launcher.py
goto :eof

:error
echo.
echo Setup failed. Check your internet connection and try again.
pause
exit /b 1
