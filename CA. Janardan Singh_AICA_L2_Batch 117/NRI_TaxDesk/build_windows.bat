@echo off
rem Build NRI TaxDesk for Windows: dependencies, tests, EXE, self-test, installer.
rem Usage: build_windows.bat            one-folder build (recommended)
rem        build_windows.bat onefile    single EXE (slower start; no installer step)
setlocal
cd /d "%~dp0"

if not exist .venv-build\Scripts\python.exe (
    python -m venv .venv-build || goto :fail
)
set PY=.venv-build\Scripts\python.exe
%PY% -m pip install --quiet --upgrade pip || goto :fail
%PY% -m pip install --quiet -r requirements-dev.txt || goto :fail

echo Running tests...
set QT_QPA_PLATFORM=offscreen
%PY% -m pytest -q || goto :fail
set QT_QPA_PLATFORM=

set MODE=--onedir
set EXE=dist\NRI_TaxDesk\NRI_TaxDesk.exe
if /i "%~1"=="onefile" (
    set MODE=--onefile
    set EXE=dist\NRI_TaxDesk.exe
)

echo Building EXE...
%PY% -m PyInstaller --noconfirm --clean %MODE% --windowed --name NRI_TaxDesk ^
    --icon assets\NRI_TaxDesk.ico ^
    --hidden-import PyQt6.QtPrintSupport ^
    --collect-data docx --collect-data pdfminer ^
    --exclude-module pytest --exclude-module tkinter ^
    NRI_TaxDesk.py || goto :fail

echo Self-testing the EXE in a temporary data folder...
set SELFDIR=%TEMP%\NRI_TaxDesk_selftest_%RANDOM%
start "" /wait %EXE% --data-dir "%SELFDIR%" --self-test "%SELFDIR%.json"
if errorlevel 1 (
    echo EXE self-test FAILED. See "%SELFDIR%.json"
    goto :fail
)
type "%SELFDIR%.json"
echo.

if /i "%~1"=="onefile" goto :done
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if exist "%ISCC%" (
    echo Building installer...
    "%ISCC%" NRI_TaxDesk_Setup.iss || goto :fail
) else (
    echo Inno Setup 6 not found - installer step skipped.
    echo Install it, then compile NRI_TaxDesk_Setup.iss.
)

:done
echo Build completed: %EXE%
exit /b 0

:fail
echo BUILD FAILED
exit /b 1
