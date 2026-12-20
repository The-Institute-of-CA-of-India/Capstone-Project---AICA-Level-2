# Shared PyInstaller settings for both Payroll Connect executables (imported by the two .spec files).
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))  # noqa: F821 - SPECPATH is defined by PyInstaller

DATAS = [
    (os.path.join(ROOT, "tax_configs"), "tax_configs"),
    (os.path.join(ROOT, "database", "migrations"), os.path.join("database", "migrations")),
    (os.path.join(ROOT, "assets"), "assets"),
]

# Python 3.15 keeps python3t.dll (the stable-ABI forwarder used by "abi3t" wheels such as cryptography's _rust.pyd)
# in <python>\abi3t-compat, which PyInstaller 6.22 does not search. Without it the frozen app fails at start-up with
# "DLL load failed while importing _rust". Bundle it next to python3.dll when present.
import sys as _sys
BINARIES = []
_abi3t = os.path.join(_sys.base_prefix, "abi3t-compat", "python3t.dll")
if os.path.exists(_abi3t):
    BINARIES.append((_abi3t, "."))

HIDDEN = (collect_submodules("sklearn.ensemble") + collect_submodules("sklearn.tree")
          + ["sklearn.utils._typedefs", "sklearn.utils._sorting", "sklearn.utils._vector_sentinel",
             "sklearn.neighbors._partition_nodes", "xlrd", "openpyxl"])

EXCLUDES = ["tkinter", "matplotlib", "pandas", "IPython", "jupyter", "notebook", "pytest", "PySide6.QtWebEngineCore",
            "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtQuick",
            "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization"]
