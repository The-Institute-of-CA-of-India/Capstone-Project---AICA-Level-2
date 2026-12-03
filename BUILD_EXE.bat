@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (
  echo Run INSTALL_AND_RUN.bat first.
  pause
  exit /b 1
)
call .venv\Scripts\activate
py -m PyInstaller --noconfirm --clean --onefile --windowed --name 26AS_Reconciliation_Studio --collect-all fitz --collect-all pymupdf --hidden-import=pytesseract --hidden-import=PIL app\main.py
if errorlevel 1 echo Build failed. Review the PyInstaller output above.
if not errorlevel 1 echo Executable created in dist\26AS_Reconciliation_Studio.exe
pause
