@echo off
cd /d "%~dp0"
py -3 --version >nul 2>&1 || (echo Python is not installed. See README.txt step 1. & pause & exit /b 1)
if not exist .venv py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt || (echo Installation failed. Check the internet connection. & pause & exit /b 1)
.venv\Scripts\python manage.py setup_desk || (echo Setup failed. & pause & exit /b 1)
pause
