@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw -3 "Temp_Cleaner.pyw" & exit /b)
where pythonw >nul 2>nul && (start "" pythonw "Temp_Cleaner.pyw" & exit /b)
echo Python was not found on this PC. Please install Python 3.13 from python.org
pause
