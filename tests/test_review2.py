"""Second review (22 Dec): deck import media wait until the import is confirmed and the import is one commit; deck
names checked on rename and export file names safe and never over an earlier export; a phone isn't told the
computer's file paths in recent video sources."""
import tempfile
import unittest
from pathlib import Path

import kmtest
from kmtest import window_call, window_port
from test_security import upload


def an_apkg():
    import genanki
    d = Path(tempfile.mkdtemp())
    snd = d / "hello-review2.mp3"
    snd.write_bytes(b"ID3 not really a sound")
    m = genanki.Model(1607392319, "Basic", fields=[{"name": "Front"}, {"name": "Back"}],
                      templates=[{"name": "Card 1", "qfmt": "{{Front}}", "afmt": "{{Back}}"}])
    deck = genanki.Deck(2059400110, "Review two")
    deck.add_note(genanki.Note(model=m, fields=["こんにちは-r2 [sound:hello-review2.mp3]", "hello"]))
    deck.add_note(genanki.Note(model=m, fields=["さようなら-r2", "goodbye"]))
    p = d / "review2.apkg"
    genanki.Package(deck, media_files=[str(snd)]).write_to_file(str(p))
    return p.read_bytes()


@unittest.skipUnless(__import__("importlib").util.find_spec("genanki") and __import__("importlib").util.find_spec("zstandard"),
                     "needs genanki and zstandard")
class DeckImport(unittest.TestCase):
    def test_media_wait_for_the_commit(self):
        import paths
        _, api, tok = kmtest.app()
        code, out, _ = upload(window_port(), an_apkg(), "review2.apkg", tok)
        self.assertEqual(code, 200, out)
        t = out["token"]
        code, pv, _ = window_call("import_preview", {"token": t})
        self.assertTrue(pv["ok"], pv)
        self.assertFalse(list(paths.CLIPS.glob("anki_hello-review2*")), "media written before the import was confirmed")
        model = pv["result"]["models"][0]
        code, r, _ = window_call("import_commit", {"token": t, "model_id": model["id"], "mapping": {"word": 0, "meaning": 1},
                                                   "lang": "ja", "deck_name": "Review two import"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["result"]["added"], 2)
        self.assertTrue(list(paths.CLIPS.glob("anki_hello-review2*")))
        n = api.store.one("SELECT audio FROM notes WHERE lemma = ?", ("こんにちは-r2",))
        self.assertTrue(n and n["audio"].startswith("anki_hello-review2"), n)


class Decks(unittest.TestCase):
    def test_rename_checked(self):
        _, api, _ = kmtest.app()
        a = window_call("create_deck", {"name": "R2 first", "lang": "ja"})[1]["result"]["id"]
        window_call("create_deck", {"name": "R2 second", "lang": "ja"})
        self.assertFalse(window_call("update_deck", {"id": a, "name": "  "})[1]["ok"])
        self.assertFalse(window_call("update_deck", {"id": a, "name": "r2 SECOND"})[1]["ok"])
        self.assertTrue(window_call("update_deck", {"id": a, "name": "R2 renamed"})[1]["ok"])

    def test_file_names(self):
        from features.decks.api import file_name, unique_path
        self.assertEqual(file_name("Song words. "), "Song words")
        self.assertEqual(file_name('a/b:c?'), "a_b_c_")
        self.assertEqual(file_name("CON"), "CON deck")
        self.assertEqual(file_name("..."), "deck")
        d = Path(tempfile.mkdtemp())
        (d / "x.apkg").write_bytes(b"old")
        self.assertEqual(unique_path(d / "x.apkg"), d / "x 2.apkg")


class Batch(unittest.TestCase):
    def test_a_failed_batch_writes_nothing(self):
        _, api, _ = kmtest.app()
        with self.assertRaises(RuntimeError):
            with api.store.batch():
                api.store.x("INSERT INTO collections(name, url, created) VALUES(?,?,?)", ("r2-batch", "", 0))
                raise RuntimeError("stop")
        self.assertIsNone(api.store.one("SELECT name FROM collections WHERE name = ?", ("r2-batch",)))


class PhoneSources(unittest.TestCase):
    def test_file_paths_hidden_from_phones(self):
        _, api, _ = kmtest.app()
        api.store.x("INSERT OR REPLACE INTO sources(id, kind, ref, title, status, created) VALUES(?,?,?,?,?,?)",
                    ("r2src", "file", "C:/Users/me/Videos/secret.mp4", "secret", "ready", 9e12))
        code, out, _ = kmtest.phone_call("recent_sources")
        if code == 403:
            return  # (not on the phone list at all)
        row = next(r for r in out["result"] if r["id"] == "r2src")
        self.assertEqual(row["ref"], "")
        row = next(r for r in window_call("recent_sources")[1]["result"] if r["id"] == "r2src")
        self.assertEqual(row["ref"], "C:/Users/me/Videos/secret.mp4")


if __name__ == "__main__":
    unittest.main()
