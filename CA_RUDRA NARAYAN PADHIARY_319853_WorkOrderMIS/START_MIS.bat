@echo off
setlocal EnableExtensions
title WO MIS - Development and Testing
cd /d "%~dp0"
set "ROOT=%~dp0"
set "PORT=8080"
set "URL=http://localhost:%PORT%"

:menu
cls
echo ================================================================
echo   WORK ORDER / SERVICE ORDER MIS DASHBOARD
echo   Development and Testing Launcher
echo ================================================================
echo.
echo   1. Start MIS app            (development - data kept in this browser)
echo   2. Start MIS app with DEMO data   (fictitious data for training/testing)
echo   3. Run automated test suite (opens in browser, 60 checks)
echo   4. Run full end-to-end tests      (needs Node.js - saves a test report)
echo   5. Package app for deployment     (creates a ZIP in the dist folder)
echo   6. Open README / developer guide
echo   7. Stop local server
echo   0. Exit
echo.
set "CH="
set /p "CH=  Choose an option and press Enter: "
if "%CH%"=="1" goto app
if "%CH%"=="2" goto demo
if "%CH%"=="3" goto tests
if "%CH%"=="4" goto e2e
if "%CH%"=="5" goto package
if "%CH%"=="6" goto readme
if "%CH%"=="7" goto stop
if "%CH%"=="0" goto end
goto menu

:app
call :server || goto menu
start "" "%URL%/app/index.html"
echo.
echo   App opened at %URL%/app/index.html
echo   In local development the shared claude.ai database is not used;
echo   entries are saved in this browser only.
pause
goto menu

:demo
call :server || goto menu
start "" "%URL%/app/demo.html"
echo.
echo   Demo opened at %URL%/app/demo.html
echo   Demo data is fictitious and stored separately from real data.
echo   Use the "Reset demo data" button at the top of the page to start again.
pause
goto menu

:tests
call :server || goto menu
start "" "%URL%/tests/test.html"
echo.
echo   Test suite opened at %URL%/tests/test.html
echo   Results appear in the panel on the right: green = all passed.
pause
goto menu

:e2e
where node >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Node.js is not installed. Install the LTS version from https://nodejs.org
  echo   and run this option again. Option 3 runs the same checks without Node.js.
  pause
  goto menu
)
call :server || goto menu
echo.
echo   [1/3] Checking JavaScript syntax...
set "SYNERR=0"
for %%f in ("%ROOT%app\js\*.js") do (
  node --check "%%f" >nul 2>&1 || (echo     Syntax error in %%~nxf & set "SYNERR=1")
)
if "%SYNERR%"=="0" echo     All source files OK
echo   [2/3] Preparing test tools...
pushd "%ROOT%tests"
if not exist "node_modules\playwright-core" (
  call npm install --no-audit --no-fund
  if errorlevel 1 (
    echo     npm install failed - check your internet connection or proxy.
    popd
    pause
    goto menu
  )
)
echo   [3/3] Running browser tests using Microsoft Edge or Chrome...
node e2e.js %URL%
set "RC=%ERRORLEVEL%"
popd
if exist "%ROOT%tests\e2e-results\report.html" start "" "%ROOT%tests\e2e-results\report.html"
echo.
if "%RC%"=="0" (echo   RESULT: ALL TESTS PASSED) else (echo   RESULT: SOME TESTS FAILED - see the report)
pause
goto menu

:package
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set "STAMP=%%i"
set "OUTDIR=%ROOT%dist\WO_MIS_App_%STAMP%"
if not exist "%ROOT%dist" mkdir "%ROOT%dist"
robocopy "%ROOT%app" "%OUTDIR%" /E /XF demo.html /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo   Copy failed.
  pause
  goto menu
)
powershell -NoProfile -Command "Compress-Archive -Path '%OUTDIR%\*' -DestinationPath '%OUTDIR%.zip' -Force"
echo.
echo   Package created:
echo     %OUTDIR%.zip
echo   It contains index.html, app.css and the js folder - the files that make up
echo   the published app. See README section "Deploying changes".
start "" "%ROOT%dist"
pause
goto menu

:readme
start "" notepad "%ROOT%README.md"
goto menu

:stop
taskkill /fi "WINDOWTITLE eq WO MIS Server*" /t /f >nul 2>&1
echo   Local server stopped.
timeout /t 2 >nul
goto menu

:end
endlocal
exit /b 0

rem ---------------------------------------------------------------
rem Starts the local web server once; returns 1 if it cannot start.
:server
netstat -an | find ":%PORT% " | find "LISTENING" >nul 2>&1
if not errorlevel 1 exit /b 0
python -c "import sys; sys.exit(0 if sys.version_info >= (3,7) else 1)" >nul 2>&1
if not errorlevel 1 (
  start "WO MIS Server" /min python -m http.server %PORT% --bind 127.0.0.1 --directory "%ROOT%."
) else (
  start "WO MIS Server" /min powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%tools\serve.ps1" -Root "%ROOT%." -Port %PORT%
)
set /a TRIES=0
:waitloop
timeout /t 1 >nul
netstat -an | find ":%PORT% " | find "LISTENING" >nul 2>&1
if not errorlevel 1 exit /b 0
set /a TRIES+=1
if %TRIES% lss 12 goto waitloop
echo.
echo   The local server did not start on port %PORT%.
echo   Another program may be using it: change PORT near the top of this file.
pause
exit /b 1
