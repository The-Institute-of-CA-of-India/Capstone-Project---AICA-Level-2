@echo off
cd /d "%~dp0"
echo Installing Split Mate dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Dependency installation failed. Check Python and internet connectivity.
    pause
    exit /b 1
)
python main.py
if errorlevel 1 pause
