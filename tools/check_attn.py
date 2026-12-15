"""CI: prove the attention-exported whisper tiny gives token/word times with sherpa-onnx 2.0.3 (x86 Linux),
and write info.json next to the model for the app to show."""
import json
import os
import sys
import time
import wave

import numpy as np
import sherpa_onnx

d, wavdir, export_note = sys.argv[1], sys.argv[2], sys.argv[3]
parts = []
for n in ["0.wav", "1.wav"]:
    with wave.open(os.path.join(wavdir, n)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    parts += [x, np.zeros(4800, np.float32)]
x = np.concatenate(parts)
rec = sherpa_onnx.OfflineRecognizer.from_whisper(
    encoder=f"{d}/tiny-encoder.int8.onnx", decoder=f"{d}/tiny-decoder.int8.onnx", tokens=f"{d}/tiny-tokens.txt",
    language="", task="transcribe", num_threads=2, enable_token_timestamps=True)
s = rec.create_stream()
s.accept_waveform(16000, x)
t = time.time()
rec.decode_stream(s)
r = s.result
print("decode", round(time.time() - t, 2), "s;", r.text)
toks, ts, durs = list(r.tokens), list(r.timestamps), list(r.durations)
print(len(toks), "tokens,", len(ts), "timestamps,", len(durs), "durations")
words = []
for i, tk in enumerate(toks):
    if i >= len(ts):
        break
    a, e = ts[i], ts[i] + (durs[i] if i < len(durs) else 0)
    if tk.startswith(" ") or not words:
        words.append([tk.strip(), a, e])
    else:
        words[-1][0] += tk
        words[-1][2] = max(words[-1][2], e)
ws = [f"{w} {a:.2f}-{e:.2f}" for w, a, e in words if w][:15]
print("first 15 words:", ws)
json.dump({"export": export_note, "ci_words": ws if ts else "NO TIMESTAMPS"}, open(os.path.join(d, "info.json"), "w"))
if not ts:
    sys.exit("no token timestamps from the exported model")
