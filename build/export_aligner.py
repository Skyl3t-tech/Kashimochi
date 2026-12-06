"""Makes the lyric-timing model the app downloads: Meta's MMS forced aligner (torchaudio's MMS_FA, CC-BY-NC 4.0),
exported to ONNX with its matrix weights in 8 bits, plus its letters (labels). Then checks the app's own
alignment (app/aligner.py, onnxruntime) against torchaudio's forced_align on a speech sample.

usage: python build/export_aligner.py OUT_DIR"""
import json
import sys
from pathlib import Path

import numpy as np
import torch
import torchaudio

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
bundle = torchaudio.pipelines.MMS_FA
model = bundle.get_model(with_star=False).eval()
labels = bundle.get_dict(star=None)
# the pipeline's wrapper normalizes the waveform with a shape the exporter can't follow: the app does that part
# itself (_normalize) and the inner model is exported
normalize = bool(getattr(model, "normalize_waveform", False))
inner = getattr(model, "model", model)
(out / "mms-fa-labels.json").write_text(json.dumps({**labels, "_normalize": normalize}), encoding="utf-8")
print("normalize the waveform:", normalize)


class Emissions(torch.nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, waveform):
        em, _ = self.m(waveform)
        return em


full = out / "mms-fa-full.onnx"
torch.onnx.export(Emissions(inner), torch.randn(1, 16000 * 4), str(full), input_names=["waveform"],
                  output_names=["emission"], dynamic_axes={"waveform": {1: "samples"}, "emission": {1: "frames"}},
                  opset_version=17)
from onnxruntime.quantization import QuantType, quantize_dynamic  # noqa: E402
quantize_dynamic(str(full), str(out / "mms-fa-int8.onnx"), weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul", "Gemm"])
full.unlink()
for f in out.glob("*.data"):
    f.unlink()
print("model", round((out / "mms-fa-int8.onnx").stat().st_size / 1e6), "MB")

# the check: the same token times as torchaudio, within a few frames
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import aligner  # noqa: E402
path = torchaudio.utils.download_asset("tutorial-assets/Lab41-SRI-VOiCES-src-sp0307-ch127535-sg0042.wav")
wave, sr = torchaudio.load(path)
wave = torchaudio.functional.resample(wave, sr, 16000)
text = "ihadthatcuriositybesidemeatthismoment"
tokens = [labels[c] for c in text]
with torch.inference_mode():
    em, _ = model(wave)
    ref, _ = torchaudio.functional.forced_align(torch.log_softmax(em, -1), torch.tensor([tokens]), blank=0)
ref = ref[0].tolist()
ref_starts = []
for i, t in enumerate(ref):
    if t != 0 and (i == 0 or ref[i - 1] != t):
        ref_starts.append(i)
a = aligner.Aligner(out / "mms-fa-int8.onnx", out / "mms-fa-labels.json")
mine = aligner.viterbi(a.emissions(wave[0].numpy()), tokens, a.blank)
mine_starts = [p[0] for p in mine]
diff = [abs(x - y) for x, y in zip(ref_starts, mine_starts)]
print("tokens", len(tokens), "torchaudio starts", ref_starts[:10], "app starts", mine_starts[:10])
print("frame differences: mean", round(float(np.mean(diff)), 2), "max", max(diff), "confidence", round(float(np.exp(np.mean([p[2] for p in mine]))), 3))
assert len(ref_starts) == len(mine_starts) and np.mean(diff) < 1.5 and max(diff) <= 6, "the app's alignment differs from torchaudio's"
print("ok")
