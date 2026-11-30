"""Daqeeq launcher (v3.2). The exe starts here.

Kept deliberately small and never replaced by a patch: it applies a verified patch if one is
installed (see patching.py), then starts the program. If the patched program fails to start, it
falls back to the version built into the exe and tells the user.
"""

import sys
from pathlib import Path

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
for p in (str(BASE), str(BASE / "app"), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.append(p)

import patching  # noqa: E402

BUILT_VERSION = "3.2.0"     # the exe's own version; patches must share its major.minor
sys._daqeeq_built = BUILT_VERSION


def _purge():
    for name in list(sys.modules):
        if name in ("fawtara_gui", "themes") or name.split(".")[0] == "fawtara_readiness":
            del sys.modules[name]


def run():
    applied = None
    try:
        applied = patching.activate(BASE, BUILT_VERSION)
    except Exception:  # noqa: BLE001  (a broken patch must never stop the program)
        applied = None
    if applied:
        try:
            import fawtara_gui
        except Exception as exc:  # noqa: BLE001
            # fall back to the built-in code
            pdir = getattr(sys, "_daqeeq_patch", {}).get("dir", "")
            sys.path[:] = [x for x in sys.path if not x.startswith(pdir)] if pdir else sys.path
            sys._daqeeq_patch = {"failed": f"{exc.__class__.__name__}: {exc}", "version": applied.get("version", "")}
            _purge()
            import fawtara_gui
    else:
        import fawtara_gui
    fawtara_gui.main()


if __name__ == "__main__":
    run()
