"""Library format and numbered migrations (spec §4, R3): a 1.10.2 library is copied first, then brought up to date one
step at a time; a newer library is refused and left as it was; a failed step changes nothing."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest

FIXTURE = kmtest.ROOT / "tests" / "fixtures" / "library-1.10.2.sql"


def old_library(folder, version=0):
    """A library as 1.10.2 left it (tests/fixtures/library-1.10.2.sql) in folder/library.db."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / "library.db"
    db = sqlite3.connect(p)
    db.executescript(FIXTURE.read_text(encoding="utf-8"))
    db.execute(f"PRAGMA user_version = {version}")
    db.commit()
    db.close()
    return p


def table_counts(p):
    import migrations
    db = sqlite3.connect(p)
    try:
        return migrations.counts(db)
    finally:
        db.close()


class Migrations(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()) / "data"

    def test_steps_are_numbered_without_gaps(self):
        import migrations
        nums = [n for n, _ in migrations.steps()]
        self.assertEqual(nums, list(range(2, migrations.FORMAT + 1)))

    def test_1_10_2_library_is_copied_then_brought_up_to_date(self):
        from store import FORMAT, Store
        p = old_library(self.d)
        before = table_counts(p)
        s = Store(p)
        self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0], FORMAT)
        # the copy made first: the 1.10.2 library as it was, rows and all
        self.assertIsNotNone(s.backup)
        self.assertEqual(s.backup.parent, self.d / "backups")
        self.assertEqual(table_counts(s.backup), before)
        self.assertEqual(sqlite3.connect(s.backup).execute("PRAGMA user_version").fetchone()[0], 0)
        # nothing lost
        for t in ("songs", "lines", "notes", "cards", "reviews", "vocab", "decks"):
            self.assertEqual(s.q(f"SELECT COUNT(*) n FROM {t}")[0]["n"], before[t], t)
        self.assertTrue(s.q("SELECT name FROM sqlite_master WHERE name = 'jobs'"))
        s.db.close()

    def test_opening_again_makes_no_new_copy(self):
        from store import Store
        p = old_library(self.d)
        Store(p).db.close()
        s = Store(p)
        self.assertIsNone(s.backup)
        s.db.close()
        self.assertEqual(len(list((self.d / "backups").glob("*.db"))), 1)

    def test_format_1_library_from_r1_builds_is_migrated(self):
        from store import FORMAT, Store
        p = old_library(self.d, version=1)
        s = Store(p)
        self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0], FORMAT)
        self.assertIn("from1", s.backup.name)
        s.db.close()

    def test_new_library_needs_no_copy(self):
        from store import FORMAT, Store
        s = Store(self.d / "library.db")
        self.assertIsNone(s.backup)
        self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0], FORMAT)
        self.assertFalse((self.d / "backups").exists())
        s.db.close()

    def test_only_the_last_three_copies_are_kept(self):
        import migrations
        p = old_library(self.d)
        made = []
        for i in range(5):
            with mock.patch.object(migrations.time, "strftime", return_value=f"2026121{i}-000000"):
                made.append(migrations.backup_before(p, self.d / "backups", 0))
        left = sorted(x.name for x in (self.d / "backups").glob("*.db"))
        self.assertEqual(left, sorted(x.name for x in made[-3:]))

    def test_no_copy_no_migration(self):
        import migrations
        from store import Store
        p = old_library(self.d)
        before = p.read_bytes()
        real = migrations.counts
        calls = []

        def off(db):  # the copy comes out with a row missing
            c = real(db)
            calls.append(1)
            if len(calls) == 2:
                c["songs"] -= 1
            return c
        with mock.patch.object(migrations, "counts", off):
            with self.assertRaises(migrations.MigrationFailed) as e:
                Store(p)
        self.assertIn("Nothing was changed", str(e.exception))
        self.assertEqual(p.read_bytes(), before)
        self.assertEqual(list((self.d / "backups").glob("*")), [])

    def test_a_failing_step_is_rolled_back(self):
        import migrations
        from store import Store
        p = old_library(self.d, version=1)
        m3 = __import__("importlib").import_module("migrations.0003_relative_names")

        def broken(db, ctx):
            db.execute("UPDATE songs SET title = 'changed'")
            raise RuntimeError("disk said no")
        with mock.patch.object(m3, "up", broken):
            with self.assertRaises(migrations.MigrationFailed) as e:
                Store(p)
        self.assertIn("step 3", str(e.exception))
        db = sqlite3.connect(p)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)  # step 2 done, step 3 not at all
        self.assertNotIn("changed", [r[0] for r in db.execute("SELECT title FROM songs")])
        db.close()

    def test_newer_library_is_refused_with_a_plain_message(self):
        import migrations
        from store import LibraryTooNew, Store
        p = old_library(self.d, version=migrations.FORMAT + 1)
        before = p.read_bytes()
        with self.assertRaises(LibraryTooNew) as e:
            Store(p)
        self.assertIn("newer version", str(e.exception))
        self.assertIn("Nothing was changed", str(e.exception))
        self.assertEqual(p.read_bytes(), before)
        self.assertFalse((self.d / "backups").exists())


class Step0002Jobs(unittest.TestCase):
    def test_jobs_table_and_its_rows(self):
        import importlib
        m = importlib.import_module("migrations.0002_jobs")
        db = sqlite3.connect(":memory:")
        m.up(db, {})
        m.up(db, {})  # twice is harmless (R2 builds made the table already)
        db.execute("INSERT INTO jobs(song, step, state) VALUES('s1', 'transcribe', 'queued')")
        self.assertEqual(db.execute("SELECT attempt, eta_s FROM jobs").fetchone(), (0, -1))


class Step0003RelativeNames(unittest.TestCase):
    def setUp(self):
        import importlib
        self.m = importlib.import_module("migrations.0003_relative_names")
        self.d = Path(tempfile.mkdtemp()) / "data"
        self.db = sqlite3.connect(old_library(self.d, version=2))
        for sub, name in (("audio", "s2.m4a"), ("covers", "s2.jpg"), ("clips", "s1-0.mp3")):
            (self.d / sub).mkdir(parents=True, exist_ok=True)
            (self.d / sub / name).write_bytes(b"x")

    def tearDown(self):
        self.db.close()

    def col(self, sql):
        return self.db.execute(sql).fetchone()[0]

    def test_full_paths_into_the_data_folder_become_names(self):
        self.m.up(self.db, {"data": self.d})
        self.assertEqual(self.col("SELECT audio FROM songs WHERE id = 's2'"), "s2.m4a")  # Windows path
        self.assertEqual(self.col("SELECT thumb FROM songs WHERE id = 's2'"), "s2.jpg")  # Mac path
        self.assertEqual(self.col("SELECT audio FROM notes WHERE id = 1"), "s1-0.mp3")

    def test_other_files_are_left_as_they_are(self):
        self.m.up(self.db, {"data": self.d})
        self.assertEqual(self.col("SELECT audio FROM songs WHERE id = 's3'"), r"D:\Music\mine.mp3")  # the song's own file
        # a video not in this library's folder keeps its full path (still found where it is)
        self.assertTrue(self.col("SELECT video FROM songs WHERE id = 's2'").endswith(r"videos\s2.mp4"))
        self.assertEqual(self.col("SELECT audio FROM songs WHERE id = 's1'"), "s1.m4a")
        self.assertEqual(self.col("SELECT audio FROM notes WHERE id = 2"), "s1-0.mp3")

    def test_split(self):
        self.assertEqual(self.m.split(r"C:\a\data\audio\x.m4a"), ("audio", "x.m4a"))
        self.assertEqual(self.m.split("/home/v/data/covers/y.jpg"), ("covers", "y.jpg"))
        self.assertIsNone(self.m.split("x.m4a"))


class StepList(unittest.TestCase):
    """(V, 22 Dec) the Android app can't list its migrations folder: the written-out list must hold every file."""
    def test_list_matches_the_files(self):
        import migrations
        files = sorted(f.stem for f in Path(migrations.__file__).parent.glob("[0-9][0-9][0-9][0-9]_*.py"))
        self.assertEqual(sorted(migrations.STEPS), files)
        self.assertEqual(migrations.FORMAT, int(files[-1][:4]))


if __name__ == "__main__":
    unittest.main()
