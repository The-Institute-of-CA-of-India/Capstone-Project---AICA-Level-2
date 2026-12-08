"""Run the unit, integration and smoke suites:  python run_tests.py [suite ...]"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUITES = ("unit", "integration", "smoke")


def main(names: list[str]) -> int:
    results = []
    for name in names or SUITES:
        if name not in SUITES:
            print(f"Unknown suite '{name}'. Choose from: {', '.join(SUITES)}")
            return 2
        print(f"\n===== {name.upper()} TESTS =====", flush=True)
        suite = unittest.TestLoader().discover(str(ROOT / "tests" / name), top_level_dir=str(ROOT))
        results.append((name, unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)))
    print("\n===== SUMMARY =====")
    for name, result in results:
        print(f"{name:12} run={result.testsRun} failures={len(result.failures)} "
              f"errors={len(result.errors)} skipped={len(result.skipped)}")
    return 0 if all(r.wasSuccessful() and r.testsRun for _, r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
