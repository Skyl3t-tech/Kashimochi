"""The melody of a song's voice (the separated singer), as a pitch every 20 ms, for scoring how you sing it, and the
note you're singing into the microphone right now (the live pitch line in karaoke).

SwiftF0 first (report C item 4): a 135 KB ONNX model by Lars Nieradzik (MIT, app/data/swiftf0), run through the
platform's ONNX runtime (plat ML.onnx: onnxruntime on computers, the Android bridge on phones). It gives a pitch and a
confidence every 16 ms; a frame is sung when the confidence is at least 0.5. Its windowing (whole songs in pieces of
1875 frames with 11 frames before and 10 after, quiet frames unvoiced) follows the swift-f0 package's own detect()
(swift_f0/core.py, MIT, Copyright (c) 2025-2026 Lars Nieradzik).

YIN (de Cheveigné & Kawahara, 2002) when the model can't be loaded: for each frame, how much the sound differs from
itself shifted by each possible period; the first period where it nearly repeats is the pitch. Frames that don't
repeat well, or are too quiet, have no pitch (breaths, consonants, silence)."""
import threading
from pathlib import Path

import numpy as np

SR = 16000
HOP = 320            # 20 ms
WIN = 1024           # 64 ms: room for two periods of the lowest note
FMIN, FMAX = 70.0, 1000.0


def yin_track(x):
    """MIDI note numbers (float, 0 = no pitch), one per HOP of x (mono, SR), by YIN."""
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


# ------------------------------------------------------------------------------------------------ SwiftF0
MODEL = Path(__file__).resolve().parent / "data" / "swiftf0" / "model.onnx"
S_HOP = 256                  # SwiftF0's frame: 16 ms at 16 kHz
S_FMIN, S_FMAX = 46.875, 2093.75
S_WINDOW, S_LEFT, S_AHEAD = 1875, 11, 10
SILENCE_PEAK = 1e-3
_model = {"sess": None, "tried": False}
_lock = threading.Lock()


def _swift():
    """The SwiftF0 session, or None (no model file, no ONNX runtime): then YIN is used."""
    with _lock:
        if not _model["tried"]:
            _model["tried"] = True
            try:
                from plat import P as platform
                _model["sess"] = platform.ml.onnx(str(MODEL), threads=1, optimize=True) if MODEL.is_file() else None
            except Exception as e:  # (no onnxruntime here, or an Android bridge that can't take it)
                print("pitch: SwiftF0 not available, using YIN:", e)
                _model["sess"] = None
        return _model["sess"]


def engine():
    """"swiftf0" or "yin": which one track() and live() use here (saved with cached melodies)."""
    return "swiftf0" if _swift() is not None else "yin"


def _swift_run(x, fmin=S_FMIN, fmax=S_FMAX):
    sess = _swift()
    pitch, conf = sess.run({"audio": np.asarray(x, np.float32)[None, :], "fmin": np.asarray(fmin, np.float32),
                            "fmax": np.asarray(fmax, np.float32)}, ["pitch", "confidence"])
    pitch, conf = np.asarray(pitch[0], np.float64), np.array(conf[0], np.float64)
    n = len(conf)
    if len(x) >= S_HOP and n:
        hops = np.asarray(x[:n * S_HOP], np.float32).reshape(n, S_HOP)
        conf[np.abs(hops).max(axis=1) < SILENCE_PEAK] = 0.0  # digital silence: never a note
    return pitch, conf


def swift_frames(x):
    """(pitch in Hz, confidence) every 16 ms of x (mono, 16 kHz), in pieces for long songs."""
    x = np.asarray(x, np.float32)
    n = max(1, len(x) // S_HOP)
    ps, cs = [], []
    for start in range(0, n, S_WINDOW):
        end = min(start + S_WINDOW, n)
        left = max(0, start - S_LEFT)
        w = x[left * S_HOP:(end + S_AHEAD) * S_HOP] if end < n else x[left * S_HOP:]
        p, c = _swift_run(w)
        ps.append(p[start - left:end - left])
        cs.append(c[start - left:end - left])
    return np.concatenate(ps), np.concatenate(cs)


def _midi(hz):
    return 69 + 12 * np.log2(np.maximum(hz, 1e-6) / 440.0)


def track(x):
    """MIDI note numbers (float, 0 = no pitch), one per HOP (20 ms) of x (mono, SR): SwiftF0, else YIN."""
    if _swift() is None or len(x) < WIN:
        return yin_track(x)
    try:
        hz, conf = swift_frames(x)
    except Exception as e:  # a runtime that loaded the model but can't run it (Android's bridge, untested): YIN
        print("pitch: SwiftF0 failed, using YIN:", e)
        _model["sess"] = None
        return yin_track(x)
    n = 1 + (len(x) - WIN) // HOP
    # frame i of the 20 ms grid: SwiftF0's frame nearest to its middle (the YIN frame's middle, i*HOP + WIN/2)
    j = np.clip(np.round((np.arange(n) * HOP + WIN / 2) / S_HOP).astype(int), 0, len(hz) - 1)
    out = np.where((conf[j] >= 0.5) & (hz[j] >= FMIN) & (hz[j] <= FMAX), _midi(hz[j]), 0.0).astype(np.float32)
    # lone voiced frames dropped (a click, a breath)
    lone = (out > 0) & (np.r_[0, out[:-1]] == 0) & (np.r_[out[1:], 0] == 0)
    out[lone] = 0
    return out


def live(x, sr):
    """The note being sung at the end of x (the microphone's last moment, mono at sr) as a MIDI number, or 0: SwiftF0
    on the last 4096 samples at 16 kHz (about 3 ms of work), else None (the caller uses its own YIN)."""
    if _swift() is None:
        return None
    x = np.asarray(x, np.float32)
    ds = max(1, int(round(sr / SR)))
    if ds > 1:
        m = len(x) // ds
        x = x[:m * ds].reshape(m, ds).mean(1)
    x = x[-4096:]
    if len(x) < 2048 or np.sqrt(np.mean(x * x)) < 0.008:
        return 0.0
    try:
        hz, conf = _swift_run(x - x.mean(), FMIN, FMAX)
    except Exception:
        _model["sess"] = None
        return None
    tail = [h for h, c in zip(hz[-4:-1], conf[-4:-1]) if c >= 0.5]  # the last frames that are final
    return float(_midi(np.median(tail))) if tail else 0.0
