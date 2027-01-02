@echo off
rem Builds a smaller .exe from a clean Python environment. Needs internet.
cd /d "%~dp0"
if exist buildenv rmdir /s /q buildenv
if exist dist_small rmdir /s /q dist_small
py -m venv buildenv || goto failed
buildenv\Scripts\python -m pip install streamlit pandas openpyxl python-docx rapidfuzz pyinstaller || goto failed
buildenv\Scripts\python -m PyInstaller --noconfirm --clean --onedir --name MigrateSure --distpath dist_small --workpath build_small --collect-all streamlit --copy-metadata streamlit --collect-all rapidfuzz --collect-all docx --paths . --hidden-import engine --hidden-import ui --hidden-import coa --hidden-import pandas --hidden-import openpyxl --add-data "app.py;." --add-data "engine.py;." --add-data "ui.py;." --add-data "coa.py;." --exclude-module matplotlib --exclude-module scipy --exclude-module pytest --exclude-module IPython --exclude-module tkinter run_app.py || goto failed
echo Removing test folders that the tool does not use...
powershell -NoProfile -Command "Get-ChildItem 'dist_small\MigrateSure\_internal' -Recurse -Directory -Filter tests | Sort-Object { $_.FullName.Length } -Descending | ForEach-Object { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }; Remove-Item 'dist_small\MigrateSure\_internal\pyarrow\include' -Recurse -Force -ErrorAction SilentlyContinue"
echo Compressing...
powershell -NoProfile -Command "Compress-Archive -Path 'dist_small\MigrateSure' -DestinationPath 'dist_small\MigrateSure exe.zip' -CompressionLevel Optimal -Force; '{0:N1} MB zipped' -f ((Get-Item 'dist_small\MigrateSure exe.zip').Length / 1MB)"
pause
exit /b
:failed
echo BUILD FAILED. Take a screenshot of the messages above.
pause
