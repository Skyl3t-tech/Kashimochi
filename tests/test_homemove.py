"""0.5.1's folder and saved keys carried over to the app's present name (app/homemove.py, app/keystore.py)."""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest  # noqa: F401  (sets the test folders before any app module)

import homemove
import keystore
from appname import DATA_ID, OLD_DATA_ID


def library(home, songs=2):
    (home / "data" / "takes").mkdir(parents=True)
    (home / "models" / "turbo").mkdir(parents=True)
    db = sqlite3.connect(home / "data" / "library.db")
    db.execute("CREATE TABLE songs (id TEXT)")
    db.executemany("INSERT INTO songs VALUES (?)", [(str(i),) for i in range(songs)])
    db.commit()
    db.close()
    (home / "data" / "takes" / "t.m4a").write_bytes(b"voice")
    (home / "models" / "turbo" / "model.bin").write_bytes(b"model")


def songs(home):
    db = sqlite3.connect(home / "data" / "library.db")
    try:
        return db.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
    finally:
        db.close()


class Folder(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.old, self.new = self.base / OLD_DATA_ID, self.base / DATA_ID

    def home(self):
        from plat.desktop import home_folder
        return home_folder({"LOCALAPPDATA": str(self.base)}, "win32")

    def whole(self, home):
        self.assertEqual(songs(home), 2)
        self.assertEqual((home / "data" / "takes" / "t.m4a").read_bytes(), b"voice")
        self.assertEqual((home / "models" / "turbo" / "model.bin").read_bytes(), b"model")

    def test_renamed_whole(self):
        library(self.old)
        self.assertEqual(self.home(), self.old)
        self.assertIn(str(self.new), homemove.carry_over(self.old, self.new))
        self.assertFalse(self.old.exists())
        self.whole(self.new)
        self.assertEqual(self.home(), self.new)
        self.assertEqual(homemove.carry_over(self.old, self.new), "")

    def test_first_install(self):
        self.assertEqual(self.home(), self.new)
        self.assertEqual(homemove.carry_over(self.old, self.new), "")
        self.assertFalse(self.new.exists())

    def test_windows_says_no_the_library_stays_in_use(self):
        library(self.old)
        with mock.patch("homemove.os.rename", side_effect=PermissionError(13, "in use")):
            self.assertIn("next start", homemove.carry_over(self.old, self.new, wait=0))
        self.whole(self.old)
        self.assertEqual(self.home(), self.old)

    def test_a_library_already_there_is_left_alone(self):
        library(self.old)
        library(self.new, songs=5)
        self.assertEqual(homemove.carry_over(self.old, self.new), "")
        self.assertEqual((songs(self.old), songs(self.new)), (2, 5))
        self.assertEqual(self.home(), self.new)

    def test_open_in_another_copy(self):
        library(self.old)
        p = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        try:
            (self.old / "data" / "app.pid").write_text(str(p.pid))
            self.assertEqual(homemove.carry_over(self.old, self.new, wait=0), "")
        finally:
            p.communicate(b"\n")
        self.assertTrue(self.old.exists())

    def test_new_folder_without_a_library(self):
        library(self.old)
        (self.new / "data").mkdir(parents=True)
        (self.new / "data" / "install.json").write_text("{}")
        self.assertEqual(self.home(), self.old)
        homemove.carry_over(self.old, self.new)
        self.whole(self.new)
        self.assertEqual(len(list(self.new.glob("data.before-*/install.json"))), 1)

    def test_a_step_that_fails_is_undone(self):
        library(self.old)
        (self.new / "data").mkdir(parents=True)
        real = os.rename

        def rename(a, b):
            if Path(a) == self.old / "data":
                raise PermissionError(13, "in use")
            real(a, b)
        with mock.patch("homemove.os.rename", side_effect=rename):
            homemove.carry_over(self.old, self.new, wait=0)
        self.whole(self.old)
        self.assertEqual(sorted(f.name for f in self.new.iterdir()), ["data"])


class Keys(unittest.TestCase):
    def setUp(self):
        self.kept = {}

        def put(target, value):
            self.kept[target] = value
            if not value:
                del self.kept[target]
            return True
        for p in (mock.patch("keystore._system", return_value="win32"), mock.patch("keystore._win_put", side_effect=put),
                  mock.patch("keystore._win_get", side_effect=lambda t: self.kept.get(t, ""))):
            p.start()
            self.addCleanup(p.stop)

    def test_moved_at_the_first_read(self):
        self.kept[f"{OLD_DATA_ID}/deepl_key"] = "abc"
        self.assertEqual(keystore.get("deepl_key", "."), "abc")
        self.assertEqual(self.kept, {f"{DATA_ID}/deepl_key": "abc"})
        self.assertEqual(keystore.get("deepl_key", "."), "abc")

    def test_refused_the_old_one_stays_and_works(self):
        self.kept[f"{OLD_DATA_ID}/deepl_key"] = "abc"
        with mock.patch("keystore._win_put", return_value=False):
            self.assertEqual(keystore.get("deepl_key", "."), "abc")
        self.assertEqual(self.kept, {f"{OLD_DATA_ID}/deepl_key": "abc"})

    def test_a_removed_key_doesnt_come_back(self):
        self.kept[f"{OLD_DATA_ID}/deepl_key"] = "abc"
        self.assertTrue(keystore.put("deepl_key", "", "."))
        self.assertEqual(self.kept, {})


if __name__ == "__main__":
    unittest.main()
