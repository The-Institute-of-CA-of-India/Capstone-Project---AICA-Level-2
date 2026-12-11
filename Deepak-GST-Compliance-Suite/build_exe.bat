@echo off
REM Build a single-folder Windows exe. Run on Windows, in this folder.
REM The exe does NOT install anything at run time (launcher skips installs when frozen).
python -m pip install pyinstaller streamlit pandas openpyxl python-docx google-genai reportlab
pyinstaller --noconfirm --name GST-Compliance-Suite ^
  --add-data "app.py;." --add-data "sample-data;sample-data" ^
  --collect-all streamlit --collect-all google.genai ^
  --copy-metadata streamlit --copy-metadata google-genai ^
  --hidden-import recon --hidden-import report --hidden-import ai ^
  launcher.py
echo.
echo Done. Run: dist\GST-Compliance-Suite\GST-Compliance-Suite.exe
pause
