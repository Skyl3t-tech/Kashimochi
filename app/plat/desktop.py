"""Windows, Mac (and Linux for development): today's code behind the platform interfaces (plat/base.py). Engines
(faster-whisper, onnxruntime, sounddevice) are imported inside the methods that use them, never at import."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from .base import shipped_or, Device, Facts, Handle, Hooks, Mic, NotAvailable, Paths, Platform, Procs, ToolResult, Tools

APP = Path(__file__).resolve().parent.parent  # app/
EXE = ".exe" if os.name == "nt" else ""
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def home_folder(environ=None, platform=None):
    """2.0's own folder for the library and models (spec §4), outside the install folder:
    Windows %LOCALAPPDATA%\\<DATA_ID>, Mac ~/Library/Application Support/<MAC_DATA_FOLDER> (<OLD_DATA_ID> there is
    1.10's library, only read: libmove.py), Linux $XDG_DATA_HOME/<DATA_ID>. While 0.5.1's library is still in its folder
    (<OLD_DATA_ID>, homemove.py), that folder."""
    from appname import DATA_ID, MAC_DATA_FOLDER, OLD_DATA_ID
    e = os.environ if environ is None else environ
    platform = platform or sys.platform
    if platform == "win32":
        base = Path(e.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform == "darwin":
        return Path.home() / "Library" / "Application Support" / MAC_DATA_FOLDER
    else:
        base = Path(e.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    old, new = base / OLD_DATA_ID, base / DATA_ID
    waiting = (old / "data" / "library.db").exists() and not (new / "data" / "library.db").exists()
    return old if waiting else new


def old_home_folder(environ=None, platform=None):
    """(the folder of 0.5.0 and 0.5.1, today's), for homemove.carry_over; None on a Mac, where the name was right."""
    from appname import DATA_ID, OLD_DATA_ID
    if (platform or sys.platform) == "darwin":
        return None
    base = home_folder(environ, platform).parent
    return base / OLD_DATA_ID, base / DATA_ID


class DesktopPaths(Paths):
    """The install folder, and the data and models folders.
    - 1.10's layout, exactly as its paths.py, when the environment names the folders (LYRICARDS_ROOT / _DATA / _MODELS;
      the Mac launcher, the tests, the [dev] copy) or when the install folder already holds a data folder (a 1.10
      install, a developer's checkout): an existing library is never left behind.
    - Otherwise 2.0's layout (spec §4): <home_folder()>/data and /models, so uninstalling or reinstalling never touches
      the library. A 1.10 library is then offered to be copied in (libmove.py)."""
    def __init__(self, environ=None, platform=None):
        e = os.environ if environ is None else environ
        self.APP = APP
        self.ROOT = Path(e.get("LYRICARDS_ROOT") or APP.parent)
        legacy = bool(e.get("LYRICARDS_ROOT") or e.get("LYRICARDS_DATA")) or (self.ROOT / "data").is_dir()
        self.layout = "1.10" if legacy else "2.0"
        base = self.ROOT if legacy else home_folder(e, platform)
        self.DATA = Path(e.get("LYRICARDS_DATA") or base / "data")
        self.MODELS = Path(e.get("LYRICARDS_MODELS") or base / "models")
        # on a Mac the app bundle isn't written to: tools that update themselves (yt-dlp) are kept here instead
        self.USER_TOOLS = Path(e["LYRICARDS_USER_TOOLS"]) if e.get("LYRICARDS_USER_TOOLS") else None

    def app(self):
        return self.APP

    def data(self):
        return self.DATA

    def models(self):
        return self.MODELS

    def cache(self):
        return self.DATA / "cache"

    def temp(self):
        return Path(tempfile.gettempdir())

    def exports(self):
        return None

    def named(self):
        root, data, models = self.ROOT, self.DATA, self.MODELS
        try:  # which build this copy is (build.txt, written by the Mac builds: "mac-intel", "mac-legacy"; empty otherwise)
            flavour = (root / "build.txt").read_text(encoding="utf-8").strip()
        except OSError:
            flavour = ""
        return {
            "APP": self.APP, "ROOT": root, "DATA": data, "TOOLS": root / "tools", "DICTS": root / "dicts", "MODELS": models,
            "USER_TOOLS": self.USER_TOOLS, "GPU_LIBS": root / "gpu",
            "AUDIO": data / "audio", "CLIPS": data / "clips", "COVERS": data / "covers",
            "VOCAL_MODEL": shipped_or(self.APP, models, "vocals", "htdemucs_ft_vocals_fp16weights.onnx"),
            "WEB": self.APP / "web", "EXTRA_DICTS": data / "dicts", "PARTIAL": data / "partial",
            "INCOMING": data / "incoming",  # files sent by the window or a phone, until the call that uses them (infra/uploads.py)
            "VOCALS_DIR": data / "vocals",
            "FONTS_DIR": data / "fonts",  # lyrics fonts, downloaded the first time they're picked
            "TAKES_DIR": data / "takes",  # your singing: the mixed take (.m4a), your voice alone, and a .json about it
            "MEANINGS_DIR": data / "meanings",  # dictionaries with meanings in other languages than English (<lang>-<base>.db)
            "KARAOKE_DIR": data / "karaoke",  # songs without the singer (.m4a), and their videos with that sound (.mp4)
            "RESTORE": data / "restore-pending",
            "BUILD_FLAVOUR": flavour,
        }


class DesktopTools(Tools):
    def __init__(self, paths):
        self.folders = [f for f in (paths.USER_TOOLS, paths.ROOT / "tools") if f]

    def tool(self, name):
        for folder in self.folders:
            if (folder / (name + EXE)).exists():
                return str(folder / (name + EXE))
        return name  # from the system's PATH

    def ffmpeg(self):
        return self.tool("ffmpeg")

    def ytdlp(self):
        return [self.tool("yt-dlp")]

    def js_runtime(self):
        deno = self.tool("deno")
        found = deno if os.path.isabs(deno) else shutil.which(deno)
        return ("deno", found) if found else None

    def env(self):
        e = dict(os.environ)
        e["PATH"] = os.pathsep.join([str(f) for f in self.folders] + [e.get("PATH", "")])
        e["PYTHONIOENCODING"] = "utf-8"
        e["PYTHONUTF8"] = "1"
        return e

    def python(self):
        """python.exe next to the running interpreter (pythonw.exe can't print to a pipe)."""
        py = Path(sys.executable)
        if py.name.lower() == "pythonw.exe":
            py = py.with_name("python.exe")
        return str(py)


def kill_tree(pid):
    """Ends a process and everything it started: on Windows the whole tree (taskkill /T), elsewhere its process group
    (each child is started in a group of its own). A process that's already gone is not an error."""
    if not pid:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, creationflags=NO_WINDOW,
                       stdin=subprocess.DEVNULL, timeout=15)
        return
    try:
        os.killpg(pid, signal.SIGKILL)  # the group it leads (started with a session of its own)
    except OSError:
        pass
    try:
        os.kill(pid, signal.SIGKILL)  # and the process itself, if it doesn't lead a group
    except OSError:
        pass


def _group():
    """Popen arguments that give the child a process group of its own (so a Stop reaches its children too)."""
    if os.name == "nt":
        return {"creationflags": NO_WINDOW}
    return {"start_new_session": True}


def _step_back(pid):
    """A heavy step gives way to what the person is doing (V, 22 Dec: a song played slowed down): on Mac and Linux its
    priority goes down once it runs; Windows is told when it starts (spawn)."""
    if os.name != "nt":
        try:
            os.setpriority(os.PRIO_PROCESS, pid, 5)
        except OSError:
            pass


class ProcHandle(Handle):
    """A child process started by DesktopProcs. Also answers the Popen calls 1.10's code makes on what it keeps in
    Api.active (kill, poll), so a Stop ends the child's own children too (yt-dlp's ffmpeg, Whisper's workers)."""
    def __init__(self, procs, popen, on_line=None):
        self._procs, self.popen, self.pid, self._on_line = procs, popen, popen.pid, on_line
        self.stopped = False
        self.stdout = popen.stdout

    def lines(self):
        """The child's output, line by line (without the line end), until it closes it."""
        if self.popen.stdout is None:
            return
        for line in self.popen.stdout:
            yield line.rstrip("\r\n")

    def wait(self, timeout=None):
        if self._on_line:
            on_line, self._on_line = self._on_line, None
            for line in self.lines():
                on_line(line)
        try:
            return self.popen.wait(timeout)
        finally:
            if self.popen.returncode is not None:
                self._procs._forget(self)

    def poll(self):
        code = self.popen.poll()
        if code is not None:
            self._procs._forget(self)
        return code

    def alive(self):
        return self.popen.poll() is None

    @property
    def returncode(self):
        return self.popen.returncode

    def stop(self, wait=3.0):
        """Ends the process tree, then waits up to `wait` seconds for the process to be gone."""
        self.stopped = True
        # elsewhere than Windows the group is ended even when its first process has ended: a child it left is in it
        if self.popen.poll() is None or os.name != "nt":
            try:
                kill_tree(self.pid)
            except Exception:
                pass
        if self.popen.poll() is None:
            try:
                self.popen.kill()  # in case the tree kill couldn't reach it
            except OSError:
                pass
        try:
            self.popen.wait(wait)
        except subprocess.TimeoutExpired:
            pass
        self._procs._forget(self)

    kill = stop  # 1.10's code calls p.kill() on what it keeps in Api.active


class DesktopProcs(Procs):
    in_process = False

    def __init__(self, tools):
        self.tools = tools
        self._live, self._lock = set(), threading.Lock()

    def _forget(self, h):
        with self._lock:
            self._live.discard(h)

    def run(self, argv, *, timeout=None, input=None, binary=False, cwd=None, env=None):
        """A tool, to its end: ToolResult(code, out, err). On timeout the whole tree is ended and
        subprocess.TimeoutExpired is raised, as subprocess.run does."""
        text = {} if binary else {"text": True, "encoding": "utf-8", "errors": "replace"}
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                             env=self.tools.env() if env is None else env, cwd=cwd, **text, **_group())
        h = ProcHandle(self, p)
        with self._lock:
            self._live.add(h)
        try:
            out, err = p.communicate(input=input, timeout=timeout)
        except subprocess.TimeoutExpired:
            h.stop()
            p.communicate()
            raise
        except BaseException:
            h.stop()
            raise
        finally:
            self._forget(h)
        return ToolResult(p.returncode, out, err)

    def spawn(self, argv, *, on_line=None, cwd=None, env=None, merge=True, background=False):
        """A tool whose output is read while it runs: iterate handle.lines(), or give on_line and call handle.wait().
        merge: its errors come in the same lines (else they stay in handle.popen.stderr).
        background: below the app's own priority, so playing a song stays smooth (its children start the same way)."""
        group = _group()
        if background and os.name == "nt":
            group["creationflags"] |= subprocess.BELOW_NORMAL_PRIORITY_CLASS
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge else subprocess.PIPE,
                             stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                             env=self.tools.env() if env is None else env, cwd=cwd, **group)
        if background:
            _step_back(p.pid)
        h = ProcHandle(self, p, on_line)
        with self._lock:
            self._live.add(h)
        return h

    # the heavy steps' own processes (F10): kind -> builds the command line from the step's options
    WORKERS = {
        # transcribe.py AUDIO LANG MODEL DEVICE OUT_JSON PARENT_PID PARTIAL_JSON
        "transcribe": lambda a: ["transcribe.py", a["audio"], a.get("lang") or "auto", a["model"], a.get("device") or "auto",
                                 a["out"], str(os.getpid()), *([a["partial"]] if a.get("partial") else [])],
        # separate.py IN VOICE_FLAC MODEL DEVICE PARENT_PID [MUSIC VOICE_HQ]
        "separate": lambda a: ["separate.py", a["src"], a["voice"], a["model"], a.get("device") or "auto", str(os.getpid()),
                               *([a["music"], a["sing"]] if a.get("music") else [])],
        # keyshift.py IN OUT SEMITONES PARENT_PID (F11)
        "keyshift": lambda a: ["keyshift.py", a["src"], a["out"], str(int(a["semi"])), str(os.getpid())],
        # songmatch.py ITEMS_JSON OUT_JSONL PARENT_PID (F06: a big library's fingerprints)
        "prints": lambda a: ["songmatch.py", a["items"], a["out"], str(os.getpid())],
        # align_run.py JOB_JSON OUT_JSON PARENT_PID (F15: lyric timing)
        "align": lambda a: ["align_run.py", a["job"], a["out"], str(os.getpid())],
    }

    def start_worker(self, kind, args, ctx=None, *, on_line=None):
        """A heavy step in its own process, so a crash (or a graphics-card problem) can't take the app down: the same
        scripts, command lines and output lines as 1.10 ("@@ fraction eta text", errors "!! text"). With ctx (a job's
        context) the job's Stop reaches it. args["threads"] sets LYRICARDS_THREADS; args["script"] runs another script
        of the app's folder (tests)."""
        if kind in self.WORKERS:
            script, *rest = self.WORKERS[kind](args)
        elif kind == "script":
            script, rest = args["script"], list(args.get("argv") or [])
        else:
            raise NotAvailable(f"There's no step called {kind}.")
        path = Path(script) if Path(script).is_absolute() else APP / script
        env = self.tools.env()
        if args.get("threads"):
            env["LYRICARDS_THREADS"] = str(args["threads"])
        h = self.spawn([self.tools.python(), str(path), *[str(x) for x in rest]], on_line=on_line, env=env, background=True)
        if ctx is not None:
            ctx.track(h)
        return h

    def stop_all(self, wait=3.0):
        """The app is closing: every child still running is ended (with its own children)."""
        with self._lock:
            live = list(self._live)
        t = time.time()
        for h in live:
            h.stop(wait=max(0.1, wait - (time.time() - t)))


def _meminfo():
    """Linux (and Android): /proc/meminfo in bytes."""
    out = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, _, v = line.partition(":")
            parts = v.split()
            if parts and parts[0].isdigit():
                out[k.strip()] = int(parts[0]) * (1024 if len(parts) > 1 and parts[1].lower() == "kb" else 1)
    except OSError:
        pass
    return out


def _windows_memory():
    import ctypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return 0, 0
    return int(m.ullTotalPhys), int(m.ullAvailPhys)


def _mac(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


class DesktopFacts(Facts):
    """What this computer is: read once (device) or now (free memory). Never raises: unknown values are 0."""
    def __init__(self, paths):
        self.paths, self._dev = paths, None

    def device(self):
        if self._dev is None:
            import platform
            osname = {"win32": "windows", "darwin": "mac"}.get(sys.platform, sys.platform)
            try:
                total = self._total()
            except Exception:
                total = 0
            gpu = (self.paths.ROOT / "gpu").is_dir() and any((self.paths.ROOT / "gpu").glob("nvidia/*"))
            self._dev = Device(osname, platform.machine().lower(), total, os.cpu_count() or 1, bool(gpu),
                               self.paths.named()["BUILD_FLAVOUR"])
        return self._dev

    def _total(self):
        if os.name == "nt":
            return _windows_memory()[0]
        if sys.platform == "darwin":
            return int(_mac(["sysctl", "-n", "hw.memsize"]).strip() or 0)
        return _meminfo().get("MemTotal", 0)

    def ram_available(self):
        try:
            if os.name == "nt":
                return _windows_memory()[1]
            if sys.platform == "darwin":  # free + inactive + speculative pages
                out = _mac(["vm_stat"])
                size = int((out.split("page size of")[1].split()[0]) if "page size of" in out else 4096)
                pages = 0
                for line in out.splitlines():
                    if line.startswith(("Pages free", "Pages inactive", "Pages speculative")):
                        pages += int(line.split(":")[1].strip().rstrip("."))
                return pages * size
            return _meminfo().get("MemAvailable", 0)
        except Exception:
            return 0


class DesktopMic(Mic):
    """The microphone runs in its own process (audio_engine.Engine, decision 0006); unchanged in R2."""
    def available(self):
        import importlib.util
        return importlib.util.find_spec("sounddevice") is not None

    def open(self, emit=None):
        if not self.available():
            raise NotAvailable("The microphone part isn't installed with this copy of the app.")
        import audio_engine
        return audio_engine.Engine(emit or (lambda kind, **kw: None))


def make(name="desktop"):
    paths = DesktopPaths()
    tools = DesktopTools(paths)
    from .desktop_ml import DesktopML
    from . import desktop_speech
    return Platform(name=name, paths=paths, tools=tools, procs=DesktopProcs(tools), ml=DesktopML(paths), mic=DesktopMic(),
                    facts=DesktopFacts(paths), hooks=Hooks(), speech=desktop_speech.DesktopSpeech())
