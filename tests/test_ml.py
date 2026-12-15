"""Speech and ONNX models behind the platform layer (plat ML): the OnnxSession contract on a tiny generated model
(names, outputs, a subset of outputs, metadata, optimisations on and off, closed means closed), the Transcriber with
1.10's decoding settings (on a stand-in faster-whisper), and Transcript <-> 1.10's transcript JSON."""
import base64
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

import kmtest

assert kmtest.ROOT

from plat import P  # noqa: E402
from plat.base import Segment, Transcript, Word  # noqa: E402

# a 177-byte ONNX model (opset 13, IR 8): y = 2x, z = 2x + 1, metadata character = "a\nb\nc" (made with the onnx package)
TINY = ("CAgSCGttLXRlc3RzOogBChAKAXgKA3R3bxIBeSIDTXVsChAKAXkKA29uZRIBeiIDQWRkEgtrbV9jb250cmFjdCoNEAEiBAAAAEBCA3R3byoN"
        "EAEiBAAAgD9CA29uZVoRCgF4EgwKCggBEgYKAggBCgBiEQoBeRIMCgoIARIGCgIIAQoAYhEKAXoSDAoKCAESBgoCCAEKAEIECgAQDXISCglj"
        "aGFyYWN0ZXISBWEKYgpj")

HAVE_ORT = importlib.util.find_spec("onnxruntime") is not None


@unittest.skipUnless(HAVE_ORT, "onnxruntime isn't installed here")
class OnnxContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(tempfile.mkdtemp(prefix="km-onnx-")) / "tiny.onnx"
        cls.path.write_bytes(base64.b64decode(TINY))

    def test_contract(self):
        import numpy as np
        for optimize in (True, False):
            for quiet in (True, False):
                s = P.ml.onnx(self.path, device="cpu", optimize=optimize, quiet=quiet)
                self.assertEqual(s.inputs(), ["x"])
                self.assertEqual(s.outputs(), ["y", "z"])
                x = np.arange(5, dtype=np.float32)[None, :]
                y, z = s.run({"x": x})
                np.testing.assert_allclose(y, 2 * x)
                np.testing.assert_allclose(z, 2 * x + 1)
                (only_z,) = s.run({"x": x}, ["z"])  # a subset of outputs, as separate.py asks for "stems"
                np.testing.assert_allclose(only_z, 2 * x + 1)
                self.assertEqual(s.metadata()["character"].split("\n"), ["a", "b", "c"])  # as ocr.py reads it
                self.assertFalse(s.on_gpu())
                s.close()
                with self.assertRaises(RuntimeError):
                    s.run({"x": x})

    def test_auto_without_a_graphics_card_build_is_the_processor(self):
        s = P.ml.onnx(self.path, device="auto", optimize=False, quiet=False)
        self.assertFalse(s.on_gpu())
        self.assertEqual(s.sess.get_providers()[0], "CPUExecutionProvider")

    def test_aligner_reads_through_it(self):
        import numpy as np
        import aligner
        labels = Path(tempfile.mkdtemp()) / "labels.json"
        labels.write_text(json.dumps({"-": 0}), encoding="utf-8")
        a = aligner.Aligner(self.path, labels)
        self.assertEqual(a.input, "x")  # the model's first input, as before
        out = a.sess.run({a.input: np.ones((1, 3), np.float32)})[0][0]  # what emissions() reads
        np.testing.assert_allclose(out, [2, 2, 2])


class FakeWhisper:
    """A stand-in faster_whisper module: records what it was asked, answers two segments."""
    calls = []
    fail_on_cuda = False

    class WhisperModel:
        def __init__(self, path, device, compute_type, cpu_threads):
            FakeWhisper.calls.append(("load", device, compute_type, cpu_threads))
            if device == "cuda" and FakeWhisper.fail_on_cuda:
                raise RuntimeError("CUDA driver too old")

        def transcribe(self, audio, **kw):
            FakeWhisper.calls.append(("transcribe", kw))
            W = types.SimpleNamespace
            segs = [W(text=" Hola mundo", start=1.0, end=2.2, words=[W(word=" Hola", start=1.004, end=1.5, probability=0.91234),
                                                                     W(word=" mundo", start=1.6, end=2.2, probability=0.8)]),
                    W(text="", start=3.0, end=4.0, words=[]),
                    W(text=" otra", start=5.0, end=5.5, words=[W(word=" otra", start=5.0, end=5.5, probability=0.7)])]
            return iter(segs), W(duration=180.0, language="es", language_probability=0.97)


class TranscriberTest(unittest.TestCase):
    def setUp(self):
        FakeWhisper.calls, FakeWhisper.fail_on_cuda = [], False
        self.saved = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = FakeWhisper
        self.model = tempfile.mkdtemp(prefix="km-whisper-")

    def tearDown(self):
        if self.saved is None:
            sys.modules.pop("faster_whisper", None)
        else:
            sys.modules["faster_whisper"] = self.saved

    def test_1_10_settings_and_words(self):
        t = P.ml.transcriber(self.model, device="cpu", threads=3)
        seen = []
        out = t.transcribe([0.0], "es", on_segment=lambda seg, total: seen.append((seg.start, total)), offset=12.345,
                           prompt="Song lyrics.")
        self.assertEqual(FakeWhisper.calls[0], ("load", "cpu", "int8", 3))
        kw = FakeWhisper.calls[1][1]
        self.assertEqual(kw, {"language": "es", "initial_prompt": "Song lyrics.", "beam_size": 5, "word_timestamps": True,
                              "vad_filter": False, "condition_on_previous_text": False,
                              "hallucination_silence_threshold": 2.0, "no_speech_threshold": 0.6,
                              "temperature": [0.0, 0.2, 0.4], "clip_timestamps": "12.35"})
        self.assertEqual(seen, [(1.0, 180.0), (3.0, 180.0), (5.0, 180.0)])
        self.assertEqual((out.lang, out.lang_prob), ("es", 0.97))
        self.assertEqual(out.to_words(), [
            {"w": " Hola", "s": 1.0, "e": 1.5, "p": 0.912, "seg_start": True}, {"w": " mundo", "s": 1.6, "e": 2.2, "p": 0.8},
            {"w": " otra", "s": 5.0, "e": 5.5, "p": 0.7, "seg_start": True}])
        t.transcribe([0.0], "auto")
        self.assertIsNone(FakeWhisper.calls[-1][1]["language"])
        self.assertNotIn("clip_timestamps", FakeWhisper.calls[-1][1])

    def test_graphics_card_falls_back_to_the_processor(self):
        FakeWhisper.fail_on_cuda = True
        t = P.ml.transcriber(self.model, device="cuda", threads=2)
        self.assertEqual(t.device, "cpu")
        self.assertEqual([c[1:3] for c in FakeWhisper.calls], [("cuda", "float16"), ("cpu", "int8")])

    def test_stop_between_segments(self):
        from plat.base import Cancelled

        class Ctx:
            n = 0

            def check(self):
                Ctx.n += 1
                if Ctx.n > 1:
                    raise Cancelled()
        t = P.ml.transcriber(self.model, device="cpu")
        with self.assertRaises(Cancelled):
            t.transcribe([0.0], "es", ctx=Ctx())

    def test_model_not_downloaded(self):
        from plat import NotAvailable
        with self.assertRaises(NotAvailable):
            P.ml.transcriber(str(Path(self.model) / "missing"))


class TranscriptJsonTest(unittest.TestCase):
    WORDS = [{"w": " 사랑", "s": 0.5, "e": 1.02, "p": 0.988, "seg_start": True}, {"w": "해", "s": 1.02, "e": 1.4, "p": 0.75},
             {"w": " 너를", "s": 3.0, "e": 3.6, "p": 0.6, "seg_start": True}]

    def test_round_trip(self):
        t = Transcript.from_words(self.WORDS, "ko", 0.9)
        self.assertEqual([s.text for s in t.segments], [" 사랑해", " 너를"])
        self.assertEqual([(s.start, s.end) for s in t.segments], [(0.5, 1.4), (3.0, 3.6)])
        self.assertEqual(t.to_words(), self.WORDS)
        self.assertEqual(json.loads(json.dumps(t.to_words(), ensure_ascii=False)), self.WORDS)

    def test_rounding_as_transcribe_py(self):
        seg = Segment("x", 0.0, 1.0, [Word("x", 0.123456, 0.98765, 0.123456)])
        self.assertEqual(seg.to_words(), [{"w": "x", "s": 0.12, "e": 0.99, "p": 0.123, "seg_start": True}])

    def test_lyrics_lines_unchanged(self):
        import lyrics
        self.assertEqual(lyrics.lines_from_transcript(Transcript.from_words(self.WORDS).to_words()),
                         lyrics.lines_from_transcript(self.WORDS))


if __name__ == "__main__":
    unittest.main()
