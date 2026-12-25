"""Safe file operations (App Framework §3.5). The only module that deletes, moves or renames files (checked by
build/checks/ratchet.py).

- Writes go to a temp file in the same folder, then replace the target in one step: readers see the old file or the
  new one, never half of it.
- Moves and deletes retry while Windows still holds a file (a playing video, an antivirus scan).
- A delete that still fails is queued and tried again at the next start (data/pending-deletes.json). The queue keeps
  each file's modification time: a file made again since (a song downloaded again under the same name) is left alone.
- Deletes never raise: a failure is logged and queued, so the work around them never stops half-way.

Child processes (transcription, separation) can use it too; without init() a failed delete is only logged.
"""
import json
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

_pending = None  # data/pending-deletes.json, set by init()
_lock = threading.Lock()


def init(data_dir):
    """Once at start-up, before the features run: deletes what couldn't be deleted last time."""
    global _pending
    _pending = Path(data_dir) / "pending-deletes.json"
    retry_pending()


def _retry(fn, tries=6, delay=0.1):
    """fn(), tried again on PermissionError (Windows: the file is open somewhere), about 3 s in all."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(delay * 2 ** i)


def atomic_write(path, data, encoding="utf-8"):
    """Writes text or bytes in one step."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data.encode(encoding) if isinstance(data, str) else data)
            f.flush()
            os.fsync(f.fileno())
        _retry(lambda: os.replace(tmp, path))
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def atomic_write_json(path, obj, indent=1):
    atomic_write(path, json.dumps(obj, ensure_ascii=False, indent=indent))


def move(src, dst):
    """Moves or renames a file or folder, replacing dst. One step on the same drive; across drives, a copy then a
    delete of the source. Raises if it can't be done."""
    src, dst = str(src), str(dst)
    try:
        _retry(lambda: os.replace(src, dst))
    except OSError as e:
        if getattr(e, "winerror", None) == 17 or e.errno == 18:  # another drive (EXDEV / ERROR_NOT_SAME_DEVICE)
            _retry(lambda: shutil.move(src, dst))
        else:
            raise


def _remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def delete(path, queue=True):
    """Deletes a file or a folder (a missing one is fine). True: gone now. False: still in use after retrying,
    queued for the next start (queue=False: only logged)."""
    path = Path(path)
    try:
        _retry(lambda: _remove(path))
        return True
    except OSError as e:
        print(f"delete postponed, {path} is in use: {e}")
        if queue:
            _queue(path)
        return False


def delete_soon(paths):
    """Deletes files now if it can; files still in use are tried again in the background for ~20 s (without
    blocking the caller), then queued for the next start. A file changed in the meantime (made again) is kept."""
    left = []
    for p in map(Path, paths):
        try:
            _remove(p)
        except OSError:
            if _mtime(p) is not None:
                left.append((p, _mtime(p)))
    if not left:
        return

    def later():
        for _ in range(40):
            time.sleep(0.5)
            for p, mt in list(left):
                if _mtime(p) != mt:  # gone, or made again: leave it
                    left.remove((p, mt))
                    continue
                try:
                    _remove(p)
                    left.remove((p, mt))
                except OSError:
                    pass
            if not left:
                return
        for p, mt in left:
            print("couldn't delete (still in use), trying again at the next start:", p)
            _queue(p, mt)
    threading.Thread(target=later, daemon=True, name="delete-soon").start()


def _load():
    try:
        return json.loads(_pending.read_text(encoding="utf-8")) if _pending and _pending.exists() else []
    except (OSError, ValueError):
        return []


def _queue(path, mtime=None):
    if not _pending:
        return
    with _lock:
        items = [x for x in _load() if x.get("path") != str(path)]
        items.append({"path": str(path), "mtime": mtime if mtime is not None else _mtime(Path(path))})
        atomic_write_json(_pending, items)


def retry_pending():
    """Deletes the files queued last time, unless they were made again since."""
    with _lock:
        items = _load()
        if not items:
            return
        left = []
        for x in items:
            p = Path(x["path"])
            if _mtime(p) is None or (x.get("mtime") is not None and _mtime(p) != x["mtime"] and not p.is_dir()):
                continue  # gone already, or a new file under the same name
            try:
                _remove(p)
            except OSError as e:
                print("still can't delete", p, e)
                left.append(x)
        atomic_write_json(_pending, left)
        print(f"pending deletes: {len(items) - len(left)} done, {len(left)} left")


# ---------------------------------------------------------------- F08: results under a temp name, sweeping, own files
PARTIAL_TAG = ".partial"


def partial(path):
    """The name a result is written under until it's complete: song.m4a -> song.partial.m4a (same folder, same
    extension, so tools that pick the format from the name still work). finish() gives it its real name."""
    path = Path(path)
    return path.with_name(path.stem + PARTIAL_TAG + path.suffix)


def finish(tmp, final):
    """A complete result takes its real name in one step: readers never see half a file under that name."""
    move(tmp, final)
    return Path(final)


class writing:
    """with fs.writing(dest) as tmp: ... -> the step writes tmp (dest's .partial name, same folder and extension); when
    the block ends without an error and tmp is there, tmp takes dest's name in one step. On an error, or a stop that
    raises, tmp is removed and dest is left as it was (F08: a result is complete or not there).

    Also usable without `with` for code that checks a return code:  w = fs.writing(dest); run(..., w.tmp);
    w.done() if ok else w.drop()."""
    def __init__(self, final):
        self.final = Path(final)
        self.tmp = partial(self.final)
        self.final.parent.mkdir(parents=True, exist_ok=True)
        if os.path.lexists(self.tmp):
            delete(self.tmp, queue=False)

    def done(self):
        if not self.tmp.exists():
            raise FileNotFoundError(f"{self.tmp.name} wasn't written")
        return finish(self.tmp, self.final)

    def drop(self):
        if os.path.lexists(self.tmp):
            delete(self.tmp)

    def __enter__(self):
        return self.tmp

    def __exit__(self, kind, value, tb):
        if kind is None and self.tmp.exists():
            self.done()
        else:
            self.drop()
        return False


def sweep(folders):
    """At start: results a stop left half-written (*.partial.*, .tmp-* from atomic_write, and *.part.<ext> from key
    changes and iPhone copies: review 22 Dec) are removed. -> how many. (*.part downloads are left: they resume.)"""
    n = 0
    for folder in folders:
        folder = Path(folder)
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            if (f.is_file() and (PARTIAL_TAG + "." in f.name or f.name.endswith(PARTIAL_TAG) or f.name.startswith(".tmp-")
                                 or ".part." in f.name)) \
                    or (f.is_dir() and f.name.endswith(PARTIAL_TAG)):  # a folder of results (studio tracks) cut off
                delete(f)
                n += 1
    return n


def is_inside(path, root):
    """True when path is inside root (after resolving links and ".."). A song's own file somewhere else is never the
    app's to delete (F08)."""
    try:
        return Path(root).resolve() in Path(path).resolve().parents
    except (OSError, ValueError):
        return False

