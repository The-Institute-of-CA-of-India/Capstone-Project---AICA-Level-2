@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo  Building Invoice Processing Tool - Doha  (Windows .exe)
echo  Usage:  build_exe.bat           = folder build (recommended)
echo          build_exe.bat onefile   = single .exe (slower to start)
echo ============================================================

rem --- Prefer Python 3.12 (onnxruntime/OCR has no wheels for 3.13+)
set PYCMD=
py -3.12 --version >nul 2>&1 && set PYCMD=py -3.12
if "%PYCMD%"=="" (
  py -3.11 --version >nul 2>&1 && set PYCMD=py -3.11
)
if "%PYCMD%"=="" (
  python --version >nul 2>&1 && set PYCMD=python
)
if "%PYCMD%"=="" (
  echo Python not found. Install Python 3.12 from python.org and tick "Add to PATH".
  pause & exit /b 1
)
echo Using: %PYCMD%

if not exist buildenv (
  %PYCMD% -m venv buildenv || (echo Could not create venv & pause & exit /b 1)
)
call buildenv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install pyinstaller PyQt6 pymupdf Pillow openpyxl reportlab arabic-reshaper python-bidi pyqtgraph numpy
pip install rapidocr-onnxruntime || echo [WARNING] OCR package not installed - exe will work without local OCR.

set MODE=--onedir
if /i "%1"=="onefile" set MODE=--onefile

set OCRFLAGS=
python -c "import rapidocr_onnxruntime" >nul 2>&1 && set OCRFLAGS=--collect-all rapidocr_onnxruntime --collect-all onnxruntime

pyinstaller --noconfirm --clean --windowed %MODE% --name InvoiceTool ^
  --collect-all pymupdf --collect-all pyqtgraph --collect-all reportlab ^
  --collect-all arabic_reshaper --collect-all bidi ^
  --hidden-import PyQt6.QtMultimedia --hidden-import PyQt6.QtMultimediaWidgets ^
  %OCRFLAGS% invoice_tool.py

if errorlevel 1 (echo BUILD FAILED & pause & exit /b 1)
echo.
if "%MODE%"=="--onefile" (echo DONE: dist\InvoiceTool.exe) else (echo DONE: dist\InvoiceTool\InvoiceTool.exe  - copy the whole InvoiceTool folder to other PCs)
pause
