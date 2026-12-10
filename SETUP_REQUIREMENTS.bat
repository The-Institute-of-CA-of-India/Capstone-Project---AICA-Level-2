@echo off
setlocal
cd /d "%~dp0"

title Challan Email Automation - Requirements Setup

echo ==================================================
echo   CHALLAN EMAIL AUTOMATION - REQUIREMENTS SETUP
echo ==================================================
echo.

REM Check that requirements.txt exists
if not exist "requirements.txt" (
    echo ERROR: requirements.txt was not found.
    echo Keep this BAT file in the same folder as requirements.txt and main.py.
    echo.
    pause
    exit /b 1
)

REM Check Python launcher
where py >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python Launcher ^(py^) was not found.
    echo Install Python 3.11 or 3.12 and select "Add Python to PATH".
    echo Download: https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

REM Create virtual environment if required
if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    py -3 -m venv .venv
    if errorlevel 1 (
        echo ERROR: Could not create the virtual environment.
        echo Check your Python installation.
        echo.
        pause
        exit /b 1
    )
)

echo.
echo Updating pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto install_error

echo.
echo Installing packages from requirements.txt...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto install_error

echo.
echo Installing Playwright Chromium browser...
".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 (
    echo.
    echo WARNING: Python packages were installed, but Chromium installation failed.
    echo Retry this command when internet is available:
    echo .venv\Scripts\python.exe -m playwright install chromium
    echo.
    pause
    exit /b 1
)

echo.
echo Checking package dependencies...
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto install_error

echo.
echo ==================================================
echo   SETUP COMPLETED SUCCESSFULLY
echo ==================================================
echo You can now start the application using START_TOOL.bat
echo or run: .venv\Scripts\python.exe main.py
echo.
pause
exit /b 0

:install_error
echo.
echo ==================================================
echo   SETUP FAILED
echo ==================================================
echo Check the error message above and verify your internet connection.
echo You can run this BAT file again after correcting the issue.
echo.
pause
exit /b 1
