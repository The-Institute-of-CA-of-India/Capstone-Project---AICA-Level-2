"""FinSight AI launcher. Uses only the Python standard library.

First run: creates a private environment and installs every library, first from the bundled
"wheels" folder (no internet needed) and otherwise from the public Python package index.
Later runs start immediately.   Options:  --with-claude   asks for the n8n webhook token.
All other options are passed to FinSight_AI.py.
"""

import getpass, hashlib, os, shutil, subprocess, sys, venv
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = HERE / "requirements.txt"
WHEELS = HERE / "wheels"


def environment_folder():
    # Kept outside the package so that the submission folder stays clean.
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(base) / "FinSightAI" / f"env-py{sys.version_info[0]}{sys.version_info[1]}"


def install(folder):
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    marker = folder / "installed.txt"
    wanted = hashlib.sha256(LOCK.read_bytes()).hexdigest()
    if python.exists() and marker.exists() and marker.read_text() == wanted:
        return python
    print("First run: installing the libraries. This happens once and can take a minute.")
    if folder.exists():
        shutil.rmtree(folder)
    venv.create(folder, with_pip=True)
    pip = [str(python), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "-r", str(LOCK)]
    offline = subprocess.run(pip + ["--no-index", "--find-links", str(WHEELS)], capture_output=True)
    if offline.returncode:
        print("The bundled libraries do not match this computer. Downloading them instead...")
        if subprocess.run(pip).returncode:
            sys.exit(
                "The libraries could not be installed. Check the internet connection or use Python 3.12, 3.13 or 3.14 (64-bit)."
            )
    marker.write_text(wanted)
    print("Libraries installed.")
    return python


def main():
    if sys.version_info < (3, 12):
        sys.exit("Python 3.12 or later is required. Install it from https://www.python.org/downloads/")
    options = sys.argv[1:]
    env = dict(os.environ)
    if "--with-claude" in options:
        options.remove("--with-claude")
        if not env.get("FINSIGHT_N8N_TOKEN"):
            token = getpass.getpass(
                "Enter the n8n webhook token (NOT your Claude API key). Nothing is shown while you type: "
            ).strip()
            if len(token) < 24:
                sys.exit("The token must contain at least 24 characters.")
            env["FINSIGHT_N8N_TOKEN"] = token  # held in memory for this run only
    python = install(environment_folder())
    try:
        sys.exit(subprocess.call([str(python), str(HERE / "FinSight_AI.py"), *options], env=env))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
