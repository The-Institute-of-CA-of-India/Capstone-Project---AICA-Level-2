"""Runs every automatic check of TRACES Downloader against the built-in TRACES imitation.
    python run_all_checks.py
(The real TRACES site and the PDF utility can only be checked on a live run.)"""
import os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.stdout.reconfigure(errors="replace")
CHECKS = [("Unit tests", [sys.executable, "-m", "pytest", "-q", "tests"]),
          ("New portal driver", [sys.executable, "tests/new_portal_check.py"]),
          ("Initiate + download in one login (incl. 'Downloaded' status)", [sys.executable, "tests/engine_live_check.py"]),
          ("Expired old requests -> new request + download", [sys.executable, "tests/expired_request_check.py"]),
          ("Browser page: all screens, simulation run", [sys.executable, "tests/ui_sim_check.py"]),
          ("Browser page: live run, CAPTCHA box, Chrome in background", [sys.executable, "tests/ui_live_check.py"])]
if sys.platform.startswith("win"):
    CHECKS.append(("Hidden Chrome window fallback", [sys.executable, "tests/background_fallback_check.py"]))
    CHECKS.append(("FULL CHAIN: request, download, real PDF utility, filed", [sys.executable, "tests/full_chain_check.py"]))
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")   # Windows console = cp1252
ok = True
for name, cmd in CHECKS:
    t0 = time.time()
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    passed = r.returncode == 0
    ok &= passed
    print(f"{'PASS' if passed else 'FAIL'}  {name}  ({int(time.time() - t0)} s)")
    if not passed:
        print((r.stdout + r.stderr)[-3000:])
print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")
sys.exit(0 if ok else 1)
