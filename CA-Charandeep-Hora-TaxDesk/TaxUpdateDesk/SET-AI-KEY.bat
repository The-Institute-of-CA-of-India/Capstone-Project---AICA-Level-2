@echo off
cd /d "%~dp0"
.venv\Scripts\python manage.py set_ai_key
pause
