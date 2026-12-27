"""Lyrics timed on another recording (V, 25 Dec 2026: a song's lyrics came more than 3 s off, further than the sync could
move them): one offset measured on the separated voice moves every line (align_run.find_shift), and the sync reaches
far enough to do it by hand."""
import json
import unittest

import numpy as np

import kmtest

import align_run

SR = 16000
STARTS = [10.0, 13.1, 17.6, 20.0, 27.4, 30.2, 36.9, 39.5, 41.8, 50.3, 53.0, 60.7]


def song(off):
    """A voice singing at STARTS (2 s each), and lyrics that say each line comes off s earlier."""
    wave = np.random.default_rng(3).normal(0, 0.001, SR * 75).astype(np.float32)
    for a in STARTS:
        wave[int(a * SR):int((a + 2) * SR)] += np.random.default_rng(int(a)).normal(0, 0.2, 2 * SR).astype(np.float32)
    lines = [{"idx": i, "text": f"line number {i}", "start": a - off, "end": a - off + 2, "segs": []} for i, a in enumerate(STARTS)]
    return wave, lines


def land(l, off):
    """Lands when the line, moved, is where it's really sung (as aligner.plausible: 1.2 s before to 2 s after)."""
    sung = STARTS[l["idx"]]
    return {0: [sung, sung + 1]} if -1.2 <= sung - (l["start"] + off) <= 2 else None


class Shift(unittest.TestCase):
    def test_found(self):
        for off in (7.3, 41.5, -6.4):
            wave, lines = song(off)
            self.assertAlmostEqual(align_run.find_shift(wave, lines, land), off, delta=0.15)

    def test_left_alone(self):
        wave, lines = song(0.0)
        self.assertEqual(align_run.find_shift(wave, lines, land), 0.0)
        wave, lines = song(7.3)
        self.assertEqual(align_run.find_shift(wave, lines, lambda l, off: None), 0.0)  # other lyrics: nothing lands anywhere


class Moved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.api, _ = kmtest.app()

    def setUp(self):
        st = self.api.store
        st.save_song("shifted", kind="song", title="S", status="ready", lang="ja", sync=2.5)
        self.addCleanup(st.delete_song, "shifted")
        st.save_lines("shifted", [{"start": 1.0, "end": 3.0, "text": "あ", "segs": [{"t": "あ"}]}, {"start": None, "end": None, "text": "い"}])
        self.asked = [dict(l) for l in st.lines("shifted") if l["start"] is not None]

    def test_lines_and_sync(self):
        st = self.api.store
        self.assertTrue(self.api._shift_song("shifted", self.asked, 7.34))
        a, b = st.lines("shifted")
        self.assertEqual((a["start"], a["end"], a["segs"]), (8.34, 10.34, [{"t": "あ"}]))
        self.assertIsNone(b["start"])
        self.assertEqual(st.song("shifted")["sync"], 0)

    def test_lyrics_changed_meanwhile(self):
        st = self.api.store
        st.save_lines("shifted", [{"start": 5.0, "end": 6.0, "text": "う"}])
        self.assertFalse(self.api._shift_song("shifted", self.asked, 7.34))
        self.assertEqual(st.lines("shifted")[0]["start"], 5.0)

    def test_older_songs_looked_at_once(self):
        from paths import KARAOKE_DIR
        self.api.store.save_lines("shifted", [{"start": i, "end": i + 1, "text": "あ"} for i in range(10)])
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        f = KARAOKE_DIR / "shifted.align.json"
        self.addCleanup(f.unlink)
        for made, want in (({"lines": {"0": {}}}, True), ({"lines": {"0": {}}, "shift": 0.0}, False), ({"lines": {str(i): {} for i in range(8)}}, False)):
            f.write_text(json.dumps(made), encoding="utf-8")
            self.assertEqual(self.api._maybe_off("shifted", f), want)

    def test_sync_goes_far(self):
        self.assertEqual(self.api.set_sync("shifted", 42.6), 42.6)
        self.assertEqual(self.api.set_sync("shifted", -17), -17.0)
        self.assertEqual(self.api.set_sync("shifted", 9999), self.api.SYNC_MAX)


if __name__ == "__main__":
    unittest.main()
