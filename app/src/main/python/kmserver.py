"""km-proof: local HTTP server + test jobs, started by KmService through Chaquopy."""

import gc
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import traceback
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.environ.get("HOME", HERE)
TOKEN = ""
LOG = []
LOG_LOCK = threading.Lock()
RUNNING = set()

WHISPER_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
               "asr-models/sherpa-onnx-whisper-{}.tar.bz2")
# whisper-small's archive is 639 MB (over the ~400 MB budget), so the bigger model is base (208 MB).
# turbo = large-v3-turbo; its archive holds only the int8 files (encoder 675 MB + decoder 361 MB).
WHISPER_SIZES = {"tiny": 116, "base": 208, "turbo": 564}
WHISPER_UNPACKED_MB = {"tiny": 110, "base": 170, "turbo": 1040}
# The desktop app's vocals model (app/features/models/downloads.py): HT-Demucs v4 ft vocals, StemSplit ONNX export.
DEMUCS_URL = ("https://huggingface.co/StemSplitio/htdemucs-ft-vocals-onnx/resolve/main/"
              "htdemucs_ft_vocals_fp16weights.onnx")
DEMUCS_SIZE = 165612636
DEMUCS_SHA256 = "0cbe651f535415c9d26a7bb614f7d322dd5a080fa0298f2e50f478030a994dce"
SHERPA = None
SHERPA_LOCK = threading.Lock()


def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg)
    with LOG_LOCK:
        LOG.append(line)
    print(line)


def app_context():
    from com.chaquo.python import Python
    return Python.getPlatform().getApplication()


def _help():
    from java import jclass
    return jclass("tech.skyl3t.kmproof.Help")


def mem():
    """(VmRSS MB, VmHWM MB) of this process."""
    r = h = float("nan")
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    r = int(line.split()[1]) / 1024
                elif line.startswith("VmHWM:"):
                    h = int(line.split()[1]) / 1024
    except Exception:
        pass
    return r, h


def mem_str():
    r, h = mem()
    return f"rss={r:.0f} MB peak(VmHWM)={h:.0f} MB"


def reset_peak():
    """Writing 5 to clear_refs resets VmHWM (Linux 4.0+); SELinux may refuse it."""
    try:
        with open("/proc/self/clear_refs", "w") as f:
            f.write("5")
        return f"peak reset OK ({mem_str()})"
    except Exception as e:
        return f"peak reset not allowed ({e.__class__.__name__}); VmHWM is the process-lifetime peak"


def battery():
    try:
        t = float(_help().batteryTemp(app_context()))
        return "n/a" if math.isnan(t) else f"{t:.1f} C"
    except Exception as e:
        return f"n/a ({e.__class__.__name__})"


def free_mb(path):
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


# ---------------------------------------------------------------- device info

def device_info():
    info = {}
    try:
        from java import jclass
        Build = jclass("android.os.Build")
        Ver = jclass("android.os.Build$VERSION")
        info["device"] = f"{Build.MANUFACTURER} {Build.MODEL} ({Build.DEVICE})"
        info["android"] = f"{Ver.RELEASE} (API {Ver.SDK_INT})"
        info["abis"] = ", ".join(str(a) for a in Build.SUPPORTED_ABIS)
        if Ver.SDK_INT >= 31:
            info["soc"] = f"{Build.SOC_MANUFACTURER} {Build.SOC_MODEL}"
    except Exception as e:
        info["java_error"] = repr(e)
    info["machine"] = platform.machine()
    try:
        info["page_size"] = os.sysconf("SC_PAGESIZE")
    except Exception as e:
        info["page_size"] = repr(e)
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith(("MemTotal", "MemAvailable")):
                    k, v = line.split(":")
                    info[k] = f"{int(v.split()[0]) / 1048576:.1f} GiB"
    except Exception as e:
        info["ram"] = repr(e)
    info["cpus"] = os.cpu_count()
    info["python"] = sys.version.split()[0]
    return info


# ---------------------------------------------------------------- jobs

def job_python():
    import numpy as np
    log(f"Python {sys.version}")
    log(f"numpy {np.__version__} from {os.path.dirname(np.__file__)}")
    rng = np.random.default_rng(0)
    a = rng.standard_normal((500, 500))
    t0 = time.perf_counter()
    for _ in range(10):
        b = a @ a
    t1 = time.perf_counter()
    s = np.linalg.svd(a[:200, :200], compute_uv=False)
    t2 = time.perf_counter()
    log(f"10x matmul 500x500: {t1 - t0:.3f} s ({10 * 2 * 500 ** 3 / (t1 - t0) / 1e9:.2f} GFLOP/s)")
    log(f"SVD 200x200: {t2 - t1:.3f} s, largest singular value {s[0]:.4f}, checksum {float(b.sum()):.6e}")
    try:
        import sqlite3
        log(f"sqlite3 {sqlite3.sqlite_version}")
    except Exception as e:
        log(f"sqlite3 import failed: {e!r}")


def _download(url, dest):
    tmp = dest + ".part"
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done, last = 0, -1
        t0 = time.time()
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            pct = int(done * 100 / total) if total else 0
            if pct // 5 != last:
                last = pct // 5
                rate = done / max(time.time() - t0, 0.001) / 1e6
                log(f"download {done / 1e6:.1f}/{total / 1e6:.1f} MB ({pct}%) {rate:.1f} MB/s")
    os.replace(tmp, dest)


class _Progress:
    """File-like wrapper around an HTTP response that logs download progress."""

    def __init__(self, r, total):
        self.r, self.total, self.done, self.last, self.t0 = r, total, 0, -1, time.time()

    def read(self, n=-1):
        b = self.r.read(n)
        self.done += len(b)
        pct = int(self.done * 100 / self.total) if self.total else 0
        if pct // 5 != self.last:
            self.last = pct // 5
            rate = self.done / max(time.time() - self.t0, 0.001) / 1e6
            log(f"download {self.done / 1e6:.1f}/{self.total / 1e6:.1f} MB ({pct}%) {rate:.1f} MB/s")
        return b


def ensure_whisper(size="tiny"):
    """Streams the release archive straight into tar (no archive copy on disk) and keeps only
    the int8 models, tokens and test wavs."""
    name = f"sherpa-onnx-whisper-{size}"
    url = WHISPER_URL.format(size)
    mdir = os.path.join(HOME, "models")
    d = os.path.join(mdir, name)
    marker = os.path.join(d, ".complete")
    if os.path.exists(marker):
        return d
    os.makedirs(mdir, exist_ok=True)
    need = WHISPER_UNPACKED_MB.get(size, 500) + 200
    free = free_mb(mdir)
    log(f"free disk {free:.0f} MB, need ~{need} MB for {name}")
    if free < need:
        raise RuntimeError(f"not enough free disk: {free:.0f} MB < {need} MB")
    shutil.rmtree(d, ignore_errors=True)
    log(f"downloading {url} (~{WHISPER_SIZES.get(size, '?')} MB), extracting int8 files while it streams")
    t0 = time.time()
    with urllib.request.urlopen(url, timeout=60) as r:
        prog = _Progress(r, int(r.headers.get("Content-Length") or 0))
        with tarfile.open(fileobj=prog, mode="r|bz2") as tf:
            for m in tf:
                base = os.path.basename(m.name)
                if not m.isfile():
                    continue
                if base.endswith(".int8.onnx") or base.endswith("tokens.txt") or base.endswith(".wav"):
                    rel = m.name.split("/", 1)[1] if "/" in m.name else base
                    out = os.path.join(d, rel)
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    with tf.extractfile(m) as src, open(out, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
                    log(f"  extracted {rel} ({m.size / 1e6:.1f} MB)")
    open(marker, "w").close()
    log(f"download+extract {time.time() - t0:.1f} s: {sorted(os.listdir(d))}")
    return d


def load_clip(d, max_s=25.0):
    """Concatenate the model's bundled test wavs (LibriSpeech/aishell samples) to ~24 s (one Whisper window)."""
    import numpy as np
    wdir = os.path.join(d, "test_wavs")
    parts, names, total = [], [], 0.0
    gap = np.zeros(4800, dtype=np.float32)
    for name in sorted(os.listdir(wdir)):
        if not name.endswith(".wav"):
            continue
        with wave.open(os.path.join(wdir, name)) as w:
            if w.getframerate() != 16000 or w.getsampwidth() != 2 or w.getnchannels() != 1:
                continue
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        if total + len(x) / 16000 > max_s and parts:
            break
        parts += [x, gap]
        names.append(name)
        total += (len(x) + len(gap)) / 16000
    return np.concatenate(parts), names


def _show_result(tag, r, dt, dur, threads):
    log(f"[{tag}] decode {dt:.2f} s for {dur:.1f} s audio, RTF {dt / dur:.3f}, threads={threads}, "
        f"lang={getattr(r, 'lang', '?')}")
    log(f"[{tag}] text: {r.text}")
    toks = list(getattr(r, "tokens", []) or [])
    ts = list(getattr(r, "timestamps", []) or [])
    if ts:
        pairs = ", ".join(f"{t!r}@{s:.2f}" for t, s in list(zip(toks, ts))[:15])
        log(f"[{tag}] first token times: {pairs}")
    else:
        log(f"[{tag}] no token timestamps ({len(toks)} tokens)")
    st = list(getattr(r, "segment_timestamps", []) or [])
    if st:
        sd = list(getattr(r, "segment_durations", []) or [])
        sx = list(getattr(r, "segment_texts", []) or [])
        for i, s in enumerate(st[:6]):
            e = s + sd[i] if i < len(sd) else float("nan")
            log(f"[{tag}] segment {s:.2f}-{e:.2f}: {sx[i] if i < len(sx) else ''}")


def ort_maps():
    """onnxruntime libraries currently mapped into this process."""
    found = set()
    try:
        with open("/proc/self/maps") as f:
            for line in f:
                if "onnxr" in line:
                    found.add(line.split()[-1])
    except Exception as e:
        return [f"maps unreadable: {e!r}"]
    return sorted(found)


def _drop_sherpa_modules():
    for k in [k for k in sys.modules if k == "sherpa_onnx" or k.startswith("sherpa_onnx.")]:
        del sys.modules[k]


def _strategy_plain():
    # Primary: the CI-patched wheel ships sherpa's ORT 1.28.2 as chaquopy/lib/libonnxrt_sher.so
    # (unique SONAME); Chaquopy pre-loads it by absolute path because _sherpa_onnx NEEDs it.
    import sherpa_onnx
    return sherpa_onnx


def _strategy_ctypes_global():
    # Fallback 1: load the renamed copy by absolute path, RTLD_GLOBAL, then import.
    import ctypes
    import ctypes.util
    path = ctypes.util.find_library("onnxrt_sher")  # Chaquopy override: extracts from the wheel
    log(f"  find_library('onnxrt_sher') -> {path}")
    if not path:
        raise ImportError("libonnxrt_sher.so not in requirements (wheel not patched?)")
    ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
    import sherpa_onnx
    return sherpa_onnx


def _strategy_unpatched_path():
    # Fallback 2: an unpatched wheel. Load any non-AAR libonnxruntime*.so under the requirements
    # folder by path, RTLD_GLOBAL. Only helps if the AAR copy is not loaded yet (press order).
    import ctypes
    import importlib.util
    spec = importlib.util.find_spec("sherpa_onnx")
    root = os.path.dirname(os.path.dirname(spec.origin))
    cands = []
    for dp, _, fns in os.walk(root):
        cands += [os.path.join(dp, f) for f in fns if f.startswith("libonnx") and f.endswith(".so")]
    log(f"  candidates under {root}: {cands}")
    for c in cands:
        ctypes.CDLL(c, mode=ctypes.RTLD_GLOBAL)
    import sherpa_onnx
    return sherpa_onnx


def import_sherpa():
    with SHERPA_LOCK:
        return _import_sherpa()


def _import_sherpa():
    global SHERPA
    if SHERPA is not None:
        return SHERPA
    log(f"ORT libs mapped before sherpa import: {ort_maps() or 'none'}")
    errors = []
    for name, fn in [("A plain import (patched wheel)", _strategy_plain),
                     ("B ctypes RTLD_GLOBAL libonnxrt_sher.so", _strategy_ctypes_global),
                     ("C unpatched: dlopen wheel ORT by path", _strategy_unpatched_path)]:
        log(f"sherpa import strategy {name}")
        t0 = time.perf_counter()
        try:
            mod = fn()
        except Exception as e:
            log(f"  strategy {name} FAILED: {e!r}")
            errors.append(f"{name}: {e!r}")
            _drop_sherpa_modules()
            continue
        ov = getattr(mod, "onnxruntime_version", "?")
        try:
            ov = ov() if callable(ov) else ov
        except Exception as e:
            ov = repr(e)
        log(f"  OK: sherpa_onnx {getattr(mod, '__version__', '?')} imported in "
            f"{time.perf_counter() - t0:.2f} s; sherpa's onnxruntime {ov}")
        log(f"ORT libs mapped after sherpa import: {ort_maps()}")
        SHERPA = mod
        return mod
    raise ImportError("all sherpa import strategies failed: " + " | ".join(errors))


def decode_seek(rec, samples, tag):
    """Segment-timestamp decode with OpenAI-style seeking.

    Phone run 2 / base: in segment mode Whisper ends a window with a lone timestamp when it thinks the
    last sentence continues past the window, and sherpa (one window, no seek loop) then stops: base
    returned text only up to 18.16 s of the 23.9 s clip. Reproduced on Linux with sherpa-onnx 2.0.3 +
    base int8 (60 tokens, so not the max_tokens_per_second cap; plain mode without timestamps returns
    everything). Fix: decode again from the last segment end, like openai-whisper's transcribe loop.
    Returns (text, [(start, end, text)], decode seconds, passes)."""
    dur = len(samples) / 16000
    off, segs, texts, passes, t0 = 0.0, [], [], 0, time.perf_counter()
    while off < dur - 1.0 and passes < 10:
        passes += 1
        s = rec.create_stream()
        s.accept_waveform(16000, samples[int(off * 16000):])
        rec.decode_stream(s)
        r = s.result
        st = list(r.segment_timestamps or [])
        sd = list(r.segment_durations or [])
        sx = list(r.segment_texts or [])
        if not st:
            if r.text.strip():
                texts.append(r.text.strip())
            break
        for i, a in enumerate(st):
            segs.append((off + a, off + a + (sd[i] if i < len(sd) else 0), sx[i] if i < len(sx) else ""))
        texts.append(r.text.strip())
        end = st[-1] + (sd[-1] if sd else 0)
        log(f"[{tag}] pass {passes} at {off:.2f} s: {len(r.tokens)} tokens, last segment ends {off + end:.2f} s")
        if end <= 0.5:
            break
        off += end
    return " ".join(texts), segs, time.perf_counter() - t0, passes


def _transcribe(size, token_run, thread_list=None):
    d = ensure_whisper(size)
    samples, names = load_clip(d)
    dur = len(samples) / 16000
    log(f"clip: {names} = {dur:.1f} s")
    sherpa_onnx = import_sherpa()
    enc = os.path.join(d, f"{size}-encoder.int8.onnx")
    dec = os.path.join(d, f"{size}-decoder.int8.onnx")
    tok = os.path.join(d, f"{size}-tokens.txt")
    cpus = os.cpu_count() or 2
    thread_list = thread_list or [min(4, cpus)]

    for threads in thread_list:
        tag = f"{size}/t{threads}"
        log(f"[{tag}] loading model ({mem_str()}); if the app dies here, it ran out of memory")
        t0 = time.perf_counter()
        rec = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=enc, decoder=dec, tokens=tok, language="", task="transcribe",
            num_threads=threads, enable_segment_timestamps=True)
        log(f"[{tag}] model load {time.perf_counter() - t0:.2f} s ({mem_str()})")
        text, segs, dt, passes = decode_seek(rec, samples, tag)
        log(f"[{tag}] decode {dt:.2f} s for {dur:.1f} s audio, RTF {dt / dur:.3f}, threads={threads}, "
            f"passes={passes}, {mem_str()}, battery {battery()}")
        log(f"[{tag}] text: {text}")
        for a, e, t in segs[:8]:
            log(f"[{tag}] segment {a:.2f}-{e:.2f}: {t}")
        del rec
        gc.collect()

    if token_run:
        threads = thread_list[0]
        log("now trying token timestamps on the released model (expected: none, no attention outputs)")
        rec = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=enc, decoder=dec, tokens=tok, language="", task="transcribe",
            num_threads=threads, enable_token_timestamps=True)
        t1 = time.perf_counter()
        s = rec.create_stream()
        s.accept_waveform(16000, samples)
        rec.decode_stream(s)
        _show_result(f"{size}/tokens", s.result, time.perf_counter() - t1, dur, threads)


def job_transcribe():
    _transcribe("tiny", token_run=True)


def job_transcribe_base():
    _transcribe("base", token_run=False)


def job_transcribe_turbo():
    _transcribe("turbo", token_run=False, thread_list=[4, 8])


# ---------------------------------------------------------------- separation (HT-Demucs vocals)

def ensure_demucs():
    mdir = os.path.join(HOME, "models")
    os.makedirs(mdir, exist_ok=True)
    path = os.path.join(mdir, "htdemucs_ft_vocals_fp16weights.onnx")
    ok = path + ".sha-ok"
    if os.path.exists(ok) and os.path.getsize(path) == DEMUCS_SIZE:
        return path
    free = free_mb(mdir)
    log(f"free disk {free:.0f} MB, need ~{DEMUCS_SIZE / 1e6 + 50:.0f} MB")
    if free < DEMUCS_SIZE / 1e6 + 50:
        raise RuntimeError("not enough free disk for the vocals model")
    log(f"downloading {DEMUCS_URL} ({DEMUCS_SIZE / 1e6:.1f} MB)")
    _download(DEMUCS_URL, path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    size = os.path.getsize(path)
    good = h.hexdigest() == DEMUCS_SHA256 and size == DEMUCS_SIZE
    log(f"model {size} bytes, sha256 {'matches the desktop app' if good else 'MISMATCH ' + h.hexdigest()}")
    if not good:
        os.remove(path)
        raise RuntimeError("vocals model checksum mismatch")
    open(ok, "w").close()
    return path


def job_separate():
    import numpy as np
    import sepinput
    from java import cast, jarray, jclass
    model = ensure_demucs()
    Env = jclass("ai.onnxruntime.OrtEnvironment")
    Opts = jclass("ai.onnxruntime.OrtSession$SessionOptions")
    OptLevel = jclass("ai.onnxruntime.OrtSession$SessionOptions$OptLevel")
    OnnxTensor = jclass("ai.onnxruntime.OnnxTensor")
    Collections = jclass("java.util.Collections")
    HashMap = jclass("java.util.HashMap")
    H = _help()
    env = Env.getEnvironment()
    try:
        avail = [str(p) for p in Env.getAvailableProviders().toArray()]
    except Exception as e:
        avail = [f"? {e!r}"]
    log(f"onnxruntime-android {env.getVersion()}, available providers: {avail}")
    log(reset_peak())

    x = sepinput.make()
    N = sepinput.N_SAMPLES
    song_chunks = sepinput.chunks_for(240)
    log(f"input mix {list(x.shape)} float32 ({x.nbytes / 1e6:.1f} MB): 7.8 s window at 44.1 kHz, "
        f"noise + 440 Hz sine; a 4-minute song = {song_chunks} windows (25% overlap, as separate.py)")
    ref = None
    try:
        ref = json.load(open(os.path.join(HERE, "data", "sep_ref.json")))
    except Exception:
        log("no CI reference checksum in this build")
    tensor = OnnxTensor.createTensor(env, H.directFloats(x.tobytes()), jarray("J")(list(x.shape)))

    def attempt(label, threads, ep=None):
        log(f"--- {label}: building session (graph optimizations OFF, as the desktop app does on CPU)")
        opts = Opts()
        opts.setOptimizationLevel(OptLevel.NO_OPT)
        if ep is None:
            opts.setIntraOpNumThreads(threads)
        elif ep == "XNNPACK":
            if not any("XNNPACK" in p for p in avail):
                log(f"{label}: XNNPACK not available in this onnxruntime-android build")
                return None
            m = HashMap()
            m.put("intra_op_num_threads", str(threads))
            opts.addXnnpack(m)
            opts.setIntraOpNumThreads(1)  # XNNPACK guidance: its own pool does the work
        elif ep == "NNAPI":
            if not any("NNAPI" in p for p in avail):
                log(f"{label}: NNAPI not available in this onnxruntime-android build")
                return None
            opts.addNnapi()
            opts.setIntraOpNumThreads(threads)
        t0 = time.perf_counter()
        sess = env.createSession(model, opts)
        log(f"{label}: session in {time.perf_counter() - t0:.1f} s, {mem_str()}")
        ins = list(sess.getInputNames().toArray())
        outs = list(sess.getOutputNames().toArray())
        oname = "stems" if "stems" in outs else outs[0]
        log(f"{label}: inputs {ins} outputs {outs}")
        feeds = Collections.singletonMap(ins[0], tensor)
        per = []
        for run in range(1 if ep else 2):
            t = time.perf_counter()
            res = sess.run(feeds, Collections.singleton(oname))
            dt = time.perf_counter() - t
            out = cast(OnnxTensor, res.get(0))
            shape = list(out.getInfo().getShape())
            L = int(shape[-1])
            per_stem = int(shape[-2]) * L if len(shape) >= 2 else L
            st = H.stats(out, sepinput.VOCALS * per_stem, (sepinput.VOCALS + 1) * per_stem)
            res.close()
            per.append(dt)
            log(f"{label} run {run + 1}: {dt:.2f} s per chunk, threads={threads}, out {oname} {shape}, "
                f"checksum all={st[0]:.4f} vocals={st[1]:.4f} max|x|={st[2]:.4f}, {mem_str()}, "
                f"battery {battery()}")
            if ref:
                rel = abs(st[1] - ref["vocals_sum"]) / max(abs(ref["vocals_sum"]), 1e-6)
                log(f"{label}: CI reference (onnxruntime {ref.get('ort')} on x86) vocals={ref['vocals_sum']:.4f}, "
                    f"all={ref['all_sum']:.4f}; relative diff {rel:.2e}")
        best = min(per)
        song = best * song_chunks
        log(f"RESULT {label}: {best:.2f} s/chunk, x real time {best / 7.8:.2f}; "
            f"4-minute song ~ {song / 60:.1f} min ({song_chunks} chunks); {mem_str()}")
        sess.close()
        opts.close()
        gc.collect()
        return best

    results = {}
    tries = [("CPU threads=4", 4, None), ("CPU threads=8", 8, None),
             ("XNNPACK threads=4", 4, "XNNPACK"), ("NNAPI", 4, "NNAPI")]
    for label, threads, ep in tries:
        if ep == "NNAPI":
            log("NNAPI next: if the app dies here, NNAPI crashed natively on this model (that is the result)")
        try:
            r = attempt(label, threads, ep)
            if r is not None:
                results[label] = r
        except BaseException as e:
            log(f"{label} FAILED: {e!r}")
            if "OutOfMemory" in repr(e):
                break
    tensor.close()
    if results:
        k = min(results, key=results.get)
        song = results[k] * song_chunks / 60
        verdict = "GO (< 8 min)" if song < 8 else ("hand off to the computer (> 20 min)" if song > 20 else "borderline")
        log(f"SEPARATION SUMMARY: best {k} {results[k]:.2f} s/chunk -> 4-min song {song:.1f} min: {verdict}")


# ---------------------------------------------------------------- word times

def ensure_attn_model():
    """Whisper tiny exported in CI with scripts/whisper/export-onnx-with-attention.py (sherpa-onnx v2.0.3),
    shipped in the APK under assets/whisper_attn and copied to files/ on first use."""
    d = os.path.join(HOME, "models", "whisper-tiny-attn")
    marker = os.path.join(d, ".complete")
    if os.path.exists(marker):
        return d
    ctx = app_context()
    names = [str(n) for n in ctx.getAssets().list("whisper_attn")]
    log(f"APK assets/whisper_attn: {names}")
    if not any(n.endswith("decoder.int8.onnx") for n in names):
        raise RuntimeError("this APK has no attention-export model (CI export step failed?)")
    os.makedirs(d, exist_ok=True)
    H = _help()
    for n in names:
        b = H.copyAsset(ctx, "whisper_attn/" + n, os.path.join(d, n))
        log(f"  copied {n} ({int(b) / 1e6:.1f} MB)")
    open(marker, "w").close()
    return d


def words_from_tokens(toks, ts, durs):
    words = []
    for i, t in enumerate(toks):
        s = ts[i]
        e = s + (durs[i] if i < len(durs) else 0.0)
        if t.startswith(" ") or not words:
            words.append([t.strip(), s, e])
        else:
            words[-1][0] += t
            words[-1][2] = max(words[-1][2], e)
    return [w for w in words if w[0]]


def job_words():
    from java import jclass
    d = ensure_attn_model()
    try:
        info = json.load(open(os.path.join(d, "info.json")))
        log(f"CI export: {info.get('export')}")
        log(f"CI check (sherpa-onnx 2.0.3 on x86 Linux): {info.get('ci_words')}")
    except Exception as e:
        log(f"no info.json: {e!r}")
    enc = os.path.join(d, "tiny-encoder.int8.onnx")
    dec = os.path.join(d, "tiny-decoder.int8.onnx")
    tok = os.path.join(d, "tiny-tokens.txt")
    # Evidence: the decoder's outputs, read with onnxruntime-android (cross_attention_weights expected).
    try:
        Env = jclass("ai.onnxruntime.OrtEnvironment")
        env = Env.getEnvironment()
        sess = env.createSession(dec, jclass("ai.onnxruntime.OrtSession$SessionOptions")())
        log(f"decoder outputs: {list(sess.getOutputNames().toArray())}")
        sess.close()
    except Exception as e:
        log(f"could not list decoder outputs: {e!r}")
    samples, names = load_clip(ensure_whisper("tiny"))
    dur = len(samples) / 16000
    log(f"clip: {names} = {dur:.1f} s")
    sherpa_onnx = import_sherpa()
    threads = min(4, os.cpu_count() or 2)
    t0 = time.perf_counter()
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=enc, decoder=dec, tokens=tok, language="", task="transcribe",
        num_threads=threads, enable_token_timestamps=True)
    t1 = time.perf_counter()
    log(f"model load {t1 - t0:.2f} s ({mem_str()})")
    s = rec.create_stream()
    s.accept_waveform(16000, samples)
    rec.decode_stream(s)
    r = s.result
    dt = time.perf_counter() - t1
    log(f"decode {dt:.2f} s for {dur:.1f} s audio, RTF {dt / dur:.3f}, threads={threads}, {mem_str()}")
    log(f"text: {r.text}")
    toks = list(r.tokens or [])
    ts = list(r.timestamps or [])
    durs = list(getattr(r, "durations", []) or [])
    if not ts:
        log(f"NO token timestamps ({len(toks)} tokens): the decoder lacks attention outputs or sherpa ignored them")
        return
    words = words_from_tokens(toks, ts, durs)
    log(f"{len(toks)} tokens with times -> {len(words)} words; first 15:")
    for w, a, e in words[:15]:
        log(f"  {a:6.2f}-{e:6.2f}  {w}")
    log(f"WORD TIMES: OK on device via sherpa-onnx token timestamps (cross-attention DTW)")


def job_onnx():
    import numpy as np
    from java import cast, jarray, jclass
    model = os.path.join(HERE, "data", "tiny.onnx")
    ref = json.load(open(os.path.join(HERE, "data", "tiny_ref.json")))
    Env = jclass("ai.onnxruntime.OrtEnvironment")
    Opts = jclass("ai.onnxruntime.OrtSession$SessionOptions")
    OnnxTensor = jclass("ai.onnxruntime.OnnxTensor")
    ByteBuffer = jclass("java.nio.ByteBuffer")
    ByteOrder = jclass("java.nio.ByteOrder")
    Collections = jclass("java.util.Collections")
    env = Env.getEnvironment()
    log(f"ORT libs mapped: {ort_maps()}")
    try:
        log(f"onnxruntime-android version {env.getVersion()}")
    except Exception:
        pass
    t0 = time.perf_counter()
    sess = env.createSession(model, Opts())
    log(f"session created in {time.perf_counter() - t0:.3f} s; inputs {list(sess.getInputNames().toArray())}")
    x = np.asarray(ref["input"], dtype=np.float32)
    bb = ByteBuffer.allocateDirect(x.nbytes).order(ByteOrder.nativeOrder())
    bb.put(x.tobytes())
    bb.rewind()
    shape = jarray("J")(list(x.shape))
    tensor = OnnxTensor.createTensor(env, bb.asFloatBuffer(), shape)
    feeds = Collections.singletonMap(ref["input_name"], tensor)
    times = []
    out = None
    for _ in range(20):
        t = time.perf_counter()
        res = sess.run(feeds)
        ot = cast(OnnxTensor, res.get(0))
        fb = ot.getFloatBuffer()
        arr = jarray("F")(fb.remaining())
        fb.get(arr)
        out = np.array(arr, dtype=np.float32)
        res.close()
        times.append(time.perf_counter() - t)
    log(f"20 runs: total {sum(times) * 1000:.1f} ms, first {times[0] * 1000:.2f} ms, "
        f"median {sorted(times)[10] * 1000:.2f} ms")
    log(f"output checksum {float(out.sum()):.6f} (numpy reference from CI {ref['checksum']:.6f}), "
        f"max abs diff {float(np.abs(out - np.asarray(ref['output'], dtype=np.float32).ravel()).max()):.2e}")
    tensor.close()
    sess.close()


def _try_run(label, argv):
    try:
        t = time.perf_counter()
        p = subprocess.run(argv, capture_output=True, text=True, timeout=10)
        log(f"{label}: rc={p.returncode} in {(time.perf_counter() - t) * 1000:.1f} ms, "
            f"stdout={p.stdout.strip()!r} stderr={p.stderr.strip()[:200]!r}")
        return p.returncode == 0
    except Exception as e:
        log(f"{label}: FAILED {e!r}")
        return False


def job_subprocess():
    ctx = app_context()
    libdir = str(ctx.getApplicationInfo().nativeLibraryDir)
    exe = os.path.join(libdir, "libhello.so")
    log(f"nativeLibraryDir={libdir}")
    try:
        log(f"contents: {sorted(os.listdir(libdir))}")
    except Exception as e:
        log(f"listdir failed: {e!r}")
    log(f"libhello.so exists={os.path.exists(exe)} X_OK={os.access(exe, os.X_OK)}")
    ok = _try_run("subprocess.run(libhello.so)", [exe, "from-python"])
    try:
        from java import jclass
        PB = jclass("java.lang.ProcessBuilder")
        pb = PB(exe, "from-java")
        pb.redirectErrorStream(True)
        proc = pb.start()
        reader = jclass("java.io.BufferedReader")(jclass("java.io.InputStreamReader")(proc.getInputStream()))
        line = reader.readLine()
        log(f"ProcessBuilder(libhello.so): rc={proc.waitFor()} stdout={line!r}")
    except Exception as e:
        log(f"ProcessBuilder: FAILED {e!r}")
    # Control: a copy in the writable home folder (expected to be blocked on API 29+).
    try:
        copy = os.path.join(HOME, "hello_copy")
        shutil.copy(exe, copy)
        os.chmod(copy, 0o755)
        _try_run("subprocess.run(copy in HOME, expected to fail)", [copy])
    except Exception as e:
        log(f"copy test: {e!r}")
    _try_run("subprocess.run(/system/bin/sh -c 'echo $$')", ["/system/bin/sh", "-c", "echo sh-pid $$"])
    log("VERDICT: bundled executables " + ("CAN" if ok else "CANNOT") + " be launched with subprocess")


JOBS = {"python": job_python, "transcribe": job_transcribe, "transcribe_base": job_transcribe_base,
        "transcribe_turbo": job_transcribe_turbo, "separate": job_separate, "words": job_words,
        "onnx": job_onnx, "subprocess": job_subprocess}


JOB_T0 = {}


def _awake(on):
    try:
        log(str(_help().keepAwake(app_context(), on)))
    except Exception as e:
        log(f"wake lock: {e!r}")


def heartbeat():
    """One line every 10 s while a job runs, so a screen-off test shows whether anything paused."""
    while True:
        time.sleep(10)
        if RUNNING:
            now = time.perf_counter()
            jobs = ", ".join(f"{j} {now - JOB_T0.get(j, now):.0f}s" for j in sorted(RUNNING))
            log(f"tick: {jobs}; {mem_str()}; battery {battery()}")


def start_job(name):
    """Jobs run as threads of the Python interpreter that KmService (the foreground service) owns,
    with a partial wake lock held while any job runs."""
    if name not in JOBS:
        return "unknown job"
    if name in RUNNING:
        return "already running"
    first = not RUNNING
    RUNNING.add(name)
    JOB_T0[name] = time.perf_counter()

    def runner():
        if first:
            _awake(True)
        log(f"=== {name} started; battery {battery()}; {mem_str()}")
        t0 = time.perf_counter()
        try:
            JOBS[name]()
            log(f"=== {name} done in {time.perf_counter() - t0:.2f} s; battery {battery()}; {mem_str()}")
        except BaseException:
            log(f"=== {name} FAILED\n{traceback.format_exc()}")
        finally:
            RUNNING.discard(name)
            if not RUNNING:
                _awake(False)

    threading.Thread(target=runner, daemon=True, name=f"job-{name}").start()
    return "started"


# ---------------------------------------------------------------- HTTP

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>KM proof</title><style>
body{font-family:sans-serif;margin:12px;background:#111;color:#eee}
h1{font-size:22px;margin:4px 0 10px}
#btns{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
button{font-size:20px;min-height:64px;border-radius:12px;border:0;background:#2b6cb0;color:#fff}
button:active{background:#1a4a80}
#info{font-size:14px;background:#222;padding:8px;border-radius:8px;margin:10px 0;white-space:pre-wrap}
#log{font:13px monospace;background:#000;padding:8px;border-radius:8px;white-space:pre-wrap;
word-break:break-word;min-height:40vh}
</style></head><body>
<h1>KM proof</h1>
<div id="btns">
<button onclick="run('python')">Python</button>
<button onclick="run('transcribe')">Transcribe</button>
<button onclick="run('transcribe_base')">Transcribe (base)</button>
<button onclick="run('transcribe_turbo')">Transcribe (turbo)</button>
<button onclick="run('separate')">Separate</button>
<button onclick="run('words')">Word times</button>
<button onclick="run('onnx')">ONNX</button>
<button onclick="run('subprocess')">Subprocess</button>
<button onclick="copyLog()" style="background:#555">Copy log</button>
</div>
<div id="info">loading device info...</div>
<div id="log"></div>
<script>
const T=new URLSearchParams(location.search).get('t');let n=0;
async function api(p){const r=await fetch(p+(p.includes('?')?'&':'?')+'t='+T,{method:'POST'});return r.json()}
async function run(j){const r=await api('/api/run/'+j);if(r.status!=='started')add('['+j+'] '+r.status)}
function add(s){const l=document.getElementById('log');l.textContent+=s+'\\n';window.scrollTo(0,document.body.scrollHeight)}
function copyLog(){const t=document.getElementById('info').textContent+'\\n'+document.getElementById('log').textContent;
navigator.clipboard.writeText(t).then(()=>add('(log copied)'),()=>add('(copy failed: select the text by hand)'))}
async function poll(){try{const r=await api('/api/log?since='+n);for(const s of r.lines)add(s);n=r.next}catch(e){}
setTimeout(poll,700)}
api('/api/info').then(i=>{document.getElementById('info').textContent=Object.entries(i).map(([k,v])=>k+': '+v).join('\\n')});
poll();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _route(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if q.get("t", [""])[0] != TOKEN:
            return self._send(403, '{"error":"bad token"}')
        if u.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if u.path == "/api/info":
            return self._send(200, json.dumps(device_info()))
        if u.path == "/api/log":
            since = int(q.get("since", ["0"])[0])
            with LOG_LOCK:
                lines = LOG[since:]
                nxt = len(LOG)
            return self._send(200, json.dumps({"lines": lines, "next": nxt}))
        if u.path.startswith("/api/run/"):
            return self._send(200, json.dumps({"status": start_job(u.path[9:])}))
        return self._send(404, '{"error":"not found"}')

    do_GET = _route
    do_POST = _route


def start(token):
    """Called from KmService. Returns the port."""
    global TOKEN
    TOKEN = str(token)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    threading.Thread(target=heartbeat, daemon=True, name="heartbeat").start()
    log(f"server on 127.0.0.1:{port}, Python {sys.version.split()[0]}, build 0.4-proof (versionCode 4); "
        f"battery {battery()}")
    return port
