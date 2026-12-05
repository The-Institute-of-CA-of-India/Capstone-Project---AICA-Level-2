@echo off
cd /d "%~dp0"
.venv\Scripts\python -c "import truststore" >nul 2>&1 || .venv\Scripts\python -m pip install "truststore>=0.10"
.venv\Scripts\python manage.py check_now
pause
