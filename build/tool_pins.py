"""The tools the installers carry (yt-dlp, ffmpeg, deno), pinned: build/tools.json gives each file's URL (a fixed
version, never "latest") and SHA-256 (review 22 Dec point 12).

    python build/tool_pins.py find                 newest versions with their SHA-256, as tools.json (Tool pins workflow)
    python build/tool_pins.py get <name> <out>     downloads one file of tools.json and checks it (make_stage.ps1,
                                                   make_mac.sh); exits with an error when the SHA-256 differs
"""
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

PINS = Path(__file__).resolve().parent / "tools.json"


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "kashimochi-build", **(headers or {})})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read(), r.geturl()


def gh_latest(repo):
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    h = {"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {tok}"} if tok else {})}
    return json.loads(get(f"https://api.github.com/repos/{repo}/releases/latest", h)[0])


def pin(url):
    data, final = get(url)
    return {"url": final, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def find():
    out = {}
    yt = gh_latest("yt-dlp/yt-dlp")
    for name, asset in (("yt-dlp-win", "yt-dlp.exe"), ("yt-dlp-mac", "yt-dlp_macos")):
        a = next(x for x in yt["assets"] if x["name"] == asset)
        out[name] = {"version": yt["tag_name"], **pin(a["browser_download_url"])}
    de = gh_latest("denoland/deno")
    for name, asset in (("deno-win", "deno-x86_64-pc-windows-msvc.zip"), ("deno-mac-arm64", "deno-aarch64-apple-darwin.zip"),
                        ("deno-mac-x64", "deno-x86_64-apple-darwin.zip")):
        a = next(x for x in de["assets"] if x["name"] == asset)
        out[name] = {"version": de["tag_name"], **pin(a["browser_download_url"])}
    ff = gh_latest("GyanD/codexffmpeg")  # gyan.dev's builds, the same files on GitHub with fixed names
    a = next(x for x in ff["assets"] if x["name"].endswith("-essentials_build.zip"))
    out["ffmpeg-win"] = {"version": ff["tag_name"], **pin(a["browser_download_url"])}
    for name, arch in (("ffmpeg-mac-arm64", "arm64"), ("ffmpeg-mac-x64", "amd64")):
        # martin-riedl.de: its "latest release" link redirects to the fixed address of that build
        out[name] = {"version": "", **pin(f"https://ffmpeg.martin-riedl.de/redirect/latest/macos/{arch}/release/ffmpeg.zip")}
        out[name]["version"] = out[name]["url"].rstrip("/").split("/")[-2]
    print(json.dumps(out, indent=1))


def fetch(name, dest):
    p = json.loads(PINS.read_text(encoding="utf-8"))[name]
    data, _ = get(p["url"])
    got = hashlib.sha256(data).hexdigest()
    if got != p["sha256"]:
        sys.exit(f"{name}: SHA-256 {got} isn't the pinned {p['sha256']} ({p['url']})")
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    Path(dest).write_bytes(data)
    print(f"{name} {p.get('version', '')}: SHA-256 ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["find"]:
        find()
    elif a[:1] == ["get"] and len(a) == 3:
        fetch(a[1], a[2])
    else:
        sys.exit(__doc__)
