@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PY=py"
if not "%~1"=="" set "PY=%~1"
"%PY%" -c "import sys,struct; assert sys.platform=='win32' and struct.calcsize('P')==8; print(sys.version)" || goto failed
if not exist ".buildenv\Scripts\python.exe" "%PY%" -m venv .buildenv
if errorlevel 1 goto failed
set "BUILD_PY=.buildenv\Scripts\python.exe"
"%BUILD_PY%" -m pip install --disable-pip-version-check pyinstaller || goto failed
REM Build the dependency-free core. Office exports and ML are optional in the launcher edition.
"%BUILD_PY%" -m PyInstaller --noconfirm --clean --onefile --console --name INTERNAL_AUDIT_AI_AGENT_STANDALONE --add-data "static;static" --add-data "sample_data;sample_data" --add-data "ABC_Ltd_Sample_Data;ABC_Ltd_Sample_Data" --add-data "CSV_Templates;CSV_Templates" --add-data "Dataset_Column_Mapping.csv;." --exclude-module sklearn --exclude-module openpyxl --exclude-module xlsxwriter --exclude-module docx --exclude-module reportlab frozen_entry.py || goto failed
echo Build complete: dist\INTERNAL_AUDIT_AI_AGENT_STANDALONE.exe
echo Test it on Windows before relying on the executable.
pause
exit /b 0
:failed
echo Build failed. Review the Python/PyInstaller compatibility message above.
echo If PyInstaller does not support your Python version, use a supported 64-bit Python separately.
echo Example: BUILD_STANDALONE_EXE.bat "C:\Path\To\python.exe"
echo If switching Python versions, rename only .buildenv before retrying.
echo The normal EXE launcher and your client data are not changed.
pause
exit /b 1
