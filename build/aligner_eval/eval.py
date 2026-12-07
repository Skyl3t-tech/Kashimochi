"""Lyric timing (1.8): the current aligner (Meta's MMS, CC BY-NC: can't stay in a paid app) against
Qwen3-ForcedAligner-0.6B (Apache-2.0), on singing with timings written by people:
  - CSD, Children's Song Dataset (Zenodo 4916302, CC BY-NC-SA, evaluation only): Korean songs, clean vocals,
    a time per syllable;
  - JamendoLyrics (Hugging Face jamendolyrics/jamendolyrics, evaluation only): English, French, Spanish songs,
    full mixes, a time per word.
Each line is aligned on its own in a window around its true timing (±1 s), the way the app aligns a line around
its transcribed timing. Scored on word starts: mean and median error, and the share within 0.1, 0.3 and 0.5 s.

usage: python eval.py CSD_DIR JAMENDO_DIR MMS_DIR OUT_DIR [songs per language]"""
import csv
import glob
import json
import os
import re
import subprocess
import sys
import time
import types
import unicodedata
from pathlib import Path

import numpy as np

csd, jam, mms_dir, out = (Path(a).resolve() for a in sys.argv[1:5])
N = int(sys.argv[5]) if len(sys.argv) > 5 else 8
out.mkdir(parents=True, exist_ok=True)
APP = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(APP))
pkg = types.ModuleType("lang")  # the app's lang package without its __init__ (which loads every analyzer)
pkg.__path__ = [str(APP / "lang")]
sys.modules["lang"] = pkg
from lang.ko import romanize_hangul  # noqa: E402
import aligner  # noqa: E402

SR = 16000
HANGUL = re.compile(r"[가-힣]")


def log(*a):
    print(*a, flush=True)


def real_path(path):
    """Jamendo's mp3 folder holds little text files with the path of the real file (links saved as text)."""
    path = Path(path)
    for _ in range(3):
        if path.stat().st_size > 1000:
            return path
        target = path.read_text(encoding="utf-8", errors="replace").strip()
        path = (path.parent / target).resolve()
    return path


def load16(path):
    path = real_path(path)
    p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    if p.returncode or not p.stdout:
        log(f"can't read {Path(path).name} ({Path(path).stat().st_size} bytes): {p.stderr.decode(errors='replace')[-200:]}")
        return None
    return np.frombuffer(p.stdout, np.float32)


def latin(word):
    w = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in w if "a" <= c <= "z" or c == "'")


# ---------------------------------------------------------------- the two aligners, on one line
MMS = aligner.Aligner(mms_dir / "mms-fa-int8.onnx", mms_dir / "mms-fa-labels.json")


def mms_words(wave, words, lang, offset):
    """words -> start time of each (None when not placed)."""
    units, owner = [], []
    for wi, w in enumerate(words):
        if lang == "ko":
            for c in w:
                if HANGUL.match(c):
                    units.append(([len(owner)], romanize_hangul(c)))
                    owner.append(wi)
        else:
            t = latin(w)
            if t:
                units.append(([len(owner)], t))
                owner.append(wi)
    got, conf = MMS.align_units(wave, units, offset)
    starts = [None] * len(words)
    for ci, (s, _) in got.items():
        wi = owner[ci]
        starts[wi] = s if starts[wi] is None else min(starts[wi], s)
    return starts, conf


QWEN = None
QLANG = {"ko": "Korean", "en": "English", "fr": "French", "es": "Spanish", "de": "German"}


def qwen_words(wave, words, lang, offset):
    global QWEN
    import torch
    if QWEN is None:
        from qwen_asr import Qwen3ForcedAligner
        QWEN = Qwen3ForcedAligner.from_pretrained("Qwen/Qwen3-ForcedAligner-0.6B", dtype=torch.float32, device_map="cpu")
    res = QWEN.align(audio=(wave.astype(np.float32), SR), text=" ".join(words), language=QLANG[lang])
    if not getattr(qwen_words, "shown", False):
        qwen_words.shown = True
        log("qwen result:", type(res), repr(res)[:600])
    segs = res[0] if res and isinstance(res[0], (list, tuple)) else res
    if hasattr(segs, "items") and not isinstance(segs, dict):
        segs = segs.items
    if segs and not hasattr(segs[0], "start_time") and hasattr(segs[0], "__iter__"):
        segs = [x for part in segs for x in part]
    # its units are words (or characters for some languages): matched back to our words in order
    starts, k = [None] * len(words), 0
    flat = "".join(words)
    pos, cut = 0, []
    for w in words:  # where each word starts in the text without spaces
        cut.append(pos)
        pos += len(w)
    acc = 0
    for sg in segs:
        t = re.sub(r"\s+", "", str(getattr(sg, "text", "") or ""))
        if not t:
            continue
        at = flat.find(t, acc)
        if at < 0:
            continue
        while k + 1 < len(cut) and cut[k + 1] <= at:
            k += 1
        if starts[k] is None and cut[k] <= at < cut[k] + len(words[k]):
            starts[k] = offset + float(sg.start_time)
        acc = at + len(t)
    return starts, 1.0


OWSM = {}
OLANG = {"ko": "<kor>", "en": "<eng>", "fr": "<fra>", "es": "<spa>", "de": "<deu>", "ja": "<jpn>", "zh": "<zho>"}


def owsm_words(wave, words, lang, offset):
    """OWSM-CTC v4 (CMU, CC BY 4.0) with CTC segmentation: each word as its own piece of text."""
    if lang not in OWSM:
        OWSM.clear()  # one language's aligner at a time (the model is large)
        from espnet2.bin.s2t_ctc_align import CTCSegmentation
        from espnet_model_zoo.downloader import ModelDownloader
        d = ModelDownloader()
        OWSM[lang] = CTCSegmentation(**d.download_and_unpack("espnet/owsm_ctc_v4_1B"), fs=SR, ngpu=0, batch_size=4,
                                     kaldi_style_text=True, time_stamps="auto", lang_sym=OLANG[lang], task_sym="<asr>",
                                     context_len_in_secs=2)
    text = "\n".join(f"w{i:03d} {w}" for i, w in enumerate(words))
    seg = OWSM[lang](wave.astype(np.float32), text)
    if not getattr(owsm_words, "shown", False):
        owsm_words.shown = True
        log("owsm result:", str(seg)[:500])
    return [offset + float(x[0]) for x in seg.segments], 1.0


# ---------------------------------------------------------------- the songs: (lang, name, wave, [(line words, true word starts, t0, t1)])
def csd_songs():
    root = next((Path(p) for p in glob.glob(str(csd / "**" / "korean"), recursive=True)), None)
    if not root:
        log("CSD: no korean folder", list(csd.iterdir())[:5])
        return
    for wav in sorted((root / "wav").glob("*.wav"))[:N]:
        name = wav.stem
        rows = list(csv.DictReader(open(root / "csv" / f"{name}.csv", encoding="utf-8")))
        text = (root / "lyric" / f"{name}.txt").read_text(encoding="utf-8").splitlines()
        syl = [(float(r["start"]), r.get("syllable") or "") for r in rows]
        k, lines = 0, []
        for line in text:
            words = line.split()
            n = sum(len(HANGUL.findall(w)) for w in words)
            if not words or not n:
                continue
            if k + n > len(syl):
                break
            starts, j = [], k
            for w in words:
                starts.append(syl[j][0])
                j += len(HANGUL.findall(w))
            lines.append((words, starts, syl[k][0], float(rows[k + n - 1]["end"])))
            k += n
        if k != len(syl):
            log(f"CSD {name}: {k} of {len(syl)} syllables matched to the lyrics; skipped")
            continue
        w = load16(wav)
        if w is not None:
            yield "ko", name, w, lines


def jamendo_songs():
    meta = jam / "JamendoLyrics.csv"
    langs = {}
    if meta.exists():
        for r in csv.DictReader(open(meta, encoding="utf-8")):
            path = r.get("Filepath") or r.get("filepath") or ""
            lang = (r.get("Language") or r.get("language") or "").lower()[:2]
            langs[Path(path).stem] = {"en": "en", "fr": "fr", "es": "es", "de": "de"}.get(lang, lang)
    count = {}
    for wf in sorted(glob.glob(str(jam / "annotations" / "words" / "*.csv"))):
        name = Path(wf).stem
        lang = langs.get(name, "")
        if lang not in ("en", "fr", "es") or count.get(lang, 0) >= N:
            continue
        mp3 = next(iter(glob.glob(str(jam / "mp3" / f"{name}.mp3"))), None)
        lf = jam / "annotations" / "lines" / f"{name}.csv"
        if not mp3 or not lf.exists():
            continue
        with open(wf, encoding="utf-8") as f:
            wr = list(csv.reader(f))
        head = [h.lower() for h in wr[0]]
        si = next((i for i, h in enumerate(head) if "start" in h), 0)
        wstarts = [float(r[si]) for r in wr[1:] if r and r[si] not in ("", "nan")]
        with open(lf, encoding="utf-8") as f:
            lr = list(csv.reader(f))
        lines, k = [], 0
        for r in lr[1:] if not re.match(r"^[\d.]+$", lr[0][0]) else lr:
            t0, t1, text = float(r[0]), float(r[1]), ",".join(r[2:])
            words = text.split()
            if k + len(words) > len(wstarts):
                break
            lines.append((words, wstarts[k:k + len(words)], t0, t1))
            k += len(words)
        if k != len(wstarts):
            log(f"Jamendo {name}: {k} of {len(wstarts)} words matched to the lines; skipped")
            continue
        w = load16(mp3)
        if w is None:
            continue
        count[lang] = count.get(lang, 0) + 1
        yield lang, name, w, lines


# ---------------------------------------------------------------- run
results = {}
import itertools  # noqa: E402
for lang, name, wave, lines in itertools.chain(csd_songs(), jamendo_songs()):
    for model, fn in [(m, {"mms": mms_words, "qwen": qwen_words, "owsm": owsm_words}[m])
                      for m in os.environ.get("MODELS", "mms,owsm").split(",")]:
        errs, miss, t0 = [], 0, time.time()
        for words, truth, a, b in lines:
            lo, hi = max(0.0, a - 1.0), min(len(wave) / SR, b + 1.0)
            seg = wave[int(lo * SR):int(hi * SR)]
            try:
                got, _ = fn(seg, words, lang, lo)
            except Exception as e:
                log(model, name, "error:", repr(e)[:200])
                got = [None] * len(words)
            for g, t in zip(got, truth):
                if g is None:
                    miss += 1
                else:
                    errs.append(abs(g - t))
        r = results.setdefault(lang, {}).setdefault(model, {"errs": [], "miss": 0, "secs": 0.0, "audio": 0.0, "songs": 0})
        r["errs"] += errs
        r["miss"] += miss
        r["secs"] += time.time() - t0
        r["audio"] += len(wave) / SR
        r["songs"] += 1
        e = np.array(errs) if errs else np.array([np.nan])
        log(f"{lang} {name} {model}: median {np.median(e):.3f} s, within 0.3 s {np.mean(e < 0.3) * 100:.0f}%, missed {miss}, {time.time() - t0:.0f} s")

summary = {}
for lang, models in results.items():
    for model, r in models.items():
        e = np.array(r["errs"]) if r["errs"] else np.array([np.nan])
        summary.setdefault(lang, {})[model] = {
            "songs": r["songs"], "words": len(r["errs"]) + r["miss"], "missed": r["miss"],
            "mean_s": round(float(np.mean(e)), 3), "median_s": round(float(np.median(e)), 3),
            "within_0.1": round(float(np.mean(e < 0.1)), 3), "within_0.3": round(float(np.mean(e < 0.3)), 3),
            "within_0.5": round(float(np.mean(e < 0.5)), 3),
            "seconds_per_minute_of_song": round(r["secs"] / max(r["audio"], 1) * 60, 1)}
(out / "aligner-eval.json").write_text(json.dumps(summary, indent=1))
log(json.dumps(summary, indent=1))
