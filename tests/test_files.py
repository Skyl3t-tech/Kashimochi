"""Files kept safe (F08): an unreadable settings file kept aside, the library's format checked, half-written results
swept, and a song's own file outside the library never deleted."""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import kmtest


class Settings(unittest.TestCase):
    def test_unreadable_settings_kept_aside(self):
        from store import Settings as S
        d = Path(tempfile.mkdtemp())
        (d / "settings.json").write_text('{"deepl_key": "abc", broken', encoding="utf-8")
        s = S(d / "settings.json")
        self.assertEqual(s.get("theme"), "auto")  # defaults
        self.assertTrue((d / "settings.bad").exists())
        self.assertIn("broken", (d / "settings.bad").read_text(encoding="utf-8"))
        s.update({"theme": "dark"})
        self.assertIn("broken", (d / "settings.bad").read_text(encoding="utf-8"))  # never overwritten
        self.assertEqual(S(d / "settings.json").get("theme"), "dark")

    def test_settings_have_a_format(self):
        from store import Settings as S
        d = Path(tempfile.mkdtemp())
        s = S(d / "settings.json")
        s.update({"theme": "dark"})
        self.assertEqual(S(d / "settings.json").data["format"], 1)


class LibraryFormat(unittest.TestCase):
    def test_new_library_gets_the_format(self):
        from store import FORMAT, Store
        p = Path(tempfile.mkdtemp()) / "library.db"
        Store(p).db.close()
        self.assertEqual(sqlite3.connect(p).execute("PRAGMA user_version").fetchone()[0], FORMAT)

    def test_newer_library_is_refused_and_not_changed(self):
        from store import FORMAT, LibraryTooNew, Store
        p = Path(tempfile.mkdtemp()) / "library.db"
        db = sqlite3.connect(p)
        db.execute(f"PRAGMA user_version = {FORMAT + 1}")
        db.execute("CREATE TABLE future(x)")
        db.commit()
        db.close()
        before = p.read_bytes()
        with self.assertRaises(LibraryTooNew):
            Store(p)
        self.assertEqual(p.read_bytes(), before)


class Sweep(unittest.TestCase):
    def test_half_written_results_go(self):
        from infra import fs
        d = Path(tempfile.mkdtemp())
        for n in ("song.partial.m4a", ".tmp-abc.json", "song.m4a", "video.mp4.part", "take.voice.m4a"):
            (d / n).write_bytes(b"x")
        self.assertEqual(fs.sweep([d]), 2)
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["song.m4a", "take.voice.m4a", "video.mp4.part"])

    def test_partial_then_finish(self):
        from infra import fs
        d = Path(tempfile.mkdtemp())
        out = d / "a.m4a"
        tmp = fs.partial(out)
        self.assertEqual(tmp.name, "a.partial.m4a")
        tmp.write_bytes(b"done")
        fs.finish(tmp, out)
        self.assertTrue(out.exists())
        self.assertFalse(tmp.exists())


class OwnFiles(unittest.TestCase):
    def test_deleting_a_song_never_deletes_a_file_outside_the_library(self):
        _, api, _ = kmtest.app()
        mine = Path(tempfile.mkdtemp()) / "my song.mp3"
        mine.write_bytes(b"ID3 my own recording")
        api.store.save_song("ownfile1", title="Mine", kind="song", status="ready", audio=str(mine))
        code, out, _ = kmtest.window_call("delete_song", {"id": "ownfile1"})
        self.assertTrue(out.get("ok"), out)
        time.sleep(0.5)
        self.assertTrue(mine.exists(), "a file outside the library was deleted with its song")
        self.assertIsNone(api.store.song("ownfile1"))


if __name__ == "__main__":
    unittest.main()


class Writing(unittest.TestCase):
    """F08: a step's result is written under its .partial name and takes its real name only when complete."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.final = self.d / "song.m4a"

    def test_complete_result_takes_its_name(self):
        from infra import fs
        with fs.writing(self.final) as tmp:
            self.assertEqual(tmp.name, "song.partial.m4a")  # same extension: ffmpeg picks the format from the name
            tmp.write_bytes(b"new")
            self.assertFalse(self.final.exists())
        self.assertEqual(self.final.read_bytes(), b"new")
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["song.m4a"])

    def test_an_error_leaves_the_old_result(self):
        from infra import fs
        self.final.write_bytes(b"old")
        with self.assertRaises(RuntimeError):
            with fs.writing(self.final) as tmp:
                tmp.write_bytes(b"half")
                raise RuntimeError("stopped")
        self.assertEqual(self.final.read_bytes(), b"old")
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["song.m4a"])

    def test_nothing_written_nothing_named(self):
        from infra import fs
        with fs.writing(self.final):
            pass
        self.assertFalse(self.final.exists())
        w = fs.writing(self.final)
        with self.assertRaises(FileNotFoundError):
            w.done()

    def test_return_code_style(self):
        from infra import fs
        w = fs.writing(self.final)
        w.tmp.write_bytes(b"x")
        w.drop()
        self.assertEqual(list(self.d.iterdir()), [])

    def test_a_folder_of_results_cut_off_is_swept(self):
        from infra import fs
        (self.d / "mix-stems.partial").mkdir()
        (self.d / "mix-stems.partial" / "01 Voice.wav").write_bytes(b"x")
        (self.d / "mix-stems").mkdir()
        self.assertEqual(fs.sweep([self.d]), 1)
        self.assertEqual([p.name for p in self.d.iterdir()], ["mix-stems"])
