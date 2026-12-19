"""The update feed (spec §8-9, F34): update.json, a file of every release from 2.0 on, in the same GitHub repo as 1.x
(decision D4). The app reads it at appname.FEED_URL (the latest release's update.json); the release workflow writes it
with build/release_feed.py, which calls make() below. Plain functions, no network: tests/test_updatefeed.py.

Format 1:
    {"format": 1, "name": "<NAME>", "version": "2.0.0", "released": "2026-12-26",
     "notes_url": "https://github.com/<REPO>/releases/tag/v2.0.0", "notes": "<text the app shows>",
     "platforms": {"windows": "<file name>", "mac-arm64": …, "mac-arm64-legacy": …, "mac-intel": …},
     "files": {"<file name>": {"sha256": "<64 hex>", "size": <bytes>, "url": "https://github.com/…"}}}
A reader takes any format >= 1 with these keys and ignores keys it doesn't know; a later format that can't be read
this way must use a new file name. "files" also lists the copies under 1.x's names (Kashimochi-Setup.exe…): 1.10.2
doesn't read this file, but its SHA-256 lookup (and 2.0's) accepts update.json lines for any asset.

How 1.10.2 sees 2.0 (it never reads update.json): it asks api.github.com/repos/<REPO>/releases/latest, compares the
tag's first three numbers with 1.10.2, and downloads the asset with its fixed name (Kashimochi-Setup.exe on Windows;
Kashimochi-mac.dmg, -mac-legacy.dmg or -mac-intel.dmg on a Mac by its build). So the 2.0 release must be the latest
(published, not a draft or pre-release), tagged v2.0.0, and carry those copies (appname.OLD_UPDATE_COPIES).
"""
import re

FORMAT = 1
_HEX64 = re.compile(r"[0-9a-f]{64}")
PLATFORM_KEYS = ("windows", "mac-arm64", "mac-arm64-legacy", "mac-intel")


def version_key(v):
    """A sortable key: '2.0.0' > '2.0.0-rc.1' > '2.0.0-beta.2' > '2.0.0-dev' > '1.10.2'. A leading v is ignored;
    missing numbers count as 0. Text that has no number at all sorts first."""
    v = str(v or "").strip().lstrip("vV")
    main, _, pre = v.partition("-")
    nums = [int(x) for x in re.findall(r"\d+", main)[:3]]
    nums += [0] * (3 - len(nums))
    if not pre:
        return (*nums, 1, ())
    rank = {"dev": 0, "alpha": 1, "a": 1, "beta": 2, "b": 2, "rc": 3}  # words: dev < alpha < beta < rc < others
    parts = tuple((0, int(p), "") if p.isdigit() else (1, rank.get(p.lower(), 4), p.lower())
                  for p in re.split(r"[.\-+]", pre) if p)
    return (*nums, 0, parts)


def newer(latest, current):
    """True when `latest` is a later version than `current`."""
    if not re.search(r"\d", str(latest or "")):
        return False
    return version_key(latest) > version_key(current)


def platform_key(sys_platform, flavour=""):
    """Which file of the feed this copy takes: by OS and, on a Mac, by its build (paths.BUILD_FLAVOUR)."""
    if sys_platform == "win32":
        return "windows"
    if sys_platform == "darwin":
        return {"mac-intel": "mac-intel", "mac-legacy": "mac-arm64-legacy"}.get(flavour or "", "mac-arm64")
    return None


def parse(data):
    """The feed, checked: -> {"version", "notes", "notes_url", "platforms", "files"}. Raises ValueError when it can't be
    trusted (a file without a SHA-256 or with a non-https address, a platform naming a missing file…)."""
    if not isinstance(data, dict):
        raise ValueError("the update feed isn't an object")
    fmt = data.get("format")
    if not isinstance(fmt, int) or fmt < 1:
        raise ValueError("the update feed has no format number")
    ver = data.get("version")
    if not isinstance(ver, str) or not re.fullmatch(r"v?\d+(\.\d+){0,2}(-[0-9A-Za-z.\-]+)?", ver.strip()):
        raise ValueError("the update feed has no version")
    files = {}
    for name, f in (data.get("files") or {}).items():
        if not isinstance(f, dict) or not isinstance(name, str) or "/" in name or "\\" in name or not name.strip():
            raise ValueError(f"bad file entry {name!r}")
        sha, size, url = str(f.get("sha256") or "").lower(), f.get("size"), f.get("url")
        if not _HEX64.fullmatch(sha):
            raise ValueError(f"{name}: no SHA-256")
        if not isinstance(size, int) or size <= 0:
            raise ValueError(f"{name}: no size")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise ValueError(f"{name}: not an https address")
        files[name] = {"name": name, "sha256": sha, "size": size, "url": url}
    platforms = {}
    for key, name in (data.get("platforms") or {}).items():
        if name not in files:
            raise ValueError(f"{key}: {name!r} isn't in the feed's files")
        platforms[key] = name
    notes_url = data.get("notes_url") if isinstance(data.get("notes_url"), str) and data["notes_url"].startswith("https://") else ""
    return {"format": fmt, "version": ver.strip().lstrip("vV"), "name": str(data.get("name") or ""),
            "released": str(data.get("released") or ""), "notes": str(data.get("notes") or "")[:4000],
            "notes_url": notes_url, "platforms": platforms, "files": files}


def pick(feed, key):
    """The file for one platform key (from parse()), or None."""
    name = (feed.get("platforms") or {}).get(key)
    return feed["files"].get(name) if name else None


def make(name, version, repo, files, copies=None, notes="", released=""):
    """The feed for one release. files: {platform key: (file name, sha256, size)}; copies: {platform key: [names]}:
    the same bytes under 1.x's names (listed under files, so a SHA-256 is found for them too)."""
    tag = "v" + version.lstrip("vV")
    base = f"https://github.com/{repo}/releases/download/{tag}/"
    out = {"format": FORMAT, "name": name, "version": version.lstrip("vV"), "released": released,
           "notes_url": f"https://github.com/{repo}/releases/tag/{tag}", "notes": notes, "platforms": {}, "files": {}}
    for key, (fname, sha, size) in files.items():
        out["platforms"][key] = fname
        out["files"][fname] = {"sha256": sha, "size": size, "url": base + fname}
        for alias in (copies or {}).get(key, ()):
            out["files"][alias] = {"sha256": sha, "size": size, "url": base + alias}
    parse(out)  # never write a feed the app would refuse
    return out
