"""Computer → phone (see __init__.py): the computer's side. A 30-minute window, a consistent copy of the library and a
numbered list of files with their SHA-256 (the manifest), served to paired phones by number only (httpd.LanHandler,
GET /xfer/<transfer id>/<number>, with HTTP Range so a cut transfer resumes)."""
import hashlib
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from appname import NAME
from infra import fs, log
from infra.errors import UserError
from paths import AUDIO, CLIPS, COVERS, DATA, KARAOKE_DIR, TAKES_DIR
from version import VERSION

OPEN_SECS = 30 * 60
OUT = "transfer-out"  # in the data folder: the library copy of the open window (removed when it closes)


def folders():
    """The folders whose files go to the phone, by the name used in the manifest (the same names as a backup's)."""
    import video as vid
    return {"audio": AUDIO, "videos": vid.VIDEOS, "covers": COVERS, "clips": CLIPS, "frames": vid.FRAMES,
            "karaoke": KARAOKE_DIR, "takes": TAKES_DIR}


_SUMS = {}  # (path, size, mtime_ns) -> SHA-256: a window opened again doesn't read every file again


def sha256_of(path, stop=None):
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key in _SUMS:
        return _SUMS[key]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            if stop and stop():
                raise InterruptedError
    _SUMS[key] = h.hexdigest()
    return _SUMS[key]


def own_files(db):
    """Songs whose file was left where it is (an absolute path, F01–F03): it goes to the phone as a library file, and
    the copy's row names it so. -> [(manifest name, source path)]."""
    out = []
    cols = {r[1] for r in db.execute("PRAGMA table_info(songs)")}
    for col, folder in (("audio", "audio"), ("video", "videos")):
        if col not in cols:
            continue
        for sid, value in db.execute(f"SELECT id, {col} FROM songs WHERE COALESCE({col}, '') <> ''").fetchall():
            p = Path(str(value))
            if not p.is_absolute() or not p.is_file():
                continue
            name = f"own-{sid}{p.suffix.lower()}"
            db.execute(f"UPDATE songs SET {col} = ? WHERE id = ?", (name, sid))
            if "file_copy" in cols:
                db.execute("UPDATE songs SET file_copy = 1, missing = 0 WHERE id = ?", (sid,))
            out.append((f"{folder}/{name}", p))
    return out


def make_copy(dest, stop=None, report=None):
    """The library as the phone will get it, in dest (a folder): library.db (SQLite's backup call, so consistent while
    the app runs) without the computer's job rows, and the list of files. -> [{name, path, size, sha256}], db first."""
    dest.mkdir(parents=True, exist_ok=True)
    db_path = dest / "library.db"
    src = sqlite3.connect(str(DATA / "library.db"))
    dst = sqlite3.connect(str(db_path))
    try:
        src.backup(dst)
        tables = {r[0] for r in dst.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "jobs" in tables:
            dst.execute("DELETE FROM jobs")  # the computer's work in progress is not the phone's
        extra = own_files(dst)
        dst.commit()
        dst.execute("VACUUM")
    finally:
        dst.close()
        src.close()
    files = [("library.db", db_path)] + extra
    for folder, base in folders().items():
        if not base.is_dir():
            continue
        for f in sorted(base.iterdir()):
            if f.is_file() and not f.name.startswith(".") and fs.PARTIAL_TAG + "." not in f.name \
                    and not f.name.endswith((".part", fs.PARTIAL_TAG)):
                files.append((f"{folder}/{f.name}", f))
    total = sum(p.stat().st_size for _, p in files) or 1
    done, out = 0, []
    for name, p in files:
        out.append({"name": name, "path": p, "size": p.stat().st_size, "sha256": sha256_of(p, stop)})
        done += out[-1]["size"]
        if report:
            report(done / total)
    return out


class TransferApi:
    _xfer = None  # the open window: {id, until, state, progress, files, error, served}
    _xfer_lock = threading.Lock()

    def transfer_open(self):
        """Opens the 30-minute window: the phones' server comes on (if it wasn't), a pairing code for the phone app,
        and the library copy is made in the background (progress in transfer_status)."""
        try:
            self._lan_up(True)
        except OSError as e:
            raise UserError(f"Couldn't open the connection for phones: {e}")
        with self._xfer_lock:
            old = self._xfer
            if old:
                old["stop"] = True
            x = {"id": secrets.token_hex(6), "until": time.time() + OPEN_SECS, "state": "preparing", "progress": 0.0,
                 "files": [], "error": "", "served": 0, "stop": False}
            self._xfer = x
        self.phone_pair_any()
        threading.Thread(target=self._transfer_prepare, args=(x,), daemon=True, name="transfer").start()
        self.events.emit("transfer")
        return self.transfer_status()

    def _transfer_prepare(self, x):
        out = DATA / OUT
        fs.delete(out)
        try:
            def report(p):
                x["progress"] = round(p, 3)
            files = make_copy(out / x["id"], stop=lambda: x["stop"], report=report)
            if x["stop"]:
                return
            x.update(files=files, state="ready", progress=1.0)
            log.say("transfer", f"ready: {len(files)} files, {sum(f['size'] for f in files) / 1e6:.0f} MB")
        except InterruptedError:
            return
        except Exception as e:
            if x["stop"]:  # closed while it was being made
                return
            log.error("transfer", "the library copy failed")
            x.update(state="error", error=f"Couldn't get the songs ready: {e}")
        self.events.emit("transfer")

    def _transfer_live(self):
        x = self._xfer
        if x and x["until"] < time.time():
            self.transfer_close()
            return None
        return x

    def transfer_status(self):
        x = self._transfer_live()
        if not x:
            return {"open": False}
        out = {"open": True, "left": int(x["until"] - time.time()), "state": x["state"], "progress": x["progress"],
               "error": x["error"], "served": x["served"]}
        if x["state"] == "ready":
            out.update(files=len(x["files"]), size=sum(f["size"] for f in x["files"]))
        if not self._pair or self._pair["until"] < time.time():  # a code is good for 5 minutes: a new one while open
            self.phone_pair_any()
        st = self.phone_status()
        out.update(urls=st.get("urls") or [], pair=st.get("pair"))
        return out

    def transfer_close(self):
        with self._xfer_lock:
            x, self._xfer = self._xfer, None
        if x:
            x["stop"] = True
            self._pair = None  # its pairing code too
            fs.delete(DATA / OUT)
            if not self.settings.get("phone_on") and not self._party_on():
                self._lan_up(False)
            self.events.emit("transfer")
        return {"open": False}

    def transfer_manifest(self):
        """For the phone app (a paired phone's key): what it will get. While the copy is being made: its progress."""
        x = self._transfer_live()
        if not x:
            raise UserError("Sending isn't open on the computer: open Settings › Your phone › Send my songs to the "
                            "phone app there, then try again.")
        if x["state"] != "ready":
            return {"state": x["state"], "progress": x["progress"], "error": x["error"]}
        from store import FORMAT
        return {"state": "ready", "id": x["id"], "app": NAME, "version": VERSION, "format": FORMAT, "created": time.time(),
                "size": sum(f["size"] for f in x["files"]),
                "files": [{"n": n, "name": f["name"], "size": f["size"], "sha256": f["sha256"]} for n, f in enumerate(x["files"])]}

    def _transfer_listed(self, xid, n):
        x = self._transfer_live()
        return bool(x and x["state"] == "ready" and secrets.compare_digest(str(xid), x["id"]) and int(n) < len(x["files"]))

    def _transfer_file(self, xid, n):
        """httpd.LanHandler: the file numbered n of the open window's manifest, or None (never a path from the caller)."""
        x = self._transfer_live()
        if not x or x["state"] != "ready" or not secrets.compare_digest(str(xid), x["id"]):
            return None
        try:
            f = x["files"][int(n)]
        except (ValueError, IndexError):
            return None
        p = Path(f["path"])
        try:
            if p.stat().st_size != f["size"]:
                return None  # changed since the list was made: the phone's hash check would refuse it anyway
        except OSError:
            return None
        return p

    def _transfer_sent(self, size):
        x = self._xfer
        if x:
            x["served"] += size
            x["until"] = max(x["until"], time.time() + 120)  # a file being sent at the last minute isn't cut off

    def phone_pair_any(self):
        """A pairing code even when "Use on your phone" is off (the transfer window opened the phones' server)."""
        from features.phone.api import PAIR_SECS, new_code
        self._pair = {"code": new_code(), "until": time.time() + PAIR_SECS, "wrong": 0}

