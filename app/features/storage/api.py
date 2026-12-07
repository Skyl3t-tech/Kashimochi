"""What the app keeps on disk, and freeing space. The window's API methods (/api/<name>), mixed into server.Api."""
import re
import time

import video as vid
from infra import fs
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
