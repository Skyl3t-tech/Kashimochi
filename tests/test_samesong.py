"""The same song twice (F06): the sound fingerprint finds the same recording at any offset and not another song; the
names match without "(Official MV)" and with a music video's longer intro; an answer is kept and asked once; "same"
shows the newer song as the older; deleting a song frees its other versions. Fingerprints come from made-up sound
(no ffmpeg needed)."""
import json
import shutil
import threading
import unittest

import kmtest


def tone_song(seed, seconds=60, sr=11025):
    """A made-up 'song': a chord sequence of its own (seeded), mono at sr."""
    import numpy as np
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    x = np.zeros_like(t, dtype=np.float32)
    step = 1.5
    for i in range(int(seconds / step)):
        m = (t >= i * step) & (t < (i + 1) * step)
        for note in rng.choice(np.arange(48, 72), 3, replace=False):
            x[m] += np.sin(2 * np.pi * 440 * 2 ** ((note - 69) / 12) * t[m]).astype(np.float32)
    return (x / 3).astype(np.float32)


class Fingerprint(unittest.TestCase):
    def test_same_recording_with_an_intro(self):
        import numpy as np
        import songmatch
        a = tone_song(1)
        b = np.concatenate([tone_song(9, 12), a])  # a "music video": 12 s of something else first
        fa, fb = songmatch.fingerprint_audio(a), songmatch.fingerprint_audio(b)
        score, offset = songmatch.compare(fb, fa)
        self.assertGreater(score, songmatch.SAME)
        self.assertAlmostEqual(offset, 12, delta=0.5)

    def test_another_song(self):
        import songmatch
        score, _ = songmatch.compare(songmatch.fingerprint_audio(tone_song(1)), songmatch.fingerprint_audio(tone_song(2)))
        self.assertLess(score, songmatch.SAME)

    def test_too_short_and_stored(self):
        import songmatch
        short = songmatch.fingerprint_audio(tone_song(1, seconds=10))
        self.assertEqual(songmatch.compare(short, short), (0.0, 0.0))
        fp = songmatch.fingerprint_audio(tone_song(3, seconds=30))
        self.assertTrue((songmatch._from_blob(songmatch._to_blob(fp)) == fp).all())
        self.assertIsNone(songmatch._from_blob(bytes([99]) + fp.tobytes()))  # an older method's print is made again


class Names(unittest.TestCase):
    def test_clean(self):
        import songmatch
        self.assertEqual(songmatch.clean_name("Love wins all (Official MV) [4K]"), "lovewinsall")
        self.assertEqual(songmatch.clean_name("Song feat. Someone"), "song")
        self.assertEqual(songmatch.clean_name("Café"), "cafe")

    def test_same_names(self):
        import songmatch
        a = {"title": "Love wins all", "artist": "IU", "duration": 271}
        self.assertTrue(songmatch.same_names(a, {"title": "IU - Love wins all (Official MV)", "artist": "IU", "duration": 275}))
        self.assertFalse(songmatch.same_names(a, {"title": "Love wins all", "artist": "Someone else", "duration": 271}))
        self.assertFalse(songmatch.same_names(a, {"title": "Love wins all", "artist": "IU", "duration": 230}))
        self.assertTrue(songmatch.same_names(a, {"title": "Love wins all M/V", "artist": "IU", "duration": 300}))  # intro


class Library(unittest.TestCase):
    def setUp(self):
        _, self.api, _ = kmtest.app()
        st = self.api.store
        self.ids = ["sm-old", "sm-new", "sm-other"]
        st.save_song("sm-old", title="Blueming", artist="IU", kind="song", status="ready", duration=217, created=1)
        st.save_song("sm-new", title="Blueming (Official Audio)", artist="IU", kind="song", status="ready", duration=218,
                     created=2, url="https://example.com/x")
        st.save_song("sm-other", title="Palette", artist="IU", kind="song", status="ready", duration=217, created=3)
        for sid in self.ids:
            self.addCleanup(st.delete_song, sid)
        self.addCleanup(st.x, "DELETE FROM song_pairs WHERE a LIKE 'sm-%'")

    def test_asked_once_then_shown_as_one(self):
        api, st = self.api, self.api.store
        got = []
        api.events.emit = (lambda orig: lambda kind, **d: (got.append((kind, d)), orig(kind, **d)))(api.events.emit)
        self.addCleanup(lambda: api.events.__dict__.pop("emit", None))
        others = api._check_lookalikes("sm-new")
        self.assertEqual([o["id"] for o in others], ["sm-old"])
        self.assertEqual(others[0]["how"], "title")
        ask = [d for k, d in got if k == "same_ask"]
        self.assertEqual(ask[0]["others"][0]["id"], "sm-old")
        self.assertEqual([q["id"] for q in api.same_pending()], ["sm-new"])  # still asked after a restart
        api.same_answer("sm-new", "sm-old", True)
        self.assertEqual(st.song("sm-new")["same_as"], "sm-old")
        self.assertEqual(api.same_pending(), [])
        self.assertEqual(api._check_lookalikes("sm-new"), [])  # never asked again
        self.assertEqual([v["id"] for v in api.versions_of("sm-old")], ["sm-new"])
        self.assertEqual(api.versions_of("sm-new")[0]["from"], "file")
        api.same_answer("sm-new", "sm-old", False)  # set apart again
        self.assertIsNone(st.song("sm-new")["same_as"])
        self.assertEqual(api._check_lookalikes("sm-new"), [])  # "not the same" is kept too

    def test_delete_frees_the_versions(self):
        st = self.api.store
        self.api.same_answer("sm-new", "sm-old", True)
        st.delete_song("sm-old")
        self.assertIsNone(st.song("sm-new")["same_as"])

    def test_scan_and_stop(self):
        import songmatch
        groups = songmatch.scan(self.api.store)
        self.assertTrue(any(set(g) == {"sm-old", "sm-new"} for g in groups))
        self.assertFalse(any("sm-other" in g for g in groups))
        self.assertEqual(songmatch.scan(self.api.store, stop=lambda: True), [])

    def test_whole_library_events(self):
        api = self.api
        done = threading.Event()
        got = []

        def emit(kind, **d):
            if kind == "dupes":
                got.append(d)
                if d.get("done") or d.get("error"):
                    done.set()
        api.events.emit, orig = emit, api.events.emit
        try:
            api.dupes_scan()
            self.assertTrue(done.wait(20))
        finally:
            api.events.emit = orig
        last = got[-1]
        self.assertTrue(last.get("done"), last)
        self.assertTrue(any({r["id"] for r in g} == {"sm-old", "sm-new"} for g in last["groups"]))
        json.dumps(last)  # (sent to the window as it is)

    def test_route_and_phone(self):
        import features
        m = next(x for x in features.MANIFESTS if x["name"] == "samesong")
        self.assertEqual(m["phone"], [])
        self.assertIn("same_answer", m["routes"])


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class OwnProcess(unittest.TestCase):
    """A big library's fingerprints are made in a process of their own (F10) and kept."""
    def test_make_prints(self):
        import wave
        import numpy as np
        import paths
        import songmatch
        _, api, _ = kmtest.app()
        st = api.store
        paths.AUDIO.mkdir(parents=True, exist_ok=True)
        f = paths.AUDIO / "sm-wav.wav"
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(11025)
            w.writeframes((tone_song(5, 40) * 20000).astype(np.int16).tobytes())
        st.save_song("sm-wav", title="Wav", kind="song", status="ready", audio="sm-wav.wav")
        self.addCleanup(st.delete_song, "sm-wav")
        st.x("DELETE FROM song_prints WHERE song_id = 'sm-wav'")
        self.assertGreaterEqual(songmatch.make_prints(st), 1)
        self.assertIsNotNone(st.one("SELECT print FROM song_prints WHERE song_id = 'sm-wav'"))
        f.unlink()


if __name__ == "__main__":
    unittest.main()
