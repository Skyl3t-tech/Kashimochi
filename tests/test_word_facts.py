"""Opening a song: its words are looked up all at once and kept (V, 29 Dec: up to 25 s from a hard disk), with the answers
the lookups one by one give; the app starts without loading the tokenizers."""
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest
import scoring
from infra import warm
from lang.base import Language
from lang.en import English

WORDS = {"dream": (0, 5.1), "over": (-1, 5.9), "London": (3, 0), "night": (2, 5.6)}


def make(path, words):
    path.unlink(missing_ok=True)  # check: allow (a test's own folder)
    db = sqlite3.connect(path)
    db.executescript("CREATE TABLE entries(id INTEGER PRIMARY KEY, head TEXT, reading TEXT, pos TEXT, glosses TEXT, rank "
                     "INTEGER); CREATE TABLE forms(form TEXT, id INTEGER); CREATE TABLE freq(word TEXT PRIMARY KEY, zipf REAL)")
    for i, (w, (rank, z)) in enumerate(words.items()):
        db.execute("INSERT INTO entries VALUES(?, ?, '', 'noun', '[]', ?)", (i, w, rank))
        db.execute("INSERT INTO forms VALUES(?, ?)", (w, i))
        if z:
            db.execute("INSERT INTO freq VALUES(?, ?)", (w, z))
    db.commit()
    db.close()


class WordFacts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        make(self.dir / "en.db", WORDS)
        self.L = English(self.dir)

    def test_the_same_answers_as_one_by_one(self):
        words = [*WORDS, "Dream", "unknown", "it's", "%'\"", "a\x1fb\x1e"]
        facts = self.L.facts(words)
        for w in words:
            self.assertEqual(facts[w][1], bool(self.L.lookup(w, 1)), w)
        self.assertEqual([facts[w][0] for w in ("dream", "Dream", "London", "unknown")], [5.1, 5.1, 0.0, 0.0])
        self.assertTrue(self.L.is_noise("over"))
        self.assertFalse(self.L.is_noise("dream"))

    def test_a_song_asks_once_and_the_next_time_not_at_all(self):
        lines = [{"idx": i, "segs": [{"t": f"word{chr(97 + i % 26)}{chr(97 + i // 26)}", "w": [
            {"k": f"word{chr(97 + i % 26)}{chr(97 + i // 26)}", "p": "noun"}]}]} for i in range(300)]
        with mock.patch.object(English, "_ask", side_effect=English._ask) as ask:
            first = scoring.pick(self.L, lines, {}, set())
            self.assertLessEqual(ask.call_count, 4)
            ask.reset_mock()
            self.assertEqual(scoring.pick(self.L, lines, {}, set()), first)
            scoring.known_share(self.L, lines, {}, set())
            ask.assert_not_called()

    def test_another_dictionary_is_read_again(self):
        self.assertFalse(self.L.facts(["sakura"])["sakura"][1])
        make(self.dir / "en.db", {**WORDS, "sakura": (0, 3.0)})
        os.utime(self.dir / "en.db", (1, 1))
        self.L._checked = -1.0  # (looked at twice a second at most)
        self.assertEqual(self.L.facts(["sakura"])["sakura"], (3.0, True))

    def test_the_start_and_the_library_load_no_tokenizer(self):
        kmtest.app()
        from features.settings import api
        with mock.patch.object(Language, "tool", side_effect=AssertionError("a tokenizer")):
            api.dict_infos()
            lines = [{"idx": 0, "segs": [{"t": "夢", "w": [{"k": "夢", "p": "noun"}]}]}]
            for L in api.languages.LANGUAGES.values():  # the library's "% of words known"
                scoring.known_share(L(self.dir), lines, {}, set())

    def test_reading_ahead_skips_what_isnt_there(self):
        f = self.dir / "a.bin"
        f.write_bytes(b"x" * 3_000_000)
        self.assertEqual(warm.read([f, self.dir / "no.bin"]), 3.0)


if __name__ == "__main__":
    unittest.main()
