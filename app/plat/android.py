"""Android: the folders Kotlin gives at start, and the shapes of what comes later. In R2 only the shape is here:
everything that needs the phone (sherpa-onnx, the Java bridge to onnxruntime-android, the bundled ffmpeg and QuickJS,
the foreground service's notification and wake lock) comes in R4/R5 and raises NotAvailable until then.

Imports cleanly on a computer: every Android-only import (`java`, `sherpa_onnx`) is inside a function, so the tests
check this file on Linux. Kotlin calls configure(...) once, before the server starts."""
import os
from pathlib import Path

from .base import Device, Facts, Hooks, Mic, ML, NotAvailable, Paths, Platform, Procs, Tools

_CONFIG = {}
_BRIDGE = {}  # Kotlin's callbacks: started(title), progress(title, fraction, eta_s), idle(), and the Stop button


def configure(bridge=None, **folders):
    """app, data, models, cache, exports: absolute folder paths. bridge: an object with Kotlin's hook methods."""
    _CONFIG.update({k: Path(v) for k, v in folders.items() if v})
    if bridge is not None:
        _BRIDGE["it"] = bridge


def _folder(key):
    if key not in _CONFIG:
        raise NotAvailable("The app's folders aren't set up yet (the Android app gives them at start).")
    return _CONFIG[key]


class AndroidPaths(Paths):
    def app(self):
        return _folder("app")

    def data(self):
        return _folder("data")

    def models(self):
        return _CONFIG.get("models") or self.data() / "models"

    def cache(self):
        return _CONFIG.get("cache") or self.data() / "cache"

    def temp(self):
        return self.data() / "tmp"  # same volume as the library, so finished files are renamed into place

    def exports(self):
        return _CONFIG.get("exports")

    def named(self):
        app, data, models = self.app(), self.data(), self.models()
        return {
            "APP": app, "ROOT": data, "DATA": data, "TOOLS": data / "tools", "DICTS": data / "dicts", "MODELS": models,
            "USER_TOOLS": None, "GPU_LIBS": data / "gpu",
            "AUDIO": data / "audio", "CLIPS": data / "clips", "COVERS": data / "covers",
            "VOCAL_MODEL": models / "vocals" / "htdemucs_ft_vocals_fp16weights.onnx",
            "WEB": app / "web", "EXTRA_DICTS": data / "dicts", "PARTIAL": data / "partial", "INCOMING": data / "incoming",
            "VOCALS_DIR": data / "vocals", "FONTS_DIR": data / "fonts", "TAKES_DIR": data / "takes",
            "MEANINGS_DIR": data / "meanings", "KARAOKE_DIR": data / "karaoke", "RESTORE": data / "restore-pending",
            "BUILD_FLAVOUR": "android",
        }


class AndroidTools(Tools):
    """ffmpeg and QuickJS come as lib*.so files in the native-library folder (R4); yt-dlp is the pure-Python package."""
    def tool(self, name):
        raise NotAvailable(f"{name} isn't on this phone yet.")

    def ffmpeg(self):
        raise NotAvailable("ffmpeg isn't on this phone yet.")

    def ytdlp(self):
        raise NotAvailable("Downloading from links isn't on this phone yet.")

    def js_runtime(self):
        return None

    def python(self):
        return None  # no child Python processes on Android: heavy steps are threads

    def env(self):
        return dict(os.environ)


class AndroidProcs(Procs):
    in_process = True  # heavy steps run as threads in the app's one process

    def run(self, argv, *, timeout=None, input=None, binary=False):
        raise NotAvailable("Running programs isn't on this phone yet.")

    def spawn(self, argv, *, on_line=None, cwd=None, env=None, merge=True):
        raise NotAvailable("Running programs isn't on this phone yet.")

    def start_worker(self, kind, args, ctx=None, *, on_line=None):
        raise NotAvailable("This step can't run on this phone yet. Use the computer app for it.")


class AndroidML(ML):
    def transcriber(self, model, device="auto", threads=0):
        # R4: sherpa-onnx (the patched wheel) with the seek loop; imported here, never at the top of the file
        raise NotAvailable("Writing down lyrics on the phone comes in a later version.")

    def onnx(self, model, *, device="cpu", threads=0, optimize=False, quiet=True):
        # R4: onnxruntime-android through Chaquopy's `java` bridge, imported here, never at the top of the file
        raise NotAvailable("Voice separation on the phone comes in a later version.")

    def whisper_models(self):
        return []


class AndroidMic(Mic):
    def available(self):
        return False

    def open(self, emit=None):
        raise NotAvailable("Singing with the microphone isn't on the phone yet.")


class AndroidFacts(Facts):
    """Android is Linux underneath: memory from /proc/meminfo (no Java needed)."""
    def __init__(self):
        self._dev = None

    def device(self):
        if self._dev is None:
            from .desktop import _meminfo
            import platform
            self._dev = Device("android", platform.machine().lower(), _meminfo().get("MemTotal", 0), os.cpu_count() or 1,
                               False, "android")
        return self._dev

    def ram_available(self):
        from .desktop import _meminfo
        return _meminfo().get("MemAvailable", 0)


class AndroidHooks(Hooks):
    """Passed to Kotlin when it gave a bridge; nothing happens before (or on a computer)."""
    def _call(self, name, *args):
        b = _BRIDGE.get("it")
        f = getattr(b, name, None) if b is not None else None
        if f:
            try:
                f(*args)
            except Exception:
                pass

    def job_started(self, title):
        self._call("job_started", title)

    def job_progress(self, title, fraction, eta_s):
        self._call("job_progress", title, fraction, eta_s)

    def jobs_idle(self):
        self._call("jobs_idle")

    def on_stop_pressed(self, fn):
        self._call("on_stop_pressed", fn)


def make(name="android"):
    return Platform(name=name, paths=AndroidPaths(), tools=AndroidTools(), procs=AndroidProcs(), ml=AndroidML(),
                    mic=AndroidMic(), facts=AndroidFacts(), hooks=AndroidHooks())
