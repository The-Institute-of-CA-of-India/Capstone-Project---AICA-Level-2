@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onedir --windowed --version-file app_version.txt --name Jayasree --add-data "Forms;Forms"  --exclude-module numpy --exclude-module pandas --exclude-module matplotlib --exclude-module scipy --exclude-module IPython --exclude-module PIL app.py

