"""CI: one-window reference run of the desktop vocals model on the app's synthetic input (sepinput.make)."""
import json
import os
import sys
import time

import numpy as np
import onnxruntime as ort

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "src", "main", "python"))
import sepinput  # noqa: E402

model, out = sys.argv[1], sys.argv[2]
so = ort.SessionOptions()
so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL  # as separate.py on CPU
t = time.time()
s = ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])
print("load", round(time.time() - t, 1), "s; inputs", [(i.name, i.shape, i.type) for i in s.get_inputs()],
      "outputs", [(o.name, o.shape, o.type) for o in s.get_outputs()])
x = sepinput.make()
names = [o.name for o in s.get_outputs()]
oname = "stems" if "stems" in names else names[0]
t = time.time()
y = s.run([oname], {s.get_inputs()[0].name: x})[0]
dt = time.time() - t
flat = y.reshape(-1).astype(np.float64)
per = y.shape[-2] * y.shape[-1]
ref = {"ort": ort.__version__, "shape": list(y.shape), "all_sum": float(flat.sum()),
       "vocals_sum": float(flat[sepinput.VOCALS * per:(sepinput.VOCALS + 1) * per].sum()),
       "absmax": float(np.abs(flat).max()), "x86_seconds": round(dt, 2), "threads": os.cpu_count()}
print(json.dumps(ref))
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(ref, open(out, "w"))
