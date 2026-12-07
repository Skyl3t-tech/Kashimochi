"""The guide vocal sung again by a guide voice (one male, one female), in any key: Seed-VC's singing voice conversion
(GPL-3.0) run with onnxruntime and numpy only.

The singer's voice gives what is sung (Whisper-small encoder features: words and phrasing) and how (the pitch line,
from RMVPE, moved to the key asked for); a diffusion transformer draws the guide voice's mel spectrogram from them,
in the guide voice's timbre (its prompt and style, computed once when the models were exported), and BigVGAN turns it
into sound. The models are exported to ONNX by .github/workflows/guidevoice-export.yml (build/guidevoice/export.py),
which also checks this file against the original PyTorch code."""
import json
from pathlib import Path

import numpy as np

SR, HOP, SR16 = 44100, 512, 16000
WINDOW = SR // HOP * 30          # frames the transformer sees at once (prompt included), as Seed-VC does
OVERLAP = 16                     # frames shared by two pieces, crossfaded
FILES = ("gv-whisper.onnx", "gv-rmvpe.onnx", "gv-regulator.onnx", "gv-dit.onnx", "gv-bigvgan.onnx", "gv-voices.npz")


# ---------------------------------------------------------------- filters (librosa's, without librosa)
def _hz_to_mel(f, htk):
    f = np.asarray(f, np.float64)
    if htk:
        return 2595.0 * np.log10(1.0 + f / 700.0)
    m = f / (200.0 / 3)
    return np.where(f >= 1000.0, 15.0 + np.log(np.maximum(f, 1e-9) / 1000.0) / (np.log(6.4) / 27.0), m)


def _mel_to_hz(m, htk):
    m = np.asarray(m, np.float64)
    if htk:
        return 700.0 * (10.0 ** (m / 2595.0) - 1.0)
    return np.where(m >= 15.0, 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0)), m * (200.0 / 3))


def mel_filters(sr, n_fft, n_mels, fmin, fmax, htk=False):
    """librosa.filters.mel(sr, n_fft, n_mels, fmin, fmax, htk, norm="slaney")."""
    freqs = np.linspace(0, sr / 2, n_fft // 2 + 1)
    pts = _mel_to_hz(np.linspace(_hz_to_mel(fmin, htk), _hz_to_mel(fmax, htk), n_mels + 2), htk)
    fd = np.diff(pts)
    ramps = pts[:, None] - freqs[None, :]
    w = np.maximum(0, np.minimum(-ramps[:-2] / fd[:-1, None], ramps[2:] / fd[1:, None]))
    return (w * (2.0 / (pts[2:] - pts[:-2]))[:, None]).astype(np.float32)


def _stft_mag(y, n_fft, hop, win, center, power=1):
    if center:
        y = np.pad(y, (n_fft // 2, n_fft // 2), mode="reflect")
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(win) / win)).astype(np.float32)
    if win < n_fft:
        lpad = (n_fft - win) // 2
        window = np.pad(window, (lpad, n_fft - win - lpad))
    n = 1 + (len(y) - n_fft) // hop
    frames = np.lib.stride_tricks.sliding_window_view(y, n_fft)[::hop][:n]
    out = np.empty((n_fft // 2 + 1, n), np.float32)
    for a in range(0, n, 4096):
        spec = np.fft.rfft(frames[a:a + 4096] * window, n_fft)
        out[:, a:a + 4096] = (np.abs(spec) ** power).T
    return out


def fill_gaps(f0, longest=8):
    """Pitch dropouts of up to `longest` frames (80 ms) inside a sung phrase bridged (in log pitch): left as they
    are, the guide voice stops for an instant there, like a tiny cut."""
    f0 = np.array(f0, np.float64)
    v = f0 > 1
    i, n = 0, len(f0)
    while i < n:
        if v[i]:
            i += 1
            continue
        j = i
        while j < n and not v[j]:
            j += 1
        if i > 0 and j < n and j - i <= longest:
            f0[i:j] = np.exp(np.linspace(np.log(f0[i - 1]), np.log(f0[j]), j - i + 2)[1:-1])
        i = j
    return f0


# ---------------------------------------------------------------- the guide voice
class GuideVoice:
    def __init__(self, folder, ort, providers=None, nsf=None):
        """nsf: a vocoder.Vocoder (OpenVPI's singing vocoder) to make the sound instead of BigVGAN: much faster on
        the processor, through a fixed mapping between the two mel scales (gv-voices.npz "mel_map")."""
        folder = Path(folder)
        so = ort.SessionOptions()
        so.log_severity_level = 3
        prov = providers or ["CPUExecutionProvider"]
        parts = ("whisper", "rmvpe", "regulator", "dit") + (() if nsf else ("bigvgan",))
        self.s = {k: ort.InferenceSession(str(folder / f"gv-{k}.onnx"), so, providers=prov) for k in parts}
        self.nsf = nsf
        v = np.load(folder / "gv-voices.npz")
        self.mel_map = v["mel_map"] if "mel_map" in v.files else None
        self.voices = {k: {"mel": v[f"{k}_mel"], "cond": v[f"{k}_cond"], "style": v[f"{k}_style"],
                           "f0": float(v[f"{k}_f0"])} for k in ("male", "female")}
        self.wmel = mel_filters(SR16, 400, 80, 0, 8000)
        self.rmel = mel_filters(SR16, 1024, 128, 30, 8000, htk=True)
        self.cents = np.pad(20 * np.arange(360) + 1997.3794084376191, (4, 4))

    # what is sung: Whisper-small encoder features, 50 per second, 30 s at a time with 5 s of overlap (as Seed-VC)
    def _whisper(self, y16):
        y = np.zeros(480000, np.float32)
        y[:min(len(y16), 480000)] = y16[:480000]
        p = _stft_mag(y, 400, 160, 400, True, power=2)[:, :-1]
        logm = np.log10(np.maximum(self.wmel @ p, 1e-10))
        logm = (np.maximum(logm, logm.max() - 8.0) + 4.0) / 4.0
        out = self.s["whisper"].run(None, {"input_features": logm[None].astype(np.float32)})[0][0]
        return out[:len(y16) // 320 + 1]

    def semantic(self, y16):
        if len(y16) <= SR16 * 30:
            return self._whisper(y16)
        parts, buf, pos = [], None, 0
        while pos < len(y16):
            chunk = y16[pos:pos + SR16 * 30] if buf is None else np.concatenate([buf, y16[pos:pos + SR16 * 25]])
            s = self._whisper(chunk)
            parts.append(s if pos == 0 else s[50 * 5:])
            buf = chunk[-SR16 * 5:]
            pos += SR16 * 30 if pos == 0 else len(chunk) - SR16 * 5
        return np.concatenate(parts)

    # how it's sung: RMVPE's pitch line, 100 per second (0 where nothing is sung)
    def f0(self, y16):
        m = np.log(np.maximum(self.rmel @ _stft_mag(y16, 1024, 160, 1024, True), 1e-5))
        n = m.shape[1]
        m = np.pad(m, ((0, 0), (0, 32 * ((n - 1) // 32 + 1) - n)))
        sal = self.s["rmvpe"].run(None, {"mel": m[None].astype(np.float32)})[0][0][:n]
        center = np.argmax(sal, axis=1) + 4
        sal = np.pad(sal, ((0, 0), (4, 4)))
        idx = center[:, None] + np.arange(-4, 5)[None]
        w = np.take_along_axis(sal, idx, 1)
        cents = (w * self.cents[idx]).sum(1) / np.maximum(w.sum(1), 1e-9)
        cents[sal.max(1) <= 0.03] = 0
        f0 = 10 * 2 ** (cents / 1200)
        f0[f0 == 10] = 0
        return fill_gaps(f0).astype(np.float32)

    def pick_voice(self, f0):
        sung = f0[f0 > 1]
        return "male" if not len(sung) or np.median(sung) < 200 else "female"

    def convert(self, y44, y16, semi=0, voice=None, steps=10, cfg=0.7, seed=0, progress=None):
        """The voice y44 (mono, 44.1 kHz; y16 the same at 16 kHz) sung by the guide voice, semi semitones higher or
        lower, with the same timing."""
        S = self.semantic(y16)
        f0 = self.f0(y16)
        voice = voice or self.pick_voice(f0)
        g = self.voices[voice]
        f0 = np.where(f0 > 1, f0 * 2 ** (semi / 12), f0).astype(np.float32)
        n = 1 + (len(y44) - HOP) // HOP                              # the mel frames of the song (as Seed-VC)
        cond = self.s["regulator"].run(None, {"S": S[None].astype(np.float32), "ylens": np.array([n], np.int64),
                                              "f0": f0[None]})[0]
        f0v = self._f0_frames(f0, n) if self.nsf else None
        rng = np.random.default_rng(seed)
        win = WINDOW - g["mel"].shape[1]
        out, prev, done = [], None, 0
        lap = OVERLAP * HOP
        fade_out = np.cos(np.linspace(0, np.pi / 2, lap)) ** 2
        fade_in = np.cos(np.linspace(np.pi / 2, 0, lap)) ** 2
        while done < cond.shape[1]:
            piece = cond[:, done:done + win]
            last = done + win >= cond.shape[1]
            mel = self._draw(np.concatenate([g["cond"], piece], 1), g, steps, cfg, rng)
            wav = self._sound(mel, None if f0v is None else f0v[done:done + mel.shape[2]])
            if prev is not None:
                k = min(lap, len(wav))
                wav[:k] = wav[:k] * fade_in[:k] + prev[:k] * fade_out[:k]
            if last:
                out.append(wav)
                break
            out.append(wav[:-lap])
            prev = wav[-lap:]
            done += mel.shape[2] - OVERLAP
            if progress:
                progress(min(1.0, done / cond.shape[1]))
        y = np.concatenate(out) if out else np.zeros(0, np.float32)
        return y[:len(y44)] if len(y) >= len(y44) else np.pad(y, (0, len(y44) - len(y)))

    @staticmethod
    def _f0_frames(f0, n):
        """The pitch line (100 per second) at the mel frames, carried across the gaps in log pitch: the singing
        vocoder always needs a pitch to follow."""
        t = np.arange(len(f0)) * 0.01
        on = f0 > 1
        if not on.any():
            return np.zeros(n, np.float32)
        lh = np.interp(np.arange(n) * HOP / SR, t[on], np.log(f0[on]))
        return np.exp(lh).astype(np.float32)

    def _sound(self, mel, f0):
        if self.nsf is None:
            return self.s["bigvgan"].run(None, {"mel": mel})[0].reshape(-1)
        m = np.log(np.maximum(self.mel_map @ np.exp(mel[0]), 1e-5)).T  # Seed-VC's mel scale -> the vocoder's
        k = min(len(m), len(f0))
        return self.nsf.run(m[:k], f0[:k])

    def _draw(self, mu, g, steps, cfg, rng):
        """Euler steps of the flow from noise to the mel spectrogram, with classifier-free guidance (Seed-VC's
        solve_euler); the prompt (the guide voice's own mel) fills the start and is cut off at the end."""
        P, T = g["mel"].shape[1], mu.shape[1]
        x = rng.standard_normal((1, 128, T)).astype(np.float32)
        prompt_x = np.zeros_like(x)
        prompt_x[..., :P] = g["mel"]
        x[..., :P] = 0
        style = g["style"][None].astype(np.float32)
        ts = np.linspace(0, 1, steps + 1, dtype=np.float32)
        lens = np.array([T, T], np.int64)
        z = np.zeros_like
        for i in range(steps):
            t, dt = ts[i], ts[i + 1] - ts[i]
            d = self.s["dit"].run(None, {
                "x": np.concatenate([x, x]), "prompt_x": np.concatenate([prompt_x, z(prompt_x)]), "x_lens": lens,
                "t": np.array([t, t], np.float32), "style": np.concatenate([style, z(style)]),
                "mu": np.concatenate([mu, z(mu)]).astype(np.float32)})[0]
            x = x + dt * ((1.0 + cfg) * d[:1] - cfg * d[1:])
            x[..., :P] = 0
        return x[..., P:].astype(np.float32)


def manifest(folder):
    f = Path(folder) / "gv-manifest.json"
    return json.loads(f.read_text()) if f.exists() else {}
