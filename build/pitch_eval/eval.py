"""How accurate is the app's pitch analysis? Synthetic sung phrases with an exact pitch curve, then each method's
curve against it, frame by frame (every 10 ms):
  RPA  raw pitch accuracy: of the sung frames, the share found voiced and within 50 cents
  RCA  the same, ignoring octave mistakes
  OCT  octave mistakes (right note, wrong octave), share of the sung frames
  VR   voicing recall: sung frames found voiced · VFA: unsung frames found voiced (false alarms)
  OA   overall: frames right (voiced and within 50 cents, or unvoiced and unvoiced)
The phrases: a melody of notes with glides and vibrato, sung on changing vowels (a pulse train through vowel
formants), consonant noise and silences between notes, from a low male to a high female range; then the same with
a room's reverb, with music leaking in (as after separating the voice), and with noise.

    python build/pitch_eval/eval.py            (from the repo root; methods that aren't installed are skipped)
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
SR = 16000
STEP = 0.01


def phrase(rng, lo, hi, secs=8.0):
    """(audio at SR, truth: f0 in Hz every 10 ms, 0 where nothing is sung)."""
    n = int(secs * SR)
    f0 = np.zeros(n)
    amp = np.zeros(n)
    noise_env = np.zeros(n)
    vowels = [(730, 1090, 2440), (270, 2290, 3010), (300, 870, 2240), (530, 1840, 2480), (570, 840, 2410)]
    form = np.zeros((n, 3))
    t = int(rng.uniform(0.1, 0.3) * SR)
    prev = None
    while t < n - SR // 4:
        dur = int(rng.uniform(0.18, 1.1) * SR)
        note = rng.uniform(lo, hi) if prev is None else np.clip(prev + rng.choice([-7, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 7, 12, -12]) + rng.normal(0, 0.15), lo, hi)
        end = min(n, t + dur)
        m = np.full(end - t, note)
        glide = int(rng.uniform(0.03, 0.09) * SR)
        if prev is not None and glide < len(m):  # sliding into the note
            m[:glide] = prev + (note - prev) * (0.5 - 0.5 * np.cos(np.pi * np.arange(glide) / glide))
        if dur > 0.45 * SR:  # vibrato on long notes, growing in
            k = np.arange(end - t) / SR
            depth = rng.uniform(0.2, 0.6) * np.clip((k - 0.25) / 0.3, 0, 1)
            m += depth * np.sin(2 * np.pi * rng.uniform(4.8, 6.6) * k)
        m += np.cumsum(rng.normal(0, 0.002, end - t))  # a little wander
        f0[t:end] = 440 * 2 ** ((m - 69) / 12)
        a = np.ones(end - t)
        r = min(len(a) // 4, int(0.03 * SR))
        a[:r] = np.linspace(0, 1, r)
        a[-r:] = np.linspace(1, 0, r)
        amp[t:end] = a * rng.uniform(0.4, 1.0)
        form[t:end] = vowels[rng.integers(len(vowels))]
        prev = note
        gap = int(rng.choice([0, 0, rng.uniform(0.04, 0.12), rng.uniform(0.15, 0.6)]) * SR)
        if gap:  # a consonant or a breath in the gap
            g = min(n, end + gap)
            noise_env[end:end + min(gap, int(0.07 * SR))] = rng.uniform(0.05, 0.3)
            t = g
        else:
            t = end
    # the voice: harmonics falling off (12 dB/octave) through three vowel formants, sample by sample formants
    phase = 2 * np.pi * np.cumsum(f0) / SR
    src = np.zeros(n)
    for h in range(1, 40):
        fh = f0 * h
        src += np.where(fh < SR / 2 - 200, np.sin(h * phase) / h ** 2, 0)
    y = np.zeros(n)
    for (k, bw) in zip(range(3), (80, 100, 140)):
        fc = form[:, k]
        # a resonator per sample (coefficients follow the vowel)
        r = np.exp(-np.pi * bw / SR)
        c1, c2 = 2 * r * np.cos(2 * np.pi * fc / SR), -r * r
        out = [0.0, 0.0]
        sl, cl = src.tolist(), c1.tolist()
        for i in range(2, n):
            out.append(sl[i] + cl[i] * out[-1] + c2 * out[-2])
        y += np.array(out) / (k + 1)
    y = y / (np.abs(y).max() + 1e-9) * amp
    y += noise_env * rng.normal(0, 1, n) * np.abs(y).max()
    y = y / (np.abs(y).max() + 1e-9) * 0.7
    truth = f0[(np.arange(0, secs, STEP) * SR).astype(int)] * (amp[(np.arange(0, secs, STEP) * SR).astype(int)] > 0.15)
    return y.astype(np.float32), truth


def degrade(y, kind, rng):
    if kind == "clean":
        return y
    if kind == "reverb":
        ir_t = np.arange(int(0.6 * SR)) / SR
        ir = rng.normal(0, 1, len(ir_t)) * np.exp(-ir_t / 0.12)
        ir[0] = 6
        out = np.convolve(y, ir)[:len(y)]
        return (out / np.abs(out).max() * 0.7).astype(np.float32)
    if kind == "bleed":  # music left over after separating the voice: chords and a bass, -18 dB
        t = np.arange(len(y)) / SR
        music = np.zeros(len(y))
        for k in range(0, len(y), SR):
            root = 440 * 2 ** ((rng.integers(-24, -12)) / 12)
            seg = slice(k, k + SR)
            for r in (1, 1.26, 1.5, 2):
                music[seg] += np.sin(2 * np.pi * root * r * t[seg])
        music *= np.abs(y).max() / np.abs(music).max() * 10 ** (-18 / 20)
        return (y + music).astype(np.float32)
    if kind == "noise":  # 20 dB below the voice
        p = np.sqrt(np.mean(y ** 2))
        return (y + rng.normal(0, p * 0.1, len(y))).astype(np.float32)


def score(times, est, truth):
    """est: Hz (0 = unvoiced) at times (s); truth every 10 ms."""
    tt = np.arange(len(truth)) * STEP
    e = np.interp(tt, times, est, left=0, right=0)
    # nearest frame for voicing (interp blurs it)
    idx = np.clip(np.searchsorted(times, tt), 0, len(times) - 1)
    e = np.where(est[idx] > 0, np.where(e > 0, e, est[idx]), 0)
    sung, found = truth > 0, e > 0
    both = sung & found
    cents = np.zeros(len(truth))
    cents[both] = 1200 * np.log2(e[both] / truth[both])
    ok = both & (np.abs(cents) <= 50)
    chroma = both & (np.abs((cents + 600) % 1200 - 600) <= 50)
    return {"RPA": ok.sum() / max(1, sung.sum()), "RCA": chroma.sum() / max(1, sung.sum()),
            "OCT": (chroma & ~ok).sum() / max(1, sung.sum()), "VR": found[sung].mean(), "VFA": found[~sung].mean() if (~sung).any() else 0,
            "OA": (ok.sum() + (~sung & ~found).sum()) / len(truth),
            "cents": float(np.median(np.abs(cents[ok]))) if ok.any() else 0.0}


# ---------- the methods ----------
def m_yin(y):
    import pitch
    midi = pitch.track_yin(y)
    times = (np.arange(len(midi)) * pitch.HOP + pitch.WIN / 2) / SR
    return times, np.where(midi > 0, 440 * 2 ** ((midi - 69) / 12), 0)


def m_swift(y):
    from swift_f0 import SwiftF0
    r = SwiftF0().detect(y, SR, fmin=60, fmax=1100)
    return r.timestamps, np.where(r.confidence >= 0.5, r.pitch_hz, 0)


def m_app(y):
    import pitch
    midi = pitch.track(y)
    times = (np.arange(len(midi)) * pitch.HOP + pitch.WIN / 2) / SR
    return times, np.where(midi > 0, 440 * 2 ** ((midi - 69) / 12), 0)


METHODS = {"yin (before)": m_yin, "swiftf0 (pkg)": m_swift, "app pitch.track": m_app}


def main():
    rng = np.random.default_rng(7)
    ranges = {"low male": (43, 62), "male": (48, 67), "female": (55, 74), "high female": (60, 81)}
    clips = []
    for name, (lo, hi) in ranges.items():
        for k in range(3):
            clips.append((name, *phrase(rng, lo, hi)))
    print(f"{len(clips)} phrases of 8 s")
    for kind in ("clean", "reverb", "bleed", "noise"):
        print(f"\n== {kind}")
        print(f"{'method':14} {'RPA':>6} {'RCA':>6} {'OCT':>6} {'VR':>6} {'VFA':>6} {'OA':>6} {'|cents|':>8} {'time':>6}")
        for mname, fn in METHODS.items():
            try:
                rows, t0 = [], time.time()
                for _, y, truth in clips:
                    times, est = fn(degrade(y, kind, np.random.default_rng(1)))
                    rows.append(score(np.asarray(times), np.asarray(est), truth))
                dt = time.time() - t0
                avg = {k: np.mean([r[k] for r in rows]) for k in rows[0]}
                print(f"{mname:14} {avg['RPA']:6.1%} {avg['RCA']:6.1%} {avg['OCT']:6.1%} {avg['VR']:6.1%} {avg['VFA']:6.1%} {avg['OA']:6.1%} {avg['cents']:8.1f} {dt:5.1f}s")
            except ImportError as e:
                print(f"{mname:14} skipped ({e})")


if __name__ == "__main__":
    main()
