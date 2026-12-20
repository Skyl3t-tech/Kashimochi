"""Processing that holds up, B3 (F11–F13): key changes in their own process (Signalsmith Stretch, else 1.10's ffmpeg),
a key picked before the karaoke version is kept and made first, play a key without keeping it, and the song's language
from four parts of it with the window asking when they disagree."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import kmtest

FFMPEG = shutil.which("ffmpeg")


def peak_hz(path):
    import numpy as np
    p = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "44100", "-"],
                       capture_output=True, check=True)
    x = np.frombuffer(p.stdout, np.float32)[44100 // 4:44100]  # a steady part
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.fft.rfftfreq(len(x), 1 / 44100)[int(spec.argmax())])


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class KeyShift(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="km-key-"))
        self.src = self.d / "a.m4a"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-ac", "2",
                        str(self.src)], check=True, capture_output=True)

    def check(self, out, semi):
        want = 440 * 2 ** (semi / 12)
        self.assertLess(abs(peak_hz(out) - want), 6, f"{peak_hz(out):.1f} Hz, wanted {want:.1f}")

    def test_ffmpeg_fallback(self):
        import keyshift
        out = self.d / "f.m4a"
        keyshift.shift_ffmpeg(self.src, out, 2)
        self.check(out, 2)

    def test_signalsmith(self):
        import keyshift
        if not keyshift.have_stretch():
            self.skipTest("python-stretch isn't installed")
        out = self.d / "s.m4a"
        keyshift.shift_stretch(self.src, out, -3)
        self.check(out, -3)

    def test_in_its_own_process(self):
        _, api, _ = kmtest.app()
        out = self.d / "w.m4a"
        api._shift(self.src, out, 1)
        self.check(out, 1)
        p = subprocess.run([sys.executable, str(kmtest.ROOT / "app" / "keyshift.py"), str(self.d / "none.m4a"),
                            str(self.d / "x.m4a"), "1"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("!! ", p.stdout)


class KeyBeforeKaraoke(unittest.TestCase):
    """F12: a key picked before the karaoke version exists is kept and made first; play a key without keeping it."""
    def setUp(self):
        _, self.api, _ = kmtest.app()
        self.made, self.queued = [], []
        self.api.make_karaoke = lambda sid: self.made.append(sid) or True
        self.api._queue_keys = lambda sid, keys, first=False: self.queued.append((sid, list(keys), first))
        self.addCleanup(lambda: [self.api.__dict__.pop(n, None) for n in ("make_karaoke", "_queue_keys")])
        self.api.store.save_song("keysong", title="K", kind="song", status="ready", audio="keysong.m4a")

    def test_kept_and_made_first(self):
        r = self.api.set_key("keysong", -2)
        self.assertEqual(r, {"ready": False, "key": -2, "later": True})
        self.assertEqual(self.api.store.song("keysong")["kara_key"], -2)
        self.assertEqual(self.made, ["keysong"])
        self.api._keys_after_karaoke("keysong")
        self.assertEqual(self.queued[0], ("keysong", [-2, -1, -3], True))
        self.assertEqual(self.api.key_want.get("keysong"), -2)

    def test_song_still_being_made(self):
        self.api.store.save_song("keysong", status="queued", audio=None)
        r = self.api.set_key("keysong", 3)
        self.assertTrue(r["later"])
        self.assertEqual(self.api.store.song("keysong")["auto_kara"], 1)
        self.assertEqual(self.made, [])

    def test_prepare_key_keeps_the_songs_own(self):
        self.api.store.save_song("keysong", kara_key=0)
        self.assertEqual(self.api.prepare_key("keysong", 4), {"ready": False, "later": True, "key": 4})
        self.assertEqual(self.api.store.song("keysong")["kara_key"], 0)
        code, out, _ = kmtest.window_call("prepare_key", {"id": "keysong", "semi": 1})
        self.assertTrue(out["ok"], out)


class Language(unittest.TestCase):
    """F13: the language from four parts of the song; asked when they disagree."""
    class Fake:
        def __init__(self, answers):
            self.answers = list(answers)

        def detect_language(self, audio):
            lang, p = self.answers.pop(0)
            return lang, p, [(lang, p), ("en", 1 - p)]

    def test_four_parts(self):
        import numpy as np
        import transcribe
        samples = np.zeros(16000 * 200, np.float32)
        lang, sure, votes = transcribe.detect_lang(self.Fake([("ja", .9), ("ja", .8), ("ja", .7), ("ko", .6)]), samples)
        self.assertEqual((lang, sure), ("ja", True))
        lang, sure, votes = transcribe.detect_lang(self.Fake([("ja", .5), ("ko", .6), ("ja", .4), ("ko", .5)]), samples)
        self.assertFalse(sure)
        self.assertEqual(len(votes), 3)
        short = np.zeros(16000 * 20, np.float32)
        self.assertEqual(transcribe.detect_lang(self.Fake([("ko", .95)]), short)[:2], ("ko", True))

        class NoDetect:
            def detect_language(self, audio):
                raise NotImplementedError
        self.assertEqual(transcribe.detect_lang(NoDetect(), short), (None, False, {}))

    @unittest.skipUnless(kmtest.japanese_tokenizer(), "needs a Japanese tokenizer (fugashi or Janome)")
    def test_unsure_is_asked_then_cleared(self):
        _, api, _ = kmtest.app()
        api.store.save_song("langsong", title="L", kind="song", status="queued", audio="langsong.m4a", lang="auto")
        words = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4, "p": 0.9} for i, w in enumerate("君 の 名前 は".split())]
        api._run_whisper = lambda *a, **k: {"words": words, "language": "ja", "lang_sure": False, "lang_votes": {"ja": .5, "zh": .4}}
        for n in ("fill_missed_singing", "_done", "_auto_translate"):
            setattr(api, n, lambda *a, **k: None)
        self.addCleanup(lambda: [api.__dict__.pop(n, None) for n in ("_run_whisper", "fill_missed_singing", "_done", "_auto_translate")])
        q = api.events.subscribe()
        api._job_transcribe("langsong")
        s = api.store.song("langsong")
        self.assertEqual((s["lang"], s["lang_unsure"]), ("ja", 1))
        got = []
        while not q.empty():
            got.append(json.loads(q.get()))
        self.assertTrue(any(m["type"] == "lang_unsure" and m["lang"] == "ja" for m in got))
        api.set_language("langsong", "ja")
        self.assertEqual(api.store.song("langsong")["lang_unsure"], 0)


if __name__ == "__main__":
    unittest.main()
