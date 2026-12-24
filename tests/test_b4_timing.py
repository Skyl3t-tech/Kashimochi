"""Lyric timing, B4 (F23, F17, F18; F15/F16 in test_aligner.py): the karaoke fill on long songs finds each line's
heard characters by halving with the same result; no line starts where nobody sings; lyrics you gave keep the timing
the transcription heard where most of a line was heard. No model or ffmpeg needed."""
import json
import os
import time
import unittest

import kmtest


def seg(t):
    return {"t": t}


class FillTiming(unittest.TestCase):
    """F23: the same fill, faster: the heard characters near a line are found by halving."""
    def words(self, n):
        return [{"w": f"word{i}", "s": i * 0.5, "e": i * 0.5 + 0.4} for i in range(n)]

    def test_same_result_in_order_and_not(self):
        from core.timing import karaoke_times
        words = self.words(400)
        lines = [{"start": k * 5.0, "end": k * 5.0 + 4.5, "segs": [seg(f"word{k * 10}"), seg(f"word{k * 10 + 1}")]} for k in range(20)]
        a = [dict(l) for l in lines]
        karaoke_times(a, words)
        b = [dict(l) for l in lines]
        unordered = words + [{"w": "x", "s": -100.0, "e": -99.0}]  # not in song order: every heard character is looked at
        karaoke_times(b, unordered)
        self.assertEqual([l["kt"] for l in a], [l["kt"] for l in b])
        self.assertEqual(a[3]["kx"], 1.0)

    def test_long_song_is_quick(self):
        from core.timing import karaoke_times
        words = self.words(6000)
        lines = [{"start": k * 2.5, "end": k * 2.5 + 2.4, "segs": [seg(f"word{k * 5}")]} for k in range(1200)]
        t0 = time.time()
        karaoke_times(lines, words)
        self.assertLess(time.time() - t0, 5)
        self.assertEqual(lines[600]["kx"], 1.0)


class NobodySings(unittest.TestCase):
    """F17: the stretches with no voice, and lines moved out of them."""
    def test_gaps(self):
        from core.timing import voice_gaps
        frames = [1] * 20 + [0] * 60 + [1] * 3 + [0] * 40 + [1] * 20  # hop 0.05: 1 s sung, 3 s silent, a click, ...
        self.assertEqual(voice_gaps(frames, 0.05), [(1.0, 6.15)])
        self.assertEqual(voice_gaps([0] * 40, 0.05), [(0.0, 2.0)])

    def test_line_moved_to_the_singing(self):
        from core.timing import snap_to_voice
        lines = [{"start": 0.0, "end": 1.0, "kt": [[[0.0, 0.5], [0.5, 1.0]]]},
                 {"start": 2.0, "end": 3.5, "kt": [[[2.0, 2.5], [2.5, 3.0]], [[3.0, 3.5]]]},
                 {"start": 10.0, "end": 11.0, "kt": [[[10.0, 11.0]]]}]
        snap_to_voice(lines, [(1.5, 6.0)])
        self.assertEqual(lines[1]["start"], 6.0)
        self.assertEqual(lines[1]["kt"][0][0], [6.0, 6.5])
        self.assertTrue(lines[1]["snapped"])
        self.assertEqual(lines[0]["start"], 0.0)
        self.assertEqual(lines[2]["start"], 10.0)

    def test_squeezed_before_the_next_line(self):
        from core.timing import snap_to_voice
        lines = [{"start": 2.0, "end": 5.0, "kt": [[[2.0, 3.0], [3.0, 4.0], [4.0, 5.0]]]}, {"start": 7.0, "end": 8.0}]
        snap_to_voice(lines, [(1.5, 5.0)])
        cells = lines[0]["kt"][0]
        self.assertEqual(cells[0][0], 5.0)
        self.assertLessEqual(cells[-1][1], 6.95 + 1e-6)

    def test_untimed_line_moves_whole(self):
        from core.timing import snap_to_voice
        lines = [{"start": 2.0, "end": 3.0}]
        snap_to_voice(lines, [(1.0, 5.0)])
        self.assertEqual((lines[0]["start"], lines[0]["end"]), (5.0, 6.0))


class GivenLyrics(unittest.TestCase):
    """F18 and F17 on the song page: pasted lyrics keep the heard timing over the precise timing; a line timed inside
    a break moves to where the voice comes back."""
    def setUp(self):
        from paths import KARAOKE_DIR
        _, self.api, _ = kmtest.app()
        st = self.api.store
        self.sid = "b4-given"
        st.save_song(self.sid, title="G", kind="song", status="ready", lang="xx", lyrics_source="Pasted (timed from the transcription)")
        self.addCleanup(st.delete_song, self.sid)
        st.save_lines(self.sid, [{"start": 1.0, "end": 3.0, "text": "hello there", "segs": [seg("hello"), seg("there")]},
                                 {"start": 12.0, "end": 14.0, "text": "again now", "segs": [seg("again"), seg("now")]}])
        st.save_transcript(self.sid, [{"w": "hello", "s": 1.2, "e": 1.8}, {"w": "there", "s": 2.0, "e": 2.6}], "turbo")
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        self.files = [KARAOKE_DIR / f"{self.sid}.align.json", KARAOKE_DIR / f"{self.sid}.voice.m4a", KARAOKE_DIR / f"{self.sid}.vad.json"]
        for f in self.files:
            self.addCleanup(lambda f=f: f.exists() and os.remove(f))
        t = [[1.5 + 0.1 * k, 1.6 + 0.1 * k] for k in range(10)]  # the precise timing says otherwise
        self.files[0].write_text(json.dumps({"v": 1, "lines": {"0": {"text": "hello there", "t": t, "c": 0.9}}}), encoding="utf-8")

    def test_pasted_keeps_heard(self):
        d = self.api.song(self.sid)
        l = d["lines"][0]
        self.assertTrue(l.get("kt_heard"))
        self.assertNotIn("kt_fa", l)
        self.assertEqual(l["kt"][0][0][0], 1.2)

    def test_a_phones_shared_out_times_give_way(self):
        """A phone's speech model times phrases only: the timing on the voice wins over it, and a line without that is
        marked as a guess (its words light up whole)."""
        from core.timing import SPREAD_P
        self.api.store.save_transcript(self.sid, [{"w": w, "s": s, "e": s + 0.6, "p": SPREAD_P} for w, s in
                                                  (("hello", 1.2), ("there", 2.0), ("again", 12.2), ("now", 13.0))], "turbo")
        a, b = self.api.song(self.sid)["lines"]
        self.assertTrue(a.get("kt_fa"))
        self.assertEqual(a["kt"][0][0][0], 1.5)
        self.assertNotIn("kt_guess", a)
        self.assertTrue(b.get("kt_guess"))

    def test_transcribed_takes_the_precise_timing(self):
        self.api.store.save_song(self.sid, lyrics_source="Transcription (turbo)")
        l = self.api.song(self.sid)["lines"][0]
        self.assertTrue(l.get("kt_fa"))
        self.assertEqual(l["kt"][0][0][0], 1.5)

    def test_break_moves_the_line(self):
        self.files[1].write_bytes(b"voice")
        old = time.time() - 60
        os.utime(self.files[1], (old, old))
        frames = [1] * 70 + [0] * 230 + [1] * 100  # hop 0.05: sung to 3.5 s, nobody until 15 s
        self.files[2].write_text(json.dumps({"hop": 0.05, "frames": frames}), encoding="utf-8")
        l = self.api.song(self.sid)["lines"][1]
        self.assertEqual(l["start"], 15.0)


if __name__ == "__main__":
    unittest.main()
