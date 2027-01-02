@echo off
cd /d "%~dp0"
pip install openpyxl reportlab pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --windowed --name NCEFinancials --collect-submodules reportlab.graphics --exclude-module numpy --add-data "templates/genius_template.xlsx;templates" app.py
echo EXE is in the dist folder
pause
