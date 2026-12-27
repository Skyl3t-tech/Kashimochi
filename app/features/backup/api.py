"""Backup of the library to one .zip, and restoring one (put in place at the next start). The window's API methods (/api/<name>), mixed into server.Api."""
import hashlib
import json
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
            tmp = Path(tempfile.mkdtemp(prefix="kashimochi-bk-"))
            part = fs.partial(out)  # the backup has its real name only once it's written and checked (F08, R3)
            try:
                db = tmp / "library.db"
                src = sqlite3.connect(str(DATA / "library.db"))
                dst = sqlite3.connect(str(db))
                src.backup(dst)  # a consistent copy, while the app keeps running
                fmt = dst.execute("PRAGMA user_version").fetchone()[0]
                # songs whose sound stays where it was (file_copy off) aren't in the library's folders, so not in the
                # backup: the window says how many (review, 20 Dec)
                left = sum(1 for (a,) in dst.execute("SELECT audio FROM songs WHERE COALESCE(audio, '') != ''")
                           if not fs.is_inside(AUDIO / a, AUDIO)) if media else 0
                dst.close()
                src.close()
                folders = backup_folders()
                names = ["covers", "takes"] + (["audio", "clips", "videos"] if media else [])
                # (named by folder, not by place: on a phone the songs' sound isn't inside the data folder)
                files = [(f, Path(n) / f.relative_to(folders[n])) for n in names if folders[n].exists()
                         for f in folders[n].rglob("*") if f.is_file() and not fs.PARTIAL_TAG + "." in f.name]
                total = sum(f.stat().st_size for f, _ in files) or 1
                done = 0
                sums = {}
                with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                    sums["library.db"] = _put(z, db, "library.db")
                    if (DATA / "settings.json").exists():
                        sums["settings.json"] = _put(z, DATA / "settings.json", "settings.json")
                    for f, rel in files:
                        packed = f.suffix.lower() in (".m4a", ".mp4", ".webm", ".jpg", ".png", ".opus", ".mp3")
                        sums[rel.as_posix()] = _put(z, f, rel.as_posix(), zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED)
                        done += f.stat().st_size
                        self.events.emit("backup", progress=done / total)
                    # last, with every file's SHA-256: restore checks each one against it
                    z.writestr("manifest.json", json.dumps({"app": NAME, "version": VERSION, "created": time.time(),
                                                            "media": bool(media), "format": fmt, "files": sums}))
                verify_backup(part)  # read back: every file there with its SHA-256, the library sound
                fs.finish(part, out)
                self.events.emit("backup", done=True, path=str(out), verified=True, left=left)
            except Exception as e:
                traceback.print_exc()
                fs.delete(part)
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
        file in pieces (any size), and only the names a backup holds, inside the restore folder. Refused (nothing
        kept) when it can't be verified: a file whose SHA-256 differs from its manifest, a damaged zip, a library
        that fails its integrity check, or one made by a newer version of the app (R3)."""
        import zipfile
        up = self.uploads.pop(token, None)
        if not up:
            raise UserError("The file didn't arrive.")
        f = Path(up["path"])
        made = False  # the restore folder is this call's (removed again when the checks fail)
        try:
            with zipfile.ZipFile(f) as z:
                names = z.namelist()
                if "library.db" not in names or "manifest.json" not in names:
                    raise UserError(f"This isn't a {NAME_NATIVE} backup.")
                try:
                    man = json.loads(z.read("manifest.json"))
                    if not isinstance(man, dict):
                        raise ValueError
                except ValueError:
                    raise UserError(f"This isn't a {NAME_NATIVE} backup.")
                _not_newer(man.get("format"))
                sums = man.get("files") if isinstance(man.get("files"), dict) else None
                fs.delete(RESTORE)
                RESTORE.mkdir(parents=True)
                made = True
                skipped = 0
                got = {}
                for n in names:
                    p = self._restore_target(n)
                    if p is None:
                        skipped += not n.endswith("/")
                        continue
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(n) as src, open(p, "wb") as dst:  # zipfile checks each entry's CRC as it reads
                        got[n] = _copy_hashed(src, dst)
                if skipped:
                    log.say("backup", f"restore: left out {skipped} unexpected entries")
                if sums is not None:  # a 2.0 backup: every file it lists, with the same SHA-256
                    bad = [n for n, h in sums.items() if self._restore_target(n) and got.get(n) != h]
                    if bad:
                        raise UserError(f"This backup is damaged ({len(bad)} files don't match, e.g. {bad[0]}). "
                                        "Nothing was restored.")
                _library_ok(RESTORE / "library.db")
                fs.atomic_write_json(RESTORE / VERIFIED, {"checked": time.time(), "sha256": sums is not None})
        except zipfile.BadZipFile:
            if made:
                fs.delete(RESTORE)
            raise UserError(f"This isn't a {NAME_NATIVE} backup, or it's damaged.")
        except UserError:
            if made:
                fs.delete(RESTORE)
            raise
        finally:
            fs.delete(f)
        return {"created": man.get("created"), "media": man.get("media"), "version": man.get("version"),
                "verified": "sha256" if sums is not None else "crc"}

    def restore_result(self):
        """(V, 22 Dec) once, after a start that restored a backup (or couldn't): {"ok", "created", "error"}, else None."""
        import server
        f = DATA / server.RESTORE_RESULT
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        fs.delete(f)
        return r

    def cancel_restore(self):
        """-> True when something was waiting (False: it's in place already)."""
        with RESTORING:
            was = (RESTORE / "library.db").exists()
            fs.delete(RESTORE)
        return was


def backup_folders():
    """A backup's folders by name -> where they are on this device (on a phone the songs' sound, clips and takes are
    in the app's external folder, not in the data folder)."""
    return {"covers": COVERS, "takes": TAKES_DIR, "audio": AUDIO, "clips": CLIPS, "videos": vid.VIDEOS}


RESTORING = threading.Lock()  # held while what waits is put in place, or cancelled
VERIFIED = ".verified"  # in the restore folder: written only after the checks; apply_restore needs it


def _copy_hashed(src, dst):
    h = hashlib.sha256()
    for chunk in iter(lambda: src.read(1 << 20), b""):
        h.update(chunk)
        dst.write(chunk)
    return h.hexdigest()


def _put(z, path, name, compress=None):
    """One file into the zip, read once: -> its SHA-256."""
    import zipfile
    info = zipfile.ZipInfo.from_file(path, name)
    info.compress_type = zipfile.ZIP_DEFLATED if compress is None else compress
    with open(path, "rb") as src, z.open(info, "w", force_zip64=True) as dst:
        return _copy_hashed(src, dst)


def _not_newer(fmt):
    from store import FORMAT
    if isinstance(fmt, int) and fmt > FORMAT:
        raise UserError(f"This backup was made by a newer version of {NAME_NATIVE} (library format {fmt}; this one reads up "
                        f"to {FORMAT}). Install the newest version to restore it. Nothing was restored.")


def _library_ok(path):
    """The backup's library opens, passes SQLite's integrity check and is not newer than this app."""
    import sqlite3
    try:
        db = sqlite3.connect(str(path))
        try:
            ok = db.execute("PRAGMA integrity_check").fetchone()[0]
            fmt = db.execute("PRAGMA user_version").fetchone()[0]
            db.execute("SELECT COUNT(*) FROM songs").fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        ok, fmt = "unreadable", 0
    if ok != "ok":
        raise UserError(f"The library in this backup is damaged ({ok}). Nothing was restored.")
    _not_newer(fmt)


def verify_backup(path):
    """Reads a backup back: every file its manifest lists, with that SHA-256 (zipfile also checks each CRC), and its
    library sound. Raises UserError when it doesn't match."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        man = json.loads(z.read("manifest.json"))
        sums = man.get("files") or {}
        if "library.db" not in sums:
            raise UserError("The backup has no library in it.")
        tmp = Path(tempfile.mkdtemp(prefix="kashimochi-bkv-"))
        try:
            for n, h in sums.items():
                with z.open(n) as src:
                    if n == "library.db":
                        with open(tmp / "library.db", "wb") as dst:
                            got = _copy_hashed(src, dst)
                    else:
                        got = _copy_hashed(src, _Null())
                if got != h:
                    raise UserError(f"The backup didn't read back the same ({n}).")
            _library_ok(tmp / "library.db")
        finally:
            fs.delete(tmp)
    return True


class _Null:
    def write(self, b):
        return len(b)
