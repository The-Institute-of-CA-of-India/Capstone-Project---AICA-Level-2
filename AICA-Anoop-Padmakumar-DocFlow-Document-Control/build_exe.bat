@echo off
REM Builds DocFlow.exe (Windows). Needs Python 3.11 or newer on the PATH. Takes about 5-10 minutes.
cd /d "%~dp0"
python -m venv .buildenv || goto :err
call .buildenv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-build.txt || goto :err
pyinstaller --noconfirm --clean --onefile --name DocFlow ^
  --paths . --collect-all streamlit --copy-metadata streamlit --collect-submodules docflow ^
  --exclude-module pkg_resources --exclude-module matplotlib --exclude-module scipy --exclude-module tkinter --hidden-import werkzeug.security --hidden-import reportlab --hidden-import pypdf --hidden-import segno --hidden-import tzdata ^
  --add-data "app.py;." --add-data ".streamlit;.streamlit" launcher.py || goto :err
echo.
echo Done:  dist\DocFlow.exe   (double-click it; a browser window opens)
exit /b 0
:err
echo BUILD FAILED - see the messages above.
exit /b 1
