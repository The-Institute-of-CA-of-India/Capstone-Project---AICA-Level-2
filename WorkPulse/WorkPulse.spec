# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build spec for WorkPulse (one-folder build: fast start, easy to update).
#   pyinstaller WorkPulse.spec --noconfirm --clean
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = [("assets", "assets")]
datas += collect_data_files("docx")          # python-docx default template
datas += collect_data_files("reportlab")     # PDF fonts
datas += collect_data_files("matplotlib", includes=["mpl-data/**"])

hiddenimports = [
    "matplotlib.backends.backend_agg",
    "openpyxl.cell._writer",
    "PySide6.QtNetwork",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",   # camera check-in
    "win32api", "win32net", "win32com", "win32com.client", "pythoncom",   # Outlook calendar
    "openpyxl.worksheet.table",
]
hiddenimports += collect_submodules("workpulse")

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PyQt6", "IPython", "jupyter", "scipy", "pytest",
              "fastapi", "uvicorn", "sqlalchemy", "server", "tests"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="WorkPulse",
    icon="assets/icon.ico",
    console=False,            # windowed app (no console window)
    upx=False,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="WorkPulse")
