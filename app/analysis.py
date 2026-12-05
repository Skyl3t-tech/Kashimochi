"""A song's tempo, beat grid and key, for the Studio's grid.

Tempo: how strongly the music's onsets (sudden rises in loudness, band by band) repeat at each possible beat length,
weighted gently towards common tempos; then where the beats fall (the phase that lands on the most onsets).
Key: the notes of the sung melody, counted by how long each is held, compared with the major and minor key profiles
of Krumhansl & Kessler (1982); the closest one wins."""
import numpy as np

SR = 11025
HOP = 256            # ~23 ms
NFFT = 1024
NAMES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def onsets(x, low=False):
    """Onset strength per HOP of x (mono, SR); low: only the low bands (kick and bass: where the beats are)."""
    x = np.asarray(x, np.float32)
    if len(x) < NFFT * 4:
        return np.zeros(0, np.float32)
    n = 1 + (len(x) - NFFT) // HOP
    win = np.hanning(NFFT).astype(np.float32)
    env = np.zeros(n, np.float32)
    prev = None
    for a in range(0, n, 2048):  # in blocks, to keep memory small
        idx = np.arange(a, min(n, a + 2048))
        frames = np.lib.stride_tricks.sliding_window_view(x, NFFT)[::HOP][idx] * win
        mag = np.log1p(30 * np.abs(np.fft.rfft(frames, axis=1)))
        bands = mag[:, 1:191].reshape(len(idx), 19, 10).mean(2)  # 19 bands up to ~2 kHz
        if low:
            bands = mag[:, 1:13].reshape(len(idx), 3, 4).mean(2)  # up to ~140 Hz
        d = np.diff(np.vstack([bands[:1] if prev is None else prev[None], bands]), axis=0)
        env[idx] = np.maximum(d, 0).sum(1)
        prev = bands[-1]
    env -= np.convolve(env, np.ones(16) / 16, "same")  # keep the peaks above the local level
    return np.maximum(env, 0)


def tempo(x):
    """(bpm, time of the first beat in seconds), or (None, None) when there's no clear beat."""
    env = onsets(x)
    if len(env) < 400:
        return None, None
    fps = SR / HOP
    env = (env - env.mean()) / (env.std() + 1e-9)
    ac = np.correlate(env, env, "full")[len(env) - 1:]
    lags = np.arange(len(ac))
    bpms = 60 * fps / np.maximum(lags, 1)
    ok = (bpms >= 60) & (bpms <= 190)
    weight = np.exp(-0.5 * (np.log2(np.maximum(bpms, 1) / 115) / 0.9) ** 2)  # common tempos a little more likely
    score = np.where(ok, ac * weight, -np.inf)
    lag = int(np.argmax(score))
    if not np.isfinite(score[lag]) or ac[lag] <= 0:
        return None, None
    # refine between frames (parabola through the peak)
    if 1 <= lag < len(ac) - 1:
        a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
        den = a - 2 * b + c
        lagf = lag + (0.5 * (a - c) / den if den else 0)
    else:
        lagf = float(lag)
    bpm = 60 * fps / lagf
    period = lagf
    lowenv = onsets(x, low=True)
    if lowenv.std() > 1e-6:
        env = 0.7 * (lowenv - lowenv.mean()) / (lowenv.std() + 1e-9) + 0.3 * env
    phases = np.arange(int(period))
    hits = [env[(p + np.arange(int((len(env) - 1 - p) / period)) * period).astype(int)].sum() for p in phases]
    first = phases[int(np.argmax(hits))] / fps + NFFT / 2 / SR * 0.5  # frames are dated by their start: a bit later
    return round(float(bpm), 2), round(float(first), 3)


def key(frames):
    """The key of a melody given as MIDI x10 per frame (0 = none): ("A minor", 9, "minor") or (None, None, None)."""
    m = np.asarray([f / 10 for f in frames if f], np.float64)
    if len(m) < 100:
        return None, None, None
    hist = np.bincount(np.round(m).astype(int) % 12, minlength=12).astype(np.float64)
    best = None
    for tonic in range(12):
        for mode, prof in (("major", MAJOR), ("minor", MINOR)):
            r = np.corrcoef(hist, np.roll(prof, tonic))[0, 1]
            if best is None or r > best[0]:
                best = (r, tonic, mode)
    _, tonic, mode = best
    return f"{NAMES[tonic]} {mode}", tonic, mode


def notes(frames, hop, min_len=0.09):
    """The melody as notes: [[start, end, midi], …] from MIDI x10 frames: frames that stay within half a semitone
    make one note; very short ones (slides, consonants) are left out."""
    out, cur = [], None
    for i, f in enumerate(frames):
        v = f / 10 if f else 0
        if v and cur and abs(v - cur[2] / cur[3]) <= 0.5:
            cur[1] = i + 1
            cur[2] += v
            cur[3] += 1
            continue
        if cur and (cur[1] - cur[0]) * hop >= min_len:
            out.append([round(cur[0] * hop, 2), round(cur[1] * hop, 2), round(cur[2] / cur[3], 1)])
        cur = [i, i + 1, v, 1] if v else None
    if cur and (cur[1] - cur[0]) * hop >= min_len:
        out.append([round(cur[0] * hop, 2), round(cur[1] * hop, 2), round(cur[2] / cur[3], 1)])
    return out
