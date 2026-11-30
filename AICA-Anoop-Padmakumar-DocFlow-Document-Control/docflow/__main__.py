"""Command line:  python -m docflow <command>

  run      start the Streamlit application (sample data is created on the first start)
  init     create the folders and database (the first administrator is created in the browser)
  notify   send overdue notifications now (the web app also does this every 10 minutes)
  backup   copy database, files and log to a backup folder
  patch    apply any pending upgrades to an existing data folder (also done at every start)
  verify   check the audit-log chain
"""
from __future__ import annotations

import sys

from .config import Config


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "run"
    home = argv[2] if len(argv) > 2 else None
    cfg = Config.load(home)
    if cmd in ("run", "demo"):
        import os
        os.environ["DOCFLOW_HOME"] = str(cfg.home)
        sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
        import launcher
        return launcher.main()
    if cmd == "init":
        from .db import init_db
        init_db(cfg)
        print(f"Ready. Data folder: {cfg.home}")
        return 0
    if cmd == "patch":
        from .db import init_db
        init_db(cfg)
        print("Data folder is up to date.")
        return 0
    if cmd == "notify":
        from .db import Ctx
        from .reports import run_overdue_notifications
        print(run_overdue_notifications(Ctx(cfg)), "notification batch(es) sent")
        return 0
    if cmd == "verify":
        from .db import Ctx, verify_audit_chain
        ok, bad, n = verify_audit_chain(Ctx(cfg))
        print(f"{n} entries checked." if ok else f"TAMPERING DETECTED at entry {bad}.")
        return 0 if ok else 1
    if cmd == "backup":
        from .backup import backup
        print(backup(cfg, argv[3] if len(argv) > 3 else str(cfg.home / "backups")))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
