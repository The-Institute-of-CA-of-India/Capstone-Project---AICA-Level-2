@echo off
cd /d "%~dp0"
.venv\Scripts\python -m pip install -r requirements.txt || (echo Installation failed. Check the internet connection. & pause & exit /b 1)
.venv\Scripts\python manage.py migrate
echo Upgrade finished.
pause
