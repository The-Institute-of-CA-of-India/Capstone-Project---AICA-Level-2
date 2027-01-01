@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run setup_windows.bat first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -m pip install "pyinstaller>=6,<7"
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name FinSight_AI --collect-all customtkinter --add-data "data;data" app.py
if errorlevel 1 goto fail
echo Built dist\FinSight_AI\FinSight_AI.exe. Keep the entire folder together.
echo Run the application and Load sample to verify.
pause
exit /b 0
:fail
echo Build failed. Source application remains available through run_finsight.bat.
pause
exit /b 1
