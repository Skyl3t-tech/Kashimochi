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


class DeletedStaysDeleted(unittest.TestCase):
    """A song deleted while its job still runs isn't brought back as an empty card by the job's late writes."""
    def test_late_writes_dropped_until_added_again(self):
        from store import Store
        st = Store(Path(tempfile.mkdtemp()) / "library.db")
        st.save_song("file-abc", kind="song", status="working", title="A song")
        st.delete_song("file-abc")
        st.save_song("file-abc", step="Listening again...")  # the job, still running
        st.save_song("file-abc", status="ready")
        self.assertIsNone(st.song("file-abc"))
        st.save_lines("file-abc", [{"text": "late", "start": 1, "end": 2}])  # its lyrics, its transcript: dropped too
        st.save_transcript("file-abc", [{"w": "late", "s": 1, "e": 2}], "turbo")
        self.assertEqual((st.lines("file-abc"), st.transcript("file-abc")), ([], None))
        st.revive("file-abc")  # you add the same file again
        st.save_song("file-abc", kind="song", status="queued")
        self.assertEqual(st.song("file-abc")["status"], "queued")


if __name__ == "__main__":
    unittest.main()
