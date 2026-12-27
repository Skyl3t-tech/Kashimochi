"""App basics 0.2.0 (app/app_basics, app/web/app-basics), by this app's own author under the MIT licence: taken in as it is
and never changed here, so nothing written for this GPL app ends up in the library. A new version is copied whole, and its
sums below with it. Also the problem report made with it."""
import hashlib
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from kmtest import window_call

APP = Path(__file__).resolve().parent.parent / "app"
SUMS = {
    "app_basics/LICENSE": "d13e74721e060fc133cd3c4790091e3bb55ec7769e149a5e5adc1025e791b6d6",
    "app_basics/__init__.py": "9cb22d73046c31e3952c108e98aa53e95ad1836754fa9110777388e9d3b5e318",
    "app_basics/errors.py": "10cd04adadf68a70031e9a4ef29280920e058130de5654593f40ef6da1634341",
    "app_basics/fs.py": "b1e6b8e641c331e61396b35f6801d8b76fe7486f9bc95974433bf08458bc6882",
    "app_basics/report.py": "7badd8da6961534007928a1a44b464ab061826d2814a16f271c365a43c3aa61b",
    "web/app-basics/LICENSE": "d13e74721e060fc133cd3c4790091e3bb55ec7769e149a5e5adc1025e791b6d6",
    "web/app-basics/app-basics.css": "6c5fb14b5072ca96a2cb55066877084f2b2602a144563e289b385bba519e56ad",
    "web/app-basics/app-basics.js": "f781642b7c4f9adc21ccd3d07c6a47d97b297fa3748b72e7b43546dbde257c63",
    "web/app-basics/i18n/es.json": "f6f21d1a3ebd72f3ce25cc1e629989e9cf1562cdd946f60dd3f47f5fbf861b0d",
    "web/app-basics/i18n/fr.json": "9b7db99f70d56fdad7918c0cddb667aa8ee632b6fab612b4d22cb1d143673ee9",
    "web/app-basics/i18n/ja.json": "6b04cd3ce8ba72c4970ee9ced2b38bf349a29439fa26b06d13a4d9a9dae7920c",
    "web/app-basics/i18n/ko.json": "e285f6305c753338d014dcdcdedcb5cd885df90722d1b240cf84fb5b6325dd50",
    "web/app-basics/i18n/zh-Hans.json": "47c007a26eb44e75717b0e1b7dd28ef50f694d4914a0bd3ab211ca26d15ae4fa",
    "web/app-basics/i18n/zh-Hant.json": "c4b5a5456c882fe435dd1e80694739888472c3ec3dcc2866f0c8803d52e60387",
}


class TakenAsItIs(unittest.TestCase):
    def test_unchanged(self):
        here = {f.relative_to(APP).as_posix() for d in ("app_basics", "web/app-basics") for f in (APP / d).rglob("*")
                if f.is_file() and "__pycache__" not in f.parts}
        self.assertEqual(here, set(SUMS))
        for name, want in SUMS.items():
            data = (APP / name).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(data).hexdigest(), want, f"{name}: change it in App basics, then copy it here")

    def test_one_fs(self):
        import app_basics.fs
        from infra import fs
        self.assertIs(fs, app_basics.fs)


class Report(unittest.TestCase):
    def test_text_and_email(self):
        ok = window_call("problem_report", {})[1]["result"]
        self.assertIn("--- end of the log ---", ok["text"])
        self.assertNotIn(str(Path.home()) + "/", ok["text"])
        self.assertTrue(ok["url"].startswith("mailto:hello@tobiume.app?subject="))

    def test_a_downloader_that_doesnt_answer(self):
        """A user's Mac, 25 Dec: the report waited 30 s for yt-dlp's version, with nothing on the screen."""
        from features.models import api

        class It(api.ModelsApi):
            pass
        it, asked = It(), []

        def slow(args, timeout=0):
            asked.append(args)
            time.sleep(0.6)
            return 0, "2026.12.12\n", ""
        with mock.patch.object(api.media, "run", slow):
            t = time.time()
            self.assertEqual(it.ytdlp_version(wait=0.1), {"version": ""})
            self.assertEqual(it.ytdlp_version(wait=0.1), {"version": ""})
            self.assertLess(time.time() - t, 0.5)
            self.assertEqual(it.ytdlp_version(), {"version": "2026.12.12"})
            self.assertEqual(it.ytdlp_version(wait=0), {"version": "2026.12.12"})
        self.assertEqual(len(asked), 1)


if __name__ == "__main__":
    sys.exit(unittest.main())
