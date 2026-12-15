"""Runs the tests in this folder with plain Python (no pytest needed):

    python tests/run.py            all of them
    python tests/run.py security   only files whose name contains "security"

Each test file is a unittest module (tests/test_*.py). The app's data folder is a fresh temporary folder for the run
(LYRICARDS_DATA, set here before any app module is imported), so nothing touches a real library.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def prepare():
    tmp = Path(tempfile.mkdtemp(prefix="km-tests-"))
    os.environ.setdefault("LYRICARDS_DATA", str(tmp / "data"))
    os.environ.setdefault("LYRICARDS_MODELS", str(tmp / "models"))
    os.environ["KM_TESTS"] = "1"
    for p in (str(ROOT / "app"), str(HERE)):
        if p not in sys.path:
            sys.path.insert(0, p)


def main(argv):
    prepare()
    pattern = f"test_*{argv[0]}*.py" if argv else "test_*.py"
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern=pattern, top_level_dir=str(HERE))
    result = unittest.TextTestRunner(verbosity=1 if os.environ.get("CI") else 2).run(suite)
    print(f"tests: {result.testsRun} run, {len(result.failures)} failed, {len(result.errors)} errors, {len(result.skipped)} skipped")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
