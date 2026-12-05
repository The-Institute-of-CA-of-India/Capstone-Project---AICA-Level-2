@echo off
rem ===========================================================================
rem  InsureGuard - start everything (Windows)
rem
rem  Double-click this file, or run it from a command prompt:
rem      start-insureguard.bat            install what is missing, start all, open the browser
rem      start-insureguard.bat setup      only install / update the libraries, start nothing
rem      start-insureguard.bat reinstall  reinstall every library from scratch, then start
rem      start-insureguard.bat no-n8n     start without n8n
rem      start-insureguard.bat no-browser start without opening the browser
rem
rem  It starts, each in its own window:
rem      Web app   http://localhost:3000      (apps\web, Next.js)
rem      AI API    http://127.0.0.1:8000      (services\ai-api, FastAPI + Claude)
rem      n8n       http://localhost:5678      (only if installed, see n8n\start_n8n.ps1)
rem  The MCP server is not started here: Claude Desktop starts it itself.
rem  Stop everything with stop-insureguard.bat (or close the windows).
rem ===========================================================================
setlocal EnableExtensions EnableDelayedExpansion
title InsureGuard launcher
cd /d "%~dp0"
set "ROOT=%~dp0"
set "MODE=%~1"
set "REINSTALL="
set "NO_N8N="
set "NO_BROWSER="
if /i "%MODE%"=="reinstall" set "REINSTALL=1"
if /i "%MODE%"=="no-n8n" set "NO_N8N=1"
if /i "%MODE%"=="no-browser" set "NO_BROWSER=1"

echo.
echo  ==============================================
echo    InsureGuard - insurance programme control tower
echo  ==============================================
echo.

rem ---------------------------------------------------------------------------
echo [1/6] Checking the tools...
rem ---------------------------------------------------------------------------
where node >nul 2>&1
if errorlevel 1 (
  echo   Node.js is not installed. Install the LTS version from https://nodejs.org and run this again.
  goto :fail
)
for /f "tokens=1 delims=v." %%a in ('node -v') do set "NODE_MAJOR=%%a"
if !NODE_MAJOR! LSS 20 (
  echo   Node.js 20 or newer is needed; this computer has version !NODE_MAJOR!. Update it from https://nodejs.org
  goto :fail
)
where npm.cmd >nul 2>&1
if errorlevel 1 (
  echo   npm was not found. Reinstall Node.js from https://nodejs.org
  goto :fail
)

set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo   Python is not installed. Install Python 3.10 or newer from https://www.python.org/downloads
  echo   and tick "Add python.exe to PATH" during setup.
  goto :fail
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo   Python 3.10 or newer is needed. Update it from https://www.python.org/downloads
  goto :fail
)
for /f "delims=" %%v in ('node -v') do set "NODE_V=%%v"
for /f "delims=" %%v in ('%PY% --version') do set "PY_V=%%v"
echo   Node.js !NODE_V!, !PY_V! - OK

rem ---------------------------------------------------------------------------
echo [2/6] Checking the settings files...
rem ---------------------------------------------------------------------------
set "NEED_KEYS="
if not exist ".env" (
  copy /y ".env.example" ".env" >nul
  echo   Created .env from .env.example.
  set "NEED_KEYS=1"
)
if not exist "apps\web\.env.local" (
  copy /y "apps\web\.env.example" "apps\web\.env.local" >nul
  echo   Created apps\web\.env.local from apps\web\.env.example.
)
for %%k in (SUPABASE_URL SUPABASE_SERVICE_ROLE_KEY ANTHROPIC_API_KEY) do (
  findstr /r /c:"^%%k=..*" ".env" >nul 2>&1
  if errorlevel 1 (
    echo   %%k is empty in .env
    set "NEED_KEYS=1"
  )
)
if defined NEED_KEYS (
  echo.
  echo   Fill in SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and ANTHROPIC_API_KEY in .env
  echo   Notepad will open now. Save the file, close Notepad, then run this file again.
  start "" notepad ".env"
  goto :fail
)
echo   .env has the Supabase and Claude keys - OK

rem ---------------------------------------------------------------------------
echo [3/6] Web app libraries (apps\web)...
rem ---------------------------------------------------------------------------
set "WEB_STAMP=apps\web\node_modules\.insureguard-installed-lock.json"
set "WEB_INSTALL="
if defined REINSTALL set "WEB_INSTALL=1"
if not exist "apps\web\node_modules" set "WEB_INSTALL=1"
if not exist "%WEB_STAMP%" set "WEB_INSTALL=1"
if not defined WEB_INSTALL (
  fc /b "apps\web\package-lock.json" "%WEB_STAMP%" >nul 2>&1 || set "WEB_INSTALL=1"
)
set "WEB_CMD=install"
if defined REINSTALL set "WEB_CMD=ci"
if not exist "apps\web\node_modules" set "WEB_CMD=ci"
if defined WEB_INSTALL (
  echo   Installing the web libraries with npm. The first time this takes a few minutes...
  pushd "apps\web"
  call npm.cmd !WEB_CMD! --no-audit --no-fund
  set "NPM_ERR=!errorlevel!"
  popd
  if not "!NPM_ERR!"=="0" (
    echo   npm could not install the libraries. Check the internet connection and try again.
    goto :fail
  )
  copy /y "apps\web\package-lock.json" "%WEB_STAMP%" >nul
  echo   Web libraries installed.
) else (
  echo   Web libraries are up to date - OK
)

rem ---------------------------------------------------------------------------
echo [4/6] Python libraries (AI API and MCP server)...
rem ---------------------------------------------------------------------------
call :python_env "services\ai-api" "requirements-dev.txt" || goto :fail
call :python_env "services\mcp-server" "requirements.txt" || goto :fail

if /i "%MODE%"=="setup" (
  echo.
  echo   Setup finished. Run start-insureguard.bat to start the app.
  goto :end
)

rem ---------------------------------------------------------------------------
echo [5/6] Starting the services...
rem ---------------------------------------------------------------------------
call :port_busy 8000
if defined BUSY (
  echo   AI API      already running on port 8000
) else (
  start "InsureGuard - AI API" /D "%ROOT%services\ai-api" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"
  echo   AI API      starting  http://127.0.0.1:8000
)

call :port_busy 3000
if defined BUSY (
  echo   Web app     already running on port 3000
) else (
  start "InsureGuard - Web app" /D "%ROOT%apps\web" cmd /k "npm.cmd run dev"
  echo   Web app     starting  http://localhost:3000
)

if defined NO_N8N (
  echo   n8n         skipped
) else (
  call :port_busy 5678
  if defined BUSY (
    echo   n8n         already running on port 5678
  ) else if exist "%USERPROFILE%\n8n-app\node_modules\n8n\bin\n8n" (
    start "InsureGuard - n8n" powershell -NoExit -ExecutionPolicy Bypass -File "%ROOT%n8n\start_n8n.ps1"
    echo   n8n         starting  http://localhost:5678
  ) else (
    echo   n8n         not installed - skipped. To install it, see the comments in n8n\start_n8n.ps1
  )
)

rem ---------------------------------------------------------------------------
echo [6/6] Waiting for the web app...
rem ---------------------------------------------------------------------------
set /a TRIES=0
:wait_web
set /a TRIES+=1
set "CODE="
for /f %%c in ('curl.exe -s -o nul -w "%%{http_code}" --max-time 20 http://localhost:3000/dashboard 2^>nul') do set "CODE=%%c"
if "!CODE!"=="200" goto :web_ready
if "!CODE!"=="401" goto :web_ready
if !TRIES! GEQ 40 (
  echo   The web app did not answer within 2 minutes. Look at the "InsureGuard - Web app" window for errors.
  goto :end
)
timeout /t 3 /nobreak >nul
goto :wait_web

:web_ready
set "API_STATE=not answering yet - see its window"
for /f %%c in ('curl.exe -s -o nul -w "%%{http_code}" --max-time 5 http://127.0.0.1:8000/health 2^>nul') do if "%%c"=="200" set "API_STATE=running"
echo.
echo  ==============================================
echo    InsureGuard is running
echo  ==============================================
echo    Web app : http://localhost:3000
echo    AI API  : http://127.0.0.1:8000/docs   (!API_STATE!)
echo    n8n     : http://localhost:5678          (if started)
echo.
echo    Stop everything: double-click stop-insureguard.bat
echo  ==============================================
if not defined NO_BROWSER start "" "http://localhost:3000/dashboard"
goto :end

rem ===========================================================================
rem  :python_env <folder> <requirements file>
rem  Creates <folder>\.venv if needed and installs the requirements when they are
rem  new or have changed since the last install (a copy is kept in .venv).
rem ===========================================================================
:python_env
set "PE_DIR=%~1"
set "PE_REQ=%~2"
set "PE_STAMP=%PE_DIR%\.venv\installed-%PE_REQ%"
set "PE_INSTALL="
if defined REINSTALL (
  if exist "%PE_DIR%\.venv" rmdir /s /q "%PE_DIR%\.venv"
)
if not exist "%PE_DIR%\.venv\Scripts\python.exe" (
  echo   Creating the Python environment in %PE_DIR%\.venv ...
  %PY% -m venv "%PE_DIR%\.venv"
  if errorlevel 1 (
    echo   Could not create the Python environment in %PE_DIR%.
    exit /b 1
  )
  set "PE_INSTALL=1"
)
if not exist "%PE_STAMP%" set "PE_INSTALL=1"
if not defined PE_INSTALL (
  fc /b "%PE_DIR%\%PE_REQ%" "%PE_STAMP%" >nul 2>&1 || set "PE_INSTALL=1"
)
if defined PE_INSTALL (
  echo   Installing the libraries in %PE_DIR% ...
  "%PE_DIR%\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip
  "%PE_DIR%\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r "%PE_DIR%\%PE_REQ%"
  if errorlevel 1 (
    echo   pip could not install the libraries for %PE_DIR%. Check the internet connection and try again.
    exit /b 1
  )
  copy /y "%PE_DIR%\%PE_REQ%" "%PE_STAMP%" >nul
  echo   %PE_DIR% libraries installed.
) else (
  echo   %PE_DIR% libraries are up to date - OK
)
exit /b 0

rem  :port_busy <port>  ->  sets BUSY=1 when something is listening on that port
:port_busy
set "BUSY="
netstat -ano | findstr /r /c:":%~1 .*LISTENING" >nul 2>&1 && set "BUSY=1"
exit /b 0

:fail
echo.
echo  InsureGuard did not start. Fix the message above, then run this file again.
echo.
pause
exit /b 1

:end
echo.
if not defined NO_BROWSER pause
endlocal
exit /b 0
