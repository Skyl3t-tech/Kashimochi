"""Android: the folders Kotlin gives at start. In R2 only the shape is here: everything that needs the phone (sherpa-onnx,
the Java bridge, the bundled ffmpeg) comes in R4/R5 and raises NotAvailable until then. Imports cleanly on a computer
(every Android-only import is inside a function), so the tests check it on Linux."""
from pathlib import Path

from .base import Facts, Hooks, Mic, ML, NotAvailable, Paths, Platform, Procs, Tools

_CONFIG = {}


def configure(**folders):
    """Called once by Kotlin before the server starts: app, data, models, cache, exports (absolute folder paths)."""
    _CONFIG.update({k: Path(v) for k, v in folders.items() if v})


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
    def tool(self, name):
        raise NotAvailable(f"{name} isn't on this phone yet.")

    def ffmpeg(self):
        raise NotAvailable("ffmpeg isn't on this phone yet.")

    def ytdlp(self):
        raise NotAvailable("Downloading from links isn't on this phone yet.")

    def env(self):
        import os
        return dict(os.environ)


def make(name="android"):
    return Platform(name=name, paths=AndroidPaths(), tools=AndroidTools(), procs=Procs(), ml=ML(), mic=Mic(),
                    facts=Facts(), hooks=Hooks())
