@echo off
REM ======================================================================
REM  Build "Shaha & Associates Financial Consultants.exe" (single file) with PyInstaller.
REM  Double-click this file. The finished program appears in the "dist" folder.
REM  Steps: create a private Python environment (venv) if missing, install the
REM  libraries from requirements.txt, then package the app.
REM ======================================================================
setlocal
pushd "%~dp0"

echo.
echo === 1/3  Preparing Python environment (venv) ===
REM PyQt6 needs a normal Python 3.11+. The experimental "free-threading" builds
REM (3.13t, 3.14t - sometimes the default of the "py" launcher) cannot install it.
if exist "venv\Scripts\python.exe" (
    call :python_ok "venv\Scripts\python.exe"
    if errorlevel 1 (
        echo The existing venv uses an unsuitable Python - recreating it...
        rmdir /s /q venv
    )
)
call :try_python py -3.14
call :try_python py -3.13
call :try_python py -3.12
call :try_python py -3.11
call :try_python py -3
call :try_python python
if not exist "venv\Scripts\python.exe" (
    echo.
    echo ERROR: Could not create the Python environment.
    echo Please install Python 3.11 or newer from https://www.python.org
    echo - the normal version, NOT the "free-threaded" one - and tick
    echo "Add Python to PATH" during installation.
    goto :fail
)

echo.
echo === 2/3  Installing libraries from requirements.txt ===
"venv\Scripts\python.exe" -m pip install --upgrade pip
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo === 3/3  Building the single .exe (this takes a few minutes) ===
"venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "Shaha & Associates Financial Consultants" ^
    --icon "assets\app.ico" ^
    --add-data "assets;assets" ^
    --exclude-module tkinter ^
    --exclude-module PyQt5 ^
    --exclude-module PySide6 ^
    main.py
if errorlevel 1 goto :fail

echo.
echo ======================================================================
echo  DONE.  Your program is:  dist\Shaha ^& Associates Financial Consultants.exe
echo  Copy that one file anywhere (e.g. the Desktop) and double-click to run.
echo  Your data is NOT inside the .exe - it stays in the database folder
echo  shown in Settings ^> Data ^& Backups.
echo ======================================================================
popd
if "%1"=="" pause
exit /b 0

:fail
echo.
echo BUILD FAILED - please read the messages above.
popd
if "%1"=="" pause
exit /b 1

REM ---------------------------------------------------------------------------
REM  :python_ok <python command...>   errorlevel 0 = Python 3.11+ and NOT free-threaded
:python_ok
%* -c "import sys, sysconfig; sys.exit(0 if sys.version_info >= (3, 11) and not sysconfig.get_config_var('Py_GIL_DISABLED') else 1)" >nul 2>nul
exit /b %errorlevel%

REM  :try_python <python command...>  create the venv with it, if none yet and it is suitable
:try_python
if exist "venv\Scripts\python.exe" exit /b 0
call :python_ok %*
if errorlevel 1 exit /b 0
echo Creating venv with: %*
%* -m venv venv
exit /b 0
