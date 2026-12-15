import os
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("LYRICARDS_ROOT") or APP.parent)
DATA = Path(os.environ.get("LYRICARDS_DATA") or ROOT / "data")
TOOLS = ROOT / "tools"
DICTS = ROOT / "dicts"
MODELS = Path(os.environ.get("LYRICARDS_MODELS") or ROOT / "models")
# on a Mac the app bundle isn't written to: tools that update themselves (yt-dlp) are kept here instead
USER_TOOLS = Path(os.environ["LYRICARDS_USER_TOOLS"]) if os.environ.get("LYRICARDS_USER_TOOLS") else None
GPU_LIBS = ROOT / "gpu"
AUDIO = DATA / "audio"
CLIPS = DATA / "clips"
COVERS = DATA / "covers"
VOCAL_MODEL = MODELS / "vocals" / "htdemucs_ft_vocals_fp16weights.onnx"
WEB = APP / "web"
EXTRA_DICTS = DATA / "dicts"
PARTIAL = DATA / "partial"
INCOMING = DATA / "incoming"  # files sent by the window or a phone, until the call that uses them (infra/uploads.py)
VOCALS_DIR = DATA / "vocals"
FONTS_DIR = DATA / "fonts"  # lyrics fonts, downloaded the first time they're picked
TAKES_DIR = DATA / "takes"  # your singing: the mixed take (.m4a), your voice alone, and a .json about it
MEANINGS_DIR = DATA / "meanings"  # dictionaries with meanings in other languages than English (<lang>-<base>.db)
KARAOKE_DIR = DATA / "karaoke"  # songs without the singer (.m4a), and their videos with that sound (.mp4)
RESTORE = DATA / "restore-pending"
EXE = ".exe" if os.name == "nt" else ""
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# which build this copy is (build.txt, written by the Mac builds: "mac-intel", "mac-legacy"; empty otherwise)
try:
    BUILD_FLAVOUR = (ROOT / "build.txt").read_text(encoding="utf-8").strip()
except OSError:
    BUILD_FLAVOUR = ""


def tool(name):
    for folder in (USER_TOOLS, TOOLS):
        if folder and (folder / (name + EXE)).exists():
            return str(folder / (name + EXE))
    return name


def env():
    e = dict(os.environ)
    e["PATH"] = os.pathsep.join([str(f) for f in (USER_TOOLS, TOOLS) if f] + [e.get("PATH", "")])
    e["PYTHONIOENCODING"] = "utf-8"
    e["PYTHONUTF8"] = "1"
    return e


def python():
    """python.exe next to the running interpreter (pythonw.exe can't print to a pipe)."""
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe":
        py = py.with_name("python.exe")
    return str(py)
