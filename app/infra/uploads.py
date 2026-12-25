"""Files sent by the window or a phone (F39, F43): written in 1 MB pieces into data/incoming/, never held whole in
memory, with a size cap per kind; the caller gets a token, which is good for one use, for one hour, and only for the
caller that sent the file. API methods take the token, never a path."""
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from infra import fs

PIECE = 1 << 20
LIFETIME = 3600
GB = 1 << 30
# size caps by file type: backups can hold every song's sound and video; anything else is smaller
CAPS = {".zip": 200 * GB, ".apkg": 4 * GB, ".colpkg": 4 * GB, ".db": 4 * GB, ".json": 64 << 20}
MEDIA = {".m4a", ".mp3", ".wav", ".webm", ".ogg", ".opus", ".flac", ".aac", ".mp4", ".m4v", ".mov", ".mkv"}
MEDIA_CAP = 8 * GB
OTHER_CAP = 512 << 20


class TooBig(ValueError):
    pass


def cap_for(name):
    ext = Path(name or "").suffix.lower()
    return CAPS.get(ext) or (MEDIA_CAP if ext in MEDIA else OTHER_CAP)


class Uploads:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.items = {}
        self.lock = threading.Lock()

    def sweep(self):
        """At start: files of uploads that were never used (their tokens died with the last run)."""
        if self.folder.exists():
            for f in self.folder.iterdir():
                fs.delete(f)

    def receive(self, stream, length, name, caller):
        """Reads length bytes from stream into a new file; -> token. Raises TooBig before reading anything when the
        file is over its kind's cap, or ValueError when the body is shorter than announced."""
        name = Path(str(name or "upload")).name[:120] or "upload"
        if length < 0 or length > cap_for(name):
            raise TooBig(f"{name}: too big ({length} bytes)")
        self.folder.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(self.folder).free
        if length > free - (256 << 20):
            raise TooBig("not enough free space")
        ext = re.sub(r"[^\w.]", "", Path(name).suffix)[:12]
        path = self.folder / f"up-{secrets.token_hex(8)}{ext}"
        left = length
        try:
            with open(path, "wb") as out:
                while left > 0:
                    chunk = stream.read(min(PIECE, left))
                    if not chunk:
                        raise ValueError("the upload stopped early")
                    out.write(chunk)
                    left -= len(chunk)
        except BaseException:
            fs.delete(path)
            raise
        tok = secrets.token_urlsafe(18)
        with self.lock:
            self._expire()
            self.items[tok] = {"path": str(path), "name": name, "caller": tuple(caller), "until": time.time() + LIFETIME}
        return tok

    def pop(self, token, default=None):
        """The upload for this token ({path, name}) if the current caller sent it and it's still good; else default.
        Used once: the file is the taker's to delete."""
        from infra.routes import caller
        if not isinstance(token, str):
            return default
        with self.lock:
            self._expire()
            up = self.items.get(token)
            if not up:
                return default
            me = caller()
            if me[0] != "none" and tuple(up["caller"]) != tuple(me):
                return default  # another caller's file: not yours to use
            del self.items[token]
        return up

    def get(self, token, default=None):
        """Looks without taking (import previews read the file before the import uses it)."""
        from infra.routes import caller
        with self.lock:
            up = self.items.get(token) if isinstance(token, str) else None
            if not up or up["until"] < time.time():
                return default
            me = caller()
            if me[0] != "none" and tuple(up["caller"]) != tuple(me):
                return default
            return up

    def _expire(self):
        now = time.time()
        for t in [t for t, u in self.items.items() if u["until"] < now]:
            fs.delete(Path(self.items.pop(t)["path"]))

    def is_incoming(self, path):
        """True for a file inside the incoming folder (the only files a method may delete after using them)."""
        try:
            return Path(path).resolve().parent == self.folder.resolve()
        except OSError:
            return False
