@echo off
REM ============================================================
REM  Daqeeq 3.2 - build the Windows exe
REM  Double-click this file. The window stays open until you close it.
REM  Full log: build_log.txt in this folder.
REM  Single-file exe instead of a folder: build_exe.bat onefile
REM
REM  v3.1.1 build fixes:
REM   - Builds in a short folder (C:\DaqeeqBuild) so Windows' 260-character
REM     path limit cannot break PySide6 ("filename or extension is too long").
REM   - Uses Python 3.13 / 3.12 / 3.11. If only a newer Python is installed,
REM     it installs Python 3.13 with winget (user-level, no admin needed).
REM ============================================================
if /i not "%~1"=="__run" (
  start "Daqeeq - build" cmd /k call "%~f0" __run %1
  goto :eof
)
setlocal EnableDelayedExpansion
set "SRC=%~dp0"
if "%SRC:~-1%"=="\" set "SRC=%SRC:~0,-1%"
cd /d "%SRC%"
set "MODE=%~2"
if "%MODE%"=="" set "MODE=onedir"
set "LOG=%SRC%\build_log.txt"
set "WORK=%SystemDrive%\DaqeeqBuild"
echo Daqeeq build started %date% %time% > "%LOG%"

echo.
echo [1/6] Checking project files...
if not exist "%SRC%\requirements-app.txt" goto :not_extracted
if not exist "%SRC%\app\fawtara_gui.py" goto :not_extracted
if not exist "%SRC%\fawtara_readiness\resources\pint_om" goto :incomplete
if not exist "%SRC%\release_docs\Daqeeq User Manual.pdf" goto :incomplete
echo       OK

echo [2/6] Finding a supported Python (3.13, 3.12 or 3.11)...
call :find_python
if not defined PYCMD (
  echo       Not found. Installing Python 3.13 with winget, please wait...
  echo Installing Python 3.13 via winget >> "%LOG%"
  winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements >> "%LOG%" 2>&1
  call :find_python
)
if not defined PYCMD goto :no_python
%PYCMD% -c "import sys;print(sys.version.split()[0])" > "%TEMP%\daqeeq_pyver.txt" 2>nul
set /p PYVER=<"%TEMP%\daqeeq_pyver.txt"
echo       Using %PYCMD%  (Python %PYVER%)
echo Python: %PYCMD% %PYVER% >> "%LOG%"

echo [3/6] Copying the project to a short build folder: %WORK%
if exist "%SRC%\.build_venv" (
  echo       Removing the old build environment from the long path...
  powershell -NoProfile -Command "Remove-Item -LiteralPath '\\?\%SRC%\.build_venv' -Recurse -Force -ErrorAction SilentlyContinue" >nul 2>&1
)
if not exist "%WORK%" mkdir "%WORK%"
robocopy "%SRC%" "%WORK%\src" /MIR /XD .build_venv build dist release_stage __pycache__ /XF build_log.txt *.zip /NFL /NDL /NJH /NJS /NP >> "%LOG%" 2>&1
if errorlevel 8 goto :fail
echo       OK

echo [4/6] Creating build environment (first time: a few minutes)...
set "VENV=%WORK%\venv"
set "VPY=%VENV%\Scripts\python.exe"
if exist "%VPY%" (
  "%VPY%" -c "import sys;assert sys.version_info[:2] in ((3,11),(3,12),(3,13))" >nul 2>&1
  if errorlevel 1 rmdir /S /Q "%VENV%"
)
if not exist "%VPY%" %PYCMD% -m venv "%VENV%" >> "%LOG%" 2>&1
if not exist "%VPY%" goto :fail
"%VPY%" -m pip install --upgrade pip >> "%LOG%" 2>&1

echo [5/6] Installing libraries: pandas, openpyxl, rapidfuzz, PySide6, saxonche, reportlab, PyInstaller...
cd /d "%WORK%\src"
"%VPY%" -m pip install --only-binary=:all: -r requirements-app.txt >> "%LOG%" 2>&1
if errorlevel 1 goto :libs_fail
"%VPY%" -c "import pandas, openpyxl, rapidfuzz, PySide6, PyInstaller, saxonche, reportlab; from PySide6.QtWebEngineWidgets import QWebEngineView; print('libraries OK')" >> "%LOG%" 2>&1
if errorlevel 1 goto :libs_fail
echo       OK

echo       Preparing the patch seal (public key)...
"%VPY%" tools\patch_tool.py keys >> "%LOG%" 2>&1
if errorlevel 1 goto :fail
echo [6/6] Building the exe (5 to 10 minutes)...
"%VPY%" -m PyInstaller --noconfirm --clean --windowed --name Daqeeq ^
  --workpath "%WORK%\build" --distpath "%WORK%\dist" --specpath "%WORK%" ^
  --icon "%WORK%\src\app\assets\app_icon.ico" ^
  --add-data "%WORK%\src\app\assets;app\assets" ^
  --add-data "%WORK%\src\app\patch_key.json;app" ^
  --add-data "%WORK%\src\fawtara_readiness\resources;fawtara_readiness\resources" ^
  --paths "%WORK%\src" --paths "%WORK%\src\app" ^
  --hidden-import themes --hidden-import fawtara_gui --hidden-import patching ^
  --collect-submodules fawtara_readiness ^
  --collect-submodules rapidfuzz ^
  --hidden-import saxonche ^
  --add-binary "%VENV%\Lib\site-packages\saxonc-*.dll;." ^
  --add-binary "%VENV%\Lib\site-packages\msvcp140-*.dll;." ^
  --collect-submodules reportlab ^
  --%MODE% "%WORK%\src\app\daqeeq_main.py" >> "%LOG%" 2>&1
if errorlevel 1 goto :fail

echo       Copying the result back to %SRC%\dist ...
if not exist "%SRC%\dist" mkdir "%SRC%\dist"
if /i "%MODE%"=="onefile" (
  copy /Y "%WORK%\dist\Daqeeq.exe" "%SRC%\dist\Daqeeq.exe" >nul
  set "EXE=%SRC%\dist\Daqeeq.exe"
) else (
  robocopy "%WORK%\dist\Daqeeq" "%SRC%\dist\Daqeeq" /MIR /NFL /NDL /NJH /NJS /NP >nul
  set "EXE=%SRC%\dist\Daqeeq\Daqeeq.exe"
)
if not exist "!EXE!" set "EXE=%WORK%\dist"
cd /d "%SRC%"
echo.
echo ============================================================
echo  SUCCESS: !EXE!
echo  A copy also stays in %WORK%\dist
echo ============================================================
explorer "%SRC%\dist"
goto :eof

:find_python
set "PYCMD="
for %%v in (3.13 3.12 3.11) do (
  if not defined PYCMD (
    py -%%v -c "import sys" >nul 2>&1
    if !errorlevel! equ 0 set "PYCMD=py -%%v"
  )
)
if not defined PYCMD (
  for %%p in ("%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python313\python.exe") do (
    if not defined PYCMD if exist %%p set PYCMD="%%~p"
  )
)
goto :eof

:incomplete
echo.
echo  Some project files are missing (fawtara_readiness\resources or release_docs).
echo  This happens when the zip was extracted into a folder whose path is too long.
echo  Extract the zip again into a short folder such as C:\AICA and run this from:
echo    C:\AICA\AnoopGupta-Daqeeq\04 Executable\source
goto :eof

:not_extracted
echo.
echo  The project files were not found next to this script.
echo  Right-click the zip, choose "Extract All", open the extracted folder,
echo  then double-click build_exe.bat there.
goto :eof

:no_python
echo.
echo  Python 3.13 could not be found or installed automatically.
echo  Install Python 3.13 from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo  then run this again. Your Python 3.15 can stay installed; both work side by side.
goto :eof

:libs_fail
echo.
echo  Installing the libraries failed. Last lines of the log:
echo  ------------------------------------------------------------
powershell -NoProfile -Command "Get-Content -Path '%LOG%' -Tail 25"
echo  ------------------------------------------------------------
echo  If they mention SSL, proxy or timeout: your network blocks PyPI; try another network.
goto :eof

:fail
echo.
echo  Build step failed. Last lines of the log:
echo  ------------------------------------------------------------
powershell -NoProfile -Command "Get-Content -Path '%LOG%' -Tail 30"
echo  ------------------------------------------------------------
echo  Send a screenshot of this window, or the file build_log.txt.
goto :eof
