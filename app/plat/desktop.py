"""Windows, Mac (and Linux for development): today's code behind the platform interfaces (plat/base.py). Engines
(faster-whisper, onnxruntime, sounddevice) are imported inside the methods that use them, never at import."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .base import Facts, Hooks, Mic, ML, Paths, Platform, Procs, Tools

APP = Path(__file__).resolve().parent.parent  # app/
EXE = ".exe" if os.name == "nt" else ""
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class DesktopPaths(Paths):
    """The install folder and the data folder next to it (LYRICARDS_ROOT / _DATA / _MODELS / _USER_TOOLS move them),
    exactly as 1.10's paths.py."""
    def __init__(self, environ=None):
        e = os.environ if environ is None else environ
        self.APP = APP
        self.ROOT = Path(e.get("LYRICARDS_ROOT") or APP.parent)
        self.DATA = Path(e.get("LYRICARDS_DATA") or self.ROOT / "data")
        self.MODELS = Path(e.get("LYRICARDS_MODELS") or self.ROOT / "models")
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
            "VOCAL_MODEL": models / "vocals" / "htdemucs_ft_vocals_fp16weights.onnx",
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


def make(name="desktop"):
    paths = DesktopPaths()
    return Platform(name=name, paths=paths, tools=DesktopTools(paths), procs=Procs(), ml=ML(), mic=Mic(),
                    facts=Facts(), hooks=Hooks())
