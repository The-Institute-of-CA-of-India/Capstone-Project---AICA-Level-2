@echo off
cd /d "%~dp0"
py -m pip install --quiet pdfplumber python-docx python-pptx pyinstaller
py -m PyInstaller --onefile --windowed --name TaxNoticeSummariser --collect-all pdfplumber --collect-all pdfminer --collect-all docx --collect-all pptx notice_desktop.py
echo Done. Your app: dist\TaxNoticeSummariser.exe
pause
