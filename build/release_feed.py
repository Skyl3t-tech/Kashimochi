"""Makes a release's update feed from the built files (the release workflow, .github/workflows/release.yml):

    python build/release_feed.py <folder with the built files> <version> [--allow-missing]

In that folder it writes:
- the copies under 1.x's names (appname.OLD_UPDATE_COPIES: Kashimochi-Setup.exe…), so 1.x copies update by themselves;
- update.json (app/updatefeed.py, format 1): version, the release text from CHANGELOG.md's "## <version>" section,
  and per file its SHA-256, size and download address;
- SHA256SUMS: one line per file, as `sha256sum` writes them.
Every platform's file must be there unless --allow-missing. Names come from app/appname.py; nothing here spells them.
"""
import datetime
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import appname  # noqa: E402
import updatefeed  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def notes_for(version, changelog=ROOT / "CHANGELOG.md"):
    """The text under "## <version>" in the changelog without its Internal part, opened with the app's name (the update
    window shows it)."""
    try:
        text = Path(changelog).read_text(encoding="utf-8")
    except OSError:
        text = ""
    m = re.search(rf"^## v?{re.escape(version)}\b.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    body = m.group(1).split("**Internal**")[0].strip() if m else ""  # Internal lines stay out of the release text
    return f"{appname.NAME} {version}\n\n{body}".strip()


def make(folder, version, allow_missing=False, today=None):
    folder = Path(folder)
    names = appname.asset_names(version)
    files, missing = {}, []
    for key, name in names.items():
        p = folder / name
        if not p.is_file():
            missing.append(name)
            continue
        files[key] = (name, sha256(p), p.stat().st_size)
        for alias in appname.OLD_UPDATE_COPIES.get(key, ()):
            shutil.copyfile(p, folder / alias)
    if missing and not allow_missing:
        raise SystemExit(f"missing: {', '.join(missing)}")
    if not files:
        raise SystemExit("no files to release")
    released = (today or datetime.date.today()).isoformat()
    feed = updatefeed.make(appname.NAME, version, appname.REPO, files, appname.OLD_UPDATE_COPIES,
                           notes=notes_for(version), released=released)
    (folder / "update.json").write_text(json.dumps(feed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sums = sorted([(name, f["sha256"]) for name, f in feed["files"].items()]
                  + [(p.name, sha256(p)) for p in folder.glob("*.apk")])  # the Android app: not in the feed, it has no installer
    (folder / "SHA256SUMS").write_text("".join(f"{sha}  {name}\n" for name, sha in sums), encoding="utf-8")
    return feed


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2:
        raise SystemExit(__doc__)
    feed = make(args[0], args[1].lstrip("vV"), allow_missing="--allow-missing" in sys.argv)
    print(f"update.json: {feed['version']}, {len(feed['files'])} files")
