# PyInstaller spec - OmniBooks desktop build (one folder, no console window).
# Build with:  .venv\Scripts\python.exe -m PyInstaller packaging\OmniBooks.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "launcher.pyw")],
    pathex=[ROOT],
    binaries=[],
    datas=[
        (os.path.join(ROOT, "app", "templates"), os.path.join("app", "templates")),
        (os.path.join(ROOT, "app", "static"), os.path.join("app", "static")),
        (os.path.join(ROOT, "app", "schema.sql"), "app"),
    ],
    hiddenimports=collect_submodules("app") + ["waitress", "sqlite3", "openpyxl", "reportlab", "PIL", "cryptography",
                                               "cryptography.hazmat.primitives.asymmetric.ed25519"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "tkinter", "_tkinter", "unittest", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="OmniBooks",
    icon=os.path.join(ROOT, "app", "static", "icons", "omnibooks.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
    console=False,
    disable_windowed_traceback=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="OmniBooks")
