"""Backup of the library to one .zip, and restoring one (put in place at the next start). The window's API methods (/api/<name>), mixed into server.Api."""
import json
import shutil
import tempfile
import threading
import time
import traceback
from pathlib import Path

import video as vid
from infra.errors import UserError
from paths import AUDIO, CLIPS, COVERS, DATA, RESTORE, TAKES_DIR
from version import VERSION


class BackupApi:
    def export_backup(self, media=False):
        """One .zip in the export folder: the library (songs, lyrics, decks, cards, playlists), settings, covers and
        takes; with media, the songs' sound and videos too. Made in the background."""
        import sqlite3
        import zipfile
        out = self._unique(self._export_folder() / f"Kashimochi backup {time.strftime('%Y-%m-%d')}.zip")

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
                    z.writestr("manifest.json", json.dumps({"app": "Kashimochi", "version": VERSION, "created": time.time(), "media": bool(media)}))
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
                out.unlink(missing_ok=True)
                self.events.emit("backup", error=f"Couldn't make the backup: {e}")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        threading.Thread(target=work, daemon=True).start()
        return {"path": str(out)}

    def restore_backup(self, token):
        """Checks a backup and gets it ready: it's put in place the next time Kashimochi starts."""
        import zipfile
        up = self.uploads.pop(token, None)
        if not up:
            raise UserError("The file didn't arrive.")
        f = Path(up["path"])
        try:
            with zipfile.ZipFile(f) as z:
                names = z.namelist()
                if "library.db" not in names or "manifest.json" not in names:
                    raise UserError("This isn't a Kashimochi backup.")
                man = json.loads(z.read("manifest.json"))
                shutil.rmtree(RESTORE, ignore_errors=True)
                RESTORE.mkdir(parents=True)
                for n in names:
                    p = (RESTORE / n).resolve()
                    if not str(p).startswith(str(RESTORE.resolve())):  # nothing outside the folder
                        continue
                    if n.endswith("/"):
                        continue
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(n) as src, open(p, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile:
            raise UserError("This isn't a Kashimochi backup.")
        finally:
            f.unlink(missing_ok=True)
        return {"created": man.get("created"), "media": man.get("media"), "version": man.get("version")}

    def cancel_restore(self):
        shutil.rmtree(RESTORE, ignore_errors=True)
        return True
