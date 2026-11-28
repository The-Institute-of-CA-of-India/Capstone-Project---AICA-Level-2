@echo off
cd /d "%~dp0"
py -m pip install --quiet pdfplumber python-docx python-pptx
py notice_desktop.py
if errorlevel 1 python notice_desktop.py
pause
