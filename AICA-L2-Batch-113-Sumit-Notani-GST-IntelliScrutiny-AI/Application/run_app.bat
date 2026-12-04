@echo off
title GST IntelliScrutiny AI
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe

rem --- Is the app already running on port 8501? ---
set PID=
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":8501 .*LISTENING"') do set PID=%%p
if defined PID (
  echo GST IntelliScrutiny AI is already running on port 8501 ^(process %PID%^).
  choice /C RO /M "Press R to RESTART it (loads code changes), or O to just OPEN it in the browser"
  if errorlevel 2 (
    start "" http://127.0.0.1:8501
    exit /b 0
  )
  echo Stopping the running copy...
  taskkill /PID %PID% /F >nul 2>nul
  timeout /t 2 /nobreak >nul
)

rem Skip Streamlit's first-run e-mail prompt
if not exist "%USERPROFILE%\.streamlit" mkdir "%USERPROFILE%\.streamlit"
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  echo [general]> "%USERPROFILE%\.streamlit\credentials.toml"
  echo email = "">> "%USERPROFILE%\.streamlit\credentials.toml"
)
echo Starting GST IntelliScrutiny AI at http://127.0.0.1:8501  (close this window to stop)
"%PY%" -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
pause
