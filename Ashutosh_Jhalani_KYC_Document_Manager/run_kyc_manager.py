"""Start KYC Document Manager (also the PyInstaller entry point).

Updates without rebuilding: if an Admin has installed an update file, the newer program code
sits in <storage folder>\\_KYC_SYSTEM\\APP\\kyc_manager.  This launcher loads that code instead of
the copy built into the .exe, so every staff PC runs the update at its next start.
"""
import json
import os
import sys
from pathlib import Path


def _shared_app_dir():
    try:
        if os.environ.get("KYC_CONFIG_FILE"):
            cfg = Path(os.environ["KYC_CONFIG_FILE"])
        elif sys.platform.startswith("win"):
            cfg = Path(os.environ.get("APPDATA", "")) / "KYCManager" / "config.json"
        else:
            cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "KYCManager" / "config.json"
        root = json.loads(cfg.read_text(encoding="utf-8")).get("storage_root", "")
        app_dir = Path(root) / "_KYC_SYSTEM" / "APP"
        if (app_dir / "kyc_manager" / "app.py").exists():
            return app_dir
    except Exception:
        pass
    return None


if os.environ.get("KYC_IGNORE_UPDATES") != "1":
    _dir = _shared_app_dir()
    if _dir:
        sys.dont_write_bytecode = True  # don't write cache files on the shared drive
        sys.path.insert(0, str(_dir))
        os.environ["KYC_CODE_SOURCE"] = str(_dir)

try:
    from kyc_manager.app import main
except Exception:  # a broken update must never stop the office: fall back to the built-in code
    if os.environ.get("KYC_CODE_SOURCE"):
        for name in [m for m in sys.modules if m == "kyc_manager" or m.startswith("kyc_manager.")]:
            del sys.modules[name]
        sys.path = [p for p in sys.path if p != os.environ["KYC_CODE_SOURCE"]]
        os.environ["KYC_CODE_SOURCE"] = ""
        from kyc_manager.app import main
    else:
        raise

if __name__ == "__main__":
    if "--version" in sys.argv:
        import kyc_manager

        print(kyc_manager.APP_VERSION, os.environ.get("KYC_CODE_SOURCE") or "built-in", kyc_manager.__file__)
        sys.exit(0)
    sys.exit(main())
