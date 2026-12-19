"""The live pitch line and the singer's melody with SwiftF0 (report C item 4): the model shipped with the app (its
file and licence), notes found on made-up tones (a sung A3 and A4, silence never a note), the 20 ms grid the karaoke
page and the scores already use, the microphone's last quarter second at 48 kHz, and YIN taking over when the model
can't be loaded."""
import hashlib
import importlib.util
import unittest
from unittest import mock

import numpy as np

import kmtest

import pitch

ROOT = kmtest.ROOT  # (kmtest sets the data folders)
HAS_ORT = importlib.util.find_spec("onnxruntime") is not None  # (the Ubuntu checks run without it: YIN there)
SHA = "6385e8c2ebc3872e82c9ff5946228de44cd3be77a750ea53698b7dbfe94b0a22"


def tone(hz, secs, sr=16000, level=0.3):
    t = np.arange(int(secs * sr)) / sr
    # a voice-like tone: the note and two overtones
    return (level * (np.sin(2 * np.pi * hz * t) + 0.4 * np.sin(4 * np.pi * hz * t) + 0.2 * np.sin(6 * np.pi * hz * t))).astype(np.float32)


class SwiftF0Test(unittest.TestCase):
    def test_model_shipped_with_its_licence(self):
        self.assertEqual(hashlib.sha256(pitch.MODEL.read_bytes()).hexdigest(), SHA)
        lic = (pitch.MODEL.parent / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", lic)
        self.assertIn("Lars Nieradzik", lic)
        self.assertEqual(pitch.engine(), "swiftf0" if HAS_ORT else "yin")

    @unittest.skipUnless(HAS_ORT, "onnxruntime isn't installed here")
    def test_melody_on_the_20ms_grid(self):
        x = np.concatenate([tone(220.0, 1.5), np.zeros(16000, np.float32), tone(440.0, 1.5)])
        m = pitch.track(x)
        self.assertEqual(len(m), 1 + (len(x) - pitch.WIN) // pitch.HOP)  # the same frames as before (YIN's grid)
        f = lambda a, b: m[int(a / 0.02):int(b / 0.02)]  # noqa: E731
        self.assertAlmostEqual(float(np.median(f(0.3, 1.2))), 57.0, delta=0.3)  # A3
        self.assertTrue((f(1.75, 2.3) == 0).all())  # silence: no note
        self.assertAlmostEqual(float(np.median(f(2.8, 3.7))), 69.0, delta=0.3)  # A4

    @unittest.skipUnless(HAS_ORT, "onnxruntime isn't installed here")
    def test_live_note_from_the_microphone(self):
        x = tone(330.0, 0.4, sr=48000)
        self.assertAlmostEqual(pitch.live(x, 48000), 69 + 12 * np.log2(330 / 440), delta=0.3)
        self.assertEqual(pitch.live(np.zeros(19200, np.float32), 48000), 0.0)
        import audio_engine
        self.assertAlmostEqual(audio_engine.live_note(x, 48000), pitch.live(x, 48000), delta=1e-6)

    def test_yin_when_the_model_cant_load(self):
        with mock.patch.dict(pitch._model, {"sess": None, "tried": True}):
            self.assertEqual(pitch.engine(), "yin")
            self.assertIsNone(pitch.live(tone(330.0, 0.4, sr=48000), 48000))
            m = pitch.track(tone(220.0, 1.0))
            self.assertAlmostEqual(float(np.median(m[10:40])), 57.0, delta=0.5)


if __name__ == "__main__":
    unittest.main()
