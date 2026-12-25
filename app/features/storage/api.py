"""What the app keeps on disk, and freeing space. The window's API methods (/api/<name>), mixed into server.Api."""
import re
import time

import video as vid
from infra import fs, log
from paths import AUDIO, DATA, DICTS, KARAOKE_DIR, MODELS, TAKES_DIR, VOCALS_DIR


class StorageApi:
    def _size(self, files):
        n = b = 0
        for f in files:
            try:
                b += f.stat().st_size
                n += 1
            except OSError:
                pass
        return {"bytes": b, "count": n}

    def storage(self):
        """What the app keeps on disk, by kind."""
        rec = lambda d: [f for f in d.rglob("*") if f.is_file()] if d.exists() else []
        kar = [f for f in KARAOKE_DIR.glob("*") if f.is_file()] if KARAOKE_DIR.exists() else []
        keys = [f for f in kar if re.search(r"\.k[+-]\d+\.", f.name)]
        vids = [f for f in kar if f.suffix == ".mp4"]
        return [
            {"key": "audio", **self._size(rec(AUDIO))}, {"key": "videos", **self._size(rec(vid.VIDEOS))},
            {"key": "karaoke", **self._size([f for f in kar if f not in keys and f not in vids])},
            {"key": "keys", **self._size(keys)}, {"key": "vocals", **self._size(rec(VOCALS_DIR))},
            {"key": "takes", **self._size(rec(TAKES_DIR))}, {"key": "models", **self._size(rec(MODELS))},
            {"key": "dicts", **self._size(rec(DICTS))}, {"key": "folder", "path": str(DATA)},
        ]

    def cleanup(self, what):
        """Frees space: 'keys' (prepared keys other than the one each song is sung in), 'vocals' (separated voices,
        made again when needed), 'old' (karaoke versions of songs not sung in 60 days)."""
        freed = 0

        def rm(f):
            nonlocal freed
            try:
                freed += f.stat().st_size
                fs.delete(f)
            except OSError:
                pass
        if what == "keys" and KARAOKE_DIR.exists():
            keep = {r["id"]: int(r["kara_key"] or 0) for r in self.store.q("SELECT id, kara_key FROM songs")}
            for f in KARAOKE_DIR.glob("*.k*.m4a"):
                m = re.match(r"^(.*)\.k([+-]\d+)(\.voice)?\.m4a$", f.name)
                if m and keep.get(m.group(1)) != int(m.group(2)):
                    rm(f)
        elif what == "vocals" and VOCALS_DIR.exists():
            for f in VOCALS_DIR.glob("*.flac"):
                rm(f)
        elif what == "old":
            limit = time.time() - 60 * 86400
            for r in self.store.q("SELECT id, sung_at FROM songs"):
                files = list(KARAOKE_DIR.glob(f"{r['id']}.*")) if KARAOKE_DIR.exists() else []
                if not files or (r["sung_at"] or 0) > limit or r["id"] in self.kara:
                    continue
                if max(f.stat().st_mtime for f in files) > limit:  # made recently, not sung yet
                    continue
                for f in files:
                    rm(f)
                (VOCALS_DIR / f"{r['id']}.flac").exists() and rm(VOCALS_DIR / f"{r['id']}.flac")
        self.events.emit("songs")
        return {"freed": freed}

    # ------------------------------------------------ a 1.10 library on this computer (spec §4; libmove.py). Window only.
    def oldlib_find(self):
        """1.10 libraries found on this computer, by number (the window never sends a path back), and where this
        library came from if it was moved (Settings › Data: "Your 1.10 library is still on this computer")."""
        import libmove
        self._oldlibs = libmove.find(DATA)
        found = [{"n": i, "where": str(f["data"]), "size": f["size"], "songs": f["songs"], "cards": f["cards"],
                  "running": f["running"], "models": libmove.size_of(f["models"]) if f["models"] else 0}
                 for i, f in enumerate(self._oldlibs)]
        return {"found": found, "free": libmove._free(DATA.parent), "moved": libmove.moved_from(DATA),
                "waiting": (libmove.pending(DATA) or {}).get("rows", {}).get("songs"),
                "busy": bool(getattr(self, "_oldbusy", False)), "songs_here": self.store.one("SELECT COUNT(*) n FROM songs")["n"]}

    def oldlib_move(self, n, models=True):
        """Copies library n (from oldlib_find) and checks the copy, in the background ("oldlib" events). The copy takes
        this library's place at the next start; the old folder is only read, never changed."""
        import threading

        import libmove
        from infra.errors import UserError
        found = getattr(self, "_oldlibs", None) or []
        if not isinstance(n, int) or not 0 <= n < len(found):
            raise UserError("Look for the old library again.")
        if self.store.one("SELECT COUNT(*) n FROM songs")["n"]:
            raise UserError("This library already has songs: the old one can only be copied into an empty library.")
        if getattr(self, "_oldbusy", False):
            return True
        f = found[n]
        self._oldbusy = True

        def work():
            try:
                s = libmove.prepare(f["data"], DATA, f["models"] if models else None, MODELS,
                                    progress=lambda x, rel: self.events.emit("oldlib", progress=x))
                self.events.emit("oldlib", done=True, songs=s["rows"].get("songs", 0), restart=True)
            except libmove.MoveRefused as e:
                self.events.emit("oldlib", error=str(e))
            except Exception as e:
                log.error("library", "the 1.10 library couldn't be copied")
                self.events.emit("oldlib", error=f"The old library couldn't be copied: {e}")
            finally:
                self._oldbusy = False
        threading.Thread(target=work, daemon=True, name="oldlib").start()
        return True
