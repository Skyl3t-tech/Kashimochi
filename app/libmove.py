"""Moving a 1.10 library into the app's own data folder (spec §4, "Moving a 1.10 library"). Written for 2.0; no
engine code.

Safe by design:
- The old folder is only read: the database through SQLite's backup call on a read-only connection, the other files by
  plain copy. Nothing there is ever written, renamed or deleted by the app.
- Everything is copied into <data>.incoming (and <models>.incoming) first, then checked: every file there with the same
  size, SHA-256 for settings and takes (takes can't be made again), integrity_check on the copied library and the same
  rows in every table. Any difference: the copy is removed and the move is refused with what didn't match.
- Only a checked copy takes the data folder's place, in one rename, at the next start (apply_pending, before the
  library opens). A data folder that already holds songs is never replaced; an empty one is kept aside.
- The format migrations then run on the copy (with their own backup first, store.py).

Also a command line, for testing on a computer:
    python app/libmove.py --from "<1.10 data folder>" [--models "<1.10 models folder>"] --to "<new folder>"
which copies, checks and puts the copy in place as <new folder>/data and <new folder>/models.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from appname import OLD_NAMES  # noqa: E402
from infra import fs, log  # noqa: E402
from infra.proc import alive  # noqa: E402

MARK = "migrated-from.json"  # in the new data folder: where the library came from, when, and what was checked
# never copied: the open library's side files (the database is copied through SQLite), work in progress, the pid file, its log
# (its old lines would sit above this app's in a problem report)
SKIP_TOP = {"library.db", "library.db-wal", "library.db-shm", "app.pid", "partial", "incoming", "restore-pending", "log.txt"}
SHA_TOP = {"settings.json"}
SHA_FOLDERS = {"takes"}
MARGIN = 200 << 20  # free space kept on top of the copy


class MoveRefused(Exception):
    """The move can't be done or its copy didn't match. str() is the plain message; nothing old was touched."""


def incoming(folder):
    folder = Path(folder)
    return folder.with_name(folder.name + ".incoming")


# ------------------------------------------------------------------------------------------------ finding 1.10's library
def _registry_roots():
    """Windows: where 1.10 is installed, from its uninstall entry (both names)."""
    try:
        import winreg
    except ImportError:
        return []
    out = []
    for name in OLD_NAMES:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{name}") as k:
                out.append(Path(winreg.QueryValueEx(k, "InstallLocation")[0]))
        except OSError:
            pass
    return out


def candidates(environ=None, platform=None, home=None):
    """[(data folder, models folder)] where a 1.10 library may be, most likely first (not checked yet)."""
    e = os.environ if environ is None else environ
    platform = platform or sys.platform
    home = Path(home) if home else Path.home()
    out = []
    if platform == "win32":
        roots = _registry_roots()
        local = e.get("LOCALAPPDATA")
        if local:
            roots += [Path(local) / "Programs" / n for n in OLD_NAMES]
        out = [(r / "data", r / "models") for r in roots]
    elif platform == "darwin":
        out = [(home / "Library" / "Application Support" / n / "data", home / "Library" / "Application Support" / n / "models")
               for n in reversed(OLD_NAMES)]
    seen, unique = set(), []
    for d, m in out:
        key = os.path.normcase(str(d))
        if key not in seen:
            seen.add(key)
            unique.append((d, m))
    return unique


def _same(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def find(target_data, environ=None, platform=None, home=None):
    """The 1.10 libraries on this computer: [{data, models, size, files, songs, cards, running}], none that is the
    app's own data folder already."""
    found = []
    for data, models in candidates(environ, platform, home):
        if not (data / "library.db").is_file() or _same(data, target_data):
            continue
        files, size = _listing(data)
        try:
            c = _counts_ro(data / "library.db")
        except (sqlite3.Error, OSError, MoveRefused):
            c = {}
        found.append({"data": data, "models": models if models.is_dir() else None, "size": size + _db_size(data),
                      "files": len(files) + 1, "songs": c.get("songs", 0), "cards": c.get("cards", 0),
                      "running": running(data)})
    return found


def running(old_data):
    """True when the old app seems to be open (its pid file names a running process other than this one)."""
    try:
        pid = int((Path(old_data) / "app.pid").read_text().strip())
    except (OSError, ValueError):
        return False
    return pid != os.getpid() and alive(pid)


# ----------------------------------------------------------------------------------------------------------- copying
def _skip(rel):
    parts = rel.split("/")
    name = parts[-1]
    return (parts[0] in SKIP_TOP or name.endswith(".part") or fs.PARTIAL_TAG + "." in name or name.startswith(".tmp-"))


def _listing(folder):
    """[(relative posix name, size)] of the files to copy, and their total size."""
    folder = Path(folder)
    out = []
    if folder.is_dir():
        for f in sorted(folder.rglob("*")):
            if f.is_file() and not f.is_symlink():
                rel = f.relative_to(folder).as_posix()
                if not _skip(rel):
                    out.append((rel, f.stat().st_size))
    return out, sum(s for _, s in out)


def size_of(folder):
    """How much of a folder would be copied, in bytes."""
    return _listing(folder)[1]


def _db_size(data):
    return sum((Path(data) / n).stat().st_size for n in ("library.db", "library.db-wal") if (Path(data) / n).exists())


def _raw_copy(data, dest):
    """library.db and its -wal file (what a crash may have left there), copied byte for byte into dest and checked by
    SHA-256. SQLite never opens the old file: even a read-only open may create side files in a WAL library's folder.
    -> the copy of library.db (opening it replays the -wal into the copy, not into the old one)."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for n in ("library.db", "library.db-wal"):
        src = Path(data) / n
        if src.is_file():
            shutil.copy2(src, dest / n)
            if sha256(dest / n) != sha256(src):
                raise MoveRefused(f"{n} changed while it was being copied. Close the old app, then try again.")
    return dest / "library.db"


def _counts_ro(path):
    """{table: rows} of a library, read from a byte copy (the library itself is never opened)."""
    import tempfile

    import migrations
    tmp = Path(tempfile.mkdtemp(prefix="libmove-"))
    try:
        db = sqlite3.connect(str(_raw_copy(Path(path).parent, tmp)))
        try:
            return migrations.counts(db)
        finally:
            db.close()
    finally:
        fs.delete(tmp, queue=False)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _needs_sha(rel):
    parts = rel.split("/")
    return rel in SHA_TOP or parts[0] in SHA_FOLDERS


def _free(folder):
    p = Path(folder)
    while not p.exists() and p.parent != p:
        p = p.parent
    return shutil.disk_usage(p).free


def prepare(old_data, target_data, old_models=None, target_models=None, progress=None):
    """Copies and checks a 1.10 library into <target_data>.incoming (and its models into <target_models>.incoming).
    -> the check's summary. Raises MoveRefused (with the copy removed) when anything doesn't match."""
    old_data, target_data = Path(old_data), Path(target_data)
    old_models = Path(old_models) if old_models and Path(old_models).is_dir() else None
    if not (old_data / "library.db").is_file():
        raise MoveRefused(f"There's no library in {old_data}.")
    if _same(old_data, target_data):
        raise MoveRefused("This library is already the app's own: nothing to move.")
    if running(old_data):
        raise MoveRefused("The old app is still open. Close it (also in the taskbar's corner), then try again.")
    inc = incoming(target_data)
    minc = incoming(target_models) if (old_models and target_models) else None
    for f in (inc, minc):
        if f and f.exists():
            fs.delete(f, queue=False)  # an earlier try that didn't finish: ours to remove
    files, size = _listing(old_data)
    mfiles, msize = _listing(old_models) if minc else ([], 0)
    need = size + msize + _db_size(old_data) + MARGIN
    free = _free(target_data.parent)
    if free < need:
        raise MoveRefused(f"Not enough free space: the copy needs {need / 1e9:.1f} GB and {free / 1e9:.1f} GB is free. "
                          "Nothing was copied.")
    total, done = (size + msize + _db_size(old_data)) or 1, 0
    try:
        inc.mkdir(parents=True)
        # the library: a byte copy first (checked by SHA-256), then SQLite's backup call from that copy
        raw = _raw_copy(old_data, inc / ".source")
        src = sqlite3.connect(str(raw))
        try:
            dst = sqlite3.connect(str(inc / "library.db"))
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        done += _db_size(old_data)
        for root, dest, listing in ((old_data, inc, files), (old_models, minc, mfiles)):
            for rel, n in listing:
                d = dest / rel
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / rel, d)
                done += n
                if progress:
                    progress(done / total, rel)
        summary = verify(old_data, inc, old_models, minc, raw)
        fs.delete(inc / ".source", queue=False)
    except MoveRefused:
        _drop(inc, minc)
        raise
    except Exception as e:
        _drop(inc, minc)
        raise MoveRefused(f"The copy couldn't be made ({e}). The old library wasn't changed; nothing was moved.") from e
    summary.update({"from": str(old_data), "models_from": str(old_models) if old_models else None,
                    "copied": time.strftime("%Y-%m-%d %H:%M:%S"), "verified": True})
    fs.atomic_write_json(inc / MARK, summary)
    log.say("library", f"1.10 library copied and checked from {old_data}: {summary['files']} files, "
            f"{summary['rows'].get('songs', 0)} songs")
    return summary


def _drop(*folders):
    for f in folders:
        if f and f.exists():
            fs.delete(f, queue=False)


def verify(old_data, inc, old_models=None, minc=None, raw=None):
    """Compares the copy with the old folder. -> summary; raises MoveRefused naming what differs."""
    problems = []
    checked = sha = 0
    for root, dest in ((old_data, inc), (old_models, minc)):
        if not root or not dest:
            continue
        listing, _ = _listing(root)
        for rel, n in listing:
            d = Path(dest) / rel
            if not d.is_file():
                problems.append(f"{rel} is missing from the copy")
            elif d.stat().st_size != n:
                problems.append(f"{rel} has a different size")
            elif root == old_data and _needs_sha(rel):
                sha += 1
                if sha256(d) != sha256(Path(root) / rel):
                    problems.append(f"{rel} has different contents")
            checked += 1
    want = _counts_ro(Path(old_data) / "library.db")
    if raw is not None:  # the byte copy the library was made from holds the same rows
        rdb = sqlite3.connect(str(raw))
        try:
            import migrations
            if migrations.counts(rdb) != want:
                problems.append("the library changed while it was being copied")
        finally:
            rdb.close()
    db = sqlite3.connect(str(Path(inc) / "library.db"))
    try:
        import migrations
        got = migrations.counts(db)
        ok = db.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        db.close()
    if ok != "ok":
        problems.append("the copied library failed its integrity check")
    for t in sorted(set(want) | set(got)):
        if want.get(t) != got.get(t):
            problems.append(f"table {t}: {want.get(t)} rows in the old library, {got.get(t)} in the copy")
    if problems:
        more = f" (and {len(problems) - 5} more)" if len(problems) > 5 else ""
        raise MoveRefused("The copy didn't match the old library, so it was removed and nothing was moved: "
                          + "; ".join(problems[:5]) + more + ". The old library wasn't changed.")
    return {"files": checked + 1, "sha256_checked": sha, "rows": want}


# ------------------------------------------------------------------------------------------------ putting it in place
def pending(target_data):
    """The checked copy waiting to take the data folder's place, or None."""
    mark = incoming(target_data) / MARK
    try:
        m = json.loads(mark.read_text(encoding="utf-8"))
        return m if m.get("verified") else None
    except (OSError, ValueError):
        return None


def _has_songs(data):
    p = Path(data) / "library.db"
    if not p.is_file():
        return False
    try:
        return bool(_counts_ro(p).get("songs"))
    except (sqlite3.Error, OSError, MoveRefused):
        return True  # can't tell: treated as a library to keep


def apply_pending(target_data, target_models=None):
    """At start, before the library opens: a checked copy takes the data folder's place in one rename (and the models'
    copy the models folder's). An empty data folder (a first start) is kept aside as <data>.empty-<time>; one that
    holds songs is never replaced (the copy then waits, and the log says why). -> True when the copy was put in place."""
    target_data = Path(target_data)
    m = pending(target_data)
    if not m:
        return False
    if _has_songs(target_data):
        log.say("library", f"a copied 1.10 library waits in {incoming(target_data)}, but {target_data} already has songs: "
                "left as it is")
        return False
    if target_data.exists():
        fs.move(target_data, target_data.with_name(f"{target_data.name}.empty-{time.strftime('%Y%m%d-%H%M%S')}"))
    fs.move(incoming(target_data), target_data)
    if target_models:
        target_models, minc = Path(target_models), incoming(target_models)
        if minc.is_dir():
            if not target_models.exists():
                fs.move(minc, target_models)
            else:  # models downloaded already: only the missing ones are added
                for f in sorted(minc.rglob("*")):
                    d = target_models / f.relative_to(minc)
                    if f.is_file() and not d.exists():
                        d.parent.mkdir(parents=True, exist_ok=True)
                        fs.move(f, d)
                fs.delete(minc)
    log.say("library", f"the 1.10 library from {m.get('from')} is now the app's library")
    return True


def moved_from(data):
    """Settings › Data: where this library came from and whether that folder is still there (the app never removes
    it). None for a library that wasn't moved."""
    try:
        m = json.loads((Path(data) / MARK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    old = Path(m.get("from") or "")
    still = (old / "library.db").is_file()
    return {"from": str(old), "copied": m.get("copied"), "still_there": still,
            "size": (_listing(old)[1] + _db_size(old)) if still else 0}


def main(argv):
    import argparse
    a = argparse.ArgumentParser(description="Copy a 1.10 library, check it, and put the copy in a new folder.")
    a.add_argument("--from", dest="old", required=True, help="the 1.10 data folder (holds library.db)")
    a.add_argument("--models", help="the 1.10 models folder (optional)")
    a.add_argument("--to", required=True, help="the new folder: the copy becomes <to>/data and <to>/models")
    o = a.parse_args(argv)
    to = Path(o.to)
    if running(Path(o.old)):  # (V, 22 Dec: said first, whatever the folder)
        print("\nREFUSED: The old app is still open. Close it (also in the taskbar's corner), then try again.")
        return 1
    if (to / "data").exists():
        print(f"{to / 'data'} exists already: pick an empty folder.")
        return 2
    try:
        s = prepare(o.old, to / "data", o.models, to / "models",
                    progress=lambda f, rel: print(f"\r{f * 100:5.1f} %", end="", flush=True))
    except MoveRefused as e:
        print(f"\nREFUSED: {e}")
        return 1
    apply_pending(to / "data", to / "models")
    print(f"\nOK: {s['files']} files checked ({s['sha256_checked']} by SHA-256), rows {s['rows']}")
    print(f"The copy is in {to / 'data'}. The old folder {o.old} was only read.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
