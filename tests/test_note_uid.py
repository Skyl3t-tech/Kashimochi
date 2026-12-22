"""Format 8 (review 22 Dec): each word has a permanent id Anki knows it by. Words made before keep their number (the
notes already in Anki stay matched); new words get a random one, so two libraries can't clash."""
import importlib
import re
import sqlite3
import unittest

import kmtest

kmtest.ROOT  # (importing it puts app/ on the path)


class NoteUid(unittest.TestCase):
    def test_old_words_keep_their_number(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE notes(id INTEGER PRIMARY KEY, lemma TEXT)")
        db.executemany("INSERT INTO notes(id, lemma) VALUES(?, ?)", [(5, "歌"), (9, "空")])
        importlib.import_module("migrations.0008_note_uid").up(db, {})
        self.assertEqual(db.execute("SELECT uid FROM notes ORDER BY id").fetchall(), [("5",), ("9",)])
        db.execute("INSERT INTO notes(lemma) VALUES('海')")
        uid = db.execute("SELECT uid FROM notes WHERE lemma = '海'").fetchone()[0]
        self.assertRegex(uid, r"^[0-9a-f]{16}$")

    def test_new_words_in_the_library_get_one(self):
        _, api, _ = kmtest.app()
        did = api.create_deck("uid deck", "ja")["id"]
        nid = api.store.x("INSERT INTO notes(deck_id, lang, lemma, created, modified) VALUES(?,?,?,?,?)", (did, "ja", "夢", 0, 0))
        uid = api.store.one("SELECT uid FROM notes WHERE id = ?", (nid,))["uid"]
        self.assertTrue(re.fullmatch(r"[0-9a-f]{16}", uid), uid)

    @unittest.skipUnless(__import__("importlib").util.find_spec("genanki"), "needs genanki")
    def test_anki_id_and_guid(self):
        import genanki
        from ankifiles import note_fields, note_key
        old, new = {"id": 5, "uid": "5", "lemma": "歌"}, {"id": 6, "uid": "0a1b2c3d4e5f6071", "lemma": "空"}
        field = [k for k in note_fields(old, []) if k.endswith("Id")][0]
        self.assertEqual(note_fields(old, [])[field], "5")
        self.assertEqual(note_fields(new, [])[field], "0a1b2c3d4e5f6071")
        self.assertEqual(genanki.guid_for("lyricards", note_key(old)), genanki.guid_for("lyricards", 5))  # as before
        self.assertEqual(note_key({"id": 7}), "7")


if __name__ == "__main__":
    unittest.main()
