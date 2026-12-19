"""Precise lyric timing by forced alignment: the lyrics are lined up with the singer's separated voice by a CTC
speech model (run with onnxruntime), so each character gets the time it's actually sung.

The models (F15): one per language where there is one, in MODELS/aligner/<lang>/ (model.onnx + labels.json: wav2vec2
models converted to ONNX); for the other languages Meta's MMS forced aligner (MODELS/aligner/mms-fa-int8.onnx, the
model 1.10 used, which reads the lyrics written in the alphabet). labels.json maps each token to its index; "_blank" is
the CTC blank token, "_normalize" says the model wants its input scaled to mean 0 and variance 1, "_shift" (seconds,
optional) is added to every time the model gives, "_min_conf" is the lowest confidence a line may have, and "_script"
is "native" (the model reads Hangul, kana and kanji, hanzi as they are), "jamo" (a Korean model that reads Hangul
letters), "kana" (a Japanese model that reads hiragana only: kanji go through their readings) or "latin" (letters: the
lyrics are written in the alphabet first; MMS).

With a "kana" model, a kanji word can be read several ways (on'yomi, kun'yomi, the poetic readings songs use):
choose_readings() tries the ones the dictionary offers (lang/ja.py reading_options) and keeps the one that fits the
singer's voice clearly better (F16); with_readings() makes its furigana follow.

Each line is aligned on its own, in a window around its current timing, and kept only when it lands near where the
transcription heard it (plausible). A line the model isn't sure about keeps the timing it had. Results: per character
[start, end], in the same order as karaoke_times uses.

Provenance: tobi-engine 0.72.0, tobi_engine/aligner.py lines 1–339, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F15 "publish")
Provenance: tobi-engine 0.72.0, tobi_engine/aligner.py lines 140–202 (choose_readings, MARGIN, with_readings), written by V; published under this repo's GPL-3.0 on 2026-12-19 (F16 "publish")
Adapted: the commercial-use list of models and its check were left out (this free app uses every model it has);
the session is the platform layer's OnnxSession; MMS stays for the languages without a model of their own.
"""
import json
import re
import unicodedata
from pathlib import Path

import numpy as np

SR = 16000
SMALL_KANA = set("ゃゅょぁぃぅぇぉゎっャュョァィゥェォヮッー")
# Hangul letters as a syllable splits into them (conjoining, U+1100…) -> the compatibility form (U+3131…), which
# some Korean models use instead (tlsalfm820/wav2vec2-large-xls-r-korean-all)
COMPAT_JAMO = dict(zip("ᄀᄁᄂᄃᄄᄅᄆᄇᄈᄉᄊᄋᄌᄍᄎᄏᄐᄑᄒ", "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"))
COMPAT_JAMO.update(zip("ᅡᅢᅣᅤᅥᅦᅧᅨᅩᅪᅫᅬᅭᅮᅯᅰᅱᅲᅳᅴᅵ", "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"))
COMPAT_JAMO.update(zip("ᆨᆩᆪᆫᆬᆭᆮᆯᆰᆱᆲᆳᆴᆵᆶᆷᆸᆹᆺᆻᆼᆽᆾᆿᇀᇁᇂ", "ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"))


class ModelInfo:
    """What labels.json says about a model, without loading it (the app's side; the model runs in align_run.py)."""

    def __init__(self, model_path, labels_path):
        meta = json.loads(Path(labels_path).read_text(encoding="utf-8"))
        self.model, self.labels = Path(model_path), Path(labels_path)
        self.script = meta.get("_script", "latin")


class Aligner:
    def __init__(self, model_path, labels_path, min_conf=0.0):
        from plat import P
        self.sess = P.ml.onnx(model_path, device="cpu", optimize=True)  # onnxruntime on the processor (plat OnnxSession)
        self.input = self.sess.inputs()[0]
        meta = json.loads(Path(labels_path).read_text(encoding="utf-8"))  # token -> index
        self.normalize = bool(meta.pop("_normalize", False))  # the model wants its input scaled to mean 0, variance 1
        self.script = meta.pop("_script", "latin")
        # the lowest mean probability a line's alignment may have: 0 for character models, whose probabilities say
        # little about the timing (checked against MMS on ko, ja, en songs: none over 300 ms off, at any value);
        # MMS keeps 1.10's 0.12 (min_conf)
        self.min_conf = float(meta.pop("_min_conf", min_conf))
        self.shift = float(meta.pop("_shift", 0.0))  # seconds added to every time: a model's steady lateness taken off
        blank = meta.pop("_blank", "-")
        self.labels = {k: v for k, v in meta.items() if not k.startswith("_")}
        if self.script == "latin" and not any(len(k) == 1 and k.islower() for k in self.labels):  # a model with capital letters only
            self.labels.update({k.lower(): v for k, v in list(self.labels.items()) if k.isupper()})
        if self.script == "jamo" and "ᄀ" not in self.labels:  # a model that knows the letters in their compatibility form
            self.labels.update({k: self.labels[v] for k, v in COMPAT_JAMO.items() if v in self.labels})
        self.blank = self.labels.get(blank, 0)
        self.skip = {blank, "*", "|", "<pad>", "<s>", "</s>", "<unk>"}

    def emissions(self, wave):
        """Log-probabilities per 20 ms frame (frames x tokens) for 16 kHz mono audio."""
        x = np.asarray(wave, np.float32)
        if self.normalize:
            x = (x - x.mean()) / np.sqrt(x.var() + 1e-5)
        x = x[None, :]
        out = self.sess.run({self.input: x})[0][0]
        out = out - out.max(axis=1, keepdims=True)
        return out - np.log(np.exp(out).sum(axis=1, keepdims=True))

    def tokens(self, text):
        return [self.labels[c] for c in text if c in self.labels and c not in self.skip]

    def align_units(self, wave, units, offset=0.0, em=None):
        """units: [(char indexes, romanized text)] -> ({char index: [start, end]}, confidence 0-1). em: the
        emissions of this wave, when they're already worked out."""
        seq, owner = [], []
        for ui, (_, text) in enumerate(units):
            t = self.tokens(text)
            seq += t
            owner += [ui] * len(t)
        if not seq or len(wave) < SR * 0.3:
            return {}, 0.0
        em = self.emissions(wave) if em is None else em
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
            s, e = max(0.0, offset + self.shift + a * step), max(0.0, offset + self.shift + (b + 1) * step)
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


    def choose_readings(self, wave, lang, segs, options, keep, em=None, margin=None):
        """options: {seg index: [readings in hiragana, the one it has first]} -> {seg index: reading}, for the words
        where another reading fits the voice clearly better (by more than margin, in log-probability over the line)."""
        if not options or len(wave) < SR * 0.3:
            return {}
        em = self.emissions(wave) if em is None else em
        margin = MARGIN if margin is None else margin
        chosen = {}

        def score(more):
            seq = [x for _, text in units_of(lang, with_readings(segs, {**chosen, **more}), keep, self.script)
                   for x in self.tokens(text)]
            return path_score(em, seq, self.blank) if seq and len(seq) <= em.shape[0] else None

        base = score({})
        if base is None:
            return {}
        for k, readings in options.items():
            best, pick = base, None
            for r in readings[1:]:
                s = score({k: r})
                if s is not None and s > best + margin:
                    best, pick = s, r
            if pick:
                chosen[k], base = pick, best
        return chosen


# how much better (log-probability over the line) another reading must fit to be taken: on V's test lines the reading
# sung won by 10.9 or more, a wrong one by 1.7 at most
MARGIN = 5.0


def with_readings(segs, readings):
    """The segs with some words read differently: {seg index: reading in hiragana} -> a copy, its furigana redone."""
    if not readings:
        return segs
    from lang.kana import furigana, romaji, to_hiragana
    out = list(segs)
    for k, r in readings.items():
        sg = dict(out[k])
        sg["rb"] = [list(p) for p in furigana(sg.get("t", ""), r)]
        if len(sg["rb"]) > 1:  # (the kanji's reading alone was given: the whole word's, for romaji and the word)
            r = "".join(rb or to_hiragana(t) for t, rb in sg["rb"])
        sg["ro"] = romaji(r)
        if sg.get("w"):  # the word's own reading follows (shown, and used for its cards)
            sg["w"] = [_word_reading(dict(w), sg.get("t", ""), to_hiragana(r)) for w in sg["w"]]
        out[k] = sg
    return out


def _word_reading(w, surface, now):
    """A word's dictionary-form reading after its seg's reading changed, when the seg is the word itself (私 read
    わたし). An inflected word keeps its dictionary reading: another reading there can be another verb (出した: だす
    or でる), which the person corrects in the word's own sheet."""
    if w.get("k") == surface:
        if now and now != w["k"]:
            w["r"] = now
        else:
            w.pop("r", None)
    return w


def plausible(times, start, end, before=1.2, after=2.0, late=2.0):
    """An aligned line starts and ends near where the transcription heard it (a line put on other singing doesn't).
    It may start up to `before` s earlier or `late` s later than the line's start: stored starts (LRC, subtitles) run
    early, and on V's songs 19 Korean lines whose voice came 1.2-2 s after them were dropped though right."""
    if not times or start is None or end is None:
        return False
    a, b = min(t[0] for t in times.values()), max(t[1] for t in times.values())
    return -before <= a - start <= late and abs(b - end) <= after and b > a


def knows(model, units):
    """Whether the model can read any of these units (a Korean or Japanese model has no Latin letters)."""
    return any(all(ch in model.labels for ch in text) for _, text in units if text)


def path_score(em, seq, blank):
    """The log-probability of the best path for the token sequence (higher: the voice fits it better), or None."""
    got = _forward(em, seq, blank, False)
    return None if got is None else got[0]


def viterbi(em, seq, blank):
    """CTC forced alignment (the same as torchaudio.functional.forced_align): the best path through the frames
    for the token sequence. -> [(first frame, last frame, mean log-prob)] per token, or None."""
    got = _forward(em, seq, blank, True)
    if got is None:
        return None
    end, back = got[1], got[2]
    T, L = em.shape[0], len(seq)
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


def _forward(em, seq, blank, keep_back):
    """The Viterbi pass: (best final score, its end state, back pointers or None), or None when there's no path."""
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
    back = np.zeros((T, S), dtype=np.int8) if keep_back else None  # 0 stay, 1 from s-1, 2 from s-2
    for t in range(1, T):
        prev1 = np.concatenate(([NEG], score[:-1]))
        prev2 = np.where(skip, np.concatenate(([NEG, NEG], score[:-2])), NEG)
        stack = np.stack([score, prev1, prev2])
        best = stack.argmax(axis=0)
        score = stack[best, np.arange(S)] + em[t, ext]
        if keep_back:
            back[t] = best
        # states that can't be reached yet (too far ahead for t frames) stay out
        if 2 * t + 2 < S:
            score[2 * t + 2:] = NEG
    end = S - 1 if S == 1 or score[S - 1] >= score[S - 2] else S - 2
    if score[end] <= NEG / 2:
        return None
    return float(score[end]), end, back


def plain(text):
    """Letters a-z only (accents and tone marks off): wǒ -> wo, lǜ -> lu."""
    t = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"[^a-z']", "", "".join(c for c in t if not unicodedata.combining(c)))


def units_of(lang, segs, keep, script="latin"):
    """A line's characters (those karaoke_times times, in its order) grouped into sung units with the text the model
    reads: script "native" (a model that reads the language's own characters): each character as it is, English in
    lower case; "kana" (Japanese): each mora in hiragana, kanji through their furigana; "latin": the pronunciation in the alphabet: Japanese morae (kanji with their reading), Korean
    syllables, Chinese characters, English letters. -> [(char indexes, text)]"""
    if script in ("native", "jamo") or (script == "kana" and lang != "ja"):  # "jamo": a Korean model that reads letters (ㅅ ㅏ ㄹ), not whole syllables
        units, n = [], 0
        for sg in segs:
            for c in sg.get("t", ""):
                if keep.match(c):
                    units.append(([n], unicodedata.normalize("NFD", c) if script == "jamo" else c.lower()))
                    n += 1
        return units
    from lang.kana import romaji, to_hiragana
    from lang.ko import romanize_hangul
    sound = (lambda k: "".join(c for c in to_hiragana(k) if "ぁ" <= c <= "ゖ" or c == "ー")) if script == "kana" \
        else (lambda k: plain(romaji(k)))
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
                    units.append((pidx, sound(reading)))
                    continue
                cur = None  # kana: morae (a small kana or ー goes with the one before)
                for i, c in zip(pidx, pc):
                    if c in SMALL_KANA and cur:
                        cur[0].append(i)
                        cur[1] += c
                    else:
                        cur = [[i], c]
                        units.append(cur)
            units = [(u[0], sound(u[1])) if isinstance(u, list) else u for u in units]
        else:
            units += [([i], plain(c)) for i, c in zip(idx, chars)]
    return [(i, t) for i, t in units if t]
