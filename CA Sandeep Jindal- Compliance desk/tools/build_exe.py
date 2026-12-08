"""Build "Compliance Desk.exe" (PyInstaller one-folder build) and CHECK that nothing secret is inside.

    venv\\Scripts\\python.exe tools\\build_exe.py

Result: dist\\Compliance Desk\\  - copy this whole folder to the office server PC.

After building, the folder is searched. The build FAILS if it contains:
- the licence generator (license_generator.py / licence_generator.py),
- any private key (a file containing "PRIVATE KEY", or named private_key*),
- a licence file (*.key), a .env settings file, a data\\ folder, a database, tests\\ or .git.
"""
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DIST = PROJECT / "dist" / "Compliance Desk"
AUTOSTART = PROJECT / "tools" / "autostart"

FORBIDDEN_NAMES = ("license_generator", "licence_generator", "private_key")
FORBIDDEN_SUFFIXES = (".key", ".db", ".env")
FORBIDDEN_FOLDERS = {"data", "tests", ".git", "venv"}
SCAN_SUFFIXES = {".pem", ".txt", ".json", ".py", ".cfg", ".key", ""}   # small text files to look inside
SCAN_LIMIT = 2_000_000


def find_problems(folder):
    """Everything in the folder that must never be shipped. Empty list = safe."""
    problems = []
    for path in Path(folder).rglob("*"):
        name = path.name.lower()
        relative = path.relative_to(folder)
        if path.is_dir():
            if name in FORBIDDEN_FOLDERS and path.parent == Path(folder):
                problems.append(f"folder not allowed: {relative}")
            continue
        if any(name.startswith(n) for n in FORBIDDEN_NAMES):
            problems.append(f"secret file: {relative}")
        elif name == ".env" or name.endswith(FORBIDDEN_SUFFIXES):
            problems.append(f"file not allowed: {relative}")
        elif path.suffix.lower() in SCAN_SUFFIXES and path.stat().st_size < SCAN_LIMIT:
            text = path.read_bytes()
            if b"PRIVATE KEY-----" in text:      # PEM private keys look like -----BEGIN ... PRIVATE KEY-----
                problems.append(f"contains a private key: {relative}")
    return problems


READ_ME = """COMPLIANCE DESK
===============

START
  Double-click "Compliance Desk.exe". The app opens in your browser.
  Compliance Desk runs quietly in the background - it has NO window of its own.
  Closing the browser does NOT stop it: open http://127.0.0.1:5000 to get back
  (or double-click Compliance Desk.exe again; it will not start a second copy).
  Other office PCs: Settings > Server shows the address, e.g. http://192.168.29.10:5000

STOP
  1. Ask everyone to finish what they are saving and Log out.
  2. Either: Settings > Server > tick the box > "Stop Compliance Desk" (Admin)
     or:     double-click "Stop Compliance Desk.bat" in this folder.
  3. Check it has stopped: http://127.0.0.1:5000 should no longer open.
     (Task Manager, Ctrl + Shift + Esc, should no longer list "Compliance Desk".)
  Stopping is safe - everything already saved stays saved.
  While stopped: nobody can use the app, and reminders, backups and email-to-task do not run.

IF IT DOES NOT START
  A pop-up message explains why. Details are in data\\logs\\compliance-desk.log.

START AUTOMATICALLY WITH WINDOWS
  Double-click "Start with Windows - turn ON.bat"   (undo: "... turn OFF.bat")

YOUR DATA
  The "data" folder next to the program holds everything (database, logs).
  The ".env" file holds this PC's settings (Gmail App Password) - keep it private.
  Daily backups go to the Google Drive folder chosen in Settings > Backup.

UPDATING TO A NEW VERSION
  1. While it is still running, make a backup: Settings > Backup > Back up now
     (or copy the "data" folder somewhere safe).
  2. Stop Compliance Desk and check it has really stopped (see STOP above).
  3. Replace every file and folder here with the new version EXCEPT "data" and ".env".
  4. Start Compliance Desk again.

Full instructions: docs\\installation-guide.md in the project.
Copyright (c) Compliance Desk. Licensed for use only by the authorised firm.
"""


LIVE_ITEMS = ("data", ".env")       # someone's real data and settings, if the program is used from dist\


def program_is_running():
    """Is Compliance Desk.exe open? Its files are locked then, and its data is in use."""
    if sys.platform != "win32":
        return False
    result = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Compliance Desk.exe"], capture_output=True, text=True)
    return "Compliance Desk.exe" in result.stdout


def set_aside_live_data(dist, holding):
    """PyInstaller empties dist\\Compliance Desk when it rebuilds. If someone's data\\ and .env are
    in there, move them to a holding folder first. Returns the names moved."""
    moved = []
    for name in LIVE_ITEMS:
        if (dist / name).exists():
            holding.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dist / name), str(holding / name))
            moved.append(name)
    return moved


def put_back_live_data(dist, holding, moved):
    dist.mkdir(parents=True, exist_ok=True)
    for name in moved:
        shutil.move(str(holding / name), str(dist / name))
    if holding.exists() and not any(holding.iterdir()):
        holding.rmdir()


def build():
    if program_is_running():
        print("Compliance Desk is running. Close its window first, then build again.")
        return 1
    holding = PROJECT / "dist" / "kept-during-build"
    moved = set_aside_live_data(DIST, holding)
    if moved:
        print(f"Your {' and '.join(moved)} in {DIST} will be kept (moved aside during the build).")
    try:
        return _build_and_check()
    finally:
        # Whatever happens, the data goes back next to the program.
        put_back_live_data(DIST, holding, moved)
        if moved:
            print(f"Put back: {', '.join(moved)}")


def _build_and_check():
    print("Building with PyInstaller (this takes a few minutes)...")
    subprocess.run([sys.executable, "-m", "PyInstaller", "compliance_desk.spec", "--noconfirm", "--clean"],
                   cwd=PROJECT, check=True)
    for item in AUTOSTART.iterdir():                        # the "start with Windows" helpers
        shutil.copy2(item, DIST / item.name)
    (DIST / "READ ME FIRST.txt").write_text(READ_ME, encoding="utf-8")

    problems = find_problems(DIST)                          # checked BEFORE any data is put back
    if problems:
        print("\nBUILD REJECTED - these must not be shipped:")
        for p in problems:
            print("  -", p)
        shutil.rmtree(DIST)
        return 1
    size_mb = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file()) / 1_048_576
    print(f"\nBuild OK and checked: no generator, keys, licence, .env or data inside ({size_mb:.0f} MB).")
    print(f"Program folder: {DIST}")
    return 0


if __name__ == "__main__":
    sys.exit(build())
