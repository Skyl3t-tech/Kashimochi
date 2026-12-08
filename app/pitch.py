"""The melody of a song's voice (the separated singer) or of a take, as a pitch every 20 ms: for the melody, notes,
scoring and pitch correction.

SwiftF0 (Lars Nieradzik, 2025; MIT, models/swiftf0.onnx, 135 KB, on the onnxruntime the app already has): a small
network that reads a spectrogram and gives a pitch and a confidence every 16 ms. Measured with build/pitch_eval
(synthetic sung phrases with an exact pitch): 98 % of the sung frames right within 50 cents (YIN: 95 %), 97 % with
music leaking in as after separating the voice (YIN: 60 %), 85 % with a room's reverb (YIN: 76 %).

YIN, kept for when the model can't run (de Cheveigné & Kawahara, 2002): for each frame, how much the sound differs from itself shifted by each
possible period; the first period where it nearly repeats is the pitch. Frames that don't repeat well, or are
too quiet, have no pitch (breaths, consonants, silence)."""
import threading
from pathlib import Path

import numpy as np

SR = 16000
HOP = 320            # 20 ms
WIN = 1024           # 64 ms: room for two periods of the lowest note
FMIN, FMAX = 70.0, 1000.0


VERSION = 2  # of the analysis: cached pitch files made by an older one are made again
MODEL = Path(__file__).resolve().parent / "models" / "swiftf0.onnx"
S_HOP = 256          # the model's frame: 16 ms at SR, frame j centred on sample j * S_HOP
S_LEFT, S_AHEAD, S_WINDOW = 11, 10, 1875  # frames of context it needs on each side; frames per run (30 s)
CONF = 0.5           # the model's confidence for a frame to count as sung
_session = None
_lock = threading.Lock()


def _model():
    global _session
    with _lock:
        if _session is None:
            import onnxruntime as ort
            o = ort.SessionOptions()
            o.add_session_config_entry("session.intra_op.allow_spinning", "0")
            _session = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])
        return _session


def _swift(x):
    """(MIDI per model frame, 0 = no pitch). Long audio in runs of 30 s, each with the context it needs."""
    sess = _model()
    n = max(1, len(x) // S_HOP)
    out = np.zeros(n, np.float32)
    for start in range(0, n, S_WINDOW):
        end = min(start + S_WINDOW, n)
        left = max(0, start - S_LEFT)
        w = x[left * S_HOP:(end + S_AHEAD) * S_HOP] if end < n else x[left * S_HOP:]
        hz, conf = sess.run(["pitch", "confidence"], {"audio": np.ascontiguousarray(w[None, :], np.float32),
                                                      "fmin": np.asarray(FMIN, np.float32), "fmax": np.asarray(FMAX, np.float32)})
        hz, conf = hz[0][start - left:end - left], conf[0][start - left:end - left].copy()
        k = len(conf)
        seg = x[start * S_HOP:(start + k) * S_HOP]
        if len(seg) == k * S_HOP:  # digital silence: the model wasn't trained on it (and may answer anything)
            conf[np.abs(seg.reshape(k, S_HOP)).max(1) < 1e-3] = 0
        out[start:start + k] = np.where((conf >= CONF) & (hz > 0), 69 + 12 * np.log2(np.maximum(hz, 1e-3) / 440.0), 0)
    return out


def track(x):
    """MIDI note numbers (float, 0 = no pitch), one per HOP of x (mono, SR); frame i is centred on i * HOP + WIN / 2."""
    x = np.asarray(x, np.float32)
    if len(x) < WIN:
        return np.zeros(0, np.float32)
    try:
        s = _swift(x)
    except Exception as e:  # no model or no onnxruntime: the older way
        print("pitch: SwiftF0 unavailable, YIN instead:", e)
        return track_yin(x)
    n = 1 + (len(x) - WIN) // HOP
    pos = (np.arange(n) * HOP + WIN / 2) / S_HOP  # each of our frames, in model frames
    j0 = np.clip(np.floor(pos).astype(int), 0, len(s) - 1)
    j1 = np.clip(j0 + 1, 0, len(s) - 1)
    f = (pos - np.floor(pos)).astype(np.float32)
    a, b = s[j0], s[j1]
    near = np.where(f < 0.5, a, b)
    out = np.where((a > 0) & (b > 0), a + (b - a) * f, near).astype(np.float32)
    # a lone voiced frame between unvoiced ones is noise
    lone = (out > 0) & (np.r_[0, out[:-1]] == 0) & (np.r_[out[1:], 0] == 0)
    out[lone] = 0
    return out


def track_yin(x):
    """track(), the older way (YIN): MIDI per HOP of x."""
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
