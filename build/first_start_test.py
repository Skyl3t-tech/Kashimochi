"""The first start of this version on a library made by the released 0.5.1, both in their real windows, on a build machine:
0.5.1's own code makes the library, its settings and a saved key; then this version opens it, twice. Also with a file held
open in the old folder, so that Windows refuses the rename: the app opens the library where it is, and the next start
moves it. (update_test.py tries the installers; this needs none, so it runs on any branch in a few minutes.)

    python build/first_start_test.py <a checkout of v0.5.1>

Only runs on a build machine (CI=true): it writes in the user's app folders."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_test import KEY, MEDIA, ROOT, call, rows, running_app, say, snapshot, until  # noqa: E402  (it puts app/ on the path)
import appname  # noqa: E402
import keystore  # noqa: E402
from homefolder import home_folder, old_home_folder  # noqa: E402

MAKE = """
import os, sys
sys.path.insert(0, sys.argv[1])
from paths import DATA
import store
st = store.Store(DATA / "library.db")
for i in range(3):
    st.save_song(f"s{i}", kind="song", title=f"Song {i}", artist="Nobody", lang="ja", audio=f"s{i}.m4a", duration=100, status="ready")
    st.save_lines(f"s{i}", [{"start": 5.0 * n, "end": 5.0 * n + 4, "text": "x", "segs": [{"t": "x"}]} for n in range(10)])
st.db.close()
print(DATA)
"""


def copy_app(src, to):
    """As installed: the app's folder with no data folder beside it."""
    shutil.copytree(Path(src) / "app", to / "app", ignore=shutil.ignore_patterns("__pycache__"))
    return to


def env():
    return {**{k: v for k, v in os.environ.items() if not k.startswith(("LYRICARDS_", "KM_"))}, "PYTHONIOENCODING": "utf-8"}


def start(program, data, last=None):
    p = subprocess.Popen([sys.executable, str(program / "app" / "lyricards.pyw")], env=env())
    r = running_app(data, not_pid=last)
    until("the window opens (log.txt)", lambda: (data / "log.txt").read_text(encoding="utf-8", errors="replace").rstrip().count("window loaded") >= 1, 60)
    return p, r


def stop(p, r):
    call(r["port"], r["token"], "quit_now")
    p.wait(60)
    time.sleep(1)


def make(program, home):
    """0.5.1 makes its library and opens it in its window."""
    data = home / "data"
    out = subprocess.run([sys.executable, "-c", MAKE, str(program / "app")], env=env(), check=True, capture_output=True, text=True).stdout.strip()
    if Path(out.splitlines()[-1]) != data:
        raise SystemExit(f"FAILED: 0.5.1 keeps its library in {out}, not in {data}")
    for rel, size in MEDIA:
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(os.urandom(size))
    (home / "models" / "whisper-turbo").mkdir(parents=True)
    (home / "models" / "whisper-turbo" / "model.bin").write_bytes(b"model")
    p, r = start(program, data)
    call(r["port"], r["token"], "settings_update", values={"theme": "dark", "setup_done": True, "section_asked": True, "update_check": False, "deepl_key": KEY})
    stop(p, r)
    return {t: n for t, n in rows(data / "library.db").items() if t != "jobs"}, snapshot(data), r["pid"]


def check(what, r, home, was):
    data, problems = home / "data", []
    songs = {s["id"] for s in call(r["port"], r["token"], "songs")}
    boot = call(r["port"], r["token"], "boot")
    now = rows(data / "library.db")
    problems += [] if songs == {"s0", "s1", "s2"} else [f"the window shows the songs {sorted(songs)}"]
    problems += [f"table {t}: {n} rows, now {now.get(t)}" for t, n in was[0].items() if now.get(t) != n]
    problems += [f"{f} differs" for f, v in was[1].items() if snapshot(data).get(f) != v]
    problems += [] if (home / "models" / "whisper-turbo" / "model.bin").exists() else ["the speech model isn't there"]
    s = boot["settings"]
    problems += [] if s.get("theme") == "dark" and s.get("setup_done") and s.get("deepl_key") else ["the settings or the saved key changed"]
    if problems:
        say((data / "log.txt").read_text(encoding="utf-8", errors="replace")[-3000:])
        raise SystemExit(f"FAILED, {what}: " + "; ".join(problems))
    say(f"ok, {what}: version {boot['version']}, 3 songs, {len(was[1])} files, settings and key, in {home}")


def clean(folders):
    for h in folders:
        if h.exists():
            shutil.rmtree(h)
    for owner in (appname.OLD_DATA_ID, appname.DATA_ID):
        keystore._write(owner, "deepl_key", "")


def main(checkout):
    if os.environ.get("CI") != "true":
        raise SystemExit("Only on a build machine: this test writes in the user's app folders.")
    work = Path(tempfile.mkdtemp())
    before, now = copy_app(checkout, work / "before"), copy_app(ROOT, work / "now")
    old, new = old_home_folder() or (home_folder(), home_folder())  # (on a Mac the folder's name didn't change)
    clean({old, new})

    was = make(before, old)
    p, r = start(now, new / "data", was[2])
    check("the first start", r, new, was)
    if old != new and old.exists():
        raise SystemExit(f"FAILED: {old} is still there: {[f.name for f in old.rglob('*')][:20]}")
    if keystore._read(appname.DATA_ID, "deepl_key") != KEY or keystore._read(appname.OLD_DATA_ID, "deepl_key"):
        raise SystemExit("FAILED: the saved key isn't under the present name alone")
    stop(p, r)
    p, r = start(now, new / "data", r["pid"])
    check("the second start", r, new, was)
    stop(p, r)

    if old == new or os.name != "nt":
        return
    clean({old, new})
    was = make(before, old)
    with open(old / "data" / "audio" / "s1.m4a", "rb"):  # (Windows won't rename a folder with an open file in it)
        p, r = start(now, old / "data", was[2])
        check("a start while another program has a file open", r, old, was)
        if (new / "data").exists():
            raise SystemExit(f"FAILED: something was made in {new} meanwhile")
        stop(p, r)
    p, r = start(now, new / "data", r["pid"])
    check("the start after that", r, new, was)
    stop(p, r)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
