@echo off
rem Keep this window open whatever happens (re-launch inside cmd /k when double-clicked)
if /i "%~1"=="--inner" goto inner
cmd /k ""%~f0" --inner"
exit /b
:inner
setlocal EnableExtensions
title WorkPulse - Setup and Launcher
cd /d "%~dp0"

set "VENV=.venv"
set "VPY=.venv\Scripts\python.exe"
set "VPYW=.venv\Scripts\pythonw.exe"
if not exist "logs" mkdir "logs" 2>nul
set "LOG=logs\setup.log"
echo ===== WorkPulse setup %date% %time% ===== > "%LOG%"

echo.
echo   ==================================================
echo      WorkPulse  -  Setup ^& Launcher
echo   ==================================================
echo.

rem ---------------------------------------------------------------- 0. sanity
if not exist "main.py" goto notextracted
if not exist "workpulse\__init__.py" goto notextracted
echo "%CD%" | find /i "\AppData\Local\Temp\" >nul && goto notextracted

rem ---------------------------------------------------------------- 1. Python
echo [1/6] Looking for Python...
set "PY="
rem Prefer well-supported versions through the py launcher
for %%V in (3.12 3.13 3.11 3.10) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
)
if not defined PY (
    python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY goto nopython
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >>"%LOG%" 2>&1
if errorlevel 1 goto oldpython
for /f "delims=" %%v in ('%PY% --version 2^>^&1') do echo       using %%v  [%PY%]
%PY% -c "import sys; sys.exit(0 if sys.version_info < (3, 14) else 1)" >nul 2>&1
if errorlevel 1 (
    echo       [WARN] This Python is very new. If installation fails, install Python 3.12 from python.org.
)

rem ---------------------------------------------------------------- 2. venv
echo [2/6] Preparing virtual environment...
if exist "%VPY%" (
    "%VPY%" -c "import sys" >nul 2>&1
    if errorlevel 1 (
        echo       existing .venv is broken - recreating
        rmdir /s /q "%VENV%"
    )
)
if not exist "%VPY%" (
    %PY% -m venv "%VENV%" >>"%LOG%" 2>&1
    if errorlevel 1 goto venvfail
    echo       created .venv
) else (
    echo       using existing .venv
)

rem ---------------------------------------------------------------- 3. packages
echo [3/6] Checking packages...
"%VPY%" tools\check_deps.py >>"%LOG%" 2>&1
if not errorlevel 1 (
    echo       already installed - skipping
    goto verify
)
echo       installing packages - first run can take 3-10 minutes, please wait...
"%VPY%" -m pip install --upgrade pip >>"%LOG%" 2>&1
"%VPY%" -m pip install -r requirements.txt >>"%LOG%" 2>&1
if errorlevel 1 goto pipfail
"%VPY%" tools\check_deps.py --mark >nul 2>&1
echo       packages installed

:verify
rem ---------------------------------------------------------------- 4. verify
echo [4/6] Verifying installation...
"%VPY%" -c "import PySide6, psutil, docx, reportlab, openpyxl, matplotlib, pandas, requests, PIL" >>"%LOG%" 2>&1
if errorlevel 1 goto importfail
echo       all imports OK

rem ---------------------------------------------------------------- 5. folders
echo [5/6] Creating folders...
for %%D in (config database reports logs backups assets) do if not exist "%%D" mkdir "%%D"
echo       config  database  reports  logs  backups

rem ---------------------------------------------------------------- 6. database
echo [6/6] Initialising database...
"%VPY%" main.py --init-db >>"%LOG%" 2>&1
if errorlevel 1 goto dbfail
echo       database ready

:menu
echo.
echo   What would you like to do?
echo     [1] Launch WorkPulse
echo     [2] Launch WorkPulse with a debug console (shows errors)
echo     [3] Diagnose problems (writes logs\diagnose.txt)
echo     [4] Build standalone WorkPulse.exe
echo     [5] Run automated tests
echo     [6] Generate sample reports
echo     [7] Exit
echo.
choice /c 1234567 /n /m "  Select 1-7: "
set "SEL=%errorlevel%"
if "%SEL%"=="1" goto launch
if "%SEL%"=="2" goto debug
if "%SEL%"=="3" goto diagnose
if "%SEL%"=="4" goto build
if "%SEL%"=="5" goto tests
if "%SEL%"=="6" goto samples
goto end

:launch
echo.
echo   Starting WorkPulse... the window opens in a few seconds.
echo   It also lives in the system tray (bottom-right, click the ^^ arrow).
echo   If nothing appears, choose option 2 or 3.
if exist "%VPYW%" (
    start "" "%VPYW%" main.py
) else (
    start "" "%VPY%" main.py
)
goto menu

:debug
echo.
echo   Running WorkPulse in this window. Errors will be printed below.
echo   Close the WorkPulse window or use tray - Quit to return here.
echo.
"%VPY%" main.py
echo.
echo   WorkPulse exited with code %errorlevel%.
goto menu

:diagnose
echo.
"%VPY%" main.py --diagnose
echo.
echo   Send the file logs\diagnose.txt if you need help.
start "" notepad "logs\diagnose.txt"
goto menu

:build
call Build_EXE.bat nopause
goto menu

:tests
echo   Installing test tools...
"%VPY%" -m pip install -r requirements-dev.txt >>"%LOG%" 2>&1
"%VPY%" -m pytest -q tests
goto menu

:samples
"%VPY%" tools\generate_sample_reports.py samples
if not errorlevel 1 start "" "samples"
goto menu

rem ---------------------------------------------------------------- errors
:notextracted
echo   [ERROR] WorkPulse files not found next to this script.
echo.
echo   You are probably running it from INSIDE the zip file.
echo   Right-click WorkPulse.zip - "Extract All..." - open the extracted
echo   WorkPulse folder - then double-click WorkPulse_Setup.bat again.
goto stop

:nopython
echo   [ERROR] Python was not found.
echo.
echo   1. Download Python 3.12 from https://www.python.org/downloads/
echo   2. In the installer tick "Add python.exe to PATH", then Install.
echo   3. Close this window and run WorkPulse_Setup.bat again.
echo.
echo   If the Microsoft Store opens instead: Windows Settings - Apps -
echo   Advanced app settings - App execution aliases - turn OFF python.exe and python3.exe.
goto stop

:oldpython
echo   [ERROR] Python 3.10 or newer is required. Install Python 3.12 from python.org.
goto stop

:venvfail
echo   [ERROR] Could not create the virtual environment.
goto showlog

:pipfail
echo   [ERROR] Package installation failed.
echo   Common causes: no internet, office proxy/firewall, or a Python version
echo   that is too new for the packages - Python 3.12 is recommended.
goto showlog

:importfail
echo   [ERROR] A package is installed but fails to load.
echo   Fix: delete the .venv folder and run this script again.
echo   If it still fails, install "Microsoft Visual C++ Redistributable x64" from microsoft.com.
goto showlog

:dbfail
echo   [ERROR] Database initialisation failed.
goto showlog

:showlog
echo.
echo   ---- last lines of logs\setup.log ----
powershell -NoProfile -Command "Get-Content -Tail 25 'logs\setup.log'" 2>nul
echo   --------------------------------------
goto stop

:stop
echo.
echo   Fix the problem above, then run WorkPulse_Setup.bat again.
endlocal
exit /b 1

:end
endlocal
exit /b 0
