"""A song's parts from its sound and lyrics (structure.py, V 22 Dec): a made-up song with a quiet verse and a loud
chorus that comes back with other words must come out as Intro, Verse 1, Chorus 1, Verse 2, Chorus 2, Outro."""
import unittest

import kmtest
import numpy as np

import structure

assert kmtest.ROOT  # (kmtest puts app/ on the path)

SR = 22050
BPM = 120
BEAT = 60 / BPM
BAR = 4 * BEAT
NOTES = {"C": 261.63, "D": 293.66, "E": 329.63, "F": 349.23, "G": 392.0, "A": 440.0, "B": 493.88}
VERSE = [("A", "C", "E"), ("F", "A", "C"), ("C", "E", "G"), ("G", "B", "D")]
CHORUS = [("F", "A", "C"), ("G", "B", "D"), ("E", "G", "B"), ("A", "C", "E")]
INTRO = [("D", "F", "A"), ("D", "F", "A"), ("B", "D", "F"), ("B", "D", "F")]


def chord_bar(notes, loud, bright):
    t = np.arange(int(BAR * SR)) / SR
    out = np.zeros_like(t)
    for n in notes:
        f = NOTES[n]
        out += np.sin(2 * np.pi * f * t) + bright * 0.5 * np.sin(2 * np.pi * 3 * f * t)
    hits = (np.mod(t, BEAT) < 0.03) * np.random.default_rng(0).normal(0, 0.3, len(t)) * bright  # drums on the beat
    return (loud * (out / len(notes) + hits)).astype(np.float32)


def song():
    plan = [("intro", INTRO, 0.3, 0, False)] + [("verse", VERSE, 0.4, 0, True), ("chorus", CHORUS, 0.9, 1, True)] * 2 \
        + [("outro", INTRO, 0.3, 0, False)]
    audio, lines, t, truth = [], [], 0.0, []
    for kind, prog, loud, bright, sung in plan:
        truth.append((kind, t))
        for rep in range(2):  # 8 bars a part
            for k, ch in enumerate(prog):
                audio.append(chord_bar(ch, loud, bright))
                if sung and k % 2 == 0:
                    lines.append({"start": t + 0.1, "end": t + 2 * BAR - 0.2})
                t += BAR
    a = np.concatenate(audio)
    beats = list(np.arange(0, t, BEAT))
    return a, beats, beats[::4], lines, t, truth


class Structure(unittest.TestCase):
    def test_verse_and_chorus_in_order(self):
        a, beats, down, lines, dur, truth = song()
        parts = structure.find(a, SR, beats, down, lines, dur)
        got = [(p["kind"], p["n"]) for p in parts]
        self.assertEqual(got, [("intro", None), ("verse", 1), ("chorus", 1), ("verse", 2), ("chorus", 2), ("outro", None)])
        for p, (_, t) in zip(parts, truth):
            self.assertLess(abs(p["start"] - t), BAR + 0.01, p)
        self.assertEqual(parts[-1]["end"], round(dur, 2))
        for p, q in zip(parts, parts[1:]):
            self.assertEqual(p["end"], q["start"])

    def test_too_short_gives_nothing(self):
        a = np.zeros(SR * 5, np.float32)
        self.assertEqual(structure.find(a, SR, [0, .5, 1, 1.5], [0], [], 5.0), [])

    def test_part_starts_on_a_line(self):
        lines = [{"start": 10.3, "end": 12}, {"start": 40, "end": 42}]
        self.assertEqual(structure.snap(10.0, lines, 2.0), 10.3)
        self.assertEqual(structure.snap(20.0, lines, 2.0), 20.0)


class Words(unittest.TestCase):
    """A chorus sung again shares its words (V, 22 Dec: Monster's choruses came out as verses)."""
    def test_words_compared_by_script(self):
        self.assertEqual(structure._grams("Hello, hello world!"), {"hello", "world"})
        self.assertEqual(structure._grams("君の笑顔"), {"君の", "の笑", "笑顔"})
        # English letter pairs would make any two verses alike: two different English lines share no words here
        a = structure._grams("in this fair world we were making our way")
        b = structure._grams("the sun is shining through the open window glass")
        self.assertEqual(structure.lyric_sim(a, b), 0.0)
        self.assertIsNone(structure.lyric_sim({"one"}, b))  # too few words to say

    def test_same_words_same_part(self):
        # four sung parts whose sound says nothing (all alike at the threshold); parts 0 and 2 share their words
        segs = [(0, 4), (4, 8), (8, 12), (12, 16)]
        S = np.full((16, 16), -0.8)
        for a, b in segs:
            S[a:b, a:b] = 3.0
        chorus = structure._grams("涙こぼれ落ちないように 君には笑ってほしいから 強く強くなりたいんだよ")
        verse1 = structure._grams("素晴らしき世界に今日も乾杯 街に飛び交う笑い声も")
        verse2 = structure._grams("清く正しく生きること 誰も悲しませずに生きること")
        g = structure.group(S, segs, [True] * 4, [chorus, verse1, chorus, verse2])
        self.assertEqual(g[0], g[2])
        self.assertNotEqual(g[1], g[3])

    def test_no_chaining(self):
        # 0 is like 1, 1 is like 2, but 0 is not like 2: average linkage keeps 0 and 2 apart
        S = np.full((12, 12), -1.0)
        np.fill_diagonal(S, 3.0)
        for (a, b), v in {((0, 4), (4, 8)): 2.0, ((4, 8), (8, 12)): 2.0}.items():
            S[a[0]:a[1], b[0]:b[1]] = S[b[0]:b[1], a[0]:a[1]] = v
        g = structure.group(S, [(0, 4), (4, 8), (8, 12)], [True] * 3)
        self.assertNotEqual(g[0], g[2])


class Route(unittest.TestCase):
    """song_parts: in lyrics time (the song's sync taken off), kept until the lyrics change."""
    def test_kept_and_found_again_when_lyrics_change(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from features.beats import api as BA
        a, beats, down, lines, dur, _ = song()
        sync = 0.5
        tmp = Path(tempfile.mkdtemp())
        (tmp / "s.m4a").write_bytes(b"x")
        stored = [{"start": l["start"] - sync, "end": l["end"] - sync, "text": "la"} for l in lines]

        class Store:
            def song(self, id):
                return {"id": id, "audio": "s.m4a", "sync": sync}

            def lines(self, id):
                return [dict(x) for x in stored]
        api = BA.BeatsApi()
        api.store = Store()
        calls = []
        with mock.patch.object(BA, "AUDIO", tmp), mock.patch.object(BA, "KARAOKE_DIR", tmp / "k"), \
                mock.patch.object(BA.BeatsApi, "_sound", staticmethod(lambda src: calls.append(1) or a)), \
                mock.patch.object(BA.BeatsApi, "_song_beats", lambda self, id, src, audio=None: {"beats": beats, "downbeats": down}):
            first = api.song_parts(7)["parts"]
            self.assertEqual([p["kind"] for p in first][:3], ["intro", "verse", "chorus"])
            self.assertLess(abs(first[1]["t"] - (8 * BAR + 0.1 - sync)), 0.05)  # on the first sung line, lyrics time
            api.song_parts(7)
            self.assertEqual(len(calls), 1)  # kept
            stored.pop()
            api.song_parts(7)
            self.assertEqual(len(calls), 2)  # the lyrics changed: found again


if __name__ == "__main__":
    unittest.main()
