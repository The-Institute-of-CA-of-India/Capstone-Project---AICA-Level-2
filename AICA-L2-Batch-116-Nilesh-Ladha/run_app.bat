@echo off
REM FinSight - one-click start for Windows
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo First run: creating virtual environment and installing packages. This takes a few minutes...
    python -m venv .venv
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate.bat
)
if not exist "data\gl_transactions.xlsx" python generate_data.py
streamlit run app.py
pause
