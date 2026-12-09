"""Test set for the lyric-timing evaluation (build/eval/aligner_eval.py): short lines in en / ko / ja / zh, each word
spoken by espeak-ng (only used here to make test audio, not shipped), joined with known gaps, so every word's start
and end is known exactly. Two versions of each line:
  speech  – as spoken
  sung    – slowed to 65 % and raised 3 semitones (rubberband, formants kept), over a quiet synthetic chord bed
            (-18 dB), like a separated voice with a little music left in it
Writes <out>/<lang>-<n>-<kind>.wav (16 kHz mono) and <out>/truth.json:
  {"<file>": {"lang", "words": [{"text", "roman", "start", "end"}]}}
Needs espeak-ng and ffmpeg (with rubberband) on PATH."""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 16000
# (word as written, word in the alphabet the MMS model takes); ja is written in kana (espeak reads kana)
LINES = {
    "en": ["the morning light is falling on the quiet city", "i will sing for you until the night is over",
           "hold my hand and never let me go"],
    "ko": [("나는", "naneun"), ("너를", "neoreul"), ("사랑해", "saranghae"), ("영원히", "yeongwonhi")],
    "ko2": [("오늘", "oneul"), ("밤", "bam"), ("하늘에", "haneure"), ("별이", "byeori"), ("빛나", "binna")],
    "ko3": [("우리", "uri"), ("함께", "hamkke"), ("노래를", "noraereul"), ("불러요", "bulleoyo")],
    "ja": [("きみの", "kimino"), ("こえが", "koega"), ("きこえる", "kikoeru")],
    "ja2": [("あしたも", "ashitamo"), ("また", "mata"), ("あいましょう", "aimashou")],
    "ja3": [("そらに", "sorani"), ("ひかる", "hikaru"), ("ほしを", "hoshio"), ("みた", "mita")],
    "zh": [("我们", "women"), ("一起", "yiqi"), ("唱歌", "changge"), ("吧", "ba")],
    "zh2": [("今天", "jintian"), ("晚上", "wanshang"), ("月亮", "yueliang"), ("很", "hen"), ("美", "mei")],
    "zh3": [("你", "ni"), ("是", "shi"), ("我的", "wode"), ("梦想", "mengxiang")],
}
VOICE = {"en": "en-us", "ko": "ko", "ja": "ja", "zh": "cmn"}


def say(text, voice, tmp):
    p = Path(tmp) / "w.wav"
    subprocess.run(["espeak-ng", "-v", voice, "-s", "150", "-w", str(p), text], check=True, capture_output=True)
    x, sr = sf.read(p, dtype="float32")
    if sr != SR:
        q = Path(tmp) / "r.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(p), "-ar", str(SR), "-ac", "1", str(q)], check=True)
        x, _ = sf.read(q, dtype="float32")
    # trim espeak's own silence: the word starts/ends where the level passes 2 % of its peak (10 ms frames)
    fr = 160
    env = np.array([np.abs(x[i:i + fr]).max() for i in range(0, len(x), fr)])
    on = np.nonzero(env > env.max() * 0.02)[0]
    return x[on[0] * fr:(on[-1] + 1) * fr]


def chords(n):
    t = np.arange(n) / SR
    out = np.zeros(n, np.float32)
    for k, root in enumerate([220.0, 174.6, 261.6, 196.0]):  # A, F, C, G triads, 2 s each, looping
        mask = ((t // 2) % 4) == k
        for r in (1, 1.26, 1.5):
            out += mask * np.sin(2 * np.pi * root * r * t).astype(np.float32)
    return out / np.abs(out).max()


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(7)
    truth = {}
    with tempfile.TemporaryDirectory() as tmp:
        for key, line in LINES.items():
            lang = key[:2]
            items = line if isinstance(line[0], tuple) else [(l_, None) for l_ in line]
            for n, words in enumerate(items if lang == "en" else [items]):
                ws = [(w, w) for w in words[0].split()] if lang == "en" else words
                name = f"{lang}-{key[2:] or '1'}" if lang != "en" else f"en-{n + 1}"
                pieces, marks, t = [np.zeros(int(SR * 0.6), np.float32)], [], 0.6
                for text, roman in ws:
                    x = say(text, VOICE[lang], tmp)
                    marks.append({"text": text, "roman": roman, "start": round(t, 3), "end": round(t + len(x) / SR, 3)})
                    gap = rng.uniform(0.05, 0.35)
                    pieces += [x, np.zeros(int(SR * gap), np.float32)]
                    t += len(x) / SR + int(SR * gap) / SR
                pieces.append(np.zeros(int(SR * 0.6), np.float32))
                speech = np.concatenate(pieces)
                speech = 0.8 * speech / np.abs(speech).max()
                sf.write(out / f"{name}-speech.wav", speech, SR)
                truth[f"{name}-speech.wav"] = {"lang": lang, "words": marks}
                # sung: slower and higher, then a quiet chord bed
                src, dst = Path(tmp) / "s.wav", Path(tmp) / "d.wav"
                sf.write(src, speech, SR)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af",
                                "rubberband=tempo=0.65:pitch=1.189:formant=preserved", str(dst)], check=True)
                sung, _ = sf.read(dst, dtype="float32")
                sung = sung + 0.125 * 0.8 * chords(len(sung))
                sung = 0.8 * sung / np.abs(sung).max()
                sf.write(out / f"{name}-sung.wav", sung, SR)
                k = 1 / 0.65
                truth[f"{name}-sung.wav"] = {"lang": lang, "words": [
                    dict(m, start=round(m["start"] * k, 3), end=round(m["end"] * k, 3)) for m in marks]}
    (out / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(truth)} files in {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "aligner-set")
