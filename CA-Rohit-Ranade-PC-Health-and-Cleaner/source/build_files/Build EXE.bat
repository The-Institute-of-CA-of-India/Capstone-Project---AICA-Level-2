@echo off
rem Rebuilds "PC Health and Cleaner.exe" from Temp_Cleaner.pyw (needs Python 3.13 on this PC)
rem The new .exe is saved in the main project folder (two levels up from this file).
cd /d "%~dp0.."
python -m PyInstaller --version >nul 2>nul || (echo Installing PyInstaller, please wait... & python -m pip install pyinstaller)
set B=%TEMP%\rr_pchealth_build
if exist "%B%" rmdir /s /q "%B%"
mkdir "%B%"
copy /y "Temp_Cleaner.pyw" "%B%\Temp_Cleaner.py" >nul
copy /y "app.ico" "%B%\app.ico" >nul
copy /y "%~dp0version.txt" "%B%\version.txt" >nul
pushd "%B%"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "PC Health and Cleaner" --icon app.ico --add-data "app.ico;." --version-file version.txt --noupx --exclude-module PIL --exclude-module numpy Temp_Cleaner.py
popd
copy /y "%B%\dist\PC Health and Cleaner.exe" "%~dp0..\..\" && echo. && echo DONE. The new file "PC Health and Cleaner.exe" is in the main project folder.
pause
