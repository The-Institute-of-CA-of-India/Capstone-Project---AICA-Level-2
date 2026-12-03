@echo off
REM Licence Manager - for the vendor only. Never give the license_admin folder to clients.
cd /d "%~dp0\.."
if exist ".venv-build\Scripts\python.exe" (
    .venv-build\Scripts\python.exe license_admin\license_manager.py
) else if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe license_admin\license_manager.py
) else (
    python license_admin\license_manager.py
)
pause
