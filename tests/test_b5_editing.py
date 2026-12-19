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

    def test_find_genre_asks_wikidata_first(self):
        import genre
        _, api, _ = kmtest.app()
        api.store.save_song("gensong", title="Love wins all", artist="IU", kind="song", status="new", lang="en")
        self.addCleanup(api.store.delete_song, "gensong")
        with mock.patch.object(genre, "_wd", self.fake), mock.patch.object(type(api), "_itunes_genre", lambda *a: "Pop"):
            self.assertEqual(api.find_genre("gensong"), "Ballad")


if __name__ == "__main__":
    unittest.main()
