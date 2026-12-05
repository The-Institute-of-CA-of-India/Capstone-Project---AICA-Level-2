@echo off
rem ======================================================================
rem  WorkPulse - install every required Python library, one by one.
rem  Shows OK / FAILED for each package and a summary at the end.
rem ======================================================================
if /i "%~1"=="--inner" goto inner
cmd /k ""%~f0" --inner"
exit /b
:inner
setlocal EnableExtensions EnableDelayedExpansion
title WorkPulse - Install Libraries
cd /d "%~dp0"
if not exist "logs" mkdir "logs" 2>nul
set "LOG=logs\install_libraries.log"
echo ===== Install libraries %date% %time% ===== > "%LOG%"
set /a OKS=0
set /a FAILS=0
set "FAILED_LIST="

echo.
echo   ==================================================
echo      WorkPulse - Library Installer
echo   ==================================================
echo.

rem ---------------------------------------------------------------- find Python
set "PY="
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
for /f "delims=" %%v in ('%PY% --version 2^>^&1') do set "PYVER=%%v"
echo   Found %PYVER%
echo.

rem ---------------------------------------------------------------- where to install
echo   Where should the libraries be installed?
echo     [1] WorkPulse virtual environment (.venv)  - recommended
echo     [2] System Python (global, for all projects)
echo.
choice /c 12 /n /m "  Select 1-2: "
if errorlevel 2 goto useglobal

if exist ".venv\Scripts\python.exe" goto venvready
echo   Creating virtual environment .venv ...
%PY% -m venv ".venv" >>"%LOG%" 2>&1
if errorlevel 1 goto venvfail
:venvready
set "PYEXE=.venv\Scripts\python.exe"
set "TARGET=.venv (WorkPulse virtual environment)"
goto ready

:useglobal
for /f "delims=" %%p in ('%PY% -c "import sys; print(sys.executable)"') do set "PYEXE=%%p"
set "TARGET=system Python"

:ready
echo.
echo   Installing into: %TARGET%
echo   Log file       : %LOG%
echo.
echo   Upgrading pip, setuptools and wheel...
"%PYEXE%" -m pip install --upgrade pip setuptools wheel >>"%LOG%" 2>&1
if errorlevel 1 (
    echo   [WARN] pip upgrade failed - continuing with the current pip.
)
echo.
echo   ---- Required libraries ----
call :install "PySide6>=6.6"      PySide6     "Desktop user interface"
call :install "psutil>=5.9"       psutil      "Process information"
call :install "pywin32>=306"      win32api    "Windows API helpers"
call :install "pandas>=2.0"       pandas      "Data analytics / exports"
call :install "matplotlib>=3.7"   matplotlib  "Report charts"
call :install "Pillow>=10.0"      PIL         "Images and icons"
call :install "python-docx>=1.1"  docx        "Word reports"
call :install "reportlab>=4.0"    reportlab   "PDF reports"
call :install "openpyxl>=3.1"     openpyxl    "Excel exports"
call :install "requests>=2.31"    requests    "Server sync"

echo.
choice /c YN /n /m "  Also install optional tools (EXE builder, tests, central server)? [Y/N]: "
if errorlevel 2 goto summary
echo.
echo   ---- Optional libraries ----
call :install "pyinstaller>=6.3"  PyInstaller "Build WorkPulse.exe"
call :install "pytest>=8.0"       pytest      "Automated tests"
call :install "fastapi>=0.110"    fastapi     "Central server API"
call :install "uvicorn>=0.29"     uvicorn     "Central server runner"
call :install "sqlalchemy>=2.0"   sqlalchemy  "Central server database"

:summary
echo.
echo   ==================================================
echo     Installed OK : %OKS%
echo     Failed       : %FAILS%
if %FAILS% GTR 0 echo     Failed list  :%FAILED_LIST%
echo   ==================================================
if %FAILS% GTR 0 goto failhelp
if exist "tools\check_deps.py" "%PYEXE%" tools\check_deps.py --mark >nul 2>&1
echo.
echo   All libraries are ready. Next: double-click WorkPulse_Setup.bat
echo   (it will skip installing and go straight to the launch menu).
goto end

:failhelp
echo.
echo   Some libraries failed. Common fixes:
echo     - Check your internet connection / office proxy.
echo       Behind a proxy run first:  set HTTPS_PROXY=http://proxy:port
echo     - Use Python 3.12 from python.org - very new Python versions
echo       may not have ready-made packages yet.
echo     - Install "Microsoft Visual C++ Redistributable x64" from microsoft.com.
echo     - Then run this file again (already installed ones are skipped).
echo.
echo   ---- last lines of %LOG% ----
powershell -NoProfile -Command "Get-Content -Tail 20 '%LOG%'" 2>nul
goto end

rem ---------------------------------------------------------------- subroutine
rem  call :install "<pip spec>" <import name> "<description>"
:install
set "PKG=%~1"
set "MOD=%~2"
set "DESC=%~3"
<nul set /p "=   - !PKG!  [!DESC!] ... "
rem delayed expansion keeps the ">=" in the spec from acting as a redirect
echo ---- !PKG! ---->>"%LOG%"
"%PYEXE%" -m pip install "%PKG%" >>"%LOG%" 2>&1
if errorlevel 1 goto install_fail
"%PYEXE%" -c "import %MOD%" >>"%LOG%" 2>&1
if errorlevel 1 goto install_importfail
echo OK
set /a OKS+=1
exit /b 0
:install_fail
echo FAILED
set /a FAILS+=1
set "FAILED_LIST=!FAILED_LIST! %MOD%"
exit /b 1
:install_importfail
echo installed but FAILS TO LOAD
set /a FAILS+=1
set "FAILED_LIST=!FAILED_LIST! %MOD%"
exit /b 1

rem ---------------------------------------------------------------- errors
:nopython
echo   [ERROR] Python was not found.
echo   Install Python 3.12 from https://www.python.org/downloads/
echo   and tick "Add python.exe to PATH" in the installer, then run this again.
goto end

:venvfail
echo   [ERROR] Could not create the virtual environment. See %LOG%.
goto end

:end
echo.
endlocal
exit /b 0
