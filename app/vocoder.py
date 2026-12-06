"""The singer's voice sung again in another key, sounding like the same singer (not sped-up or slowed-down tape).

The voice's spectrum (a mel spectrogram, which holds the singer's timbre and the words) is kept as it is and only
the pitch line is moved; a neural vocoder made for singing (OpenVPI's PC-NSF-HiFiGAN, CC BY-NC-SA 4.0) turns
the two back into sound. The pitch line comes from pitch.py (the same one used to score singing)."""
import numpy as np

SR, HOP, WIN, NFFT, MELS, FMIN, FMAX = 44100, 512, 2048, 2048, 128, 40.0, 16000.0
CHUNK, CTX = 1024, 48            # frames per run (about 12 s), and the frames of context on each side


def _hz_to_mel(f):
    """Slaney's mel scale (librosa's default): linear below 1 kHz, logarithmic above."""
    f = np.asarray(f, np.float64)
    m = f / (200.0 / 3)
    lo = f >= 1000.0
    return np.where(lo, 15.0 + np.log(np.maximum(f, 1e-9) / 1000.0) / (np.log(6.4) / 27.0), m)


def _mel_to_hz(m):
    m = np.asarray(m, np.float64)
    f = m * (200.0 / 3)
    lo = m >= 15.0
    return np.where(lo, 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0)), f)


def mel_basis():
    """The mel filters (librosa.filters.mel with norm="slaney"), MELS x (NFFT/2 + 1)."""
    freqs = np.linspace(0, SR / 2, NFFT // 2 + 1)
    pts = _mel_to_hz(np.linspace(_hz_to_mel(FMIN), _hz_to_mel(FMAX), MELS + 2))
    fd = np.diff(pts)
    ramps = pts[:, None] - freqs[None, :]
    lower = -ramps[:-2] / fd[:-1, None]
    upper = ramps[2:] / fd[1:, None]
    w = np.maximum(0, np.minimum(lower, upper))
    return (w * (2.0 / (pts[2:MELS + 2] - pts[:MELS]))[:, None]).astype(np.float32)


def mel(y):
    """Log mel spectrogram (natural log), frames x MELS, one frame per HOP, as the vocoder was trained on."""
    pad = (WIN - HOP) // 2
    y = np.pad(np.asarray(y, np.float32), (pad, WIN - HOP - pad), mode="reflect")
    n = 1 + (len(y) - NFFT) // HOP
    win = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(WIN) / WIN)).astype(np.float32)  # periodic Hann
    basis, out = mel_basis(), np.empty((n, MELS), np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(y, NFFT)[::HOP][:n]
    for a in range(0, n, 2048):
        spec = np.abs(np.fft.rfft(frames[a:a + 2048] * win, NFFT)).astype(np.float32)
        out[a:a + 2048] = np.log(np.maximum(spec @ basis.T, 1e-5))
    return out


def f0_line(y, n):
    """The sung pitch in Hz for each of the n frames, carried across the gaps (breaths, consonants) so the vocoder
    always has a pitch to follow; 0 for a voice with no pitch at all."""
    import pitch as P
    # pitch.py works at 16 kHz
    t16 = np.arange(int(len(y) * P.SR / SR)) * (SR / P.SR)
    y16 = np.interp(t16, np.arange(len(y)), y).astype(np.float32)
    notes = P.track(y16)
    if not len(notes) or not (notes > 0).any():
        return np.zeros(n, np.float32)
    hz = np.where(notes > 0, 440.0 * 2 ** ((notes - 69) / 12), 0.0)
    tp = (np.arange(len(hz)) * P.HOP + P.WIN / 2) / P.SR        # centres of pitch.py's frames
    on = hz > 0
    lh = np.interp(tp, tp[on], np.log(hz[on]))                    # in log Hz, so a glide stays a glide
    tv = np.arange(n) * HOP / SR
    return np.exp(np.interp(tv, tp, lh)).astype(np.float32)


class Vocoder:
    def __init__(self, model_path):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.log_severity_level = 3
        self.sess = ort.InferenceSession(str(model_path), so, providers=["CPUExecutionProvider"])

    def run(self, m, f0):
        """Sound (SR) for a mel spectrogram and a pitch line of the same number of frames, made in chunks with
        context on each side so the joins don't show."""
        n, parts = len(m), []
        for a in range(0, n, CHUNK):
            b = min(n, a + CHUNK)
            lo, hi = max(0, a - CTX), min(n, b + CTX)
            w = self.sess.run(None, {"mel": m[None, lo:hi].astype(np.float32), "f0": f0[None, lo:hi].astype(np.float32)})[0][0]
            parts.append(w[(a - lo) * HOP:(a - lo) * HOP + (b - a) * HOP])
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)

    def shift(self, y, semi, progress=None):
        """y (mono, SR) sung semi semitones higher or lower, same timing, same timbre."""
        y = np.asarray(y, np.float32)
        m = mel(y)
        f0 = f0_line(y, len(m))
        if not (f0 > 0).any():
            raise RuntimeError("no sung pitch found in the voice")
        out = self.run(m, f0 * 2 ** (semi / 12))[:len(y)]
        if len(out) < len(y):
            out = np.pad(out, (0, len(y) - len(out)))
        # kept within full scale
        peak = np.max(np.abs(out)) or 1.0
        return np.clip(out, -1, 1) if peak <= 1 else out / peak
