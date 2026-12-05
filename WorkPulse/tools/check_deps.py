"""Exit 0 if requirements.txt is already satisfied (so setup can skip pip), else 1.

    python tools/check_deps.py            check
    python tools/check_deps.py --mark     record that requirements were installed
"""
from __future__ import annotations

import hashlib
import re
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQ = ROOT / "requirements.txt"
MARK = Path(sys.prefix) / ".workpulse_requirements.sha256"


def wanted() -> list[str]:
    names = []
    for line in REQ.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if ";" in line:
            spec, marker = line.split(";", 1)
            if "win32" in marker and sys.platform != "win32":
                continue
            line = spec.strip()
        names.append(re.split(r"[<>=!~\[ ]", line, maxsplit=1)[0])
    return names


def main() -> int:
    digest = hashlib.sha256(REQ.read_bytes()).hexdigest()
    if "--mark" in sys.argv:
        MARK.write_text(digest, encoding="utf-8")
        return 0
    missing = []
    for name in wanted():
        try:
            metadata.version(name)
        except metadata.PackageNotFoundError:
            missing.append(name)
    if missing:
        print("Missing packages:", ", ".join(missing))
        return 1
    if not MARK.exists() or MARK.read_text(encoding="utf-8").strip() != digest:
        print("requirements.txt changed since last install")
        return 1
    print("All dependencies already installed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
