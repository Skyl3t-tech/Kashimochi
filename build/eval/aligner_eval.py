"""Lyric-timing evaluation (DW-3): how close each candidate puts each word's start to the truth, on the set made by
make_aligner_set.py. Candidates:
  mms      – Meta's MMS forced aligner (CC BY-NC 4.0; what Kashimochi 1.x uses), lyrics in the alphabet
  w2v      – the per-language wav2vec2 CTC models in models/aligner/<lang>/ (Apache-2.0 model cards), lyrics as written
  whisper  – faster-whisper's own word timestamps (MIT), no lyrics given (transcribes, then matches characters)
  cand:<folder> – every candidate made by the engine's tools/export_aligner_candidates.py in <folder>
                  (<lang>-<name>/aligner/<lang>/), each run on its own language's lines
Usage: python aligner_eval.py <set dir> <models dir> [candidates...]  → prints a table, writes <set>/results.json
The CTC alignment is app/aligner.py's viterbi (loaded from the file, no app imports)."""
import difflib
import importlib.util
import json
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location("aligner", HERE.parents[2] / "app" / "aligner.py")
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)
SR = 16000


class Ctc:
    """A CTC model (ONNX) + its labels.json (token → index; _blank names the blank, _normalize: scale the input)."""

    def __init__(self, model, labels):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.log_severity_level = 3
        self.sess = ort.InferenceSession(str(model), o, providers=["CPUExecutionProvider"])
        meta = json.loads(Path(labels).read_text(encoding="utf-8"))
        self.normalize = bool(meta.pop("_normalize", False))
        blank = meta.pop("_blank", "-")
        self.script = meta.pop("_script", "native")
        meta.pop("_source", None), meta.pop("_datasets", None)
        self.labels = meta
        self.blank = self.labels.get(blank, 0)
        self.upper = all(not k.isalpha() or k == k.upper() for k in meta if len(k) == 1)

    def emissions(self, x):
        x = np.asarray(x, np.float32)
        if self.normalize:
            x = (x - x.mean()) / np.sqrt(x.var() + 1e-5)
        out = self.sess.run(None, {self.sess.get_inputs()[0].name: x[None, :]})[0][0]
        out = out - out.max(axis=1, keepdims=True)
        return out - np.log(np.exp(out).sum(axis=1, keepdims=True))

    def word_starts(self, wave, words):
        seq, owner = [], []
        for wi, w in enumerate(words):
            if self.script == "jamo":  # Hangul syllables → jamo (conjoining, or the compatibility form the model knows)
                w = "".join(_jamo(c, self.labels) for c in unicodedata.normalize("NFD", w))
            for c in (w.upper() if self.upper else w):
                if c in self.labels and c not in ("-", "*", "|"):
                    seq.append(self.labels[c])
                    owner.append(wi)
        em = self.emissions(wave)
        path = A.viterbi(em, seq, self.blank)
        if path is None:
            return [None] * len(words)
        step = len(wave) / SR / em.shape[0]
        starts = [None] * len(words)
        for k, (a, _, _) in enumerate(path):
            if starts[owner[k]] is None:
                starts[owner[k]] = a * step
        return starts


# conjoining jamo (U+1100…) → compatibility jamo (U+3131…), for models whose vocabulary uses the latter
_COMPAT = dict(zip("ᄀᄁᄂᄃᄄᄅᄆᄇᄈᄉᄊᄋᄌᄍᄎᄏᄐᄑᄒ", "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"))
_COMPAT.update(zip("ᅡᅢᅣᅤᅥᅦᅧᅨᅩᅪᅫᅬᅭᅮᅯᅰᅱᅲᅳᅴᅵ", "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"))
_COMPAT.update(zip("ᆨᆩᆪᆫᆬᆭᆮᆯᆰᆱᆲᆳᆴᆵᆶᆷᆸᆹᆺᆻᆼᆽᆾᆿᇀᇁᇂ", "ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"))


def _jamo(c, labels):
    return c if c in labels else _COMPAT.get(c, c)


def nfkc(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).lower() if c.isalnum())


class Whisper:
    def __init__(self, model_dir):
        from faster_whisper import WhisperModel
        self.m = WhisperModel(str(model_dir), device="cpu", compute_type="int8", cpu_threads=4)

    def word_starts(self, wave, words, lang):
        segs, _ = self.m.transcribe(np.asarray(wave, np.float32), language=lang, word_timestamps=True, beam_size=5,
                                    vad_filter=False, condition_on_previous_text=False)
        chars, times = [], []  # each recognised character with its word's start
        for s in segs:
            for w in s.words or []:
                for c in nfkc(w.word):
                    chars.append(c)
                    times.append(w.start)
        truth, own = [], []
        for wi, w in enumerate(words):
            for c in nfkc(w):
                truth.append(c)
                own.append(wi)
        starts = [None] * len(words)
        sm = difflib.SequenceMatcher(None, truth, chars, autojunk=False)
        for a, b, n in sm.get_matching_blocks():
            for k in range(n):
                wi = own[a + k]
                if starts[wi] is None and (a + k == 0 or own[a + k - 1] != wi):  # the word's first character
                    starts[wi] = times[b + k]
        return starts


def stats(errs, missing):
    e = np.abs(np.array(errs)) if errs else np.array([np.nan])
    n = len(errs) + missing
    return {"n": n, "missed": missing, "median_ms": round(float(np.median(e)) * 1000), "p90_ms": round(float(np.percentile(e, 90)) * 1000),
            "within_100ms": round(100 * float((e <= 0.1).sum()) / n), "within_250ms": round(100 * float((e <= 0.25).sum()) / n),
            "bias_ms": round(float(np.median(np.array(errs))) * 1000) if errs else None}


def main(set_dir, models, cands):
    set_dir, models = Path(set_dir), Path(models)
    truth = json.loads((set_dir / "truth.json").read_text(encoding="utf-8"))
    res, raw = {}, {}
    loaded = {}
    expanded = []
    for cand in cands:
        if cand.startswith("cand:"):
            root = Path(cand[5:])
            expanded += [f"dir:{d}" for d in sorted(root.iterdir()) if (d / "aligner").is_dir()]
        else:
            expanded.append(cand)
    for cand in expanded:
        for f, t in truth.items():
            lang = t["lang"]
            wave, _ = sf.read(set_dir / f, dtype="float32")
            words = t["words"]
            t0 = time.time()
            if cand == "mms":
                m = loaded.get("mms") or loaded.setdefault("mms", Ctc(models / "mms-fa-int8.onnx", models / "mms-fa-labels.json"))
                got = m.word_starts(wave, [A.plain(w["roman"]) for w in words])
            elif cand == "w2v":
                key = f"w2v-{lang}"
                if key not in loaded:
                    loaded.clear()  # one big model in memory at a time
                    loaded[key] = Ctc(models / lang / "model.onnx", models / lang / "labels.json")
                got = loaded[key].word_starts(wave, [w["text"] for w in words])
            elif cand.startswith("dir:"):
                d = Path(cand[4:])
                clang = d.name.split("-")[0]
                if clang != lang:
                    continue
                if cand not in loaded:
                    loaded.clear()
                    loaded[cand] = Ctc(d / "aligner" / lang / "model.onnx", d / "aligner" / lang / "labels.json")
                got = loaded[cand].word_starts(wave, [w["text"] for w in words])
            elif cand == "whisper":
                m = loaded.get("whisper") or loaded.setdefault("whisper", Whisper(models.parent / "turbo"))
                got = m.word_starts(wave, [w["text"] for w in words], lang)
            dt = time.time() - t0
            kind = "sung" if f.endswith("-sung.wav") else "speech"
            cand_name = Path(cand[4:]).name if cand.startswith("dir:") else cand
            raw.setdefault(cand_name, {})[f] = {"got": got, "secs": round(dt, 2), "audio_secs": round(len(wave) / SR, 2)}
            r = res.setdefault(cand_name, {}).setdefault(f"{lang}/{kind}", {"errs": [], "missed": 0, "secs": 0, "audio": 0})
            for w, g in zip(words, got):
                if g is None:
                    r["missed"] += 1
                else:
                    r["errs"].append(g - w["start"])
            r["secs"] += dt
            r["audio"] += len(wave) / SR
            print(f"{cand_name[:24]:24} {f:22} {dt:5.1f}s  " + " ".join(f"{(g - w['start']) * 1000:+.0f}" if g is not None else "miss" for w, g in zip(words, got)), flush=True)
    table = {c: {k: dict(stats(v["errs"], v["missed"]), x_realtime=round(v["secs"] / v["audio"], 2)) for k, v in sorted(d.items())} for c, d in res.items()}
    (set_dir / "results.json").write_text(json.dumps({"table": table, "raw": raw}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\ncandidate  lang/kind     n  miss  median  p90  <=100ms <=250ms  bias  x-realtime")
    for c, d in table.items():
        for k, s in d.items():
            print(f"{c[:24]:24} {k:12} {s['n']:3} {s['missed']:4} {s['median_ms']:6} {s['p90_ms']:5} {s['within_100ms']:6}% {s['within_250ms']:6}% {s['bias_ms']}  {s['x_realtime']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:] or ["mms", "w2v", "whisper"])
