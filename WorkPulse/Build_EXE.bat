@echo off
setlocal EnableExtensions
title WorkPulse - Build standalone EXE
cd /d "%~dp0"
set "VPY=.venv\Scripts\python.exe"
if not exist "logs" mkdir "logs"
set "BLOG=logs\build.log"
echo ===== WorkPulse build %date% %time% ===== > "%BLOG%"

if not exist "%VPY%" (
    echo [ERROR] Virtual environment not found. Run WorkPulse_Setup.bat first.
    goto err
)

echo [1/5] Installing build tools (PyInstaller)...
"%VPY%" -m pip install -r requirements.txt "pyinstaller>=6.3" >>"%BLOG%" 2>&1 || goto err

echo [2/5] Generating application icon...
"%VPY%" tools\make_icon.py >>"%BLOG%" 2>&1 || goto err

echo [3/5] Running PyInstaller - this takes 2-5 minutes...
if exist "build" rmdir /s /q "build"
if exist "dist\WorkPulse" rmdir /s /q "dist\WorkPulse"
"%VPY%" -m PyInstaller WorkPulse.spec --noconfirm --clean >>"%BLOG%" 2>&1 || goto err

echo [4/5] Preparing folder layout...
for %%D in (config database reports logs backups) do if not exist "dist\WorkPulse\%%D" mkdir "dist\WorkPulse\%%D"
xcopy /e /i /y "extension" "dist\WorkPulse\extension" >nul
copy /y "README.md" "dist\WorkPulse\" >nul
copy /y "docs\USER_MANUAL.md" "dist\WorkPulse\" >nul
copy /y "docs\TROUBLESHOOTING.md" "dist\WorkPulse\" >nul

echo [5/5] Verifying the build...
if not exist "dist\WorkPulse\WorkPulse.exe" goto err
start "" /wait "dist\WorkPulse\WorkPulse.exe" --init-db
if errorlevel 1 goto err

echo.
echo   [OK] Build complete:  dist\WorkPulse\WorkPulse.exe
echo        Copy the whole dist\WorkPulse folder to any Windows 10/11 PC - Python is NOT required.
echo.
if /i not "%~1"=="nopause" (
    start "" "dist\WorkPulse"
    pause
)
endlocal
exit /b 0

:err
echo.
echo   [ERROR] Build failed. Last lines of logs\build.log:
powershell -NoProfile -Command "Get-Content -Tail 25 '%BLOG%'" 2>nul
echo.
if /i not "%~1"=="nopause" pause
endlocal
exit /b 1
