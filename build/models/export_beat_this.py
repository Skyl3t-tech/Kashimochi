"""Makes the beat model the app downloads (report C item 5): Beat This! (Foscarin, Schlüter, Widmer; CPJKU, code and
weights MIT), its small checkpoint, exported to ONNX with the log-mel spectrogram inside the graph, so the app only
gives it mono audio at 22050 Hz and gets the beat and downbeat scores (logits), 50 a second.

The spectrogram is written with plain convolutions (a real STFT) instead of torch.stft, which ONNX can't take with
complex numbers. This script checks it against Beat This!'s own LogMelSpect, then the ONNX file against PyTorch on a
made-up minute of music, then the app's own reading (app/beats.py: chunks, peaks, downbeats) against Beat This!'s
own inference. Run by CI (.github/workflows/beat-model.yml).

usage: python build/models/export_beat_this.py OUT_DIR [checkpoint, default small0]"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import torch
import torchaudio

from beat_this.inference import load_model
from beat_this.preprocessing import LogMelSpect

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

SR, N_FFT, HOP, F_MIN, F_MAX, N_MELS = 22050, 1024, 441, 30, 11000, 128
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
ckpt = sys.argv[2] if len(sys.argv) > 2 else "small0"
NAME = "beat_this_small.onnx" if ckpt.startswith("small") else f"beat_this_{ckpt}.onnx"


class ConvLogMel(torch.nn.Module):
    """LogMelSpect (sample rate 22050, n_fft 1024, hop 441, 30–11000 Hz, 128 slaney mels, magnitude, normalized by
    the frame length, log1p(1000·x)) with conv1d for the STFT."""
    def __init__(self):
        super().__init__()
        n = torch.arange(N_FFT, dtype=torch.float64)
        k = torch.arange(N_FFT // 2 + 1, dtype=torch.float64)[:, None]
        win = torch.hann_window(N_FFT, periodic=True, dtype=torch.float64)
        ang = 2 * torch.pi * k * n / N_FFT
        self.register_buffer("re", (win * torch.cos(ang)).float()[:, None, :])
        self.register_buffer("im", (-win * torch.sin(ang)).float()[:, None, :])
        fb = torchaudio.functional.melscale_fbanks(N_FFT // 2 + 1, F_MIN, F_MAX, N_MELS, SR, norm=None, mel_scale="slaney")
        self.register_buffer("fb", fb.float())  # (freqs, mels)

    def forward(self, audio):  # (1, samples) -> (1, frames, 128)
        x = torch.nn.functional.pad(audio[:, None, :], (N_FFT // 2, N_FFT // 2), mode="reflect")
        re = torch.nn.functional.conv1d(x, self.re, stride=HOP)
        im = torch.nn.functional.conv1d(x, self.im, stride=HOP)
        mag = torch.sqrt(re * re + im * im + 1e-12) / (N_FFT ** 0.5)  # (1, freqs, frames)
        mel = torch.matmul(mag.transpose(1, 2), self.fb)  # (1, frames, mels)
        return torch.log1p(1000 * mel)


class Wrapped(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.spect = ConvLogMel()
        self.model = model

    def forward(self, audio):
        y = self.model(self.spect(audio))
        return y["beat"], y["downbeat"]


torch.manual_seed(0)
model = load_model(ckpt, device="cpu").eval()
spect = ConvLogMel().eval()

# 1. the spectrogram matches Beat This!'s own
t = torch.arange(SR * 20) / SR
music = (0.3 * torch.sin(2 * torch.pi * 220 * t) * (torch.sin(2 * torch.pi * 2 * t) > 0)
         + 0.05 * torch.randn_like(t) + 0.5 * ((t * 2) % 1 < 0.01).float())  # a tone, noise, clicks at 120 BPM
ref = LogMelSpect(device="cpu")(music)  # (frames, 128)
mine = spect(music[None])[0]
n = min(len(ref), len(mine))
d = float((ref[:n] - mine[:n]).abs().max())
print(f"spectrogram frames {len(ref)} vs {len(mine)}, largest difference {d:.5f}")
assert abs(len(ref) - len(mine)) <= 1 and d < 1e-2, "the spectrogram differs from Beat This!'s"

# 2. ONNX export, checked against PyTorch
w = Wrapped(model).eval()
path = out / NAME
torch.onnx.export(w, music[None, :SR * 8], str(path), input_names=["audio"], output_names=["beat", "downbeat"],
                  dynamic_axes={"audio": {1: "samples"}, "beat": {1: "frames"}, "downbeat": {1: "frames"}},
                  opset_version=17, dynamo=False)
import onnxruntime as ort  # noqa: E402
sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
clip = music[None, :SR * 30]
with torch.no_grad():
    tb, td = w(clip)
ob, od = sess.run(None, {"audio": clip.numpy()})
d = max(float(np.abs(ob - tb.numpy()).max()), float(np.abs(od - td.numpy()).max()))
print(f"ONNX vs PyTorch: largest difference {d:.5f} over {ob.shape[1]} frames")
assert d < 1e-2, "the ONNX model differs from PyTorch"

# 3. the app's reading (chunks of 1500 frames, peaks, downbeats on beats) against Beat This!'s own inference
import beats  # noqa: E402
from beat_this.inference import Audio2Beats  # noqa: E402


class Sess:
    def run(self, feeds, outputs=None):
        return sess.run(["beat", "downbeat"], feeds)


long = torch.cat([music] * 4)  # 80 s: more than one chunk
app_b, app_d = beats.beats_of(long.numpy(), Sess())
ref_b, ref_d = Audio2Beats(checkpoint_path=ckpt, device="cpu", dbn=False)(long.numpy(), SR)
print(f"beats: app {len(app_b)}, Beat This! {len(ref_b)}; downbeats: app {len(app_d)}, Beat This! {len(ref_d)}")
near = np.mean([np.min(np.abs(np.asarray(ref_b) - b)) <= 0.07 for b in app_b]) if len(app_b) and len(ref_b) else 0
print(f"app beats within 70 ms of Beat This!'s: {near:.1%}")
assert abs(len(app_b) - len(ref_b)) <= max(2, len(ref_b) // 50) and near > 0.95, "the app's reading differs"

data = path.read_bytes()
(out / "SHA256SUMS").write_text(f"{hashlib.sha256(data).hexdigest()}  {NAME}\n", encoding="utf-8")
print(f"{NAME}: {len(data):,} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}")
