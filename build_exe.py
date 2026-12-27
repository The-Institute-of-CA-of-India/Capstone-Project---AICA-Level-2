"""Automated PyInstaller build script for Red-Team Financial Analyst (--onedir mode).

On Windows 11, produces: dist/RedTeamFinancialAnalyst/RedTeamFinancialAnalyst.exe
On Linux/macOS, produces: dist/RedTeamFinancialAnalyst/RedTeamFinancialAnalyst
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys


def _get_python_exe() -> str:
    """Prefer python.exe over pythonw.exe on Windows (IDLE runs under pythonw.exe)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        console_py = exe.with_name("python.exe")
        if console_py.exists():
            return str(console_py)
    return str(exe)


def build() -> None:
    root = Path(__file__).resolve().parent
    sep = os.pathsep  # ';' on Windows, ':' on Linux/macOS
    py_exe = _get_python_exe()

    # Verify all required project files exist before invoking PyInstaller
    required = ["app.py", "run_app.py", "core", "sample_data"]
    missing = [item for item in required if not (root / item).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing required project files/folders in {root}: {', '.join(missing)}.\n"
            "Make sure app.py, run_app.py, core/, and sample_data/ are in the same folder as build_exe.py."
        )

    # Clean previous build artifacts cleanly
    for folder in ("build", "dist"):
        target = root / folder
        if target.exists():
            shutil.rmtree(target)

    cmd = [
        py_exe,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--console",
        "--name",
        "RedTeamFinancialAnalyst",
        "--collect-all",
        "streamlit",
        "--copy-metadata",
        "streamlit",
        "--collect-all",
        "plotly",
        "--collect-all",
        "yfinance",
        "--collect-all",
        "reportlab",
        "--collect-all",
        "altair",
        "--collect-all",
        "narwhals",
        "--collect-all",
        "curl_cffi",
        "--copy-metadata",
        "yfinance",
        "--copy-metadata",
        "plotly",
        "--copy-metadata",
        "pandas",
        "--copy-metadata",
        "openpyxl",
        "--copy-metadata",
        "pypdf",
        "--copy-metadata",
        "reportlab",
        "--hidden-import",
        "openpyxl",
        "--hidden-import",
        "pypdf",
        "--hidden-import",
        "requests",
        "--hidden-import",
        "bs4",
        "--hidden-import",
        "core.data_loader",
        "--hidden-import",
        "core.forensics",
        "--hidden-import",
        "core.indas_mca",
        "--hidden-import",
        "core.valuation",
        "--hidden-import",
        "core.llm_redteam",
        "--hidden-import",
        "core.exporter",
        "--add-data",
        f"app.py{sep}.",
        "--add-data",
        f"core{sep}core",
        "--add-data",
        f"sample_data{sep}sample_data",
    ]

    streamlit_cfg_dir = root / ".streamlit"
    if streamlit_cfg_dir.exists():
        cmd.extend(["--add-data", f".streamlit{sep}.streamlit"])

    cmd.append("run_app.py")

    print("Running PyInstaller build:")
    print(" ".join(cmd))
    res = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
    if res.stdout:
        print(res.stdout)
    if res.returncode != 0:
        if res.stderr:
            print("\n--- PyInstaller Error Output ---\n", res.stderr)
        raise SystemExit(res.returncode)

    exe_name = "RedTeamFinancialAnalyst.exe" if os.name == "nt" else "RedTeamFinancialAnalyst"
    out_path = root / "dist" / "RedTeamFinancialAnalyst" / exe_name
    print(f"\nBuild complete! Executable located at:\n  {out_path}")


if __name__ == "__main__":
    build()
