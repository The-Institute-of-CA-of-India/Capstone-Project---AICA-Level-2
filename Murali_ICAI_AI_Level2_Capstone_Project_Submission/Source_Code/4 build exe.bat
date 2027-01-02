@echo off
cd /d "%~dp0"
py -m PyInstaller --noconfirm --clean --onedir --name MigrateSure --collect-all streamlit --copy-metadata streamlit --collect-all rapidfuzz --collect-all docx --paths . --hidden-import engine --hidden-import ui --hidden-import coa --hidden-import pandas --hidden-import openpyxl --add-data "app.py;." --add-data "engine.py;." --add-data "ui.py;." --add-data "coa.py;." run_app.py
pause
