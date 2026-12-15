"""The vocals model loads and runs on the processor without using much memory (KM 1.10 needed over 7 GB and was killed).

    KM_VOCAL_MODEL=<htdemucs_ft_vocals_fp16weights.onnx> python build/checks/test_separate.py

From the Tobiume engine's tests/test_separate.py (engine 0.2.1).

Skipped when the model isn't there (it is downloaded by the app: models/vocals). The model is loaded in a child
process; on Linux it is stopped as soon as it goes over the cap.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

CORE = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(CORE))
CAP_MB = 1500  # loading takes about 350 MB, one window of music about 500 MB more

CHILD = r"""
import json, sys, time
sys.path.insert(0, sys.argv[1])
import numpy as np
import separate
from plat import P
t = time.time()
sess = P.ml.onnx(sys.argv[2], device="cpu", optimize=False, quiet=False)  # as separate.py opens it
loaded = time.time() - t
mix = (np.random.default_rng(0).standard_normal((1, 2, separate.N_SAMPLES)) * 0.1).astype(np.float32)
t = time.time()
stems = sess.run({"mix": mix}, ["stems"])[0]
ran = time.time() - t
print(json.dumps({"providers": sess.sess.get_providers(), "load_s": round(loaded, 1), "run_s": round(ran, 1),
                  "shape": list(stems.shape), "peak_mb": peak()}))
"""

PEAK = r"""
def peak():
    try:
        import resource
        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(kb / (1024 * 1024 if sys.platform == "darwin" else 1024))
    except ImportError:  # Windows
        import ctypes
        from ctypes import wintypes
        class C(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + \
                       [(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage",
                        "PeakPagefileUsage")]
        c = C(); c.cb = ctypes.sizeof(C)
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return round(c.PeakWorkingSetSize / 2 ** 20)
"""


def rss_mb(pid):
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 0


def check_cpu_memory(model):
    code = "import json, sys, time\n" + PEAK + CHILD
    p = subprocess.Popen([sys.executable, "-c", code, str(CORE), str(model)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    worst = 0
    while p.poll() is None:
        worst = max(worst, rss_mb(p.pid))
        if worst > CAP_MB:
            p.kill()
            raise AssertionError(f"the vocals model went over {CAP_MB} MB on the processor ({worst} MB)")
        time.sleep(0.2)
    out, err = p.communicate()
    assert p.returncode == 0, err[-800:]
    r = json.loads(out.strip().splitlines()[-1])
    assert r["providers"] == ["CPUExecutionProvider"], r
    assert r["shape"][:3] == [1, 4, 2], r  # drums, bass, other, vocals; stereo
    assert r["peak_mb"] <= CAP_MB, r
    print(f"separation on the processor ok (peak {r['peak_mb']} MB, load {r['load_s']} s, one window {r['run_s']} s)")


if __name__ == "__main__":
    model = os.environ.get("KM_VOCAL_MODEL")
    if not model:
        from paths import VOCAL_MODEL as model
    if not Path(model).exists():
        print(f"(no vocals model at {model}: set KM_VOCAL_MODEL to check separation)")
    else:
        check_cpu_memory(model)
