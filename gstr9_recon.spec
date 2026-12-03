# PyInstaller spec - builds a standalone app that runs WITHOUT Python installed.
#
#   pyinstaller --noconfirm --clean gstr9_recon.spec
#
# Output (default, recommended): dist/GSTR9_8A_Reconciliation/GSTR9_8A_Reconciliation.exe
#   (a folder - zip it and copy to any Windows 10/11 PC; starts in a few seconds)
# Set environment variable ONEFILE=1 to build a single .exe instead
#   (one file, but slower to start because it unpacks itself each time).
import os

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

ONEFILE = os.environ.get("ONEFILE") == "1"
# No black console window by default. CONSOLE=1 builds a version WITH the console (for troubleshooting).
CONSOLE = os.environ.get("CONSOLE") == "1"
NAME = "GSTR9_8A_Reconciliation"

datas = [
    ("app.py", "."),
    ("gstrecon/portal/portal_config.json", "gstrecon_resources"),
] + ([("gstrecon/license_config.json", "gstrecon_resources")] if os.path.exists("gstrecon/license_config.json") else []) + [
    (".streamlit/config.toml", ".streamlit"),
]
datas += collect_data_files("streamlit")
datas += copy_metadata("streamlit")
datas += collect_data_files("plotly")
datas += collect_data_files("playwright")          # Playwright driver (node) for portal automation
for pkg in ("pandas", "numpy", "openpyxl", "xlrd", "cryptography", "rapidfuzz", "plotly",
            "pyarrow", "altair", "playwright"):
    try:
        datas += copy_metadata(pkg)
    except Exception:
        pass

# app.py is executed by Streamlit at runtime, so PyInstaller cannot see its imports.
from pathlib import Path

_root = Path(SPECPATH)
own_modules = [".".join(f.relative_to(_root).with_suffix("").parts).replace(".__init__", "")
               for f in (_root / "gstrecon").rglob("*.py")]
hiddenimports = (
    own_modules
    + collect_submodules("streamlit")
    + collect_submodules("plotly.graph_objects")
    + collect_submodules("playwright")
    + ["plotly", "plotly.graph_objs", "rapidfuzz", "rapidfuzz.fuzz", "openpyxl", "xlrd",
       "cryptography.fernet", "cryptography.hazmat.primitives.kdf.pbkdf2", "sqlite3"]
)

# Bundle compiled extensions completely (fixes "DLL load failed while importing _rust").
binaries = []
for pkg in ("cryptography", "cffi", "rapidfuzz"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass
hiddenimports += ["_cffi_backend", "cryptography.hazmat.bindings._rust", "gstrecon.fernet_compat"]

# cryptography's compiled module is built against the generic python3.dll (abi3).
# Some Python installs (Microsoft Store, Anaconda, uv) do not get it bundled
# automatically, which causes "DLL load failed while importing _rust".
import sys as _sys
if _sys.platform == "win32":
    for _dir in {_sys.base_prefix, os.path.dirname(_sys.executable), _sys.prefix}:
        for _dll in ("python3.dll", f"python{_sys.version_info[0]}{_sys.version_info[1]}.dll"):
            _p = os.path.join(_dir, _dll)
            if os.path.exists(_p):
                binaries.append((_p, "."))

a = Analysis(
    ["launcher.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PyQt5", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=NAME, console=CONSOLE,
              upx=False, icon=None)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=CONSOLE,
              upx=False, icon=None)
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name=NAME)
