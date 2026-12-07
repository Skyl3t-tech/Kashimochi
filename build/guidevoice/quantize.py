"""Guide voice (1.8): int8 weights for the two transformer parts (Whisper encoder, diffusion transformer), timed and
compared with the full-precision models on the same singer. Runs after export.py, in a Python with a recent onnx
(export.py's needs an older one). Needs only numpy and onnxruntime, like the app.

usage: python quantize.py OUT_DIR WORK_DIR"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from onnxruntime.quantization import QuantType, quantize_dynamic

out, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import guidevoice as gv  # noqa: E402

rep_path = out / "gv-report.json"
rep = json.loads(rep_path.read_text())
for k in ("whisper", "dit"):
    quantize_dynamic(str(out / f"gv-{k}.onnx"), str(out / f"gv-{k}-int8.onnx"), weight_type=QuantType.QInt8,
                     op_types_to_quantize=["MatMul", "Gemm"])  # int8 convolutions have no CPU kernel
    rep["sizes_mb"][f"gv-{k}-int8.onnx"] = round((out / f"gv-{k}-int8.onnx").stat().st_size / 1e6, 1)
src, s16 = np.load(work / "src44.npy"), np.load(work / "src16.npy")
G = gv.GuideVoice(out, ort)
so = ort.SessionOptions()
so.log_severity_level = 3
Q = gv.GuideVoice(out, ort)
Q.s["whisper"] = ort.InferenceSession(str(out / "gv-whisper-int8.onnx"), so, providers=["CPUExecutionProvider"])
Q.s["dit"] = ort.InferenceSession(str(out / "gv-dit-int8.onnx"), so, providers=["CPUExecutionProvider"])
S, Sq = G.semantic(s16), Q.semantic(s16)
rep["checks"]["whisper_int8_cosine_mean"] = float(((S * Sq).sum(1) / (np.linalg.norm(S, axis=1) * np.linalg.norm(Sq, axis=1) + 1e-9)).mean())
for name, M in (("fp32", G), ("int8", Q)):
    t0 = time.time()
    y = M.convert(src, s16, semi=0, voice="male", steps=10, seed=0)
    rep["seconds"][f"convert_15s_male_+0_10steps_{name}_ortnew"] = round(time.time() - t0, 1)
    w = work / f"q-{name}.f32"
    y.astype(np.float32).tofile(w)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", str(w), "-b:a", "160k",
                    str(out / f"2-onnx-{name}-male-+0-10steps.mp3")], check=True)
    print(name, rep["seconds"][f"convert_15s_male_+0_10steps_{name}_ortnew"], "s", flush=True)
# cheaper settings, to listen to: no classifier-free guidance (a third of the transformer's work), and 5 steps
for name, kw in (("cfg0-10steps", {"cfg": 0.0, "steps": 10}), ("cfg0.7-5steps", {"cfg": 0.7, "steps": 5}), ("cfg0-5steps", {"cfg": 0.0, "steps": 5})):
    t0 = time.time()
    y = G.convert(src, s16, semi=0, voice="male", seed=0, **kw)
    rep["seconds"][f"convert_15s_male_+0_{name}"] = round(time.time() - t0, 1)
    w = work / f"c-{name}.f32"
    y.astype(np.float32).tofile(w)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", str(w), "-b:a", "160k",
                    str(out / f"2-onnx-male-+0-{name}.mp3")], check=True)
    print(name, rep["seconds"][f"convert_15s_male_+0_{name}"], "s", flush=True)

# the app's own way: guidevoice.py run as a program on raw files, as server.py does
src.astype(np.float32).tofile(work / "in44.f32")
s16.astype(np.float32).tofile(work / "in16.f32")
t0 = time.time()
r = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[2] / "app" / "guidevoice.py"), str(out),
                    str(work / "in44.f32"), str(work / "in16.f32"), str(work / "cli.f32"), "2", "cpu"], capture_output=True, text=True)
rep["checks"]["app_cli_ok"] = r.returncode == 0 and (work / "cli.f32").exists()
rep["checks"]["app_cli_progress_lines"] = r.stdout.count("progress ")
rep["seconds"]["app_cli_15s_+2"] = round(time.time() - t0, 1)
if r.returncode:
    rep["app_cli_error"] = r.stderr[-800:]
rep_path.write_text(json.dumps(rep, indent=1))
print(json.dumps(rep, indent=1))
