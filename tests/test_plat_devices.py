"""The Android side imports on a computer and says "not available" for what isn't built yet; the computer side never
loads Android modules; device facts are sane; hooks are silent on a computer."""
import subprocess
import sys
import unittest

import kmtest

APP = kmtest.ROOT / "app"


class AndroidStubTest(unittest.TestCase):
    def test_imports_on_a_computer_and_says_not_available(self):
        """Before the shell gives its folders (and on a computer), what needs the phone says so in a sentence. The
        working parts are tested in tests/test_android.py (R4)."""
        from plat import android, NotAvailable
        saved = dict(android._CONFIG)
        android._CONFIG.clear()
        try:
            p = android.make()
            self.assertEqual(p.name, "android")
            self.assertTrue(p.procs.in_process)
            for call in (lambda: p.paths.data(), lambda: p.tools.ffmpeg(), lambda: p.tools.tool("x"),
                         lambda: p.procs.start_worker("x", {}), lambda: p.mic.open()):
                with self.assertRaises(NotAvailable) as e:
                    call()
                self.assertTrue(str(e.exception).endswith("."), str(e.exception))
            self.assertIsNone(p.tools.python())
            self.assertIsNone(p.tools.js_runtime())
            self.assertFalse(p.mic.available())
            self.assertEqual(p.ml.whisper_models(), ["turbo", "small", "base", "tiny"])
            p.hooks.job_started("x")  # no bridge yet: nothing happens
            p.hooks.jobs_idle()
        finally:
            android._CONFIG.update(saved)

    def test_configure_gives_the_folders(self):
        import tempfile
        from pathlib import Path
        from plat import android
        d = Path(tempfile.mkdtemp())
        calls = []

        class Bridge:
            def jobStarted(self, title):
                calls.append(title)
        saved = dict(android._CONFIG), dict(android._BRIDGE)
        try:
            android.configure(app=d / "app", data=d / "data", bridge=Bridge())
            p = android.make()
            self.assertEqual(p.paths.data(), d / "data")
            self.assertEqual(p.paths.named()["AUDIO"], d / "data" / "audio")
            self.assertEqual(p.paths.temp().parent, p.paths.data())
            p.hooks.job_started("Song")
            self.assertEqual(calls, ["Song"])
        finally:
            android._CONFIG.clear(), android._CONFIG.update(saved[0])
            android._BRIDGE.clear(), android._BRIDGE.update(saved[1])
        self.assertGreater(android.make().facts.device().cores, 0)

    def test_desktop_never_loads_android_modules(self):
        code = ("import sys, server; bad = [m for m in ('plat.android', 'java', 'sherpa_onnx') if m in sys.modules];"
                "print(bad)")
        p = subprocess.run([sys.executable, "-c", code], cwd=str(APP), capture_output=True, text=True, timeout=120,
                           env={**__import__("os").environ, "KM_PLATFORM": "desktop"})
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertEqual(p.stdout.strip().splitlines()[-1], "[]")


class DesktopFactsTest(unittest.TestCase):
    def test_device_is_sane(self):
        from plat import P
        d = P.facts.device()
        self.assertIs(d, P.facts.device())  # read once
        self.assertIn(d.os, ("windows", "mac", "linux", sys.platform))
        self.assertGreaterEqual(d.cores, 1)
        self.assertIsInstance(d.has_gpu, bool)
        if sys.platform in ("win32", "linux", "darwin"):
            self.assertGreater(d.ram_total, 256 << 20)
            free = P.facts.ram_available()
            self.assertGreater(free, 0)
            self.assertLessEqual(free, d.ram_total)

    def test_hooks_do_nothing_on_a_computer(self):
        from plat import P
        P.hooks.job_started("x")
        P.hooks.job_progress("x", 0.5, 10)
        P.hooks.jobs_idle()
        P.hooks.on_stop_pressed(lambda: None)

    def test_mic_answers(self):
        from plat import P
        self.assertIsInstance(P.mic.available(), bool)


if __name__ == "__main__":
    unittest.main()
