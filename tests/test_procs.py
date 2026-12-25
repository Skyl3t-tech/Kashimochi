"""Running tools (plat Procs): a Stop ends the child and everything it started, within 3 seconds, on Windows (the
whole tree) and elsewhere (the process group); a timeout does the same; media.run still answers (code, out, err)."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import kmtest

assert kmtest.ROOT  # sets the app's path and data folder

# a child that starts a grandchild which sleeps, says both ids, then sleeps itself
PARENT = r"""
import subprocess, sys, time
g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
print("pids", __import__("os").getpid(), g.pid, flush=True)
time.sleep(120)
"""


def gone(pid):
    """True when the process has ended (a zombie waiting to be collected counts as ended)."""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return True
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value != 259
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return False


def wait_gone(pids, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if all(gone(p) for p in pids):
            return True
        time.sleep(0.05)
    return all(gone(p) for p in pids)


class TreeKillTest(unittest.TestCase):
    def setUp(self):
        from plat import P
        self.P = P
        self.script = Path(tempfile.mkdtemp(prefix="km-procs-")) / "parent.py"
        self.script.write_text(PARENT, encoding="utf-8")

    def start(self):
        h = self.P.procs.spawn([sys.executable, str(self.script)])
        for line in h.lines():
            if line.startswith("pids "):
                _, a, b = line.split()
                return h, int(a), int(b)
        self.fail("the child said nothing")

    def test_stop_ends_child_and_grandchild(self):
        h, child, grand = self.start()
        self.assertFalse(gone(child))
        self.assertFalse(gone(grand))
        t = time.time()
        h.stop()
        self.assertTrue(wait_gone([child, grand], 3.0 - (time.time() - t)), "a process outlived Stop by 3 s")
        self.assertFalse(h.alive())

    def test_kill_is_the_same_stop(self):  # 1.10's code calls p.kill() on what it keeps in Api.active
        h, child, grand = self.start()
        h.kill()
        self.assertTrue(wait_gone([child, grand], 3.0))

    def test_stop_all_on_quit(self):
        from plat.desktop import DesktopProcs
        own = DesktopProcs(self.P.tools)  # its own set of children, so other tests' processes are left alone
        hs = []
        for _ in range(2):
            h = own.spawn([sys.executable, str(self.script)])
            line = next(x for x in h.lines() if x.startswith("pids "))
            hs += [int(p) for p in line.split()[1:]]
        own.stop_all()
        self.assertTrue(wait_gone(hs, 3.0))

    def test_run_timeout_ends_the_tree(self):
        marker = Path(tempfile.mkdtemp(prefix="km-procs-")) / "pids.txt"
        code = PARENT.replace('print("pids"', f'open({str(marker)!r}, "w").write(str(g.pid)); print("pids"')
        t = time.time()
        with self.assertRaises(subprocess.TimeoutExpired):
            self.P.procs.run([sys.executable, "-c", code], timeout=2)
        self.assertLess(time.time() - t, 8)
        self.assertTrue(wait_gone([int(marker.read_text())], 3.0))

    def test_run_answers_like_before(self):
        r = self.P.procs.run([sys.executable, "-c", "import sys; print('out é'); print('err', file=sys.stderr); sys.exit(3)"])
        self.assertEqual((r.code, r.out.strip(), r.err.strip()), (3, "out é", "err"))
        r = self.P.procs.run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()[::-1])"],
                             input=b"abc", binary=True)
        self.assertEqual(r.out, b"cba")
        import media
        code, out, err = media.run([sys.executable, "-c", "print('hi')"])
        self.assertEqual((code, out.strip()), (0, "hi"))

    def test_on_line(self):
        got = []
        h = self.P.procs.spawn([sys.executable, "-c", "print('a'); print('b')"], on_line=got.append)
        self.assertEqual(h.wait(), 0)
        self.assertEqual(got, ["a", "b"])


if __name__ == "__main__":
    unittest.main()
