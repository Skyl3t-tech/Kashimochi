"""Sharper lyric timing (F15) and kanji read as sung (F16), without real models: a stand-in session gives made-up
per-frame probabilities. Checks: the path through the frames, the units each model script reads, a line kept only
near where it was heard, English lines handed to a model that reads letters, a language's own model chosen over MMS,
and さだめ chosen for 運命 when the voice fits it, with its furigana following."""
import importlib.util
import json
import os
import unittest
from unittest import mock

import numpy as np

import kmtest  # noqa: F401  (sets the data folder)

FRAMES_PER_S = 50  # the stand-in's frames: 20 ms, as wav2vec2 and MMS


class FakeSession:
    """Emissions where each wanted token is likely in its own frames (plan: [(token index, first, last frame)])."""
    def __init__(self, labels, plan):
        self.labels, self.plan = labels, plan

    def inputs(self):
        return ["x"]

    def run(self, feeds):
        T = feeds["x"].shape[1] * FRAMES_PER_S // 16000
        V = max(self.labels.values()) + 1
        em = np.full((T, V), -8.0, np.float32)
        em[:, 0] = -0.1  # the blank everywhere else
        for tok, a, b in self.plan:
            em[a:min(b + 1, T), tok] = -0.05
            em[a:min(b + 1, T), 0] = -6.0
        return [em[None]]


def make_aligner(tmp, labels, plan, min_conf=0.0):
    import aligner
    p = os.path.join(tmp, "labels.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(labels, f, ensure_ascii=False)
    with mock.patch("plat.P.ml.onnx", lambda *a, **k: FakeSession({k: v for k, v in labels.items() if not k.startswith("_")}, plan)):
        return aligner.Aligner("model.onnx", p, min_conf)


class Paths(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def test_letters_land_in_their_frames(self):
        labels = {"-": 0, "a": 1, "b": 2, "_blank": "-"}
        al = make_aligner(self.tmp, labels, [(1, 10, 14), (2, 30, 34)])
        times, conf = al.align_units(np.zeros(16000, np.float32), [([0], "a"), ([1], "b")], offset=5.0)
        self.assertAlmostEqual(times[0][0], 5.2, delta=0.03)
        self.assertAlmostEqual(times[1][0], 5.6, delta=0.03)
        self.assertGreater(conf, 0.5)

    def test_shift_and_min_conf_from_labels(self):
        labels = {"-": 0, "a": 1, "_shift": -0.1, "_min_conf": 0.3, "_script": "native"}
        al = make_aligner(self.tmp, labels, [(1, 10, 14)])
        self.assertEqual((al.min_conf, al.script), (0.3, "native"))
        times, _ = al.align_units(np.zeros(16000, np.float32), [([0], "a")])
        self.assertAlmostEqual(times[0][0], 0.1, delta=0.03)
        self.assertNotIn("_shift", al.labels)

    def test_units_by_script(self):
        import aligner
        from core.timing import KEEP
        ko = [{"t": "사랑"}]
        self.assertEqual(aligner.units_of("ko", ko, KEEP, "native"), [([0], "사"), ([1], "랑")])
        self.assertEqual(len(aligner.units_of("ko", ko, KEEP, "jamo")[0][1]), 2)  # ㅅ ㅏ
        self.assertEqual(aligner.units_of("ko", ko, KEEP), [([0], "sa"), ([1], "rang")])  # MMS: the alphabet
        ja = [{"t": "運命", "rb": [["運命", "さだめ"]]}, {"t": "よ"}]
        self.assertEqual(aligner.units_of("ja", ja, KEEP, "kana"), [([0, 1], "さだめ"), ([2], "よ")])
        self.assertEqual(aligner.units_of("ja", ja, KEEP), [([0, 1], "sadame"), ([2], "yo")])

    def test_plausible(self):
        import aligner
        self.assertTrue(aligner.plausible({0: [10.5, 11], 1: [11, 12]}, 10.0, 12.5))
        self.assertFalse(aligner.plausible({0: [20, 21]}, 10.0, 12.5))  # put on other singing
        self.assertFalse(aligner.plausible({}, 10.0, 12.5))

    def test_mms_labels_still_read(self):
        labels = {"-": 0, "a": 1, "b": 2, "*": 3}  # 1.10's MMS labels: no "_" keys
        al = make_aligner(self.tmp, labels, [(1, 5, 8)], min_conf=0.12)
        self.assertEqual((al.script, al.blank, al.min_conf), ("latin", 0, 0.12))
        self.assertEqual(al.tokens("a*b"), [1, 2])


@unittest.skipUnless(importlib.util.find_spec("fugashi"), "needs fugashi")
class SungReadings(unittest.TestCase):
    """F16: 運命 offered as さだめ too, chosen when the voice fits it clearly better; furigana follow."""
    def test_options_keep_the_fixes(self):
        from lang import ja
        L = ja.Japanese("/nonexistent")
        opts = L.reading_options(L.analyze("運命の人"))
        self.assertEqual(opts[0][:2], ["うんめい", "さだめ"])
        self.assertEqual(L.reading_options(L.analyze("正義の味方")), {})  # 1.10.2's せいぎ, never a name's reading
        segs = L.analyze("一途に")
        self.assertEqual(segs[0]["rb"][0][1], "いちず")

    def test_voice_picks_sadame(self):
        import tempfile
        import aligner
        from core.timing import KEEP
        kana = "うんめいさだ"
        labels = {"-": 0, **{c: i + 1 for i, c in enumerate(kana)}, "_script": "kana"}
        plan = [(labels["さ"], 10, 14), (labels["だ"], 20, 24), (labels["め"], 30, 34)]
        al = make_aligner(tempfile.mkdtemp(), labels, plan)
        segs = [{"t": "運命", "rb": [["運命", "うんめい"]], "ro": "unmei", "w": [{"k": "運命", "r": "うんめい"}]}]
        chosen = al.choose_readings(np.zeros(16000, np.float32), "ja", segs, {0: ["うんめい", "さだめ"]}, KEEP)
        self.assertEqual(chosen, {0: "さだめ"})
        got = aligner.with_readings(segs, chosen)
        self.assertEqual(got[0]["rb"], [["運命", "さだめ"]])
        self.assertEqual((got[0]["ro"], got[0]["w"][0]["r"]), ("sadame", "さだめ"))
        self.assertEqual(segs[0]["rb"][0][1], "うんめい")  # (a copy)


class Models(unittest.TestCase):
    """F15: a language's own model when it's there, MMS for the others; the job run in align_run."""
    def setUp(self):
        import shutil
        from features.processing import align
        _, self.api, _ = kmtest.app()
        self.dir = align.ALIGN_DIR
        self.addCleanup(shutil.rmtree, self.dir, True)
        (self.dir / "ko").mkdir(parents=True, exist_ok=True)
        (self.dir / "ko" / "model.onnx").write_bytes(b"x")
        (self.dir / "ko" / "labels.json").write_text(json.dumps({"<pad>": 0, "사": 1, "_script": "native"}), encoding="utf-8")
        for f in align.ALIGN_FILES:
            (self.dir / f).write_text(json.dumps({"-": 0, "a": 1}) if f.endswith(".json") else "x", encoding="utf-8")
        self.api.__dict__.pop("_aligners", None)
        self.api._align_tried = {"ko", "ja", "en", "zh"}  # (no release asked in the tests)

    def test_own_model_else_mms(self):
        ko, ja = self.api._aligner_model("ko"), self.api._aligner_model("ja")
        self.assertEqual((ko.script, ko.min_conf, ko.model.parent.name), ("native", 0.0, "ko"))
        self.assertEqual((ja.script, ja.min_conf, ja.model.name), ("latin", 0.12, "mms-fa-int8.onnx"))

    def test_job_and_english_lines(self):
        """A Korean song: its lines go to the Korean model; an English line to the model that reads letters (MMS
        here); a line that lands far from where it was heard is left out."""
        import align_run
        job = {"model": "ko.onnx", "labels": "ko.json", "lang": "ko", "latin": {"model": "mms", "labels": "mms.json", "min_conf": 0.12},
               "lines": [{"idx": 0, "text": "사", "start": 1.0, "end": 2.0, "segs": [{"t": "사"}]},
                         {"idx": 1, "text": "a", "start": 3.0, "end": 4.0, "segs": [{"t": "a"}]},
                         {"idx": 2, "text": "사", "start": 6.0, "end": 7.0, "segs": [{"t": "사"}]}]}

        class Fake:
            def __init__(self, model, labels, min_conf=0.0):
                self.min_conf, self.script = min_conf, "native" if model == "ko.onnx" else "latin"
                self.labels = {"사": 1} if model == "ko.onnx" else {"a": 1}
                self.used = model

            def align_units(self, w, units, offset=0.0, em=None):
                far = 10 if offset > 5 else 0  # the third line: put on other singing
                return {0: [offset + 0.6 + far, offset + 1.0 + far]}, 0.9 if self.used == "ko.onnx" else 0.5
        with mock.patch("aligner.Aligner", Fake):
            out = align_run.run(job, wave=np.zeros(16000 * 9, np.float32), report=None)["lines"]
        self.assertEqual(sorted(out), ["0", "1"])
        self.assertEqual(out["0"]["c"], 0.9)
        self.assertEqual(out["1"]["c"], 0.5)  # timed by the letters' model

    def test_readings_follow_on_the_song(self):
        from paths import KARAOKE_DIR
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        f = KARAOKE_DIR / "al-song.align.json"
        self.addCleanup(lambda: f.exists() and os.remove(f))
        f.write_text(json.dumps({"v": 1, "lines": {"0": {"text": "運命", "t": [[1, 1.5], [1.5, 2]], "c": 0.9, "r": {"0": "さだめ"}}}}), encoding="utf-8")
        lines = [{"idx": 0, "text": "運命", "segs": [{"t": "運命", "rb": [["運命", "うんめい"]]}]}]
        self.api._align_cache = {}
        self.api._apply_alignment("al-song", lines)
        self.assertEqual(lines[0]["segs"][0]["rb"], [["運命", "さだめ"]])
        self.assertTrue(lines[0]["kt_fa"])


if __name__ == "__main__":
    unittest.main()
