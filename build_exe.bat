@echo off
REM ---------------------------------------------------------------
REM  Build the standalone Windows application (no Python needed to RUN it).
REM  Needs Python 3.11+ on the BUILD computer only, once.
REM
REM    build_exe.bat           -> folder build (recommended, fast start)
REM    build_exe.bat onefile   -> single GSTR9_8A_Reconciliation.exe
REM    build_exe.bat console   -> folder build WITH the black console window (troubleshooting)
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

python -c "import sys; sys.exit(1 if 'WindowsApps' in sys.executable or 'conda' in sys.version.lower() else 0)"
if errorlevel 1 (
    echo NOTE: Microsoft Store / Anaconda Python detected. For the most reliable build,
    echo install Python from https://www.python.org/downloads/ ^(tick "Add to PATH"^).
    echo The build will continue.
    echo.
)

if not exist "gstrecon\license_config.json" (
    echo.
    echo LICENSING IS NOT SET UP: the .exe would run without trial / licence check.
    echo To enable the 7-day trial and licence keys, run license_admin\license_manager.bat
    echo and choose 1 ^(First-time setup^) before building.
    choice /C YN /M "Build WITHOUT licensing anyway"
    if errorlevel 2 exit /b 1
)

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

if not exist ".venv-build\Scripts\python.exe" (
    python -m venv .venv-build || goto :error
)
call .venv-build\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller || goto :error

echo Running tests...
python -m pytest -q || goto :error

if /I "%1"=="onefile" (set ONEFILE=1) else (set ONEFILE=)
if /I "%1"=="console" (set CONSOLE=1) else (set CONSOLE=)
pyinstaller --noconfirm --clean gstr9_recon.spec || goto :error
if /I "%1"=="onefile" (
    copy /Y "Stop_GSTR9_Tool.bat" "dist\" >nul
) else (
    copy /Y "Stop_GSTR9_Tool.bat" "dist\GSTR9_8A_Reconciliation\" >nul
)

if /I "%1"=="onefile" (
    echo.
    echo Done: dist\GSTR9_8A_Reconciliation.exe
) else (
    powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\GSTR9_8A_Reconciliation' -DestinationPath 'dist\GSTR9_8A_Reconciliation_Windows.zip'"
    echo.
    echo Done: dist\GSTR9_8A_Reconciliation\GSTR9_8A_Reconciliation.exe
    echo       dist\GSTR9_8A_Reconciliation_Windows.zip  ^(copy this zip to other PCs^)
)
pause
goto :eof

:error
echo.
echo Build failed - see the messages above.
pause
exit /b 1
