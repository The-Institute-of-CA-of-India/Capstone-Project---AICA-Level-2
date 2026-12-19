@echo off
REM Builds dist\TRACES_Downloader\TRACES_Downloader.exe (folder build = fast start-up).
REM Run setup_windows.bat first. The EXE opens the app in the web browser.
REM Client logins (Client_Credentials.xlsx) are NOT bundled into the EXE: import them from the Clients page.
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (
  echo The .venv folder is missing - run setup_windows.bat first.
  goto :err
)
call .venv\Scripts\activate.bat
pyinstaller --noconfirm --clean --console --name TRACES_Downloader ^
  --collect-all streamlit ^
  --copy-metadata streamlit ^
  --collect-all playwright ^
  --hidden-import keyring.backends.Windows ^
  --collect-all pywinauto --collect-all comtypes ^
  --add-data "app\web\streamlit_app.py;app\web" ^
  main.py || goto :err
REM The TRACES PDF utility is looked up next to the EXE (tools\pdf_utility)
if not exist dist\TRACES_Downloader\tools mkdir dist\TRACES_Downloader\tools
if exist tools\pdf_utility robocopy tools\pdf_utility dist\TRACES_Downloader\tools\pdf_utility /E /NFL /NDL /NJH /NJS >nul
for %%Z in (tools\TRACESPDFUtility*.zip) do copy /Y "%%Z" dist\TRACES_Downloader\tools\ >nul
echo.
echo Built: dist\TRACES_Downloader\TRACES_Downloader.exe
echo The PC running the EXE needs Google Chrome installed.
pause
exit /b 0
:err
echo Build failed.
pause
exit /b 1
