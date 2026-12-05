@echo off
rem run.bat - OpenTally ko Windows par chalane ka self-healing launcher (P8).
rem   run.bat               app build karke Electron desktop shell chalata hai
rem   run.bat run           same as default: self-heal + build + launch app
rem   run.bat smoke         headless smoke check (window + 29 actions verify)
rem   run.bat test          typecheck + unit/integration test suite
rem   run.bat diagnose      machine readiness check (Node, npm, deps, dist, .env)
rem   run.bat repair        dependencies aur dist bundle dobara install/build karta hai
rem   flags: --rebuild (node_modules mitao aur npm ci chalao)  --yes (no pause, CI/agent safe)

setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
chcp 65001 >nul

rem IDE terminals (VS Code / Antigravity / Cursor) ELECTRON_RUN_AS_NODE=1 set karte hain;
rem isko clear karna zaroori hai warna Electron plain Node ban kar app.disableHardwareAcceleration par crash hota hai.
set "ELECTRON_RUN_AS_NODE="

set "MODE=run"
set "REBUILD=0"
set "AUTO_YES=0"

:parse_args
if "%~1"=="" goto args_done
if /i "%~1"=="run" (
  set "MODE=run"
) else if /i "%~1"=="smoke" (
  set "MODE=smoke"
) else if /i "%~1"=="test" (
  set "MODE=test"
) else if /i "%~1"=="diagnose" (
  set "MODE=diagnose"
) else if /i "%~1"=="repair" (
  set "MODE=repair"
) else if /i "%~1"=="--rebuild" (
  set "REBUILD=1"
) else if /i "%~1"=="--yes" (
  set "AUTO_YES=1"
) else if /i "%~1"=="-y" (
  set "AUTO_YES=1"
) else if /i "%~1"=="help" (
  goto show_help
) else if /i "%~1"=="--help" (
  goto show_help
) else if /i "%~1"=="-h" (
  goto show_help
) else (
  echo   [FAIL] Unknown argument: %~1
  goto show_help_err
)
shift
goto parse_args

:args_done
if not exist "logs" mkdir "logs" >nul 2>&1

rem ---- Step 1: Node.js >= 22.19 dhoondhna aur verify karna ----------------------
call :find_node
if errorlevel 1 goto fail_pause

if /i "%MODE%"=="diagnose" goto do_diagnose

rem ---- Step 2: --rebuild ya missing node_modules ko heal karna ----------------
if "%REBUILD%"=="1" (
  echo   [HEAL] --rebuild: removing node_modules and apps\desktop\dist...
  if exist "node_modules" rmdir /s /q "node_modules"
  if exist "apps\desktop\dist" rmdir /s /q "apps\desktop\dist"
)

if /i "%MODE%"=="repair" (
  echo   [HEAL] Running clean dependency install and desktop build...
  if exist "apps\desktop\dist" rmdir /s /q "apps\desktop\dist"
  call npm ci
  if errorlevel 1 (
    echo   [FAIL] npm ci failed.
    goto fail_pause
  )
  call npm run desktop:build
  if errorlevel 1 (
    echo   [FAIL] desktop:build failed.
    goto fail_pause
  )
  echo   [ OK ] Repair complete.
  goto finish_ok
)

call :ensure_deps
if errorlevel 1 goto fail_pause

if /i "%MODE%"=="test" goto do_test
if /i "%MODE%"=="smoke" goto do_smoke
goto do_run

:do_run
echo   [RUN ] Building OpenTally desktop bundle...
call npm run desktop:build
if errorlevel 1 (
  echo   [FAIL] desktop:build failed.
  goto fail_pause
)
if not exist "apps\desktop\dist\main.cjs" (
  echo   [FAIL] apps\desktop\dist\main.cjs was not produced by desktop:build.
  goto fail_pause
)
echo   [RUN ] Launching OpenTally...
call "node_modules\.bin\electron.cmd" apps\desktop\dist\main.cjs
set "APP_EXIT=!ERRORLEVEL!"
if not "!APP_EXIT!"=="0" (
  echo   [FAIL] OpenTally exited with code !APP_EXIT!.
  goto fail_with_code
)
echo   [ OK ] OpenTally closed cleanly.
goto finish_ok

:do_smoke
echo   [RUN ] Building OpenTally desktop bundle...
call npm run desktop:build
if errorlevel 1 (
  echo   [FAIL] desktop:build failed.
  goto fail_pause
)
echo   [RUN ] Running Electron smoke test...
call "node_modules\.bin\electron.cmd" apps\desktop\dist\main.cjs --smoke
set "APP_EXIT=!ERRORLEVEL!"
if not "!APP_EXIT!"=="0" (
  echo   [FAIL] Smoke test failed with exit code !APP_EXIT!.
  goto fail_with_code
)
echo   [ OK ] Smoke test passed.
goto finish_ok

:do_test
echo   [RUN ] Running typecheck...
call npm run typecheck
if errorlevel 1 (
  echo   [FAIL] TypeScript typecheck failed.
  goto fail_pause
)
echo   [RUN ] Running test suite...
call npm test
if errorlevel 1 (
  echo   [FAIL] Test suite failed.
  goto fail_pause
)
echo   [ OK ] Typecheck and test suite passed.
goto finish_ok

:do_diagnose
echo   [INFO] OpenTally diagnostics
set "DIAG_FAIL=0"
echo   [ OK ] Node.js %NODE_VER% (%NODE_EXE%)
call npm --version >nul 2>&1
if errorlevel 1 (
  echo   [FAIL] npm not found in PATH.
  set "DIAG_FAIL=1"
) else (
  for /f "delims=" %%V in ('call npm --version') do echo   [ OK ] npm %%V
)
if exist "node_modules\.bin\electron.cmd" (
  echo   [ OK ] node_modules and electron.cmd present
) else (
  echo   [WARN] node_modules or electron.cmd missing. Run: run.bat repair
  set "DIAG_FAIL=1"
)
if exist "apps\desktop\dist\main.cjs" (
  echo   [ OK ] apps\desktop\dist\main.cjs present
) else (
  echo   [WARN] apps\desktop\dist\main.cjs not built yet (auto-builds on run)
)
if exist ".env" (
  echo   [ OK ] .env present ^(values not inspected^)
) else (
  echo   [INFO] .env not present ^(optional; only needed to prefill AI Setup from .env.example^)
)
if "!DIAG_FAIL!"=="1" (
  echo   [FAIL] Diagnostics found issues.
  set "APP_EXIT=1"
  goto fail_with_code
)
echo   [ OK ] Diagnostics passed.
goto finish_ok

:find_node
set "NODE_EXE="
set "NODE_VER="
where node >nul 2>&1
if not errorlevel 1 (
  for /f "delims=" %%P in ('where node') do (
    if not defined NODE_EXE set "NODE_EXE=%%P"
  )
)
if not defined NODE_EXE if exist "%ProgramFiles%\nodejs\node.exe" set "NODE_EXE=%ProgramFiles%\nodejs\node.exe"
if not defined NODE_EXE if exist "%LOCALAPPDATA%\Programs\nodejs\node.exe" set "NODE_EXE=%LOCALAPPDATA%\Programs\nodejs\node.exe"

if not defined NODE_EXE (
  echo   [FAIL] Node.js ^>= 22.19 was not found.
  echo   How to fix:
  echo     1. Install Node.js LTS ^(22.19+^) from https://nodejs.org/
  echo        or run: winget install OpenJS.NodeJS.LTS --scope user
  echo     2. Open a new terminal and run run.bat again.
  exit /b 1
)

for /f "delims=" %%V in ('call "%NODE_EXE%" -p "process.versions.node"') do set "NODE_VER=%%V"
"%NODE_EXE%" -e "const [maj,min]=process.versions.node.split('.').map(Number); process.exit(maj>22 || (maj===22 && min>=19) ? 0 : 1)"
if errorlevel 1 (
  echo   [FAIL] Node.js %NODE_VER% is older than required ^>= 22.19.
  echo   How to fix: upgrade Node.js to 22.19+ from https://nodejs.org/
  exit /b 1
)
exit /b 0

:ensure_deps
set "NEED_INSTALL=0"
if not exist "node_modules" set "NEED_INSTALL=1"
if not exist "node_modules\.package-lock.json" set "NEED_INSTALL=1"
if not exist "node_modules\.bin\electron.cmd" set "NEED_INSTALL=1"

if "%NEED_INSTALL%"=="1" (
  echo   [HEAL] Installing dependencies from package-lock.json ^(npm ci^)...
  call npm ci
  if errorlevel 1 (
    echo   [FAIL] npm ci failed. Check network/lockfile and try: run.bat repair
    exit /b 1
  )
)
exit /b 0

:show_help
echo OpenTally launcher ^(Windows^)
echo   run.bat               Build and launch the OpenTally desktop app
echo   run.bat run           Same as default
echo   run.bat smoke         Build and run headless Electron smoke check
echo   run.bat test          Run TypeScript typecheck and Vitest suite
echo   run.bat diagnose      Check Node.js, npm, dependencies, and build state
echo   run.bat repair        Clean build and run npm ci + desktop:build
echo   Flags: --rebuild      Remove node_modules and dist before running
echo          --yes          Non-interactive mode ^(no pause on failure^)
exit /b 0

:show_help_err
call :show_help
set "APP_EXIT=1"
goto fail_with_code

:fail_pause
set "APP_EXIT=1"
:fail_with_code
if "%AUTO_YES%"=="0" pause
exit /b %APP_EXIT%

:finish_ok
exit /b 0
