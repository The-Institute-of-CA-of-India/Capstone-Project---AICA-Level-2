#!/usr/bin/env sh
# Same build for Linux/macOS (used to check the packaging recipe).
cd "$(dirname "$0")"
pyinstaller --noconfirm --clean --onefile --name DocFlow \
  --paths . --collect-all streamlit --copy-metadata streamlit --collect-submodules docflow \
  --exclude-module pkg_resources --exclude-module matplotlib --exclude-module scipy --exclude-module tkinter --hidden-import werkzeug.security --hidden-import reportlab --hidden-import pypdf --hidden-import segno --hidden-import tzdata \
  --add-data "app.py:." --add-data ".streamlit:.streamlit" launcher.py
