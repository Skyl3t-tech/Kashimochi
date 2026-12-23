"""Android: the folders and programs the Android shell gives at start (android/, MainService.kt calls
main_android.start, which calls configure), and the platform layer's pieces for a phone (spec §2, §3):

- tools: ffmpeg, ffprobe and QuickJS are lib*.so programs in the app's native-library folder (the only place Android
  lets an app start programs from), run with subprocess as on a computer; yt-dlp is the pure-Python package, run as a
  thread (plat/inproc.py) and pointed at those programs;
- heavy steps: the same scripts as on a computer (transcribe.py, separate.py…), each run as a thread, one at a time
  (infra/jobs.py: one heavy slot on Android); Stop is a flag the step sees at its next progress line;
- speech and ONNX models: sherpa-onnx and onnxruntime-android (plat/android_ml.py);
- hooks: the foreground service's notification (title, progress, Stop) and the wake lock, through Kotlin's bridge.

Imports cleanly on a computer: every Android-only import (`java`, `sherpa_onnx`, `yt_dlp`) is inside a function, so the
tests check this file on Linux (tests/test_android.py).
"""
import os
from pathlib import Path

from .base import shipped_or, Device, Facts, Hooks, Mic, ML, NotAvailable, Paths, Platform
from .desktop import DesktopProcs, _meminfo
from . import inproc

_CONFIG = {}
_BRIDGE = {}  # Kotlin's object: jobStarted(title), jobProgress(title, fraction, eta_s), jobsIdle()
_STOP = []  # the function the notification's Stop button calls (main_android.stop_pressed)
APP = Path(__file__).resolve().parent.parent
YTDLP = "yt-dlp"  # the name tool() answers for yt-dlp: AndroidProcs runs it as a thread, never as a program


def configure(bridge=None, **folders):
    """data, models, cache, exports, native (the native-library folder): absolute paths. app defaults to the folder
    this file is in. bridge: Kotlin's hook object."""
    _CONFIG.update({k: Path(v) for k, v in folders.items() if v})
    if bridge is not None:
        _BRIDGE["it"] = bridge


def _folder(key):
    if key not in _CONFIG:
        raise NotAvailable("The app's folders aren't set up yet (the Android app gives them at start).")
    return _CONFIG[key]


class AndroidPaths(Paths):
    def app(self):
        return _CONFIG.get("app") or APP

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
        media = _CONFIG.get("media") or data  # audio, vocals, karaoke, clips… (the app's external folder when given)
        return {
            "APP": app, "ROOT": data, "DATA": data, "TOOLS": data / "tools", "DICTS": data / "dicts", "MODELS": models,
            "USER_TOOLS": None, "GPU_LIBS": data / "gpu",
            "AUDIO": media / "audio", "CLIPS": media / "clips", "COVERS": data / "covers",
            "VOCAL_MODEL": shipped_or(app, models, "vocals", "htdemucs_ft_vocals_fp16weights.onnx"),
            "WEB": app / "web", "EXTRA_DICTS": data / "dicts", "PARTIAL": data / "partial", "INCOMING": data / "incoming",
            "VOCALS_DIR": media / "vocals", "FONTS_DIR": data / "fonts", "TAKES_DIR": media / "takes",
            "MEANINGS_DIR": data / "meanings", "KARAOKE_DIR": media / "karaoke", "RESTORE": data / "restore-pending",
            "BUILD_FLAVOUR": "android",
        }


class AndroidTools:
    """Programs in the native-library folder: libffmpeg.so, libffprobe.so, libqjs.so (built by the Android workflow), and llama.cpp's
    libllama-server.so, the built-in translator's engine (android/tools/prepare.py llama)."""
    NATIVE = {"ffmpeg": "libffmpeg.so", "ffprobe": "libffprobe.so", "qjs": "libqjs.so", "quickjs": "libqjs.so",
              "llama-server": "libllama-server.so"}

    def _native(self, name):
        folder = _CONFIG.get("native")
        f = folder / self.NATIVE[name] if folder else None
        if not f or not f.exists():
            raise NotAvailable(f"{name} isn't in this build of the app.")
        return str(f)

    def tool(self, name):
        if name == "yt-dlp":
            return YTDLP
        if name in self.NATIVE:
            return self._native(name)
        raise NotAvailable(f"{name} isn't on the phone.")

    def ffmpeg(self):
        return self._native("ffmpeg")

    def ytdlp(self):
        return [YTDLP]

    def js_runtime(self):
        try:
            return ("quickjs", self._native("qjs"))
        except NotAvailable:
            return None

    def python(self):
        return None  # no child Python processes on Android: heavy steps are threads

    def env(self):
        return dict(os.environ)

    def ytdlp_args(self):
        """What yt-dlp needs on a phone besides the caller's arguments: where ffmpeg and QuickJS are (YouTube's
        challenges need a JavaScript runtime), and its cache in the app's own folder."""
        args = []
        try:
            args += ["--ffmpeg-location", self.ffmpeg()]
        except NotAvailable:
            pass
        js = self.js_runtime()
        if js:
            args += ["--no-js-runtimes", "--js-runtimes", f"quickjs:{js[1]}"]
        if "cache" in _CONFIG or "data" in _CONFIG:
            args += ["--cache-dir", str(AndroidPaths().cache() / "yt-dlp")]
        return args


class AndroidProcs(DesktopProcs):
    """Programs (ffmpeg…) as on a computer; yt-dlp and the heavy steps as threads (plat/inproc.py)."""
    in_process = True  # heavy steps run as threads in the app's one process

    def _ytdlp_argv(self, argv):
        rest, skip = [], False
        for a in argv[1:]:  # no browser sign-in to borrow on a phone
            if skip or a == "--cookies-from-browser":
                skip = not skip
                continue
            rest.append(a)
        return self.tools.ytdlp_args() + rest

    def run(self, argv, *, timeout=None, input=None, binary=False, cwd=None, env=None):
        if argv and argv[0] == YTDLP:
            return inproc.run_to_end(inproc.ytdlp_handle(self._ytdlp_argv(argv)), timeout)
        return super().run(argv, timeout=timeout, input=input, binary=binary, cwd=cwd, env=env)

    def spawn(self, argv, *, on_line=None, cwd=None, env=None, merge=True):
        if argv and argv[0] == YTDLP:
            return inproc.ytdlp_handle(self._ytdlp_argv(argv), on_line)
        return super().spawn(argv, on_line=on_line, cwd=cwd, env=env, merge=merge)

    def start_worker(self, kind, args, ctx=None, *, on_line=None):
        """The step's script, its command line as on a computer (DesktopProcs.WORKERS) without the parent's process
        number (watch_parent: the step can't outlive the app here), run as a thread."""
        if kind not in self.WORKERS:
            raise NotAvailable("This step isn't on the phone yet. Do it on a computer.")
        script, *rest = self.WORKERS[kind](args)
        me = str(os.getpid())
        rest = ["0" if a == me else a for a in rest]
        # two cores stay free for the window and its sound (all of them were taken: a song played slowed down)
        threads = args.get("threads")
        if threads:
            threads = max(1, min(int(threads), (os.cpu_count() or 4) - 2))
        h = inproc.script_handle(script, rest, on_line=on_line, threads=threads)
        if ctx is not None:
            ctx.track(h)
        return h


class AndroidML(ML):
    def transcriber(self, model, device="auto", threads=0):
        from .android_ml import SherpaTranscriber
        return SherpaTranscriber(model, threads)

    def onnx(self, model, *, device="cpu", threads=0, optimize=False, quiet=True):
        from .android_ml import BridgeSession
        return BridgeSession(model, threads=threads, optimize=optimize)

    def model_folder(self, name, report):
        """The Whisper model `name` for sherpa-onnx, downloaded the first time (transcribe.py calls this on a phone)."""
        from .android_ml import model_folder
        return model_folder(AndroidPaths().models(), name, report)

    def whisper_models(self):
        return ["turbo", "small", "base", "tiny"]


class AndroidMic(Mic):
    def available(self):
        return False

    def open(self, emit=None):
        raise NotAvailable("Singing with the microphone is on a computer for now.")


class AndroidFacts(Facts):
    """Android is Linux underneath: memory from /proc/meminfo (no Java needed)."""
    def __init__(self):
        self._dev = None

    def device(self):
        if self._dev is None:
            import platform
            self._dev = Device("android", platform.machine().lower(), _meminfo().get("MemTotal", 0), os.cpu_count() or 1,
                               False, "android")
        return self._dev

    def ram_available(self):
        return _meminfo().get("MemAvailable", 0)

    def ram_own(self):
        """This process's resident memory (VmRSS), in bytes; 0 when unknown."""
        try:
            with open("/proc/self/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            pass
        return 0


class AndroidHooks(Hooks):
    """Told to Kotlin (the notification and the wake lock) once it gave its bridge; nothing happens before."""
    def _call(self, name, *args):
        b = _BRIDGE.get("it")
        f = getattr(b, name, None) if b is not None else None
        if f:
            try:
                f(*args)
            except Exception:
                pass

    def job_started(self, title):
        self._call("jobStarted", str(title or ""))

    def job_progress(self, title, fraction, eta_s):
        self._call("jobProgress", str(title or ""), float(fraction or 0), int(eta_s if eta_s is not None else -1))

    def jobs_idle(self):
        self._call("jobsIdle")

    def on_stop_pressed(self, fn):
        _STOP[:] = [fn]


def stop_pressed():
    """The notification's Stop button (Kotlin calls main_android.stop_pressed, which calls this)."""
    for fn in list(_STOP):
        fn()


def make(name="android"):
    tools = AndroidTools()
    return Platform(name=name, paths=AndroidPaths(), tools=tools, procs=AndroidProcs(tools), ml=AndroidML(),
                    mic=AndroidMic(), facts=AndroidFacts(), hooks=AndroidHooks())
