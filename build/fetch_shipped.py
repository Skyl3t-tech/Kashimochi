"""What the installers carry inside the app instead of downloading it at first use (V, 22 Dec; free-km
ship-with-installer.md):

    python build/fetch_shipped.py common <app dir> [cache dir]
        the voice separation model (HT-Demucs ft vocals ONNX, MIT; checked against its SHA-256 in
        app/features/models/downloads.py) into <app>/models/vocals/, and the Latin lyrics fonts (Google Fonts, OFL;
        Permanent Marker Apache-2.0; app/lyric_fonts.py "en") into <app>/lyric-fonts/<key>.ttf
    python build/fetch_shipped.py llama <win-x64|macos-arm64|macos-x64> <app dir>
        llama.cpp's server (MIT), the newest release with this build's file and GitHub's SHA-256 of it (the same choice
        app/builtin_mt.py makes at first use), unpacked into <app>/engines/llama/

Reads the app's own constants from its source files (no app import: that would set up its folders). Needs no
packages; GH_TOKEN (or GITHUB_TOKEN) is used for GitHub's API when set.
"""
import ast
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS_BASE = "https://raw.githubusercontent.com/google/fonts/main/"


def constants(path, names):
    """Top-level NAME = <literal> assignments of a source file."""
    out = {}
    for node in ast.parse(Path(path).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in names:
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "kashimochi-build", **(headers or {})})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def vocals(app, cache):
    c = constants(ROOT / "app/features/models/downloads.py", {"VOCAL_MODEL_URL", "VOCAL_MODEL_SHA256", "VOCAL_MODEL_SIZE"})
    name = c["VOCAL_MODEL_URL"].rsplit("/", 1)[1]
    kept = Path(cache) / name if cache else None
    if kept and kept.is_file() and sha256(kept.read_bytes()) == c["VOCAL_MODEL_SHA256"]:
        data = kept.read_bytes()
        print("voice model: from the cache")
    else:
        data = get(c["VOCAL_MODEL_URL"])
        if len(data) != c["VOCAL_MODEL_SIZE"] or sha256(data) != c["VOCAL_MODEL_SHA256"]:
            sys.exit(f"voice model: size {len(data)} / SHA-256 {sha256(data)} don't match downloads.py")
        if kept:
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_bytes(data)
    out = Path(app) / "models" / "vocals" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"voice model: {out} ({len(data)} bytes, SHA-256 ok)")


def lyric_fonts(app):
    src = (ROOT / "app/lyric_fonts.py").read_text(encoding="utf-8")
    en = src[src.index('"en": ['):]
    fonts = re.findall(r'_f\("(\w+)", "[^"]*", "[^"]*", "([^"]+\.ttf)"', en)
    if len(fonts) < 5:
        sys.exit(f"lyrics fonts: only {len(fonts)} found in app/lyric_fonts.py")
    out = Path(app) / "lyric-fonts"
    out.mkdir(parents=True, exist_ok=True)
    for key, file in fonts:
        data = get(FONTS_BASE + file)
        if data[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
            sys.exit(f"lyrics fonts: {file} isn't a font file")
        (out / f"{key}.ttf").write_bytes(data)
        folder = file.rsplit("/", 1)[0]
        lic = "LICENSE.txt" if folder.startswith("apache/") else "OFL.txt"  # each font's licence goes with it
        (out / f"{key}-{lic}").write_bytes(get(FONTS_BASE + folder + "/" + lic))
        print(f"lyrics font {key}: {len(data)} bytes, with its {lic}")


def llama(target, app):
    plat_key = {"win-x64": ("win32", "x64"), "macos-arm64": ("darwin", "arm64"), "macos-x64": ("darwin", "x64")}[target]
    pattern = constants(ROOT / "app/builtin_mt.py", {"ASSETS"})["ASSETS"][plat_key]
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    h = {"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {tok}"} if tok else {})}
    rels = json.loads(get("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10", h))
    for rel in rels:
        if rel.get("draft"):
            continue
        for a in rel.get("assets") or []:
            d = (a.get("digest") or "").lower()
            if re.match(pattern, a.get("name", "")) and d.startswith("sha256:"):
                data = get(a["browser_download_url"])
                if sha256(data) != d[7:]:
                    sys.exit(f"llama.cpp: {a['name']} doesn't match GitHub's SHA-256")
                out = Path(app) / "engines" / "llama"
                shutil.rmtree(out, ignore_errors=True)
                out.mkdir(parents=True)
                if a["name"].endswith(".zip"):
                    zipfile.ZipFile(io.BytesIO(data)).extractall(out)
                else:
                    tarfile.open(fileobj=io.BytesIO(data)).extractall(out, filter="data")
                if not target.startswith("win"):
                    for p in out.rglob("*"):
                        if p.is_file():
                            p.chmod(0o755)
                server = "llama-server.exe" if target.startswith("win") else "llama-server"
                if not any(out.rglob(server)):
                    sys.exit(f"llama.cpp: no {server} in {a['name']}")
                (out / "LICENSE-llama.cpp.txt").write_bytes(get("https://raw.githubusercontent.com/ggml-org/llama.cpp/master/LICENSE"))
                (out / "SOURCE.txt").write_text(f"{a['browser_download_url']}\nsha256:{d[7:]}\nlicence: MIT (ggml-org/llama.cpp)\n")
                print(f"llama.cpp: {rel.get('tag_name')} {a['name']} ({len(data)} bytes, SHA-256 ok)")
                return
    sys.exit(f"llama.cpp: no file matching {pattern} with a SHA-256 in the last {len(rels)} releases")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["common"] and len(a) in (2, 3):
        vocals(a[1], a[2] if len(a) == 3 else None)
        lyric_fonts(a[1])
    elif a[:1] == ["llama"] and len(a) == 3:
        llama(a[1], a[2])
    else:
        sys.exit(__doc__)
