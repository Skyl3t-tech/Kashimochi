"""Song details from MusicBrainz, covers from the Cover Art Archive, genres from Wikidata (report C item 3), with a
stand-in for the network (nothing leaves this computer): MusicBrainz's rules (a User-Agent with the app, its version
and the repository as contact, no e-mail; never two requests less than a second apart), the search's matches
(original script, the alphabet name, the first official album), the cover saved for that one song (a non-picture
refused), the Wikidata genre through the artist's link, and the window's routes."""
import json
import re
import unittest
from unittest import mock

import kmtest

import appname
import musicbrainz as mb

ART = "4f2c2b1e-1111-4a5b-9c9d-0123456789ab"
REL = "0b5d7a3c-2222-4a5b-9c9d-0123456789ab"
RG = "9e8d7c6b-3333-4a5b-9c9d-0123456789ab"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
SEARCH = {"recordings": [
    {"id": "r1", "score": 100, "title": "Lemon", "length": 255000,
     "artist-credit": [{"name": "米津玄師", "artist": {"id": ART, "name": "米津玄師", "sort-name": "Yonezu, Kenshi"}}],
     "releases": [{"id": "bootleg", "title": "Live", "status": "Bootleg", "date": "2019", "release-group": {"id": RG, "primary-type": "Album"}},
                  {"id": REL, "title": "Lemon", "status": "Official", "date": "2018-03-14", "release-group": {"id": RG, "primary-type": "Single"}}]},
    {"id": "r2", "score": 60, "title": "Lemon Tree", "length": 190000,
     "artist-credit": [{"name": "Fools Garden", "artist": {"id": "x", "name": "Fools Garden", "sort-name": "Fools Garden"}}],
     "releases": []},
]}
ARTIST = {"id": ART, "relations": [{"type": "wikidata", "url": {"resource": "https://www.wikidata.org/wiki/Q11292286"}},
                                    {"type": "official homepage", "url": {"resource": "https://reissuerecords.net/"}}]}


class Net:
    def __init__(self, cover=JPEG):
        self.calls, self.clock, self.slept, self.cover = [], 100.0, [], cover

    def fetch(self, url, headers, binary=False, max_size=0):
        self.calls.append((url, headers, self.clock))
        if url.startswith(mb.CAA):
            if "/release/" in url:
                raise OSError("404")
            return self.cover
        if "/recording?" in url:
            return SEARCH
        if f"/artist/{ART}?" in url:
            return ARTIST
        raise AssertionError(url)

    def sleep(self, s):
        self.slept.append(s)
        self.clock += s

    def now(self):
        return self.clock


class MusicBrainzTest(unittest.TestCase):
    def setUp(self):
        self.net = Net()
        for name, v in (("FETCH", self.net.fetch), ("SLEEP", self.net.sleep), ("CLOCK", self.net.now)):
            p = mock.patch.object(mb, name, v)
            p.start()
            self.addCleanup(p.stop)
        mb._last[0] = 0.0

    def test_rules_user_agent_and_one_a_second(self):
        mb.search("Lemon", "米津玄師")
        mb.artist_wikidata(ART)
        ua = self.net.calls[0][1]["User-Agent"]
        self.assertIn(appname.HOMEPAGE, ua)
        self.assertTrue(ua.startswith(appname.SLUG + "/"))
        self.assertNotIn("@", ua)
        times = [t for u, h, t in self.net.calls if u.startswith(mb.MB)]
        self.assertGreaterEqual(times[1] - times[0], 1.0)
        self.assertEqual(self.net.slept, [1.0])
        self.assertTrue(all(u.startswith("https://") for u, h, t in self.net.calls))
        self.assertNotIn("tags", self.net.calls[0][0])  # tags and ratings (CC BY-NC-SA) are never asked for

    def test_search_original_script_and_album(self):
        found = mb.search('Lemon"', "米津玄師", duration=256)
        q = self.net.calls[0][0]
        self.assertIn('recording%3A%22Lemon%5C%22%22', q)  # the quote escaped for the search
        best = found[0]
        self.assertEqual((best["title"], best["artist"], best["artist_alphabet"]), ("Lemon", "米津玄師", "Kenshi Yonezu"))
        self.assertEqual((best["album"], best["release_id"], best["year"]), ("Lemon", REL, "2018"))  # the official one
        self.assertEqual(found[1]["title"], "Lemon Tree")
        self.assertEqual(mb.search("  "), [])

    def test_cover_falls_back_and_refuses_non_pictures(self):
        self.assertEqual(mb.cover(REL, RG), JPEG)  # the release has none: its release group's
        self.net.cover = b"<html>not a picture</html>"
        self.assertIsNone(mb.cover(REL, RG))
        self.assertIsNone(mb.cover("../etc", ""))

    def test_window_routes_save_album_cover_and_genre(self):
        import genre
        from paths import COVERS
        _, api, _ = kmtest.app()
        api.store.save_song("mbsong", title="Lemon", artist="Kenshi Yonezu", kind="song", status="ready", lang="ja",
                            duration=255, thumb="mbsong.webp")
        self.addCleanup(api.store.delete_song, "mbsong")
        COVERS.mkdir(parents=True, exist_ok=True)
        (COVERS / "mbsong.webp").write_bytes(b"old")
        st, out, _ = kmtest.window_call("mb_search", {"id": "mbsong"})
        self.assertTrue(out["ok"], out)
        pick = out["result"][0]
        fake_wd = lambda params: {"entities": {"Q11292286": {"claims": {"P136": [  # noqa: E731
            {"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": "Q131272"}}}}]}}}} if params.get("props") == "claims" \
            else {"entities": {"Q131272": {"labels": {"en": {"value": "J-pop"}}}}}
        with mock.patch.object(genre, "_wd", fake_wd):
            st, out, _ = kmtest.window_call("mb_apply", {"id": "mbsong", "pick": pick, "cover": True})
        r = out["result"]
        self.assertEqual((r["title"], r["artist_native"], r["artist"], r["genre"], r["cover"]),
                         ("Lemon", "米津玄師", "Kenshi Yonezu", "J-pop", True))
        s = api.store.song("mbsong")
        self.assertEqual((s["album"], s["thumb"]), ("Lemon", "mbsong.jpg"))
        self.assertEqual((COVERS / "mbsong.jpg").read_bytes(), JPEG)
        self.assertFalse((COVERS / "mbsong.webp").exists())  # the old picture replaced
        self.assertEqual(list(COVERS.glob("*partial*")), [])
        # an id that isn't one of MusicBrainz's is never put in an address
        n = len(self.net.calls)
        st, out, _ = kmtest.window_call("mb_apply", {"id": "mbsong", "pick": {**pick, "release_id": "../../x", "release_group_id": "", "artist_id": "?"}})
        self.assertEqual(len(self.net.calls), n)
        self.assertFalse(out["result"]["cover"])

    def test_cover_finds_the_song_it_covers(self):  # (V, 19 Dec: nothing found for covers)
        from features.songmeta.api import original_title
        self.assertEqual(original_title("【歌ってみた】KICK BACK / 米津玄師 (Cover by Ado)"), "KICK BACK")
        self.assertEqual(original_title("Lemon - 米津玄師 cover"), "Lemon")
        self.assertEqual(original_title("다시 만난 세계 커버"), "다시 만난 세계")
        _, api, _ = kmtest.app()
        api.store.save_song("mbcover", title="Lemon (Cover) / Some Singer", artist="Some Singer", kind="song", status="ready",
                            lang="ja", duration=240)
        self.addCleanup(api.store.delete_song, "mbcover")
        real = mb.search
        asked = []

        def search(t, a="", d=None, limit=6):
            asked.append((t, a))
            return real(t, a, d, limit) if t == "Lemon" and not a else []
        with mock.patch.object(mb, "search", search):
            found = api.mb_search("mbcover")
        self.assertEqual(asked[-1], ("Lemon", ""))
        self.assertTrue(found and all(f["cover_of"] for f in found))
        r = api.mb_apply("mbcover", {**found[0], "artist_id": ""}, cover=False)  # (no genre lookup: no network)
        self.assertNotIn("artist", r)  # the singer stays the artist
        self.assertNotIn("artist_native", r)

    def test_busy_tried_again_then_said(self):  # (V, 19 Dec: "HTTP Error 503" shown as no internet)
        n = [0]

        def busy(url, headers, binary=False, max_size=0):
            n[0] += 1
            if n[0] < 3:
                raise OSError("HTTP Error 503: Service Temporarily Unavailable")
            return SEARCH
        with mock.patch.object(mb, "FETCH", busy):
            self.assertTrue(mb.search("Lemon", "Kenshi Yonezu"))
        self.assertEqual(n[0], 3)
        _, api, _ = kmtest.app()
        api.store.save_song("mbbusy", title="Lemon", artist="x", kind="song", status="ready", lang="ja")
        self.addCleanup(api.store.delete_song, "mbbusy")
        with mock.patch.object(mb, "FETCH", side_effect=OSError("HTTP Error 503: Service Temporarily Unavailable")):
            st, out, _ = kmtest.window_call("mb_search", {"id": "mbbusy"})
        self.assertIn("busy", out["error"])

    def test_offline_says_so(self):
        _, api, _ = kmtest.app()
        api.store.save_song("mbsong2", title="Lemon", artist="x", kind="song", status="ready", lang="ja")
        self.addCleanup(api.store.delete_song, "mbsong2")
        with mock.patch.object(mb, "FETCH", side_effect=OSError("no network")):
            st, out, _ = kmtest.window_call("mb_search", {"id": "mbsong2"})
        self.assertFalse(out["ok"])
        self.assertTrue(re.search("MusicBrainz", out["error"]))
        json.dumps(out)


if __name__ == "__main__":
    unittest.main()
