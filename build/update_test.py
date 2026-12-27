"""An update of 2.0 by itself, for real, on a build machine (build.yml): installs the new build, gives it a library, updates
it while it's open the way the app does (features/models install_update), and checks that it opens again with every
row, file and setting. (The check for a new version and its download are tested in tests/test_updatefeed.py.)

    python build/update_test.py <installer (.exe) | disk image (.dmg)>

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
import keystore  # noqa: E402

WIN = sys.platform == "win32"
MEDIA = (("audio/s1.m4a", 300_000), ("audio/s2.m4a", 500_000), ("covers/s2.jpg", 7000), ("takes/t1.m4a", 40_000),
         ("takes/t1.json", 50), ("clips/s1-0.mp3", 9000))


KEY = "test-key-0123456789"  # a saved translator key, under 0.5.1's name
CHANGING = ("jobs",)  # work in progress, not the library


def say(*a):
    print(*a, flush=True)


def snapshot(folder):
    """{file: (size, SHA-256)} of the library's files (not the whole folder: Windows locks the window's own cache)."""
    found = [(rel, Path(folder) / rel) for rel, _ in MEDIA]
    return {rel: (f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest()) for rel, f in found if f.is_file()}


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
    """A library with three songs, two cards and a deck, their files and settings (in 1.10.2's format, so it's brought up
    to date too)."""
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


def attach(dmg):
    mnt = Path(tempfile.mkdtemp())
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-quiet", "-mountpoint", str(mnt), str(dmg)], check=True)
    return mnt


def open_app(program):
    subprocess.Popen([str(program)] if WIN else ["open", str(program)])


def main(new):
    if os.environ.get("CI") != "true":
        raise SystemExit("Only on a build machine: this test writes in the user's app folders.")
    from plat.desktop import home_folder, old_home_folder
    old = old_home_folder()  # (None on a Mac: the folder's name didn't change there)
    for h in {*(old or ()), home_folder()}:  # what the build's own tries left there
        if h.exists():
            shutil.rmtree(h)
    work, home = Path(tempfile.mkdtemp()), home_folder()
    data = home / "data"
    make_library(old[0] / "data" if old else data)  # as 0.5.1 kept it: the new build brings it over
    keystore._write(appname.OLD_DATA_ID, "deepl_key", KEY)
    if WIN:
        where = Path(os.environ["LOCALAPPDATA"]) / "Programs" / appname.INSTALL_SLUG
        subprocess.run([str(new), "/S", "/MODEL=none"], check=True)
        program = where / f"{appname.INSTALL_SLUG}.exe"
    else:
        mnt = attach(new)
        app = next(mnt.glob("*.app"))
        program = where = Path("/Applications") / app.name
        subprocess.run(["ditto", str(app), str(program)], check=True)
        subprocess.run(["hdiutil", "detach", "-quiet", str(mnt)], check=True)
    say("1. the app opens its library")
    open_app(program)
    r = running_app(data)
    log = data / "log.txt"
    until("the window takes dropped files (log.txt)", lambda: "window takes dropped files: yes" in log.read_text(encoding="utf-8", errors="replace"))
    if old and old[0].exists():
        raise SystemExit(f"FAILED: {old[0]} is still there")
    call(r["port"], r["token"], "boot")  # (the settings: the key is read, so moved)
    if keystore._read(appname.DATA_ID, "deepl_key") != KEY or keystore._read(appname.OLD_DATA_ID, "deepl_key"):
        raise SystemExit("FAILED: the saved key didn't come over")
    songs = call(r["port"], r["token"], "songs")
    before = rows(data / "library.db")
    files = snapshot(data)
    if len(songs) != 3 or len(files) != len(MEDIA):
        raise SystemExit(f"FAILED: {len(songs)} songs, {len(files)} files before the update")

    say("2. the update, while it's open")
    if WIN:
        subprocess.Popen([str(new), "/S", "/UPDATE", f"/D={where}"])
    else:
        script = work / "install.sh"
        source = (ROOT / "app/features/models/downloads.py").read_text(encoding="utf-8")  # (read: importing it needs the app's packages)
        script.write_text(source.split('MAC_UPDATE_SCRIPT = r"""', 1)[1].split('"""', 1)[0], encoding="utf-8")
        subprocess.Popen(["/bin/bash", str(script), str(r["pid"]), str(where), str(new)])
    call(r["port"], r["token"], "quit_now")
    r2 = running_app(data, not_pid=r["pid"])

    say("3. what it holds now")
    boot = call(r2["port"], r2["token"], "boot")
    now, after, problems = rows(data / "library.db"), snapshot(data), []
    problems += [f"table {t}: {n} rows before, {now.get(t)} now" for t, n in before.items() if now.get(t) != n and t not in CHANGING]
    problems += [f"{k} differs" for k, v in files.items() if after.get(k) != v]
    if len(call(r2["port"], r2["token"], "songs")) != 3:
        problems.append("songs are missing")
    if boot["settings"].get("theme") != "dark" or not boot["settings"].get("setup_done"):
        problems.append("the settings changed")
    call(r2["port"], r2["token"], "quit_now")
    if problems:
        raise SystemExit("FAILED: " + "; ".join(problems))
    say(f"update ok: version {boot['version']}, 3 songs, {now['cards']} cards, {len(files)} files, settings kept")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
