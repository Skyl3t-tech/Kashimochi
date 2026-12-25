"""The built-in translator ("Built-in (works offline)"): Tencent's Hy-MT2-1.8B translation model (Apache-2.0), run by
llama.cpp's own server program (llama-server, MIT). Nothing to set up: the first translation downloads both into the
models folder (about 1.1 GB), checked like every download (F45: https only, size and SHA-256), resumed if cut off.

    rt = Runtime(spawn=..., track=ctx.track)   # one model load for a whole batch of lines
    rt.start(); rt.translate(texts, "ja", "fr", check=ctx.check); rt.stop()

Why a separate program and not llama-cpp-python: PyPI ships llama-cpp-python as source only (a compiler on the
user's computer), and its wheels are tied to one Python version (the [dev] copy runs on 1.10's Python). llama.cpp
publishes ready-made llama-server builds for Windows (x64, arm64) and macOS (arm64, Intel) with a SHA-256 for each file,
so nothing is added to the installer and nothing is compiled. It runs in its own process: the window stays responsive,
and a Stop ends it. On Android (V, 23 Dec: the backup when there's no online service) it's llama.cpp's own Android build,
packed in the APK's native-library folder by android/tools/prepare.py: the only place a phone lets an app run a program
from. Only the model is downloaded there.
"""
import json
import os
import platform as _pf
import re
import socket
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from infra import log, fs, net
from paths import MODELS

DIR = MODELS / "builtin-mt"
ENGINE_DIR = DIR / "engine"

# the model: pinned to one commit of Tencent's repository, with the size and SHA-256 Hugging Face publishes for it
MODEL_REPO = "tencent/Hy-MT2-1.8B-GGUF"
MODEL_COMMIT = "6c541cd9ceb0f6ae60efb2c29fb597a498203db1"
MODEL_FILE = "Hy-MT2-1.8B-Q4_K_M.gguf"
MODEL_URL = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_COMMIT}/{MODEL_FILE}"
MODEL_SHA256 = "dc5f44fcf1fa496ee7ad725982c0c8c553a4de00259b53af84c4b89fb0c06699"
MODEL_SIZE = 1133080448

# the engine: llama.cpp's latest release, the build for this computer; its SHA-256 is GitHub's digest of the file
RELEASE_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10"  # newest first
ASSETS = {  # (sys.platform, machine) -> the release file's name
    ("win32", "x64"): r"^llama-b\d+-bin-win-cpu-x64\.zip$",
    ("win32", "arm64"): r"^llama-b\d+-bin-win-cpu-arm64\.zip$",
    ("darwin", "arm64"): r"^llama-b\d+-bin-macos-arm64\.(zip|tar\.gz)$",
    ("darwin", "x64"): r"^llama-b\d+-bin-macos-x64\.(zip|tar\.gz)$",
}
SERVER = "llama-server.exe" if sys.platform == "win32" else "llama-server"

# the model card's settings (huggingface.co/tencent/Hy-MT2-1.8B, "Inference and Deployment"); no system prompt
DECODING = {"temperature": 0.7, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05}
CTX = 4096
PHONE_API = 28  # Android 9: what llama.cpp builds its Android programs for (the app itself runs from 8)
PHONE_CTX = 2048  # (a line at a time: a smaller window, less memory)
# the card's language names: English names in English prompts, Chinese names in Chinese prompts
NAMES_EN = {"en": "English", "fr": "French", "es": "Spanish", "ja": "Japanese", "ko": "Korean", "zh": "Chinese",
            "zh-Hans": "Chinese", "zh-Hant": "Traditional Chinese"}
NAMES_ZH = {"en": "英语", "fr": "法语", "es": "西班牙语", "ja": "日语", "ko": "韩语", "zh": "中文", "zh-Hans": "中文",
            "zh-Hant": "繁体中文"}
LANGS = set(NAMES_EN)


class MTError(Exception):
    """Shown to the user as it is."""


def machine():
    m = (os.environ.get("PROCESSOR_ARCHITEW6432") or _pf.machine() or "").lower()
    return "arm64" if m in ("arm64", "aarch64") else "x64" if m in ("amd64", "x86_64", "x64") else m


def supported():
    """Windows and macOS with a llama.cpp build for them, and an Android app that has it inside."""
    from plat import NAME
    if NAME == "android":
        return phone_server() is not None
    return NAME == "desktop" and (sys.platform, machine()) in ASSETS


def model_path():
    return DIR / MODEL_FILE


# the engine the installers put inside the app (V, 22 Dec: shipped, not downloaded at first use; build/fetch_llama.py)
SHIPPED_ENGINE = Path(__file__).resolve().parent / "engines" / "llama"


def android_api():
    """The Android version this phone runs, as its API level; 0 when it isn't known. (sys.getandroidapilevel() is
    the oldest one this Python was built for, the same on every phone.)"""
    ver = getattr(_pf, "android_ver", None)
    return ver().api_level if ver else 0


def phone_server():
    """Android: the program among the app's native libraries (plat/android.py). None on a computer, or in a build of
    the app without it."""
    from plat import NAME, P
    if NAME != "android" or 0 < android_api() < PHONE_API:
        return None
    try:
        return Path(P.tools.tool("llama-server"))
    except Exception:  # NotAvailable
        return None


def phone_env(server):
    """Its libraries are beside it, under their own names; Android's loader has to be told."""
    return {**os.environ, "LD_LIBRARY_PATH": str(server.parent)}


def server_path():
    """The engine's program, wherever the release put it in its archive: the app's own copy first."""
    phone = phone_server()
    if phone:
        return phone
    for d in (SHIPPED_ENGINE, ENGINE_DIR):
        if d.exists():
            for p in sorted(d.rglob(SERVER)):
                if p.is_file():
                    return p
    return ENGINE_DIR / SERVER


# tests: a stand-in engine ([python, script]) used in place of llama-server
SERVER_CMD = None


def installed():
    return model_path().exists() and (SERVER_CMD is not None or server_path().exists())


def partial():
    """Bytes of the model already downloaded by a download that was cut off (the app closed, the internet went)."""
    p = model_path().with_name(model_path().name + ".part")
    try:
        return p.stat().st_size if not model_path().exists() else 0
    except OSError:
        return 0


def status():
    return {"supported": supported(), "installed": installed(), "model": model_path().exists(),
            "engine": SERVER_CMD is not None or server_path().exists(), "size": MODEL_SIZE, "partial": partial()}


def engine_source():
    """(url, sha256, size) of the llama.cpp build for this computer. MTError when GitHub gives no SHA-256 (F45)."""
    pattern = ASSETS.get((sys.platform, machine()))
    if not pattern:
        raise MTError("The built-in translator isn't available on this computer.")
    try:
        rels = net.fetch_json(RELEASE_API, headers={"Accept": "application/vnd.github+json"})
    except (OSError, ValueError) as e:
        raise MTError(f"Couldn't reach GitHub to get the translator's engine ({e}). Check your internet connection.")
    if isinstance(rels, dict):  # (one release, as /releases/latest gives)
        rels = [rels]
    # the newest release that has this computer's file with its SHA-256 (V, 19 Dec: the newest one can be published
    # before all its files are, or without their checksums yet)
    seen = []
    for rel in rels or []:
        if rel.get("draft"):  # (llama.cpp's builds can be marked pre-release: they're used too)
            continue
        for a in rel.get("assets") or []:
            if re.match(pattern, a.get("name") or ""):
                d = (a.get("digest") or "").lower()
                if d.startswith("sha256:"):
                    return a["browser_download_url"], d[7:], a.get("size") or None
                seen.append(a.get("name"))
    log.say("translator", f"no engine file with a SHA-256 for {pattern} in {len(rels or [])} releases (seen: {seen[:3]}; "
            f"first: {str([(r.get('tag_name'), r.get('prerelease'), len(r.get('assets') or [])) for r in (rels or [])[:3]])[:300]}; "
            f"answer: {str(rels)[:200] if not isinstance(rels, list) or not rels else ''})")
    raise MTError("The translator's engine can't be checked right now, so it isn't installed. Try again later.")


_lock = threading.Lock()


def install(progress=None, check=None):
    """Downloads what's missing: the engine (a few tens of MB), then the model (1.1 GB). progress(fraction, text, eta).
    One install at a time (a second caller waits, then finds it done)."""
    with _lock:
        if not supported():
            raise MTError("The built-in translator isn't available on this computer.")
        DIR.mkdir(parents=True, exist_ok=True)
        if SERVER_CMD is None and not server_path().exists():
            _install_engine(progress, check)
        if not model_path().exists():
            _download(MODEL_URL, model_path(), MODEL_SHA256, MODEL_SIZE, 0.05, 1.0, "Downloading the translator",
                      progress, check)
        if progress:
            progress(1.0, "The built-in translator is ready.", -1)


def _download(url, dest, sha, size, lo, hi, what, progress, check):
    t0 = time.time()

    def report(done, total):
        if check:
            check()
        if progress and total:
            f, spent = done / total, time.time() - t0
            rate = done / spent if spent > 0 else 0
            progress(lo + (hi - lo) * f, f"{what}: {done / 1e9:.2f} of {total / 1e9:.2f} GB",
                     (total - done) / rate if rate > 0 and spent > 3 else -1)
    try:
        net.download(url, dest, sha256=sha, size=size, progress=report)
    except net.BadDownload as e:
        raise MTError(f"The download isn't the published file ({e}). Try again later.")
    except (OSError, ValueError) as e:
        raise MTError(f"Couldn't download the built-in translator ({e}). It picks up where it stopped next time.")


def _install_engine(progress, check):
    url, sha, size = engine_source()
    name = url.rsplit("/", 1)[1]
    part = DIR / ("engine" + (".zip" if name.endswith(".zip") else ".tar.gz"))
    _download(url, part, sha, size, 0.0, 0.05, "Downloading the translator's engine", progress, check)
    if progress:
        progress(0.05, "Unpacking the translator's engine…", -1)
    tmp = DIR / "unpack"
    fs.delete(tmp)
    try:
        if part.name.endswith(".zip"):
            with zipfile.ZipFile(part) as z:
                z.extractall(tmp)
        else:
            with tarfile.open(part) as t:
                try:
                    t.extractall(tmp, filter="data")
                except TypeError:  # an older Python without filters
                    t.extractall(tmp)
    except Exception as e:
        fs.delete(part)
        fs.delete(tmp)
        raise MTError(f"The engine's download was damaged ({e}); try again.")
    fs.delete(ENGINE_DIR)
    fs.move(tmp, ENGINE_DIR)
    fs.delete(part)
    if sys.platform != "win32":
        for p in ENGINE_DIR.rglob("*"):
            if p.is_file():
                os.chmod(p, 0o755)


def remove():
    fs.delete(DIR)


def prompt(text, source, target):
    """The model card's "default translation" prompt: in Chinese when Chinese is one of the two languages."""
    if source == "zh" or target in ("zh", "zh-Hans", "zh-Hant"):
        return f"将以下文本翻译为{NAMES_ZH.get(target, '英语')}，注意只需要输出翻译后的结果，不要额外解释：\n\n{text}"
    return (f"Translate the following text into {NAMES_EN.get(target, 'English')}. Note that you should only output "
            f"the translated result without any additional explanation:\n\n{text}")


def clean(answer):
    """The model's answer as a translation: no thinking block, no surrounding quotes or blank lines."""
    t = re.sub(r"<think>.*?</think>", "", answer or "", flags=re.S).strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'“”「」":
        t = t[1:-1].strip()
    return t


def _free_port():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


class Runtime:
    """llama-server with the model loaded, on a free port of this computer, for one batch of lines.
    spawn(argv, on_line=...) starts it (the platform's P.procs.spawn); track(handle) hands it to the job, so a Stop
    ends it."""

    def __init__(self, spawn, track=None, threads=0):
        self.spawn, self.track, self.threads = spawn, track, threads
        self.proc, self.port, self.log = None, 0, []

    def argv(self):
        cmd = list(SERVER_CMD) if SERVER_CMD is not None else [str(server_path())]
        cmd += ["-m", str(model_path()), "--host", "127.0.0.1", "--port", str(self.port), "-c", str(PHONE_CTX if phone_server() else CTX), "-np", "1"]
        threads = self.threads
        if phone_server():  # two cores stay free for the window and its sound, and no more memory than a line needs
            threads = threads or max(1, min(6, (os.cpu_count() or 4) - 2))
            cmd += ["-b", "512", "--cache-ram", "0", "--no-webui"]
        if threads:
            cmd += ["-t", str(threads)]
        return cmd

    def start(self, wait=180, check=None):
        if not installed():
            raise MTError("The built-in translator isn't downloaded yet.")
        self.port = _free_port()
        phone = phone_server()
        self.proc = self.spawn(self.argv(), on_line=self._line, **({"env": phone_env(phone)} if phone else {}))
        if self.track:
            self.track(self.proc)
        threading.Thread(target=self._drain, daemon=True).start()
        t0 = time.time()
        while time.time() - t0 < wait:
            if check:
                check()
            if self._health():
                return self
            if not self._alive():
                raise MTError("The built-in translator stopped as it started: " + (" ".join(self.log[-3:])[-300:] or
                                                                                    "no message"))
            time.sleep(0.3)
        self.stop()
        raise MTError("The built-in translator is taking too long to start.")

    def _line(self, line):
        self.log = (self.log + [line])[-20:]

    def _drain(self):
        try:
            self.proc.wait()  # reads its output (on_line) until it ends
        except Exception:
            pass

    def _alive(self):
        a = getattr(self.proc, "alive", None)
        return a() if a else self.proc.poll() is None

    def _health(self):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                return r.status == 200
        except (OSError, ValueError):
            return False

    def translate_one(self, text, source, target):
        if not text.strip():
            return ""
        body = {"messages": [{"role": "user", "content": prompt(text, source, target)}], "stream": False,
                "max_tokens": min(2048, 64 + 4 * len(text)), **DECODING}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions", json.dumps(body).encode("utf-8"),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                res = json.loads(r.read())
        except (OSError, ValueError) as e:
            if not self._alive():
                raise MTError("The built-in translator stopped while translating. Try again.")
            raise MTError(f"The built-in translator didn't answer ({e}).")
        msg = ((res.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        return clean(msg)

    def translate(self, texts, source, target, check=None, progress=None):
        """One translation per text, in order (an empty text stays empty)."""
        out = []
        for i, t in enumerate(texts):
            if check:
                check()
            out.append(self.translate_one(t, source, target))
            if progress:
                progress((i + 1) / max(1, len(texts)))
        return out

    def stop(self):
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            (getattr(p, "stop", None) or p.kill)()
        except Exception:
            pass

