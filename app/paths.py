"""The app's folders and tools under the names the code has always used. The values come from the platform layer
(app/plat: P.paths, P.tools), so this file stays the same on every platform and its importers don't change."""
import os
import subprocess

from plat import P

_n = P.paths.named()
APP = _n["APP"]
ROOT = _n["ROOT"]
DATA = _n["DATA"]
TOOLS = _n["TOOLS"]
DICTS = _n["DICTS"]
MODELS = _n["MODELS"]
# on a Mac the app bundle isn't written to: tools that update themselves (yt-dlp) are kept here instead
USER_TOOLS = _n["USER_TOOLS"]
GPU_LIBS = _n["GPU_LIBS"]
AUDIO = _n["AUDIO"]
CLIPS = _n["CLIPS"]
COVERS = _n["COVERS"]
VOCAL_MODEL = _n["VOCAL_MODEL"]
WEB = _n["WEB"]
EXTRA_DICTS = _n["EXTRA_DICTS"]
PARTIAL = _n["PARTIAL"]
INCOMING = _n["INCOMING"]  # files sent by the window or a phone, until the call that uses them (infra/uploads.py)
VOCALS_DIR = _n["VOCALS_DIR"]
FONTS_DIR = _n["FONTS_DIR"]  # lyrics fonts, downloaded the first time they're picked
TAKES_DIR = _n["TAKES_DIR"]  # your singing: the mixed take (.m4a), your voice alone, and a .json about it
MEANINGS_DIR = _n["MEANINGS_DIR"]  # dictionaries with meanings in other languages than English (<lang>-<base>.db)
KARAOKE_DIR = _n["KARAOKE_DIR"]  # songs without the singer (.m4a), and their videos with that sound (.mp4)
RESTORE = _n["RESTORE"]
BUILD_FLAVOUR = _n["BUILD_FLAVOUR"]  # which build this copy is ("mac-intel", "mac-legacy"; empty otherwise)
EXE = ".exe" if os.name == "nt" else ""
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def tool(name):
    return P.tools.tool(name)


def env():
    return P.tools.env()


def python():
    """python.exe next to the running interpreter (pythonw.exe can't print to a pipe)."""
    return P.tools.python()
