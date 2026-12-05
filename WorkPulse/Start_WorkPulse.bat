@echo off
rem Start WorkPulse with its own Python environment (.venv).
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto run
echo.
echo   WorkPulse is not set up yet - the libraries are missing.
echo.
echo   Please double-click Install_Libraries.bat (choose option 1)
echo   or WorkPulse_Setup.bat first, then run this file again.
echo.
pause
exit /b 1
:run
start "" ".venv\Scripts\pythonw.exe" main.py %*
exit /b 0
