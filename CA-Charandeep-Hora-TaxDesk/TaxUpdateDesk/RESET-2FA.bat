@echo off
cd /d "%~dp0"
.venv\Scripts\python manage.py reset_two_step
pause
