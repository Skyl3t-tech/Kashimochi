"""Moving a 1.10 library (spec §4, R3): copied, checked (sizes, SHA-256, rows, integrity), put in place in one rename,
then migrated; refused with the copy removed when anything differs; the old folder never changed."""
import hashlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest

FIXTURE = kmtest.ROOT / "tests" / "fixtures" / "library-1.10.2.sql"


def make_old(root):
    """A 1.10 install's folders: data (library, settings, songs, covers, a take) and models."""
    data, models = Path(root) / "data", Path(root) / "models"
    data.mkdir(parents=True)
    db = sqlite3.connect(data / "library.db")
    db.executescript(FIXTURE.read_text(encoding="utf-8"))
    db.commit()
    db.close()
    (data / "settings.json").write_text('{"theme": "dark", "deepl_key": "k"}', encoding="utf-8")
    for rel, size in (("audio/s1.m4a", 3000), ("audio/s2.m4a", 5000), ("covers/s2.jpg", 700), ("takes/t1.m4a", 4000),
                      ("takes/t1.json", 50), ("clips/s1-0.mp3", 900), ("audio/s9.partial.m4a", 10), ("partial/x", 5)):
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(os.urandom(size))
    (models / "vocals").mkdir(parents=True)
    (models / "vocals" / "m.onnx").write_bytes(os.urandom(2000))
    return data, models


def snapshot(folder):
    """Every file's name, size, modification time and SHA-256: the old folder must stay exactly this."""
    out = {}
    for f in sorted(Path(folder).rglob("*")):
        if f.is_file():
            st = f.stat()
            out[f.relative_to(folder).as_posix()] = (st.st_size, st.st_mtime_ns, hashlib.sha256(f.read_bytes()).hexdigest())
    return out


class Move(unittest.TestCase):
    def setUp(self):
        import libmove
        self.lm = libmove
        self.tmp = Path(tempfile.mkdtemp())
        self.old, self.old_models = make_old(self.tmp / "Programs" / "Kashimochi")
        self.before = snapshot(self.old.parent)
        self.new = self.tmp / "Lyricards" / "data"
        self.new_models = self.tmp / "Lyricards" / "models"

    def tearDown(self):
        self.assertEqual(snapshot(self.old.parent), self.before, "the old folder was changed")

    def prepare(self):
        return self.lm.prepare(self.old, self.new, self.old_models, self.new_models)

    def test_copy_checked_put_in_place_then_migrated(self):
        from store import FORMAT, Store
        s = self.prepare()
        self.assertTrue(s["verified"])
        self.assertEqual(s["sha256_checked"], 3)  # settings.json and the two take files
        self.assertFalse(self.new.exists())  # only at the next start
        self.assertTrue(self.lm.apply_pending(self.new, self.new_models))
        self.assertFalse(self.lm.incoming(self.new).exists())
        self.assertTrue((self.new_models / "vocals" / "m.onnx").is_file())
        self.assertFalse((self.new / "audio" / "s9.partial.m4a").exists())  # half-written results are not carried over
        self.assertFalse((self.new / "partial").exists())
        st = Store(self.new / "library.db")
        self.assertEqual(st.db.execute("PRAGMA user_version").fetchone()[0], FORMAT)
        self.assertEqual(st.q("SELECT COUNT(*) n FROM songs")[0]["n"], 3)
        self.assertEqual(st.q("SELECT COUNT(*) n FROM cards")[0]["n"], 2)
        self.assertEqual(st.song("s2")["audio"], "s2.m4a")  # 1.10's full path into its folder, now a name here
        self.assertEqual(st.song("s3")["audio"], r"D:\Music\mine.mp3")
        self.assertTrue(list((self.new / "backups").glob("*.db")))  # the migration's own copy first
        st.db.close()
        m = self.lm.moved_from(self.new)
        self.assertEqual((m["from"], m["still_there"]), (str(self.old), True))

    def test_rows_still_in_the_wal_file_are_carried_and_the_old_files_not_touched(self):
        db = sqlite3.connect(self.old / "library.db")  # as 1.10 leaves a library it didn't close (a crash)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("INSERT INTO songs(id, title) VALUES('w1', 'only in the wal')")
        db.commit()
        try:
            self.assertGreater((self.old / "library.db-wal").stat().st_size, 0)
            self.before = snapshot(self.old.parent)
            s = self.prepare()
            self.assertEqual(s["rows"]["songs"], 4)
            self.assertEqual(snapshot(self.old.parent), self.before)
        finally:
            db.close()
            self.before = snapshot(self.old.parent)
        self.lm.apply_pending(self.new, self.new_models)
        c = sqlite3.connect(self.new / "library.db")
        self.assertEqual(c.execute("SELECT title FROM songs WHERE id = 'w1'").fetchone()[0], "only in the wal")
        c.close()

    def test_a_file_cut_short_is_refused(self):
        real = shutil.copy2

        def short(src, dst):
            real(src, dst)
            if Path(src).name == "s2.m4a":
                with open(dst, "r+b") as f:
                    f.truncate(100)
        with mock.patch.object(self.lm.shutil, "copy2", short):
            with self.assertRaises(self.lm.MoveRefused) as e:
                self.prepare()
        self.assertIn("audio/s2.m4a has a different size", str(e.exception))
        self.assertIn("wasn't changed", str(e.exception))
        self.assertFalse(self.lm.incoming(self.new).exists())
        self.assertFalse(self.lm.incoming(self.new_models).exists())
        self.assertFalse(self.lm.apply_pending(self.new, self.new_models))
        self.assertFalse(self.new.exists())

    def test_a_take_with_other_contents_is_refused(self):
        real = shutil.copy2

        def flip(src, dst):
            real(src, dst)
            if Path(src).name == "t1.m4a":
                b = bytearray(Path(dst).read_bytes())
                b[10] ^= 0xFF
                Path(dst).write_bytes(bytes(b))
        with mock.patch.object(self.lm.shutil, "copy2", flip):
            with self.assertRaises(self.lm.MoveRefused) as e:
                self.prepare()
        self.assertIn("takes/t1.m4a has different contents", str(e.exception))
        self.assertFalse(self.lm.incoming(self.new).exists())

    def test_rows_that_differ_are_refused(self):
        real = self.lm._counts_ro

        def more(p):
            c = real(p)
            c["cards"] += 1
            return c
        with mock.patch.object(self.lm, "_counts_ro", more):
            with self.assertRaises(self.lm.MoveRefused) as e:
                self.prepare()
        self.assertIn("table cards: 3 rows in the old library, 2 in the copy", str(e.exception))
        self.assertFalse(self.lm.incoming(self.new).exists())

    def test_not_enough_space_copies_nothing(self):
        with mock.patch.object(self.lm, "_free", lambda p: 1000):
            with self.assertRaises(self.lm.MoveRefused) as e:
                self.prepare()
        self.assertIn("Not enough free space", str(e.exception))
        self.assertFalse(self.lm.incoming(self.new).exists())

    def test_old_app_still_open_is_refused(self):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            (self.old / "app.pid").write_text(str(p.pid))
            self.before = snapshot(self.old.parent)
            with self.assertRaises(self.lm.MoveRefused) as e:
                self.prepare()
            self.assertIn("still open", str(e.exception))
        finally:
            p.kill()
            p.wait()

    def test_a_library_with_songs_is_never_replaced(self):
        from store import Store
        self.prepare()
        st = Store(self.new / "library.db")
        st.save_song("mine", title="Already here")
        st.db.close()
        self.assertFalse(self.lm.apply_pending(self.new, self.new_models))
        self.assertTrue(self.lm.pending(self.new))
        self.assertTrue(Store(self.new / "library.db").song("mine"))

    def test_an_empty_first_start_library_is_kept_aside(self):
        from store import Store
        self.prepare()
        Store(self.new / "library.db").db.close()  # the app started once, empty
        self.assertTrue(self.lm.apply_pending(self.new, self.new_models))
        aside = list(self.new.parent.glob("data.empty-*"))
        self.assertEqual(len(aside), 1)
        self.assertTrue((aside[0] / "library.db").is_file())

    def test_command_line(self):
        to = self.tmp / "movetest"
        out = subprocess.run([sys.executable, str(kmtest.ROOT / "app" / "libmove.py"), "--from", str(self.old),
                              "--models", str(self.old_models), "--to", str(to)], capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("OK:", out.stdout)
        self.assertTrue((to / "data" / "library.db").is_file())
        self.assertTrue((to / "models" / "vocals" / "m.onnx").is_file())


class Find(unittest.TestCase):
    def test_where_1_10_is_looked_for(self):
        import libmove
        c = libmove.candidates({"LOCALAPPDATA": r"C:\L"}, "win32")
        self.assertIn((Path(r"C:\L") / "Programs" / "Kashimochi" / "data", Path(r"C:\L") / "Programs" / "Kashimochi" / "models"), c)
        self.assertIn(Path(r"C:\L") / "Programs" / "Lyricards" / "data", [d for d, _ in c])
        m = libmove.candidates({}, "darwin", home="/Users/v")
        self.assertEqual(m[0][0], Path("/Users/v/Library/Application Support/Lyricards/data"))

    def test_found_with_its_size_and_counts_but_not_the_own_folder(self):
        import libmove
        tmp = Path(tempfile.mkdtemp())
        make_old(tmp / "Programs" / "Kashimochi")
        f = libmove.find(tmp / "new" / "data", {"LOCALAPPDATA": str(tmp)}, "win32")
        self.assertEqual(len(f), 1)
        self.assertEqual((f[0]["songs"], f[0]["cards"], f[0]["running"]), (3, 2, False))
        self.assertGreater(f[0]["size"], 10000)
        self.assertEqual(libmove.find(tmp / "Programs" / "Kashimochi" / "data", {"LOCALAPPDATA": str(tmp)}, "win32"), [])


class Routes(unittest.TestCase):
    def test_window_only(self):
        import features
        from infra.routes import Routes
        r = Routes(features.MANIFESTS)
        self.assertTrue(r.allowed("oldlib_find", "window"))
        self.assertFalse(r.allowed("oldlib_find", "phone"))
        self.assertFalse(r.allowed("oldlib_move", "phone"))

    def test_find_through_the_window(self):
        _, api, _ = kmtest.app()
        out = api.oldlib_find()
        self.assertEqual(set(out), {"found", "free", "moved", "waiting", "busy", "songs_here"})
        with self.assertRaises(Exception):
            api.oldlib_move(99)


if __name__ == "__main__":
    unittest.main()
