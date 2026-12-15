"""Backup of the library to one .zip, and restoring one (put in place at the next start). The window's API methods (/api/<name>), mixed into server.Api."""
import json
import shutil
import tempfile
import threading
import time
import traceback
from pathlib import Path

from appname import NAME, NAME_NATIVE, SLUG
import video as vid
from infra import fs, log
from infra.errors import UserError
from paths import AUDIO, CLIPS, COVERS, DATA, RESTORE, TAKES_DIR
from version import VERSION


class BackupApi:
    def export_backup(self, media=False):
        """One .zip in the export folder: the library (songs, lyrics, decks, cards, playlists), settings, covers and
        takes; with media, the songs' sound and videos too. Made in the background."""
        import sqlite3
        import zipfile
        out = self._unique(self._export_folder() / f"{SLUG} backup {time.strftime('%Y-%m-%d')}.zip")

        def work():
            tmp = Path(tempfile.mkdtemp(prefix="lyricards-bk-"))
            try:
                db = tmp / "library.db"
                src = sqlite3.connect(str(DATA / "library.db"))
                dst = sqlite3.connect(str(db))
                src.backup(dst)  # a consistent copy, while the app keeps running
                dst.close()
                src.close()
                folders = [COVERS, TAKES_DIR] + ([AUDIO, CLIPS, vid.VIDEOS] if media else [])
                files = [(f, f.relative_to(DATA)) for d in folders if d.exists() for f in d.rglob("*") if f.is_file()]
                total = sum(f.stat().st_size for f, _ in files) or 1
                done = 0
                with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                    z.writestr("manifest.json", json.dumps({"app": NAME, "version": VERSION, "created": time.time(), "media": bool(media)}))
                    z.write(db, "library.db")
                    if (DATA / "settings.json").exists():
                        z.write(DATA / "settings.json", "settings.json")
                    for f, rel in files:
                        packed = f.suffix.lower() in (".m4a", ".mp4", ".webm", ".jpg", ".png", ".opus", ".mp3")
                        z.write(f, rel.as_posix(), compress_type=zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED)
                        done += f.stat().st_size
                        self.events.emit("backup", progress=done / total)
                self.events.emit("backup", done=True, path=str(out))
            except Exception as e:
                traceback.print_exc()
                fs.delete(out)
                self.events.emit("backup", error=f"Couldn't make the backup: {e}")
            finally:
                fs.delete(tmp)
        threading.Thread(target=work, daemon=True).start()
        return {"path": str(out)}

    # what a backup may hold (F35): the library, settings and the folders export_backup writes; nothing else is restored
    TOP_FILES = ("manifest.json", "library.db", "settings.json")
    FOLDERS = ("covers", "takes", "audio", "clips", "videos")

    @classmethod
    def _restore_target(cls, name):
        """Where a backup's entry goes in the restore folder, or None for a name a backup doesn't hold."""
        if not name or name.endswith("/") or "\\" in name or name.startswith("/") or ":" in name or "\0" in name:
            return None
        parts = name.split("/")
        if any(p in ("", ".", "..") for p in parts):
            return None
        if not (name in cls.TOP_FILES or (len(parts) == 2 and parts[0] in cls.FOLDERS and not parts[1].startswith("."))):
            return None
        root = RESTORE.resolve()
        target = (RESTORE / name).resolve()
        return target if target.is_relative_to(root) and target != root else None

    def restore_backup(self, token):
        """Checks a backup and gets it ready: it's put in place the next time the app starts. Read from the uploaded
        file in pieces (any size), and only the names a backup holds, inside the restore folder."""
        import zipfile
        up = self.uploads.pop(token, None)
        if not up:
            raise UserError("The file didn't arrive.")
        f = Path(up["path"])
        try:
            with zipfile.ZipFile(f) as z:
                names = z.namelist()
                if "library.db" not in names or "manifest.json" not in names:
                    raise UserError(f"This isn't a {NAME_NATIVE} backup.")
                try:
                    man = json.loads(z.read("manifest.json"))
                except ValueError:
                    raise UserError(f"This isn't a {NAME_NATIVE} backup.")
                fs.delete(RESTORE)
                RESTORE.mkdir(parents=True)
                skipped = 0
                for n in names:
                    p = self._restore_target(n)
                    if p is None:
                        skipped += not n.endswith("/")
                        continue
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(n) as src, open(p, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
                if skipped:
                    log.say("backup", f"restore: left out {skipped} unexpected entries")
        except zipfile.BadZipFile:
            raise UserError(f"This isn't a {NAME_NATIVE} backup.")
        finally:
            fs.delete(f)
        return {"created": man.get("created"), "media": man.get("media"), "version": man.get("version")}

    def cancel_restore(self):
        fs.delete(RESTORE)
        return True
