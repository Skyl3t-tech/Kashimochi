"""Which of the words written alike is meant (full songs, 22 Dec): the dictionary's first entry, the pinyin above the
characters, titles Kiwi takes for one name, っ across words in rōmaji, and lyrics longer than the recording."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import kmtest
import lyrics as lyr
from lang.ja import Japanese
from lang.ko import Korean
from lang.zh import Chinese


def dictionary(folder, code, rows):
    """A small dictionary in build_dicts' format: rows of (id, head, reading, meaning, forms)."""
    db = sqlite3.connect(Path(folder) / f"{code}.db")
    db.execute("CREATE TABLE entries(id INTEGER PRIMARY KEY, head TEXT, reading TEXT, pos TEXT, glosses TEXT, rank INTEGER)")
    db.execute("CREATE TABLE forms(form TEXT, id INTEGER)")
    for i, head, reading, meaning, forms in rows:
        db.execute("INSERT INTO entries VALUES(?,?,?,?,?,0)", (i, head, reading, "", json.dumps([meaning])))
        db.executemany("INSERT INTO forms VALUES(?,?)", [(f, i) for f in forms])
    db.commit()
    db.close()


ROOT = kmtest.ROOT  # (kmtest puts app/ on the path)


class Senses(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_japanese(self):
        dictionary(self.tmp.name, "ja", [
            (1, "射る", "いる", "shoot", ["射る", "いる"]), (2, "居る", "いる", "be", ["居る", "いる"]),
            (3, "菊", "きく", "chrysanthemum", ["菊", "きく"]), (4, "聞く", "きく", "hear", ["聞く", "きく"]),
            (5, "里", "り", "league", ["里", "り"]), (6, "里", "さと", "village", ["里", "さと"])])
        L = Japanese(self.tmp.name)
        first = lambda *a, **k: L.lookup(*a, **k)[0]["glosses"][0]  # noqa: E731
        self.assertEqual(first("いる"), "be")
        self.assertEqual(first("いる", 1), "be")
        self.assertEqual(first("里"), "village")
        self.assertEqual(first("里", 3, "り"), "league")
        word = next(w for sg in L.analyze("声をきく") for w in sg.get("w", []) if w["k"] == "きく")
        self.assertEqual(word["h"], "聞く")
        self.assertEqual(first("きく", 3, word["h"]), "hear")
        self.assertEqual(L.word_reading("きく", None, word["h"]), "")  # a spelling isn't shown as a reading
        db = L.db()
        db and db.close()

    def test_small_tsu_across_words(self):
        L = Japanese(self.tmp.name)
        self.assertEqual(L.romanize("さとへいった"), "sato e itta")
        self.assertEqual([sg.get("ro") for sg in L.analyze("いった")], ["it", "ta"])
        self.assertNotIn("っ", L.romanize("あっ"))

    def test_chinese(self):
        dictionary(self.tmp.name, "zh", [
            (1, "告诉", "gào sù", "press charges", ["告诉"]), (2, "告诉", "gào su", "tell", ["告诉"]),
            (3, "弹", "dàn", "crossball", ["弹"]), (4, "弹", "tán", "pluck", ["弹"])])
        L = Chinese(self.tmp.name)
        self.assertEqual(L.lookup("告诉")[0]["glosses"], ["tell"])
        segs = {sg["t"]: sg for sg in L.analyze("你弹了一天告诉我")}
        self.assertEqual(segs["弹"]["ro"], "tán")
        self.assertEqual(L.lookup("弹", 3, segs["弹"]["w"][0]["r"])[0]["glosses"], ["pluck"])
        self.assertEqual(segs["告诉"]["ro"], "gào su")
        db = L.db()
        db and db.close()

    def test_korean_title_is_words(self):
        L = Korean(self.tmp.name)
        if L.kiwi is None:
            self.skipTest("no Kiwi")
        words = [w["k"] for sg in L.analyze("반짝반짝 작은 별") for w in sg.get("w", [])]
        self.assertEqual(words, ["반짝반짝", "작다", "별"])


class Lines(unittest.TestCase):
    def test_latin_lines_are_longer(self):
        words = [{"w": " " + w, "s": i * .3, "e": i * .3 + .25} for i, w in enumerate("I will wait for you until the morning".split())]
        self.assertEqual([l["text"] for l in lyr.lines_from_transcript(words)], ["I will wait for you until the morning"])

    def test_lyrics_longer_than_the_recording(self):
        words = [{"w": "abcdef", "s": 1.0, "e": 3.0}, {"w": "ghijkl", "s": 4.0, "e": 6.0}]
        text = ["abcdef", "ghijkl", "mnopqr", "stuvwx", "yz1234", "567890"]
        lines = lyr.align([{"text": t} for t in text], words)
        self.assertEqual([l["text"] for l in lyr.drop_unsung_end(lines, words, 7.0)], text[:2])
        self.assertEqual(len(lyr.drop_unsung_end(lines, words, 60.0)), 6)  # room for them: they stay
        kept = lyr.align([{"text": t} for t in text[:3]], words)  # one line the model missed stays
        self.assertEqual(len(lyr.drop_unsung_end(kept, words)), 3)


if __name__ == "__main__":
    unittest.main()
