"""Editing a song, B5 (F14, F19–F22, F06): sections from the timed lyrics, the genre from Wikidata (a stand-in answers
for wikidata.org), and the song details and lyrics editing routes."""
import unittest
from unittest import mock

import kmtest


def L(t, a, b):
    return {"text": t, "start": a, "end": b}


class Sections(unittest.TestCase):
    """F14: intro, verses, chorus (the block sung most often), breaks, outro; "Part n" when nothing repeats."""
    def test_song_shape(self):
        import sections
        lines = [L("first verse line", 12, 15), L("second verse line", 15.5, 18),
                 L("this is the chorus", 22, 25), L("sing it loud", 25.5, 28),
                 L("another verse here", 40, 43), L("and it goes on", 43.5, 46),
                 L("this is the chorus!", 49, 52), L("Sing it loud", 52.5, 55)]
        got = sections.find([{**l, "idx": i} for i, l in enumerate(lines)], 70)
        kinds = [(x["kind"], x["n"]) for x in got]
        self.assertEqual(kinds, [("intro", None), ("verse", 1), ("chorus", 1), ("break", None), ("verse", 2), ("chorus", 2),
                                 ("outro", None)])
        self.assertEqual(got[2]["lines"], [2, 3])

    def test_nothing_repeats(self):
        import sections
        lines = [L("one", 1, 2), L("two", 6, 7), L("three", 11, 12)]
        self.assertEqual([x["kind"] for x in sections.find(lines)], ["part", "part", "part"])
        self.assertEqual(sections.find([]), [])

    def test_on_the_song_page(self):
        _, api, _ = kmtest.app()
        api.store.save_song("secsong", title="S", kind="song", status="ready", duration=30)
        self.addCleanup(api.store.delete_song, "secsong")
        api.store.save_lines("secsong", [L("la la", 1, 2), L("la la", 6, 7)])
        out = api.song("secsong")
        self.assertEqual([x["kind"] for x in out["sections_auto"]], ["chorus", "chorus", "outro"])


class Genre(unittest.TestCase):
    """F22: the song's own genre when an item for it names the artist as performer, else the artist's first genre."""
    def fake(self, params):
        if params["action"] == "wbsearchentities":
            return {"search": [{"id": {"IU": "Q1", "Love wins all": "Q10"}.get(params["search"], "Q99")}]}
        if params.get("props") == "labels":
            return {"entities": {params["ids"]: {"labels": {"en": {"value": {"Q50": "ballad", "Q51": "K-pop music"}[params["ids"]]}}}}}
        ents = {"Q1": {"claims": {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}],
                                  "P136": [{"mainsnak": {"datavalue": {"value": {"id": "Q51"}}}}]}},
                "Q10": {"claims": {"P175": [{"mainsnak": {"datavalue": {"value": {"id": "Q1"}}}}],
                                   "P136": [{"mainsnak": {"datavalue": {"value": {"id": "Q50"}}}, "rank": "preferred"}]}},
                "Q99": {"claims": {}}}
        return {"entities": {q: ents[q] for q in params["ids"].split("|") if q in ents}}

    def test_song_then_artist(self):
        import genre
        with mock.patch.object(genre, "_wd", self.fake):
            self.assertEqual(genre.wikidata_genre("Love wins all", "IU", "ko"), "Ballad")
            self.assertEqual(genre.wikidata_genre("Unknown song", "IU", "ko"), "K-pop")
            self.assertIsNone(genre.wikidata_genre("x", "Nobody", "ko"))
            self.assertIsNone(genre.wikidata_genre("x", "", "ko"))

    def test_offline_is_none(self):
        import genre
        with mock.patch.object(genre, "_wd", side_effect=OSError("offline")):
            self.assertIsNone(genre.wikidata_genre("a", "b"))

    def test_find_genre_asks_wikidata_only(self):
        import genre
        _, api, _ = kmtest.app()
        api.store.save_song("gensong", title="Love wins all", artist="IU", kind="song", status="new", lang="en")
        self.addCleanup(api.store.delete_song, "gensong")
        with mock.patch.object(genre, "_wd", self.fake):
            self.assertEqual(api.find_genre("gensong"), "Ballad")
        self.assertFalse(hasattr(api, "_itunes_genre"))  # decision D6: Apple's iTunes Search dropped
        with mock.patch.object(genre, "_wd", side_effect=OSError("offline")):
            self.assertIsNone(api.find_genre("gensong"))


class LyricsEdit(unittest.TestCase):
    """F19: one line a row; unchanged and reworded lines keep their time, [mm:ss] tags place a line, a song without
    lyrics gets them; F20: furigana you set are kept after the song is analysed again; F21: details and Show the file."""
    def setUp(self):
        _, self.api, _ = kmtest.app()
        self.api.store.save_song("edsong", title="E", kind="song", status="ready", duration=60, lang="en")
        self.api.store.save_lines("edsong", [L("first line", 10, 12), L("second line", 14, 16), L("third line", 20, 22)])
        self.api._queue_align = lambda *a, **k: None
        self.addCleanup(lambda: self.api.__dict__.pop("_queue_align", None))
        self.addCleanup(self.api.store.delete_song, "edsong")

    def lines(self):
        return [(l["text"], l["start"]) for l in self.api.store.lines("edsong")]

    def test_times_kept_and_tags_placed(self):
        d = self.api.lyrics_edit("edsong", "first line\nsecond line, reworded\n[00:18.00] a new line\nthird line\n")
        self.assertEqual(self.lines(), [("first line", 10), ("second line, reworded", 14), ("a new line", 18.0), ("third line", 20)])
        self.assertTrue(d["lyrics_source"].endswith("(corrected by you)"))
        self.assertEqual(len(d["lines"]), 4)

    def test_tagged_line_typed_elsewhere(self):  # (V, 19 Dec: every line after it lost its timing)
        self.api.lyrics_edit("edsong", "[0:42] a late line\nfirst line\nsecond line\nthird line\n")
        self.assertEqual(self.lines(), [("first line", 10), ("second line", 14), ("third line", 20), ("a late line", 42.0)])
        self.api.lyrics_edit("edsong", "first line\n[0:15] in between\nsecond line\nthird line\na late line")
        self.assertEqual(self.lines()[:4], [("first line", 10), ("second line", 14), ("in between", 15.0), ("third line", 20)])

    def test_placed_and_refused(self):
        self.api.lyrics_edit("edsong", "first line\nadded here\nsecond line\nthird line", placed=[{"text": "added here", "at": 12.5}])
        self.assertEqual(self.lines()[1], ("added here", 12.5))
        from infra.errors import UserError
        with self.assertRaises(UserError):
            self.api.lyrics_edit("edsong", "  \n ")
        self.api.store.save_song("edsong", status="working")
        with self.assertRaises(UserError):
            self.api.lyrics_edit("edsong", "x")

    def test_song_without_lyrics(self):
        self.api.store.save_lines("edsong", [])
        self.api.store.save_song("edsong", status="failed")
        self.api.lyrics_edit("edsong", "one\ntwo")
        s = self.api.store.song("edsong")
        self.assertEqual(s["status"], "ready")
        self.assertTrue(s["lyrics_source"].startswith("Pasted"))
        self.assertTrue(all(l["start"] is not None for l in self.api.store.lines("edsong")))

    def test_reading_choices(self):  # (suggestions in Edit furigana: a list of kana, empty without a dictionary)
        r = self.api.reading_choices("運命", "運命")
        self.assertIsInstance(r, list)
        self.assertTrue(all(isinstance(x, str) and x for x in r))

    @unittest.skipUnless(kmtest.japanese_tokenizer(), "needs a Japanese tokenizer (fugashi or Janome)")
    def test_furigana_kept_after_analysis(self):
        self.api.store.save_song("edsong", lang="ja")
        self.api.store.save_lines("edsong", [L("運命の人", 1, 3)])
        self.api.analyze("edsong")
        self.api.readings_save("edsong", [{"text": "運命の人", "seg": 0, "r": "さだめ"}])
        self.api.analyze("edsong")  # analysed again: the reading you set stays
        seg = self.api.store.lines("edsong")[0]["segs"][0]
        self.assertEqual(seg["rb"], [["運命", "さだめ"]])
        d = self.api.song_details("edsong")
        self.assertTrue(d["lines"][0]["words"][0]["fixed"])
        from infra.errors import UserError
        with self.assertRaises(UserError):
            self.api.readings_save("edsong", [{"text": "運命の人", "seg": 0, "r": "unmei"}])
        # a line you rewrite gets the worked-out reading back
        self.api.lyrics_edit("edsong", "運命の人", reset_readings=["運命の人"])
        self.assertEqual(self.api.store.lines("edsong")[0]["segs"][0]["rb"], [["運命", "うんめい"]])

    def test_show_the_file_only_the_songs_own(self):
        import tempfile
        from pathlib import Path
        f = Path(tempfile.mkdtemp()) / "mine.mp3"
        f.write_bytes(b"x")
        shown = []
        with mock.patch.object(type(self.api), "_reveal", staticmethod(lambda p: shown.append(str(p)) or True)):
            self.api.store.save_song("edsong", source_path=str(f))
            self.assertTrue(self.api.song_show_file("edsong"))
            self.assertEqual(shown, [str(f)])
            self.api.store.save_song("edsong", source_path=None, audio=None)
            from infra.errors import UserError
            with self.assertRaises(UserError):
                self.api.song_show_file("edsong")
        code, out, _ = kmtest.phone_call("song_show_file", {"id": "edsong"})
        self.assertFalse(code == 200 and out.get("ok"), out)


if __name__ == "__main__":
    unittest.main()
