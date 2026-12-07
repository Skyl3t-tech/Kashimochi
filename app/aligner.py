"""Precise lyric timing by forced alignment: the lyrics, written in the alphabet (rōmaji, Korean romanization,
pinyin, English letters), are lined up with the singer's separated voice by a CTC model (Meta's MMS forced aligner,
run with onnxruntime), so each syllable gets the time it's actually sung.

Each line is aligned on its own, in a window around its current timing. A line the model isn't sure about keeps
the timing it had. Results: per character [start, end], in the same order as karaoke_times uses."""
import json
import re
import unicodedata
from pathlib import Path

import numpy as np

SR = 16000
SMALL_KANA = set("ゃゅょぁぃぅぇぉゎっャュョァィゥェォヮッー")


class Aligner:
    def __init__(self, model_path, labels_path):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.sess = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        self.input = self.sess.get_inputs()[0].name
        meta = json.loads(Path(labels_path).read_text(encoding="utf-8"))  # token -> index, "-" is the blank
        self.normalize = bool(meta.pop("_normalize", False))  # the model wants its input scaled to mean 0, variance 1
        self.labels = meta
        self.blank = self.labels.get("-", 0)

    def emissions(self, wave):
        """Log-probabilities per 20 ms frame (frames x tokens) for 16 kHz mono audio."""
        x = np.asarray(wave, np.float32)
        if self.normalize:
            x = (x - x.mean()) / np.sqrt(x.var() + 1e-5)
        x = x[None, :]
        out = self.sess.run(None, {self.input: x})[0][0]
        out = out - out.max(axis=1, keepdims=True)
        return out - np.log(np.exp(out).sum(axis=1, keepdims=True))

    def tokens(self, text):
        return [self.labels[c] for c in text if c in self.labels and c not in ("-", "*")]

    def align_units(self, wave, units, offset=0.0):
        """units: [(char indexes, romanized text)] -> ({char index: [start, end]}, confidence 0-1)."""
        seq, owner = [], []
        for ui, (_, text) in enumerate(units):
            t = self.tokens(text)
            seq += t
            owner += [ui] * len(t)
        if not seq or len(wave) < SR * 0.3:
            return {}, 0.0
        em = self.emissions(wave)
        T = em.shape[0]
        if T < len(seq):
            return {}, 0.0
        path = viterbi(em, seq, self.blank)
        if path is None:
            return {}, 0.0
        step = len(wave) / SR / T
        spans, probs = {}, []
        for k, (a, b, lp) in enumerate(path):
            ui = owner[k]
            s, e = offset + a * step, offset + (b + 1) * step
            got = spans.get(ui)
            spans[ui] = [min(got[0], s), max(got[1], e)] if got else [s, e]
            probs.append(lp)
        out = {}
        for ui, (idxs, _) in enumerate(units):
            if ui not in spans or not idxs:
                continue
            s, e = spans[ui]
            d = (e - s) / len(idxs)
            for k, ci in enumerate(idxs):
                out[ci] = [round(s + d * k, 3), round(s + d * (k + 1), 3)]
        return out, float(np.exp(np.mean(probs)))


def viterbi(em, seq, blank):
    """CTC forced alignment (the same as torchaudio.functional.forced_align): the best path through the frames
    for the token sequence. -> [(first frame, last frame, mean log-prob)] per token, or None."""
    T, L = em.shape[0], len(seq)
    S = 2 * L + 1
    ext = np.full(S, blank, dtype=np.int64)
    ext[1::2] = seq
    # a token can follow the one two states back when it's a different token (skipping the blank between)
    skip = np.zeros(S, dtype=bool)
    skip[3::2] = ext[3::2] != ext[1:-2:2]
    NEG = -1e30
    score = np.full(S, NEG)
    score[0] = em[0, ext[0]]
    score[1] = em[0, ext[1]]
    back = np.zeros((T, S), dtype=np.int8)  # 0 stay, 1 from s-1, 2 from s-2
    for t in range(1, T):
        prev1 = np.concatenate(([NEG], score[:-1]))
        prev2 = np.where(skip, np.concatenate(([NEG, NEG], score[:-2])), NEG)
        stack = np.stack([score, prev1, prev2])
        best = stack.argmax(axis=0)
        score = stack[best, np.arange(S)] + em[t, ext]
        back[t] = best
        # states that can't be reached yet (too far ahead for t frames) stay out
        if 2 * t + 2 < S:
            score[2 * t + 2:] = NEG
    end = S - 1 if score[S - 1] >= score[S - 2] else S - 2
    if score[end] <= NEG / 2:
        return None
    states = np.empty(T, dtype=np.int64)
    s = end
    for t in range(T - 1, -1, -1):
        states[t] = s
        s -= int(back[t, s])  # a plain int: with NumPy 2, int8 arithmetic would overflow past state 127
    out = []
    for k in range(L):
        frames = np.nonzero(states == 2 * k + 1)[0]
        if not len(frames):
            return None
        out.append((int(frames[0]), int(frames[-1]), float(em[frames, seq[k]].mean())))
    return out


def plain(text):
    """Letters a-z only (accents and tone marks off): wǒ -> wo, lǜ -> lu."""
    t = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"[^a-z']", "", "".join(c for c in t if not unicodedata.combining(c)))


def units_of(lang, segs, keep):
    """A line's characters (those karaoke_times times, in its order) grouped into sung units with their
    pronunciation in the alphabet: Japanese morae (kanji with their reading), Korean syllables, Chinese characters,
    English letters. -> [(char indexes, text)]"""
    from lang.kana import romaji
    from lang.ko import romanize_hangul
    units, n = [], 0
    for sg in segs:
        text = sg.get("t", "")
        chars = [c for c in text if keep.match(c)]
        idx = list(range(n, n + len(chars)))
        n += len(chars)
        if not chars:
            continue
        if lang == "en":
            units += [([i], c.lower()) for i, c in zip(idx, chars) if "a" <= c.lower() <= "z"]
        elif lang == "ko":
            units += [([i], romanize_hangul(c)) for i, c in zip(idx, chars)]
        elif lang == "zh":
            reads = [r for _, r in sg.get("rb") or []]
            for k, (i, c) in enumerate(zip(idx, chars)):
                units.append(([i], plain(reads[k]) if k < len(reads) and reads[k] else ""))
        elif lang == "ja":
            pairs = sg.get("rb") or [[text, ""]]
            k = 0
            for part, reading in pairs:
                pc = [c for c in part if keep.match(c)]
                pidx = idx[k:k + len(pc)]
                k += len(pc)
                if not pc:
                    continue
                if reading:  # kanji: one unit, sung with its reading
                    units.append((pidx, plain(romaji(reading))))
                    continue
                cur = None  # kana: morae (a small kana or ー goes with the one before)
                for i, c in zip(pidx, pc):
                    if c in SMALL_KANA and cur:
                        cur[0].append(i)
                        cur[1] += c
                    else:
                        cur = [[i], c]
                        units.append(cur)
            units = [(u[0], plain(romaji(u[1]))) if isinstance(u, list) else u for u in units]
        else:
            units += [([i], plain(c)) for i, c in zip(idx, chars)]
    return [(i, t) for i, t in units if t]
