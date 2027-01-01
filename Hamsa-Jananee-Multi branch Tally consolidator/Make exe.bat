@echo off
rem Makes "Tally Report Consolidator.exe" again from consolidate_app.py
title Making the exe
echo Making the exe. This takes about one minute. Please wait...
set "WORK=%TEMP%\tally_exe_build"
python -m PyInstaller --noconfirm --onefile --windowed --log-level ERROR --name "Tally Report Consolidator" --distpath "%WORK%\dist" --workpath "%WORK%\work" --specpath "%WORK%" "%~dp0consolidate_app.py"
if errorlevel 1 goto failed
copy /y "%WORK%\dist\Tally Report Consolidator.exe" "%~dp0" >nul
if errorlevel 1 goto failed
echo Done. The new exe is in this folder.
pause
exit /b 0
:failed
echo It did not work. Close the app if it is open, then try again.
pause
exit /b 1
