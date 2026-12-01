@echo off
setlocal
cd /d "%~dp0"

echo Building Split Mate Windows executable...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "Split Mate" ^
  --icon "assets\splitmate.ico" ^
  --add-data "assets\splitmate.ico;assets" ^
  main.py

if errorlevel 1 (
  echo.
  echo Build failed. Check the error messages above.
  pause
  exit /b 1
)

echo.
echo Build completed. EXE is in the dist folder.
pause
