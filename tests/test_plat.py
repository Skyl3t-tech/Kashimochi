"""The platform layer (app/plat): which platform is picked, Python's own `platform` module still found, and paths.py
giving every name it gave in 1.10 with the same values."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

import kmtest

APP = kmtest.ROOT / "app"

# 1.10.2's paths.py names, and how each was made (ROOT, DATA, MODELS from the environment)
OLD_NAMES = ["APP", "ROOT", "DATA", "TOOLS", "DICTS", "MODELS", "USER_TOOLS", "GPU_LIBS", "AUDIO", "CLIPS", "COVERS",
             "VOCAL_MODEL", "WEB", "EXTRA_DICTS", "PARTIAL", "INCOMING", "VOCALS_DIR", "FONTS_DIR", "TAKES_DIR",
             "MEANINGS_DIR", "KARAOKE_DIR", "RESTORE", "EXE", "NO_WINDOW", "BUILD_FLAVOUR", "tool", "env", "python"]


def old_values(e):
    """The values as 1.10.2's paths.py worked them out (copied from that file's formulas)."""
    root = Path(e.get("LYRICARDS_ROOT") or APP.parent)
    data = Path(e.get("LYRICARDS_DATA") or root / "data")
    models = Path(e.get("LYRICARDS_MODELS") or root / "models")
    return {"APP": APP, "ROOT": root, "DATA": data, "TOOLS": root / "tools", "DICTS": root / "dicts", "MODELS": models,
            "USER_TOOLS": Path(e["LYRICARDS_USER_TOOLS"]) if e.get("LYRICARDS_USER_TOOLS") else None,
            "GPU_LIBS": root / "gpu", "AUDIO": data / "audio", "CLIPS": data / "clips", "COVERS": data / "covers",
            "VOCAL_MODEL": models / "vocals" / "htdemucs_ft_vocals_fp16weights.onnx", "WEB": APP / "web",
            "EXTRA_DICTS": data / "dicts", "PARTIAL": data / "partial", "INCOMING": data / "incoming",
            "VOCALS_DIR": data / "vocals", "FONTS_DIR": data / "fonts", "TAKES_DIR": data / "takes",
            "MEANINGS_DIR": data / "meanings", "KARAOKE_DIR": data / "karaoke", "RESTORE": data / "restore-pending"}


def child(code, **env):
    """Runs code in a fresh Python with app/ first on the path (as the app runs), returns its output."""
    e = {k: v for k, v in os.environ.items() if not k.startswith(("LYRICARDS_", "KM_PLATFORM"))}
    e.update(env)
    p = subprocess.run([sys.executable, "-c", code], cwd=str(APP), env=e, capture_output=True, text=True, timeout=60)
    if p.returncode:
        raise AssertionError(p.stderr)
    return p.stdout.strip()


class PickTest(unittest.TestCase):
    def test_env_override(self):
        import plat
        self.assertEqual(plat.pick({"KM_PLATFORM": "android"}, "win32"), "android")
        self.assertEqual(plat.pick({"KM_PLATFORM": "fake"}, "linux"), "fake")
        self.assertEqual(plat.pick({"KM_PLATFORM": "DESKTOP"}, "android"), "desktop")
        self.assertEqual(plat.pick({}, "android"), "android")
        self.assertEqual(plat.pick({"ANDROID_ROOT": "/system"}, "linux"), "android")
        self.assertEqual(plat.pick({}, "win32"), "desktop")
        self.assertEqual(plat.pick({"KM_PLATFORM": "nonsense"}, "darwin"), "desktop")

    def test_env_override_in_a_real_start(self):
        self.assertEqual(child("import plat; print(plat.P.name)", KM_PLATFORM="fake"), "fake")
        self.assertEqual(child("import plat; print(plat.P.name)", KM_PLATFORM="android"), "android")
        self.assertEqual(child("import plat; print(plat.P.name)"), "android" if sys.platform == "android" else "desktop")

    def test_python_platform_module_is_the_real_one(self):
        out = child("import platform, plat, paths; print(platform.__file__); print(platform.system())")
        where, system = out.splitlines()
        self.assertNotIn(str(APP), str(Path(where).resolve()))
        self.assertTrue(system)


class PathsTest(unittest.TestCase):
    def test_every_old_name_is_there(self):
        import paths
        for name in OLD_NAMES:
            self.assertTrue(hasattr(paths, name), name)

    def test_same_values_as_1_10(self):
        for env in ({}, {"LYRICARDS_ROOT": "/x/root", "LYRICARDS_USER_TOOLS": "/x/tools"},
                    {"LYRICARDS_DATA": "/x/data", "LYRICARDS_MODELS": "/x/models"}):
            code = ("import paths, json; print(json.dumps({n: (str(getattr(paths, n)) if getattr(paths, n) is not None else None)"
                    f" for n in {sorted(old_values({}))!r}}}))")
            import json
            got = json.loads(child(code, **env))
            want = {k: (str(v) if v is not None else None) for k, v in old_values(env).items()}
            self.assertEqual(got, want, env)

    def test_tools_and_env(self):
        import paths
        self.assertEqual(paths.tool("no-such-tool-here"), "no-such-tool-here")
        e = paths.env()
        self.assertEqual(e["PYTHONUTF8"], "1")
        self.assertEqual(e["PYTHONIOENCODING"], "utf-8")
        self.assertTrue(e["PATH"].startswith(str(paths.TOOLS)) or e["PATH"].startswith(str(paths.USER_TOOLS)))
        self.assertTrue(Path(paths.python()).name.lower().startswith("python"))
        self.assertNotEqual(Path(paths.python()).name.lower(), "pythonw.exe")


if __name__ == "__main__":
    unittest.main()
