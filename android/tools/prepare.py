"""Gets android/ ready for Gradle (the workflow runs it; a developer too, before building by hand).

    python android/tools/prepare.py models <release assets.json> <out whisper_models.json>
    python android/tools/prepare.py source [--beta] [--version-name 2.0.0-beta.N] [--manifest whisper_models.json]
    python android/tools/prepare.py wheels
    python android/tools/prepare.py kiwi

source: copies the shared app/ into app/src/main/python (Chaquopy's source folder; never committed), without what a
phone never uses (caches, the desktop window's start file, the design gallery); sets VERSION in the copy's version.py
to the beta's version name; writes the launcher label from app/appname.py (values/generated.xml); and copies the
Whisper manifest into plat/whisper_models.json.
models: from the GitHub listing of sherpa-onnx's "asr-models" release assets, the manifest of the Whisper archives a
phone may download: url, size and SHA-256 (GitHub's digest; for an older asset without one, the archive is downloaded
once here and hashed). The workflow keeps it in its cache (checked downloads, F45).
wheels: makes py3-none-any wheels of what PyPI has only as source: jieba, and PyYAML's pure-Python part (for genanki),
and Kiwi's model (Korean words).
kiwi: Kiwi's own Android library (Apache-2.0) from its GitHub release, into app/libs, checked against its SHA-256.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANDROID = ROOT / "android"
PY = ANDROID / "app" / "src" / "main" / "python"
SKIP_DIRS = {"__pycache__"}
SKIP_FILES = {"lyricards.pyw", "gallery.html", "gallery.js"}
KIWI = ("kiwi-android-v0.25.0.aar", "https://github.com/bab2min/Kiwi/releases/download/v0.25.0/kiwi-android-v0.25.0.aar",
        "552cdaaa2a918026a2ac66dacde202ca23f7e1433d219799809bda71ddbfc074")  # the same minor version as requirements.txt's kiwipiepy
WHISPER = ("tiny", "base", "small", "turbo")  # (medium and large-v3: too big for a phone)


def source(version_name=None, models=None, beta=False):
    if PY.exists():
        shutil.rmtree(PY)
    src = ROOT / "app"

    def ignore(folder, names):
        return [n for n in names if n in SKIP_DIRS or n in SKIP_FILES or n.endswith(".pyc")]
    shutil.copytree(src, PY, ignore=ignore)
    for name in ("THIRD_PARTY_NOTICES.md", "LICENSE"):  # Settings › Credits and licences reads them (features/support)
        shutil.copyfile(ROOT / name, PY / name)
    if version_name:
        v = PY / "version.py"
        text = v.read_text(encoding="utf-8")
        text, n = re.subn(r'^VERSION = "[^"]*"', f'VERSION = "{version_name}"', text, count=1, flags=re.M)
        if n != 1:
            sys.exit("version.py: no VERSION line")
        v.write_text(text, encoding="utf-8")
    sys.path.insert(0, str(src))
    import appname
    label = f"{appname.NAME} beta" if beta else appname.NAME
    res = ANDROID / "app" / "src" / "main" / "res" / "values"
    res.mkdir(parents=True, exist_ok=True)
    esc = label.replace("&", "&amp;").replace("<", "&lt;").replace("'", "\\'")
    (res / "generated.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <string name="app_name">{esc}</string>\n</resources>\n',
        encoding="utf-8")
    if models:
        shutil.copyfile(models, PY / "plat" / "whisper_models.json")
    print(f"app/ copied to {PY.relative_to(ROOT)} (label {label!r}, version {version_name or 'as in version.py'})")


def models(listing_file, out_file):
    import hashlib
    import urllib.request
    raw = json.loads(Path(listing_file).read_text(encoding="utf-8"))
    assets = raw.get("assets", raw) if isinstance(raw, dict) else raw
    out = {}
    for a in assets:
        m = re.fullmatch(r"sherpa-onnx-whisper-([\w.-]+)\.tar\.bz2", a.get("name", ""))
        if not m or m.group(1) not in WHISPER:
            continue
        digest = (a.get("digest") or "").removeprefix("sha256:")
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            h, n = hashlib.sha256(), 0
            with urllib.request.urlopen(a["browser_download_url"], timeout=120) as r:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    h.update(b)
                    n += len(b)
            if n != a["size"]:
                sys.exit(f"{a['name']}: {n} bytes, listed {a['size']}")
            digest = h.hexdigest()
        out[m.group(1)] = {"url": a["browser_download_url"], "size": a["size"], "sha256": digest}
        print(a["name"], a["size"], digest)
    missing = [w for w in ("tiny", "base", "small", "turbo") if w not in out]
    if missing:
        sys.exit(f"asr-models: no archive for {missing}")
    Path(out_file).write_text(json.dumps(out, indent=1), encoding="utf-8")


def wheels():
    out = ANDROID / "app" / "wheels" / "local"
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-binary", "jieba", "jieba==0.42.1",
                    "-w", str(out)], check=True)
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-binary", "kiwipiepy_model",
                    "kiwipiepy_model==0.25.0", "-w", str(out)], check=True)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--no-binary", ":all:", "PyYAML==6.0.2",
                        "-d", str(t)], check=True)
        sdist = next(t.glob("*.tar.gz"))
        shutil.unpack_archive(str(sdist), str(t / "x"))
        lib = next((t / "x").glob("*/lib/yaml"))
        proj = t / "proj"
        shutil.copytree(lib, proj / "yaml")
        (proj / "pyproject.toml").write_text(
            '[build-system]\nrequires = ["setuptools"]\nbuild-backend = "setuptools.build_meta"\n'
            '[project]\nname = "pyyaml_pure"\nversion = "6.0.2"\ndescription = "PyYAML 6.0.2, pure-Python part only (MIT)"\n'
            '[tool.setuptools]\npackages = ["yaml"]\n', encoding="utf-8")
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", str(proj), "-w", str(out)], check=True)
    print(sorted(p.name for p in out.iterdir()))


def kiwi():
    import hashlib
    import urllib.request
    name, url, want = KIWI
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != want:
        sys.exit(f"{name}: not the file expected")
    out = ANDROID / "app" / "libs"
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_bytes(data)
    print(f"{name}: {len(data)} bytes")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["source"]:
        vn = args[args.index("--version-name") + 1] if "--version-name" in args else None
        md = args[args.index("--manifest") + 1] if "--manifest" in args else None
        source(vn, md, "--beta" in args)
    elif args[:1] == ["models"]:
        models(args[1], args[2])
    elif args[:1] == ["wheels"]:
        wheels()
    elif args[:1] == ["kiwi"]:
        kiwi()
    else:
        sys.exit(__doc__)
