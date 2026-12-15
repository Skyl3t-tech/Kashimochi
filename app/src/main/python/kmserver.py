"""km-proof: local HTTP server + test jobs, started by KmService through Chaquopy."""

import json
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
WHISPER_SIZES = {"tiny": 116, "base": 208}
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


def ensure_whisper(size="tiny"):
    name = f"sherpa-onnx-whisper-{size}"
    url = WHISPER_URL.format(size)
    mdir = os.path.join(HOME, "models")
    d = os.path.join(mdir, name)
    marker = os.path.join(d, ".complete")
    if os.path.exists(marker):
        return d
    os.makedirs(mdir, exist_ok=True)
    arc = os.path.join(mdir, name + ".tar.bz2")
    if not os.path.exists(arc):
        log(f"downloading {url} (~{WHISPER_SIZES.get(size, '?')} MB)")
        _download(url, arc)
    log("extracting (int8 models, tokens, test wavs only)")
    t0 = time.time()
    with tarfile.open(arc, "r:bz2") as tf:
        for m in tf:
            base = os.path.basename(m.name)
            if not m.isfile():
                continue
            if base.endswith(".int8.onnx") or base.endswith("tokens.txt") or base.endswith(".wav"):
                rel = m.name.split("/", 1)[1] if "/" in m.name else base
                out = os.path.join(d, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with tf.extractfile(m) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    open(marker, "w").close()
    os.remove(arc)
    log(f"extracted in {time.time() - t0:.1f} s: {sorted(os.listdir(d))}")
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


def _transcribe(size, token_run):
    d = ensure_whisper(size)
    samples, names = load_clip(d)
    dur = len(samples) / 16000
    log(f"clip: {names} = {dur:.1f} s")
    sherpa_onnx = import_sherpa()
    enc = os.path.join(d, f"{size}-encoder.int8.onnx")
    dec = os.path.join(d, f"{size}-decoder.int8.onnx")
    tok = os.path.join(d, f"{size}-tokens.txt")
    threads = min(4, os.cpu_count() or 2)

    def run(tag, **kw):
        tag = f"{size}/{tag}"
        t0 = time.perf_counter()
        rec = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=enc, decoder=dec, tokens=tok, language="", task="transcribe",
            num_threads=threads, **kw)
        t1 = time.perf_counter()
        log(f"[{tag}] model load {t1 - t0:.2f} s")
        s = rec.create_stream()
        s.accept_waveform(16000, samples)
        rec.decode_stream(s)
        _show_result(tag, s.result, time.perf_counter() - t1, dur, threads)

    run("segments", enable_segment_timestamps=True)
    if token_run:
        log("now trying token timestamps (needs a model exported with attention outputs; "
            "if the app dies here, that is the answer)")
        run("tokens", enable_token_timestamps=True)


def job_transcribe():
    _transcribe("tiny", token_run=True)


def job_transcribe_base():
    _transcribe("base", token_run=False)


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
        "onnx": job_onnx, "subprocess": job_subprocess}


def start_job(name):
    if name not in JOBS:
        return "unknown job"
    if name in RUNNING:
        return "already running"
    RUNNING.add(name)

    def runner():
        log(f"=== {name} started")
        t0 = time.perf_counter()
        try:
            JOBS[name]()
            log(f"=== {name} done in {time.perf_counter() - t0:.2f} s")
        except BaseException:
            log(f"=== {name} FAILED\n{traceback.format_exc()}")
        finally:
            RUNNING.discard(name)

    threading.Thread(target=runner, daemon=True).start()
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
    log(f"server on 127.0.0.1:{port}, Python {sys.version.split()[0]}")
    return port
