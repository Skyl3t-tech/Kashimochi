"""The melody of a song's voice (the separated singer), as a pitch every 20 ms, for scoring how you sing it.

YIN (de Cheveigné & Kawahara, 2002): for each frame, how much the sound differs from itself shifted by each
possible period; the first period where it nearly repeats is the pitch. Frames that don't repeat well, or are
too quiet, have no pitch (breaths, consonants, silence)."""
import numpy as np

SR = 16000
HOP = 320            # 20 ms
WIN = 1024           # 64 ms: room for two periods of the lowest note
FMIN, FMAX = 70.0, 1000.0


def track(x):
    """MIDI note numbers (float, 0 = no pitch), one per HOP of x (mono, SR)."""
    x = np.asarray(x, np.float32)
    if len(x) < WIN:
        return np.zeros(0, np.float32)
    n = 1 + (len(x) - WIN) // HOP
    frames = np.lib.stride_tricks.sliding_window_view(x, WIN)[::HOP][:n].astype(np.float64)
    frames = frames - frames.mean(1, keepdims=True)
    rms = np.sqrt((frames ** 2).mean(1))
    gate = max(1e-4, np.percentile(rms[rms > 0], 60) * 0.15) if (rms > 0).any() else 1.0
    tmin, tmax = int(SR / FMAX), int(SR / FMIN)
    out = np.zeros(n, np.float32)
    nfft = 2 * WIN
    for a in range(0, n, 512):  # in blocks, to keep memory small
        f = frames[a:a + 512]
        spec = np.fft.rfft(f, nfft)
        acf = np.fft.irfft(spec * np.conj(spec), nfft)[:, :tmax + 2]
        sq = np.cumsum(np.concatenate([np.zeros((len(f), 1)), f ** 2], 1), 1)
        W = WIN - tmax - 1
        e0 = sq[:, W]
        taus = np.arange(tmax + 2)
        etau = sq[:, taus + W] - sq[:, taus]
        d = e0[:, None] + etau - 2 * acf
        d[:, 0] = 0
        cm = np.cumsum(d[:, 1:], 1)
        dn = np.ones_like(d)
        dn[:, 1:] = d[:, 1:] * np.arange(1, d.shape[1]) / np.maximum(cm, 1e-12)
        for i in range(len(f)):
            if rms[a + i] < gate:
                continue
            row = dn[i]
            cand = np.where(row[tmin:tmax] < 0.15)[0]
            if len(cand):
                t = cand[0] + tmin
                while t + 1 < tmax and row[t + 1] < row[t]:
                    t += 1
            else:
                t = int(np.argmin(row[tmin:tmax])) + tmin
                if row[t] > 0.3:
                    continue
            # parabolic interpolation around the dip
            if 1 <= t < len(row) - 1:
                y0, y1, y2 = row[t - 1], row[t], row[t + 1]
                den = y0 - 2 * y1 + y2
                t = t + (0.5 * (y0 - y2) / den if den else 0)
            if t > 0:
                out[a + i] = 69 + 12 * np.log2(SR / t / 440.0)
    # tidy: a median of 5 frames, and lone frames dropped
    m = out.copy()
    for i in range(2, n - 2):
        w = out[i - 2:i + 3]
        v = w[w > 0]
        m[i] = np.median(v) if len(v) >= 3 else 0
    return m
