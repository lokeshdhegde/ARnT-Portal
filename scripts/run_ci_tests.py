"""Run deterministic regression checks without the live external Credly scenario."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item

if __name__ == "__main__":
    discovered = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    selected = unittest.TestSuite(test for test in cases(discovered)
        if test.id() != "test_user_scenarios.TestUserScenarios.test_scan_qr_platform_link")
    result = unittest.TextTestRunner(verbosity=1).run(selected)
    raise SystemExit(0 if result.wasSuccessful() else 1)
