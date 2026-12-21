@echo off
title NyayaSim - AI-Powered Virtual Income Tax Appellate Tribunal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo  NyayaSim is not set up yet. Please double-click setup.bat first.
    pause
    exit /b 1
)
echo.
echo  Starting NyayaSim on http://localhost:8501  (this computer only)
echo  Your browser will open automatically. Keep this window open while you use the app.
echo  To stop NyayaSim, close this window or press Ctrl+C.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py --server.address localhost --server.port 8501
if errorlevel 1 (
    echo.
    echo  [ERROR] NyayaSim stopped with an error. Please read the message above.
    echo  Tip: if port 8501 is busy, close other NyayaSim windows and try again.
    pause
)
