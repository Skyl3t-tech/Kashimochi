"""Guide voice (1.8): Seed-VC's singing model (GPL-3.0) exported to ONNX for the app (app/guidevoice.py), the two
guide voices (VocalSet singers, CC BY 4.0) worked out once, each part checked against the original PyTorch code,
and the whole thing timed on the processor. Writes the models, gv-voices.npz, gv-report.json and a few mp3s to OUT_DIR.

usage: python export.py VOCALSET_DIR SEEDVC_DIR OUT_DIR"""
import glob
import json
import os
import subprocess
import sys
import time
from argparse import Namespace
from pathlib import Path

import numpy as np

vs, seed, out = (Path(a).resolve() for a in sys.argv[1:4])
out.mkdir(parents=True, exist_ok=True)
work = out.parent / "gv-export-work"
work.mkdir(exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import guidevoice as gv  # noqa: E402

os.chdir(seed)
sys.path.insert(0, str(seed))
import onnxruntime as ort  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402
import inference as I  # noqa: E402
from modules.commons import sequence_mask  # noqa: E402
from modules.length_regulator import f0_to_coarse  # noqa: E402

torch.set_grad_enabled(False)
PROMPT_S = int(os.environ.get("PROMPT_S", "10"))  # seconds of each guide voice given to the model as its example
report = {"prompt_seconds": PROMPT_S, "cpu": os.cpu_count(), "checks": {}, "seconds": {}, "sizes_mb": {}}


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- the original models
model, semantic_fn, f0_fn, vocoder, campplus, to_mel, _ = I.load_models(
    Namespace(fp16=False, f0_condition=True, checkpoint=None, config=None))
rmvpe = f0_fn.__self__
from transformers import AutoFeatureExtractor, WhisperModel  # noqa: E402
whisper = WhisperModel.from_pretrained("openai/whisper-small", torch_dtype=torch.float32).encoder.eval()
fe = AutoFeatureExtractor.from_pretrained("openai/whisper-small")


def sem_torch(y16):
    f = fe([y16], return_tensors="pt", sampling_rate=16000).input_features
    return whisper(f).last_hidden_state[0, :len(y16) // 320 + 1].numpy()


def to16(y44):
    return torchaudio.functional.resample(torch.tensor(y44)[None], 44100, 16000)[0].numpy()


# ---------------------------------------------------------------- export
class Whisper(torch.nn.Module):
    def __init__(self, e):
        super().__init__()
        self.e = e

    def forward(self, input_features):
        return self.e(input_features).last_hidden_state


class Regulator(torch.nn.Module):
    """Seed-VC's length regulator with its nearest-neighbour stretching written as a gather, so the length follows
    ylens in ONNX (F.interpolate would fix it to the example's length)."""
    def __init__(self, r):
        super().__init__()
        self.r = r

    @staticmethod
    def stretch(x, n):  # (B, T, D) -> (B, n, D), as F.interpolate(mode="nearest")
        T = x.shape[1]
        idx = torch.floor(torch.arange(n, dtype=torch.float32) * (T / n.float())).long().clamp(max=T - 1)
        return x[:, idx]

    def forward(self, S, ylens, f0):
        r = self.r
        n = ylens.max()
        x = self.stretch(r.content_in_proj(S), n)
        q = f0_to_coarse(f0, r.n_f0_bins).clamp(0, r.n_f0_bins - 1).long()
        x = (x + self.stretch(r.f0_embedding(q), n)).transpose(1, 2)
        y = r.model(x).transpose(1, 2)
        return y * sequence_mask(ylens).unsqueeze(-1)


class DiT(torch.nn.Module):
    def __init__(self, e):
        super().__init__()
        self.e = e

    def forward(self, x, prompt_x, x_lens, t, style, mu):
        return self.e(x, prompt_x, x_lens, t, style, mu)


class Vocoder(torch.nn.Module):
    def __init__(self, v):
        super().__init__()
        self.v = v

    def forward(self, mel):
        return self.v(mel)


def export(mod, args, name, inputs, outputs, dyn):
    path = out / f"gv-{name}.onnx"
    t0 = time.time()
    torch.onnx.export(mod.eval(), args, str(path), input_names=inputs, output_names=outputs, dynamic_axes=dyn,
                      opset_version=17, do_constant_folding=True)
    report["sizes_mb"][path.name] = round(path.stat().st_size / 1e6, 1)
    log(f"exported {path.name}: {report['sizes_mb'][path.name]} MB in {time.time() - t0:.0f} s")
    return path


reg = Regulator(model.length_regulator)
# the gather version must do what the original does
S_ex, f0_ex = torch.randn(1, 120, 768), torch.rand(1, 240) * 300 + 100
f0_ex[0, 50:70] = 0
a = reg(S_ex, torch.LongTensor([207]), f0_ex)
b = model.length_regulator(S_ex, ylens=torch.LongTensor([207]), n_quantizers=3, f0=f0_ex)[0]
report["checks"]["regulator_rewrite_maxdiff"] = float((a - b).abs().max())
log("regulator rewrite", report["checks"]["regulator_rewrite_maxdiff"])

export(Whisper(whisper), (torch.zeros(1, 80, 3000),), "whisper", ["input_features"], ["hidden"], None)
export(rmvpe.model.float(), (torch.zeros(1, 128, 320),), "rmvpe", ["mel"], ["salience"], {"mel": {2: "T"}, "salience": {1: "T"}})
export(reg, (S_ex, torch.LongTensor([207]), f0_ex), "regulator", ["S", "ylens", "f0"], ["cond"],
       {"S": {1: "Ts"}, "f0": {1: "Tf"}, "cond": {1: "T"}})
T = 300
est = model.cfm.estimator
est.style_as_token, est.time_as_token = int(est.style_as_token), int(est.time_as_token)  # added to a tensor: bools don't trace
export(DiT(est), (torch.randn(2, 128, T), torch.randn(2, 128, T), torch.LongTensor([T, T]), torch.tensor([0.3, 0.3]),
                  torch.randn(2, 192), torch.randn(2, T, 768)), "dit",
       ["x", "prompt_x", "x_lens", "t", "style", "mu"], ["dphi"],
       {"x": {0: "B", 2: "T"}, "prompt_x": {0: "B", 2: "T"}, "x_lens": {0: "B"}, "t": {0: "B"}, "style": {0: "B"},
        "mu": {0: "B", 1: "T"}, "dphi": {0: "B", 2: "T"}})
# BigVGAN's anti-aliasing filters are expanded to the channel count at run time, which ONNX can't take as a kernel:
# each one gets its expanded filter fixed once, from a trial run
from modules.bigvgan.alias_free_activation.torch.filter import LowPassFilter1d  # noqa: E402
from modules.bigvgan.alias_free_activation.torch.resample import UpSample1d  # noqa: E402
chans = {}
hooks = [m.register_forward_pre_hook(lambda m, a: chans.__setitem__(m, a[0].shape[1])) for m in vocoder.modules()
         if isinstance(m, (LowPassFilter1d, UpSample1d))]
vocoder(torch.randn(1, 128, 20))
for h in hooks:
    h.remove()
for m, C in chans.items():
    m.register_buffer("filter_c", m.filter.expand(C, -1, -1).clone())
    m.groups_c = C


def lp_forward(self, x):
    if self.padding:
        x = torch.nn.functional.pad(x, (self.pad_left, self.pad_right), mode=self.padding_mode)
    return torch.nn.functional.conv1d(x, self.filter_c, stride=self.stride, groups=self.groups_c)


def up_forward(self, x):
    x = torch.nn.functional.pad(x, (self.pad, self.pad), mode="replicate")
    x = self.ratio * torch.nn.functional.conv_transpose1d(x, self.filter_c, stride=self.stride, groups=self.groups_c)
    return x[..., self.pad_left:-self.pad_right]


w_before = vocoder(torch.randn(1, 128, 50, generator=torch.Generator().manual_seed(0)))
LowPassFilter1d.forward, UpSample1d.forward = lp_forward, up_forward
w_after = vocoder(torch.randn(1, 128, 50, generator=torch.Generator().manual_seed(0)))
report["checks"]["bigvgan_fixed_filters_maxdiff"] = float((w_before - w_after).abs().max())
log("bigvgan fixed filters", report["checks"]["bigvgan_fixed_filters_maxdiff"])
export(Vocoder(vocoder), (torch.randn(1, 128, 100),), "bigvgan", ["mel"], ["wav"], {"mel": {2: "T"}, "wav": {2: "N"}})


# ---------------------------------------------------------------- the guide voices
def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def excerpt(singer):
    files = [f for f in glob.glob(str(vs / "**" / f"{singer}*" / "**" / "*.wav"), recursive=True)
             if "excerpt" in f.lower() and "straight" in f.lower()]
    return sorted(set(files), key=lambda f: -dur(f))[0]


def load44(src, seconds):
    dst = work / (Path(src).stem + f"-{seconds}.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", str(seconds), "-ac", "1", "-ar", "44100",
                    "-c:a", "pcm_f32le", str(dst)], check=True)
    y, _ = torchaudio.load(str(dst))
    return y[0].numpy().astype(np.float32)


def mp3(y, name):
    w = work / "tmp.wav"
    torchaudio.save(str(w), torch.tensor(y)[None], 44100)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(w), "-b:a", "160k", str(out / name)], check=True)


refs = {"male": "male11", "female": "female9"}
voices = {}
for kind, who in refs.items():
    y44 = load44(excerpt(who), PROMPT_S)
    y16 = to16(y44)
    mel2 = to_mel(torch.tensor(y44)[None])
    S = sem_torch(y16)
    f0 = gv.fill_gaps(f0_fn(torch.tensor(y16), thred=0.03)).astype(np.float32)
    cond = model.length_regulator(torch.tensor(S)[None], ylens=torch.LongTensor([mel2.size(2)]), n_quantizers=3,
                                  f0=torch.tensor(f0)[None])[0]
    feat = torchaudio.compliance.kaldi.fbank(torch.tensor(y16)[None], num_mel_bins=80, dither=0, sample_frequency=16000)
    style = campplus((feat - feat.mean(0, keepdim=True))[None])
    voices[f"{kind}_mel"] = mel2[0].numpy().astype(np.float32)
    voices[f"{kind}_cond"] = cond.numpy().astype(np.float32)
    voices[f"{kind}_style"] = style[0].numpy().astype(np.float32)
    voices[f"{kind}_f0"] = np.float32(np.median(f0[f0 > 1]))
    mp3(y44, f"0-guide-voice-{kind}.mp3")
    log(kind, who, "prompt frames", mel2.size(2), "median f0", voices[f"{kind}_f0"])
np.savez(out / "gv-voices.npz", **voices)
report["voices"] = {k: f"VocalSet {v}" for k, v in refs.items()}

# ---------------------------------------------------------------- checks: each part against PyTorch
G = gv.GuideVoice(out, ort)
src = load44(excerpt("male1"), 15)
s16 = to16(src)
mp3(src, "1-source-male1.mp3")

t0 = time.time()
S_np = G.semantic(s16)
report["seconds"]["whisper_15s"] = round(time.time() - t0, 2)
S_t = sem_torch(s16)
n = min(len(S_np), len(S_t))
cos = (S_np[:n] * S_t[:n]).sum(1) / (np.linalg.norm(S_np[:n], axis=1) * np.linalg.norm(S_t[:n], axis=1) + 1e-9)
report["checks"]["whisper_cosine_mean"] = float(cos.mean())
report["checks"]["whisper_cosine_min"] = float(cos.min())

t0 = time.time()
f_np = G.f0(s16)
report["seconds"]["rmvpe_15s"] = round(time.time() - t0, 2)
f_t = gv.fill_gaps(f0_fn(torch.tensor(s16), thred=0.03))
n = min(len(f_np), len(f_t))
both = (f_np[:n] > 1) & (f_t[:n] > 1)
report["checks"]["f0_median_cents_diff"] = float(np.median(np.abs(1200 * np.log2(f_np[:n][both] / f_t[:n][both])))) if both.any() else None
report["checks"]["f0_voicing_agree"] = float(((f_np[:n] > 1) == (f_t[:n] > 1)).mean())

nf = 1 + (len(src) - gv.HOP) // gv.HOP
t0 = time.time()
c_np = G.s["regulator"].run(None, {"S": S_t[None].astype(np.float32), "ylens": np.array([nf], np.int64),
                                   "f0": f_t[None].astype(np.float32)})[0]
report["seconds"]["regulator"] = round(time.time() - t0, 2)
c_t = model.length_regulator(torch.tensor(S_t)[None], ylens=torch.LongTensor([nf]), n_quantizers=3,
                             f0=torch.tensor(f_t[None]).float())[0].numpy()
report["checks"]["regulator_maxdiff"] = float(np.abs(c_np - c_t).max())

g = G.voices["male"]
mu = np.concatenate([g["cond"], c_np[:, :400]], 1).astype(np.float32)
Tt = mu.shape[1]
rng = np.random.default_rng(1)
feed = {"x": rng.standard_normal((2, 128, Tt)).astype(np.float32), "prompt_x": rng.standard_normal((2, 128, Tt)).astype(np.float32),
        "x_lens": np.array([Tt, Tt], np.int64), "t": np.array([0.4, 0.4], np.float32),
        "style": np.concatenate([g["style"][None], np.zeros((1, 192), np.float32)]), "mu": np.concatenate([mu, np.zeros_like(mu)])}
t0 = time.time()
d_np = G.s["dit"].run(None, feed)[0]
report["seconds"]["dit_one_step_cfg_%d_frames" % Tt] = round(time.time() - t0, 2)
d_t = est(*[torch.tensor(feed[k]) for k in ("x", "prompt_x", "x_lens", "t", "style", "mu")]).numpy()
report["checks"]["dit_maxdiff"] = float(np.abs(d_np - d_t).max())
report["checks"]["dit_rel"] = float(np.abs(d_np - d_t).max() / (np.abs(d_t).max() + 1e-9))

m = to_mel(torch.tensor(src)[None])[:, :, :400].numpy().astype(np.float32)
t0 = time.time()
w_np = G.s["bigvgan"].run(None, {"mel": m})[0]
report["seconds"]["bigvgan_400_frames"] = round(time.time() - t0, 2)
w_t = vocoder(torch.tensor(m)).numpy()
report["checks"]["bigvgan_maxdiff"] = float(np.abs(w_np - w_t).max())
log(json.dumps(report["checks"], indent=1))

# ---------------------------------------------------------------- the whole thing, timed
STEPS = int(os.environ.get("STEPS", "10"))
for voice, semi in (("male", 0),) if os.environ.get("NSF_MODEL") else (("male", 0), ("male", 3), ("female", 12)):
    t0 = time.time()
    y = G.convert(src, s16, semi=semi, voice=voice, steps=STEPS)
    report["seconds"][f"convert_15s_{voice}_{semi:+d}_{STEPS}steps"] = round(time.time() - t0, 1)
    mp3(y, f"2-onnx-{voice}-{semi:+d}-{STEPS}steps.mp3")
    log(voice, semi, report["seconds"][f"convert_15s_{voice}_{semi:+d}_{STEPS}steps"], "s")

# ---------------------------------------------------------------- faster sound: OpenVPI's singing vocoder instead of BigVGAN
# Seed-VC's mel scale (0 Hz to 22 kHz) mapped onto the vocoder's (40 Hz to 16 kHz) by one 128x128 matrix, fitted on
# the singers' own spectra (least squares); checked on another singer
import vocoder as nsfv  # noqa: E402
NSF = os.environ.get("NSF_MODEL", "")
if NSF and Path(NSF).exists():
    import librosa  # noqa: E402

    def spectra(y):
        pad = (nsfv.WIN - nsfv.HOP) // 2
        y = np.pad(y.astype(np.float32), (pad, nsfv.WIN - nsfv.HOP - pad), mode="reflect")
        n = 1 + (len(y) - nsfv.NFFT) // nsfv.HOP
        win = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(nsfv.WIN) / nsfv.WIN)).astype(np.float32)
        fr = np.lib.stride_tricks.sliding_window_view(y, nsfv.NFFT)[::nsfv.HOP][:n]
        return np.abs(np.fft.rfft(fr * win, nsfv.NFFT)).T.astype(np.float64)

    B1 = librosa.filters.mel(sr=44100, n_fft=2048, n_mels=128, fmin=0, fmax=None).astype(np.float64)
    B2 = nsfv.mel_basis().astype(np.float64)
    train = np.concatenate([spectra(load44(excerpt(w), 30)) for w in ("male11", "female9", "male3", "female3")], 1)
    X, Y = B1 @ train, B2 @ train
    lam = 1e-3 * np.trace(X @ X.T) / 128
    Mmap = (Y @ X.T @ np.linalg.inv(X @ X.T + lam * np.eye(128))).astype(np.float32)
    test = spectra(src)
    got = np.log(np.maximum(Mmap @ (B1 @ test), 1e-5))
    want = np.log(np.maximum(B2 @ test, 1e-5))
    loud = want.max(0) > want.max() - 8
    report["checks"]["mel_map_mean_abs_log_err"] = float(np.abs(got - want)[:, loud].mean())
    voices["mel_map"] = Mmap
    np.savez(out / "gv-voices.npz", **voices)
    N = gv.GuideVoice(out, ort, nsf=nsfv.Vocoder(NSF))
    # the vocoder alone on the singer's own (mapped) mel, against the vocoder on its true mel: what the mapping costs
    m1 = to_mel(torch.tensor(src)[None]).numpy().astype(np.float32)
    nfr = m1.shape[2]
    f0f = N._f0_frames(gv.fill_gaps(f0_fn(torch.tensor(s16), thred=0.03)), nfr)
    t0 = time.time()
    y = N._sound(m1, f0f)
    report["seconds"]["nsf_vocoder_15s"] = round(time.time() - t0, 2)
    mp3(y, "3-resynth-nsf-mapped-mel.mp3")
    mp3(nsfv.Vocoder(NSF).run(nsfv.mel(src)[:nfr], f0f), "3-resynth-nsf-true-mel.mp3")
    mp3(G._sound(m1, None), "3-resynth-bigvgan.mp3")
    for voice, semi in (("male", 0), ("male", 3), ("female", 12)):
        t0 = time.time()
        y = N.convert(src, s16, semi=semi, voice=voice, steps=STEPS)
        report["seconds"][f"convert_15s_{voice}_{semi:+d}_{STEPS}steps_nsf"] = round(time.time() - t0, 1)
        mp3(y, f"2-onnx-nsf-{voice}-{semi:+d}-{STEPS}steps.mp3")
        log("nsf", voice, semi, report["seconds"][f"convert_15s_{voice}_{semi:+d}_{STEPS}steps_nsf"], "s")
    feed1 = {k: v[:1] for k, v in feed.items()}
    feed1["x_lens"] = feed["x_lens"][:1]
    t0 = time.time()
    G.s["dit"].run(None, feed1)
    report["seconds"]["dit_one_step_no_cfg_%d_frames" % Tt] = round(time.time() - t0, 2)

# ---------------------------------------------------------------- smaller: int8 weights for the transformer parts
try:
    from onnxruntime.quantization import QuantType, quantize_dynamic
    for k in ("whisper", "dit"):
        quantize_dynamic(str(out / f"gv-{k}.onnx"), str(out / f"gv-{k}-int8.onnx"), weight_type=QuantType.QInt8)
        report["sizes_mb"][f"gv-{k}-int8.onnx"] = round((out / f"gv-{k}-int8.onnx").stat().st_size / 1e6, 1)
    q = gv.GuideVoice.__new__(gv.GuideVoice)
    q.__dict__.update(G.__dict__)
    so = ort.SessionOptions()
    so.log_severity_level = 3
    q.s = dict(G.s, whisper=ort.InferenceSession(str(out / "gv-whisper-int8.onnx"), so, providers=["CPUExecutionProvider"]),
               dit=ort.InferenceSession(str(out / "gv-dit-int8.onnx"), so, providers=["CPUExecutionProvider"]))
    d_q = q.s["dit"].run(None, feed)[0]
    report["checks"]["dit_int8_rel"] = float(np.abs(d_q - d_t).max() / (np.abs(d_t).max() + 1e-9))
    t0 = time.time()
    y = q.convert(src, s16, semi=0, voice="male", steps=STEPS)
    report["seconds"][f"convert_15s_male_+0_{STEPS}steps_int8"] = round(time.time() - t0, 1)
    mp3(y, f"2-onnx-int8-male-+0-{STEPS}steps.mp3")
except Exception as e:
    report["int8_error"] = repr(e)

(out / "gv-manifest.json").write_text(json.dumps({"voices": report["voices"], "prompt_seconds": PROMPT_S,
                                                  "files": sorted(report["sizes_mb"])}, indent=1))
(out / "gv-report.json").write_text(json.dumps(report, indent=1))
log(json.dumps(report, indent=1))
