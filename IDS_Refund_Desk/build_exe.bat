@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt || goto :fail
python -m PyInstaller --onefile --windowed --collect-all customtkinter --add-data "certificate_template.docx;." --name IDSRefundChecker ids_refund_checker.py || goto :fail
echo.
echo Done. The exe is in the dist folder.
pause
exit /b 0
:fail
echo Build failed. Read the message above.
pause
exit /b 1
