"""One log format (F46)."""
import contextlib
import io
import re
import unittest

import kmtest


class LogFormat(unittest.TestCase):
    root = kmtest.ROOT  # (kmtest sets the import path)

    def test_line(self):
        from infra import log
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            log.say("backup", "restored", 3, "files")
            try:
                raise ValueError("boom")
            except ValueError:
                log.error("server", "songs failed")
        lines = out.getvalue().splitlines()
        self.assertRegex(lines[0], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d backup: restored 3 files$")
        self.assertRegex(lines[1], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d server: songs failed")
        self.assertTrue(any("ValueError: boom" in x for x in lines))
        self.assertTrue(all(re.match(r"^(\d{4}-|    )", x) for x in lines), lines)  # continuation lines indented


if __name__ == "__main__":
    unittest.main()
