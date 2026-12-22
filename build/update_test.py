"""The update from 1.10.2, for real, on a build machine (build.yml): installs the published 1.10.2, gives it a made-up
library, updates it to the new build the way 1.10.2's own updater does, copies the library through the new app's own
window calls, lets it restart, then compares every row and file and checks that nothing in the 1.10 library changed.

    python build/update_test.py <new installer (.exe)>                         Windows
    python build/update_test.py <new disk image (.dmg)> main|legacy|intel      Mac

Only runs on a build machine (CI=true): it writes in the user's app folders."""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import appname  # noqa: E402

OLD_TAG = "v1.10.2"
WIN = sys.platform == "win32"
OLD_NAME = appname.OLD_NAMES[0]
MEDIA = (("audio/s1.m4a", 300_000), ("audio/s2.m4a", 500_000), ("covers/s2.jpg", 7000), ("takes/t1.m4a", 40_000),
         ("takes/t1.json", 50), ("clips/s1-0.mp3", 9000))


def say(*a):
    print(*a, flush=True)


def snapshot(folder):
    """{file: (size, SHA-256)} of a folder."""
    return {f.relative_to(folder).as_posix(): (f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())
            for f in sorted(Path(folder).rglob("*")) if f.is_file()}


def rows(db):
    c = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    try:
        names = [n for n, in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {n: c.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}
    finally:
        c.close()


def call(port, token, name, **body):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/{name}", json.dumps(body).encode(),
                                 {"X-Token": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())["result"]


def until(what, get, seconds=120):
    end = time.time() + seconds
    while time.time() < end:
        try:
            v = get()
        except (OSError, ValueError, KeyError):
            v = None
        if v:
            return v
        time.sleep(1)
    raise SystemExit(f"FAILED: {what} (waited {seconds} s)")


def running_app(data, not_pid=None):
    """The new app as it announces itself (app/handoff.py), once its server answers."""
    def look():
        r = json.loads((data / "running.json").read_text(encoding="utf-8"))
        return r if r["pid"] != not_pid and call(r["port"], r["token"], "boot") else None
    return until("the new app opens", look)


def make_library(data):
    """1.10.2's own tables with three songs, two cards and a deck, their files and settings."""
    data.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(data / "library.db")
    db.executescript((ROOT / "tests" / "fixtures" / "library-1.10.2.sql").read_text(encoding="utf-8"))
    db.commit()
    db.close()
    (data / "settings.json").write_text(json.dumps({"theme": "dark", "setup_done": True, "section_asked": True,
                                                    "update_check": False}), encoding="utf-8")
    for rel, size in MEDIA:
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(os.urandom(size))


def open_with_old(python, root, data, models):
    """1.10.2 itself opens the library once (its own server), so what's moved is what it leaves behind."""
    env = {**os.environ, "LYRICARDS_ROOT": str(root), "LYRICARDS_DATA": str(data), "LYRICARDS_MODELS": str(models)}
    p = subprocess.Popen([str(python), "-s", str(root / "app" / "server.py"), "8797"], env=env)
    try:
        boot = until("1.10.2 answers", lambda: call(8797, "dev", "boot"))
        songs = call(8797, "dev", "songs")
        say(f"  1.10.2 (version {boot['version']}) opened the library: {len(songs)} songs")
        if boot["version"] != OLD_TAG[1:] or len(songs) != 3:
            raise SystemExit("FAILED: 1.10.2 doesn't show the made-up library")
    finally:
        p.kill()
        p.wait()


def install_old_windows(work):
    home = Path(os.environ["LOCALAPPDATA"]) / "Programs" / OLD_NAME
    (home / "models" / "turbo").mkdir(parents=True)  # (a stand-in, so its silent install doesn't fetch 1.6 GB)
    (home / "models" / "turbo" / "model.bin").write_bytes(os.urandom(5000))
    subprocess.run([str(work / f"{OLD_NAME}-Setup.exe"), "/S"], check=True)
    if not (home / f"{OLD_NAME}.exe").is_file():
        raise SystemExit("FAILED: 1.10.2 isn't installed")
    make_library(home / "data")
    open_with_old(home / "python" / "python.exe", home, home / "data", home / "models")
    return home, home / "data", home / "models"


def attach(dmg):
    mnt = Path(tempfile.mkdtemp())
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-quiet", "-mountpoint", str(mnt), str(dmg)], check=True)
    return mnt


def install_old_mac(work, asset):
    mnt = attach(work / asset)
    app = Path("/Applications") / f"{OLD_NAME}.app"
    subprocess.run(["ditto", str(mnt / app.name), str(app)], check=True)
    subprocess.run(["hdiutil", "detach", "-quiet", str(mnt)], check=True)
    home = Path.home() / "Library" / "Application Support" / appname.DATA_ID  # (1.10's own folder)
    (home / "models" / "turbo").mkdir(parents=True)
    (home / "models" / "turbo" / "model.bin").write_bytes(os.urandom(5000))
    make_library(home / "data")
    open_with_old(app / "Contents" / "MacOS" / "python3", app / "Contents" / "Resources", home / "data", home / "models")
    return app, home / "data", home / "models"


def as_release(dmg, work):
    """A beta's disk image with the app under the release's name, the one 1.10.2's updater looks for."""
    mnt, folder = attach(dmg), work / "dmg"
    app = next(mnt.glob("*.app"))
    folder.mkdir()
    subprocess.run(["ditto", str(app), str(folder / f"{appname.NAME}.app")], check=True)
    subprocess.run(["hdiutil", "detach", "-quiet", str(mnt)], check=True)
    out = work / "release.dmg"
    subprocess.run(["hdiutil", "create", "-quiet", "-srcfolder", str(folder), "-ov", "-format", "UDZO", str(out)], check=True)
    return out


def main(new, flavour="main"):
    if os.environ.get("CI") != "true":
        raise SystemExit("Only on a build machine: this test writes in the user's app folders.")
    from plat.desktop import home_folder
    work, home2 = Path(tempfile.mkdtemp()), home_folder()
    if home2.exists():  # what the build's own tries left there
        shutil.rmtree(home2)
    asset = appname.OLD_UPDATE_COPIES["windows" if WIN else {"main": "mac-arm64", "legacy": "mac-arm64-legacy",
                                                               "intel": "mac-intel"}[flavour]][0]
    say(f"1. the published {OLD_TAG} ({asset}) with a made-up library")
    subprocess.run(["gh", "release", "download", OLD_TAG, "-R", appname.REPO, "--pattern", asset, "--dir", str(work)], check=True)
    where, data, models = install_old_windows(work) if WIN else install_old_mac(work, asset)
    before, want = snapshot(data), rows(data / "library.db")
    program = snapshot(where) if WIN else None

    say("2. the update, as 1.10.2 starts it")
    if WIN:
        subprocess.run([str(new), "/S", "/UPDATE", f"/D={where}"], check=True)
        if snapshot(where) != program:
            raise SystemExit("FAILED: the update changed 1.10.2's folder")
    else:
        text = (where / "Contents/Resources/app/features/models/downloads.py").read_text(encoding="utf-8")
        script = work / "install.sh"
        script.write_text(text.split('MAC_UPDATE_SCRIPT = r"""', 1)[1].split('"""', 1)[0], encoding="utf-8")
        ended = subprocess.Popen(["true"])
        ended.wait()
        subprocess.run(["/bin/bash", str(script), str(ended.pid), str(where), str(as_release(new, work))], check=True)
    data2 = home2 / "data"
    r = running_app(data2)
    boot = call(r["port"], r["token"], "boot")
    say(f"  the new app is open: version {boot['version']}, library in {data2}")
    if boot["version"] == OLD_TAG[1:] or call(r["port"], r["token"], "songs"):
        raise SystemExit("FAILED: this isn't the new app with an empty library of its own")

    say("3. the offer, the copy, the restart")
    st = call(r["port"], r["token"], "oldlib_find")
    if [(f["songs"], f["cards"], Path(f["where"])) for f in st["found"]] != [(want["songs"], want["cards"], data)]:
        raise SystemExit(f"FAILED: the 1.10 library isn't offered: {st}")
    call(r["port"], r["token"], "oldlib_move", n=0, models=True)
    until("the copy is ready", lambda: call(r["port"], r["token"], "oldlib_find")["waiting"] == want["songs"])
    if not call(r["port"], r["token"], "quit_now", restart=True):
        raise SystemExit("FAILED: the app can't restart itself")
    r2 = running_app(data2, not_pid=r["pid"])

    say("4. what the new app holds, against the 1.10 library")
    songs = call(r2["port"], r2["token"], "songs")
    boot = call(r2["port"], r2["token"], "boot")
    got, problems = rows(data2 / "library.db"), []
    for t, n in want.items():
        if t in got and got[t] != n:
            problems.append(f"table {t}: {n} rows before, {got[t]} now")
    missing = [t for t in ("songs", "lines", "notes", "cards", "decks") if t not in got]
    if missing or len(songs) != want["songs"]:
        problems.append(f"missing: {missing}; {len(songs)} songs shown")
    if boot["settings"].get("theme") != "dark" or not boot["settings"].get("setup_done"):
        problems.append("the settings didn't come along")
    after = snapshot(data2)
    problems += [f"{rel} differs" for rel, _ in MEDIA if after.get(rel) != before[rel]]
    if snapshot(home2 / "models").get("turbo/model.bin") != snapshot(models).get("turbo/model.bin"):
        problems.append("the speech model didn't come along")
    if snapshot(data) != before:
        problems.append("the 1.10 library was changed")
    call(r2["port"], r2["token"], "quit_now")
    if problems:
        raise SystemExit("FAILED: " + "; ".join(problems))
    say(f"update ok: {len(songs)} songs, {got['cards']} cards, {len(MEDIA)} files; the 1.10 library is unchanged")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), *sys.argv[2:])
