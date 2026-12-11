"""
GST Compliance Suite - launcher.

Run as a script  :  python launcher.py
  -> on first run, installs any missing libraries with pip, then opens the app.
Run as .exe      :  (built with PyInstaller, see build_exe.bat)
  -> NO installation is attempted; everything is already bundled inside the exe.
"""
import importlib.util
import os
import subprocess
import sys

APP_NAME = "GST Compliance Suite"

# import-name -> pip-package-name
REQUIRED = {
    "streamlit": "streamlit",
    "pandas": "pandas",
    "openpyxl": "openpyxl",
    "docx": "python-docx",
    "google.genai": "google-genai",
    "reportlab": "reportlab",
}

FROZEN = getattr(sys, "frozen", False)  # True inside a PyInstaller exe
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def _is_installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):  # parent package (e.g. "google") missing
        return False


def _pip(args: list[str]) -> int:
    cmd = [sys.executable, "-m", "pip", "--disable-pip-version-check", *args]
    return subprocess.call(cmd)


def ensure_dependencies() -> None:
    """Install missing libraries once. Does nothing when frozen or when all are present."""
    if FROZEN:
        return
    missing = [pkg for mod, pkg in REQUIRED.items() if not _is_installed(mod)]
    if not missing:
        return

    print(f"[{APP_NAME}] First run: installing {', '.join(missing)} ...")
    print("This happens only once and needs an internet connection.\n")

    if _pip(["--version"]) != 0:  # pip itself missing -> bootstrap it
        subprocess.call([sys.executable, "-m", "ensurepip", "--upgrade"])

    if _pip(["install", *missing]) != 0:
        print("\nInstallation failed. Check your internet connection, or run manually:")
        print(f"    {sys.executable} -m pip install {' '.join(missing)}")
        input("Press Enter to exit...")
        sys.exit(1)

    importlib.invalidate_caches()
    still = [pkg for mod, pkg in REQUIRED.items() if not _is_installed(mod)]
    if still:
        print(f"Could not install: {', '.join(still)}")
        input("Press Enter to exit...")
        sys.exit(1)
    print("\nAll libraries installed.\n")


def main() -> None:
    ensure_dependencies()

    if FROZEN:
        # Make PyInstaller bundle the app's own modules (app.py is loaded as data).
        import ai, recon, report  # noqa: F401

    sys.path.insert(0, BASE_DIR)  # so app.py can import recon / report / ai
    from streamlit.web import cli as stcli

    sys.argv = [
        "streamlit", "run", os.path.join(BASE_DIR, "app.py"),
        "--global.developmentMode=false",
        "--browser.gatherUsageStats=false",
        *sys.argv[1:],  # allows e.g. --server.headless=true for testing
    ]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
