"""Pitch correction of a sung take: each sung note pulled towards the melody (or, where there's no melody, the nearest
note of the song's scale), by a strength and at a speed, the way a gentle Auto-Tune does.

1. The take's pitch, every 20 ms (pitch.track).
2. For each frame, the note it should be: the melody note sung at that moment (in the octave the singer is in), unless
   the singer is far from it (more than 1.5 semitones: a different note on purpose, or the melody is off); else the
   nearest note in the scale; else the nearest semitone.
3. The correction (target - sung) smoothed over time: slow = only the held note is moved, the singer's slides and
   vibrato stay; fast = every frame is pulled onto the note (the robotic sound at 100 %).
4. The shift is made with TD-PSOLA: the voice is cut into grains one period long around each pitch mark and laid down
   again closer together or further apart. The length of the take doesn't change, and the vowels (formants) stay the
   singer's. Unvoiced sound (breaths, consonants, silence) is left exactly as it was."""
import numpy as np

import pitch as P

FT = P.HOP / P.SR               # seconds per pitch frame
FC = (P.WIN / 2) / P.SR         # a frame's centre, from its start
FAR = 1.5                       # semitones: farther than this from the melody, the scale is used instead


def targets(mid, t0, notes, key=0, scale=None):
    """The note each frame should be (float MIDI, 0 where unvoiced). mid: sung MIDI per frame (0 = none); t0: the song
    time of frame 0's centre; notes: [[start, end, midi]] in song time; key: semitones the project is moved by;
    scale: pitch classes of the song's scale (in the moved key), or None."""
    out = np.zeros(len(mid))
    notes = sorted(notes or [], key=lambda n: n[0])
    starts = np.array([n[0] for n in notes]) if notes else np.zeros(0)
    sc = sorted(set(int(p) % 12 for p in scale)) if scale else None
    for i, m in enumerate(mid):
        if m <= 0:
            continue
        t = t0 + i * FT
        k = int(np.searchsorted(starts, t + 0.06, "right")) - 1
        tm = None
        for j in (k, k - 1):
            if 0 <= j < len(notes) and notes[j][0] - 0.06 <= t <= notes[j][1] + 0.06:
                n = notes[j][2] + key
                n += 12 * round((m - n) / 12)
                if abs(m - n) <= FAR:
                    tm = n
                break
        if tm is None:
            if sc:
                cands = [c for c in range(int(m) - 2, int(m) + 3) if c % 12 in sc]
                tm = min(cands, key=lambda c: abs(c - m))
            else:
                tm = round(m)
        out[i] = tm
    return out


def shifts(mid, tgt, amount, speed):
    """Semitones to move each frame by. amount 0-1 (how far towards the note), speed 0-1 (how quickly: 0 keeps the
    singer's movement within a note, 1 snaps every frame)."""
    amount, speed = max(0.0, min(1.0, amount)), max(0.0, min(1.0, speed))
    tau = 0.25 * (1 - speed) ** 2 + 0.008           # seconds: 250 ms (natural) … 8 ms (hard)
    a = 1 - np.exp(-FT / tau)
    c = np.where(mid > 0, tgt - mid, 0.0)
    out = np.zeros(len(mid))
    i, n = 0, len(mid)
    while i < n:
        if mid[i] <= 0:
            i += 1
            continue
        j = i
        while j < n and mid[j] > 0:
            j += 1
        seg = c[i:j].copy()
        if j - i >= 3:  # forward and back, so the smoothing doesn't lag behind the note
            for d in (1, -1):
                idx = range(len(seg)) if d == 1 else range(len(seg) - 1, -1, -1)
                y = None
                for q in idx:
                    y = seg[q] if y is None else y + a * (seg[q] - y)
                    seg[q] = y
            out[i:j] = amount * seg
        i = j
    return out


def _marks(x, sr, a, b, per):
    """Pitch marks between samples a and b: one per period, each on the waveform's strongest peak (of the same sign)
    near where the period says it should be. per(s) = the period in samples at sample s."""
    T = per(a)
    seg = x[a:min(b, a + int(T) + 1)]
    if not len(seg):
        return []
    p0 = a + int(np.argmax(np.abs(seg)))
    sign = 1.0 if x[p0] >= 0 else -1.0
    marks = [p0]
    while True:
        T = per(marks[-1])
        g = marks[-1] + T
        if g >= b:
            break
        lo, hi = int(g - 0.15 * T), int(g + 0.15 * T) + 1
        lo, hi = max(lo, marks[-1] + int(0.5 * T)), min(hi, len(x))
        if hi <= lo:
            break
        marks.append(lo + int(np.argmax(sign * x[lo:hi])))
    return marks


def apply(x, sr, mid, shift):
    """x (mono float, sr) with each voiced stretch moved by shift (semitones per pitch frame), the rest untouched."""
    x = np.asarray(x, np.float64)
    y = x.copy()
    n = len(mid)
    fs = lambda s: (s / sr - FC) / FT  # noqa: E731  (sample → frame index, fractional)
    hz = np.where(mid > 0, 440.0 * 2 ** ((mid - 69) / 12), 0.0)
    i = 0
    while i < n:
        if mid[i] <= 0:
            i += 1
            continue
        j = i
        while j < n and mid[j] > 0:
            j += 1
        if j - i < 3 or np.max(np.abs(shift[i:j])) < 0.02:  # too short to hear, or nothing to move
            i = j
            continue
        f, sh = hz[i:j], shift[i:j]
        fr = np.arange(i, j)
        per = lambda s: sr / np.interp(fs(s), fr, f)  # noqa: E731
        rat = lambda s: 2 ** (np.interp(fs(s), fr, sh) / 12)  # noqa: E731
        a = max(0, int((FC + (i - 0.5) * FT) * sr))
        b = min(len(x), int((FC + (j - 0.5) * FT) * sr))
        mk = _marks(x, sr, a, b, per)
        if len(mk) < 3:
            i = j
            continue
        mk = np.array(mk)
        acc, w = np.zeros(b - a + 2 * int(sr / 50)), np.zeros(b - a + 2 * int(sr / 50))
        pad = int(sr / 50)
        o = float(mk[0])
        last = mk[-1]
        while o <= last:
            k = int(np.argmin(np.abs(mk - o)))
            T = int(round(per(mk[k])))
            c = mk[k]
            if c - T < 0 or c + T + 1 > len(x):
                o += per(o) / rat(o)
                continue
            win = np.hanning(2 * T + 1)
            pos = int(round(o)) - T - a + pad
            if 0 <= pos and pos + 2 * T + 1 <= len(acc):
                acc[pos:pos + 2 * T + 1] += x[c - T:c + T + 1] * win
                w[pos:pos + 2 * T + 1] += win
            o += per(o) / rat(o)
        # the moved stretch replaces the original where the grains cover it well, fading in and out over 5 ms
        s0, s1 = mk[0] - a + pad, last - a + pad
        ok = w > 0.5
        out = np.divide(acc, w, out=np.zeros_like(acc), where=ok)
        r = max(1, int(0.005 * sr))
        mask = np.zeros(len(acc))
        mask[s0:s1] = 1.0
        mask[np.convolve((~ok).astype(float), np.ones(2 * r + 1), "same") > 0] = 0.0  # a margin from where grains are thin
        mask = np.convolve(mask, np.ones(r) / r, "same")
        lo, hi = a - pad, a - pad + len(acc)
        cl, ch = max(0, lo), min(len(x), hi)
        m = mask[cl - lo:ch - lo]
        y[cl:ch] = y[cl:ch] * (1 - m) + out[cl - lo:ch - lo] * m
        i = j
    return y.astype(np.float32)


def correct(x, sr, x16, offset, notes, key=0, scale=None, amount=0.7, speed=0.5):
    """The take x (mono, sr) tuned. x16: the same take at pitch.SR (for hearing its pitch); offset: the song time of
    the take's sample 0. Returns (tuned audio, sung MIDI per frame, target per frame)."""
    mid = P.track(x16).astype(np.float64)
    tgt = targets(mid, offset + FC, notes, key, scale)
    sh = shifts(mid, tgt, amount, speed)
    return apply(x, sr, mid, sh), mid, tgt
