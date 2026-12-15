"""
Apex Offline Payroll Suite — Multi-User RDP & Portable Launcher
- Isolates output/data folders per Windows/RDP user automatically.
- Avoids port collisions across simultaneous RDP sessions.
- Works with system-wide Python or py launcher without .bat files.
"""
from __future__ import annotations

import getpass
import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
APP_FILE = APP_DIR / "app.py"
REQ_FILE = APP_DIR / "requirements.txt"

REQUIRED_PACKAGES = {
    "streamlit": "streamlit",
    "pandas": "pandas",
    "openpyxl": "openpyxl",
    "reportlab": "reportlab",
    "requests": "requests",
}


def get_user_workspace() -> tuple[Path, Path]:
    """Create a writable per-user data/output workspace for RDP sessions."""
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        base = Path(local_app) / "ApexPayroll"
    else:
        user_tag = re_safe_user(getpass.getuser())
        base = Path.home() / f".apexpayroll_{user_tag}"

    user_data = base / "data"
    user_output = base / "output"
    user_data.mkdir(parents=True, exist_ok=True)
    user_output.mkdir(parents=True, exist_ok=True)
    return user_data, user_output


def re_safe_user(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name) or "user"


def find_open_port(preferred_port: int = 8520) -> int:
    # Offset starting port slightly per user so simultaneous RDP launches don't race
    user_offset = sum(ord(c) for c in getpass.getuser()) % 200
    candidates = [preferred_port + user_offset, preferred_port] + list(range(8521, 8750))
    for port in candidates:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def ensure_dependencies() -> None:
    missing = [
        pkg_name
        for module_name, pkg_name in REQUIRED_PACKAGES.items()
        if importlib.util.find_spec(module_name) is None
    ]
    if not missing:
        return

    print("Installing missing libraries for current user:", ", ".join(missing))
    cmd = [sys.executable, "-m", "pip", "install", "--user"]
    if REQ_FILE.exists():
        cmd.extend(["-r", str(REQ_FILE)])
    else:
        cmd.extend(missing)

    result = subprocess.run(cmd, cwd=str(APP_DIR))
    if result.returncode != 0:
        print("\nERROR: Could not install required Python libraries.")
        print("Ask your RDP Admin to run once as Administrator:")
        print(f'  "{sys.executable}" -m pip install {" ".join(missing)}')
        input("\nPress Enter to exit...")
        sys.exit(1)


def wait_until_ready(url: str, timeout_sec: float = 20.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status < 500:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> None:
    try:
        if not APP_FILE.exists():
            print(f"ERROR: app.py not found in {APP_DIR}")
            input("Press Enter to exit...")
            sys.exit(1)

        ensure_dependencies()

        user_data, user_output = get_user_workspace()
        preferred_port = int(os.environ.get("PAYROLL_PORT", "8520"))
        port = find_open_port(preferred_port)
        url = f"http://127.0.0.1:{port}"

        env = os.environ.copy()
        env["PAYROLL_PORT"] = str(port)
        env["PAYROLL_DATA_DIR"] = str(user_data)
        env["PAYROLL_OUTPUT_DIR"] = str(user_output)
        env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"

        print("============================================================")
        print(f"  Apex Offline Payroll Suite — RDP User: {getpass.getuser()}")
        print(f"  App URL      : {url}")
        print(f"  Output Folder: {user_output}")
        print("  Keep this window open while using the app.")
        print("============================================================\n")

        cmd = [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(APP_FILE),
            "--server.address=127.0.0.1",
            f"--server.port={port}",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ]

        proc = subprocess.Popen(cmd, cwd=str(APP_DIR), env=env)
        if wait_until_ready(url, timeout_sec=20.0):
            try:
                webbrowser.open(url)
            except Exception:
                pass
        else:
            print(f"\nServer took longer to respond. Open this link manually in your browser:\n  {url}\n")

        proc.wait()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"\nUNEXPECTED ERROR: {exc}")
        input("Press Enter to exit...")
        sys.exit(1)


if __name__ == "__main__":
    main()