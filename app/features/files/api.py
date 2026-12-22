"""Songs from your own files (F01–F04): an audio or video file, or a whole folder, made into songs like a link would be,
without the download. Links (yt-dlp) stay as they are; this is a second way in.

- add_file(path): the song's id comes from the file's content (the same file added twice is one song); the file is copied
  into the library (setting "file_copy", default on) or left where it is (the song keeps its path, size and date). A
  video file becomes the song's video, its sound the song's audio.
- Names from the tags (title, artist, album), else "Artist - Title" from the file name (read.names_from_file, F05);
  the cover picture from the tags, else a frame of the video; the language guessed from the names and lyrics.
- Lyrics: a same-name .lrc (timed: used as they are, the words timed after) or .txt (lined up with the transcription),
  else the tags' lyrics, else a video's subtitles (embedded or a same-name .srt/.ass/.vtt); otherwise transcribed.
- add_folder(path): every supported file in it (and its subfolders), with progress and a summary; files already in the
  library are skipped; the free space is checked before anything is copied; Stop keeps or removes what was added.
- Watched folders (setting "watch_folders"): files that appear there are added once they stop growing; a song left
  where it was follows its file when it is moved or renamed (same content), and is marked missing while it is gone.
- Files dropped on the window, or handed over by "Open with" / a second start of the app (launcher handoff).

Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/files.py lines 176–360 and 362–504, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F01 "publish")
Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/files.py lines 362–504 and 541–598, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F02 "publish")
Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/watch.py lines 1–95, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F03 "publish")
Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/files.py lines 519–566, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F04 "publish")
Adapted to this app: songs stay kind "song" (so karaoke, Studio and study treat them as any song) with source_path set;
the app's store, job runner (step "file", F09), events ("songs", "song", "import", "files") and progress; results
written through fs.writing (F08); plain lyrics wait in lyrics_given until the transcription lines them up; the duet
split of a timed lyrics file was left out (F29 is not part of this app); removing an import goes through
delete_song, which never deletes a file outside the data folder.
"""
import json
import os
import shutil
import threading
import time
import traceback
import urllib.parse
from pathlib import Path

import lang as languages
import lyrics as lyr
import video as vid
from infra import fs, log
from infra.errors import UserError
from paths import AUDIO, COVERS, DATA, NO_WINDOW, tool

from . import read
from .read import FileError, file_error

WAITING = ("queued", "working")  # a song's statuses while it's still being made
WATCH_EVERY = float(os.environ.get("KM_WATCH_EVERY") or 5)


def copy_setting(settings, copy):
    copy = settings.get("file_copy") if copy is None else copy
    return True if copy is None else bool(copy)


class FilesApi:
    # ------------------------------------------------------------------ state
    def _files_init(self):
        self._files_lock = threading.RLock()
        self._imports = set()  # Stop events of the folder imports running now
        self._batches = {}  # batch id -> its Stop event
        self._watch_lock = threading.Lock()
        self._watch_seen, self._watch_done = {}, set()

    # ------------------------------------------------------------------ a file
    def add_file(self, path, copy=None, lang="auto", tags=None, quiet=False, batch=None):
        """Adds a sound or video file as a song. -> {"id", "already": bool}. The copying and everything after it
        happen in the background (job "file"). batch: the folder import it comes from (for its Stop)."""
        p = Path(path)
        if not p.is_file():
            raise file_error("FILE-MISSING", f"{p.name} isn't there any more.")
        if not read.supported(p):
            raise file_error("FILE-FORMAT", f"{p.name} isn't a sound or video file the app can use.")
        if read.library_of(p):
            raise file_error("IN-LIBRARY", f"{p.name} is one of the app's own files, not a song to add.")
        if read.looks_like_text(p):
            raise file_error("FILE-FORMAT", f"{p.name} isn't a sound or video file that can be read.")
        sid = "file-" + read.file_hash(p)
        s = self.store.song(sid)
        if s:
            if tags:
                self._add_tags(sid, tags)
            old = s.get("source_path") or ""
            if old and old != str(p) and not s.get("file_copy") and not os.path.isfile(old):
                # found again (moved or renamed): the song left where it was follows its file
                self.store.save_song(sid, source_path=str(p), missing=0)
                if s.get("audio") == old:
                    self.store.save_song(sid, audio=str(p))
                if s.get("video") == old:
                    self.store.save_song(sid, video=str(p))
                log.say("files", f"{sid} found again at its new place")
                self.events.emit("songs")
            return {"id": sid, "already": True}
        copy = copy_setting(self.settings, copy)
        self.store.revive(sid)  # (deleted earlier in this run: added again now)
        st = p.stat()
        artist, title = read.names_from_file(p)
        self.store.save_song(sid, kind="song", status="queued", step="Waiting to be added...", title=title, artist=artist,
                             lang=lang or "auto", source_path=str(p), file_size=st.st_size, file_mtime=st.st_mtime,
                             file_copy=1 if copy else 0, file_hash=sid[5:], missing=0,
                             tags=json.dumps(tags or [], ensure_ascii=False), batch=batch)
        self.jobs.submit(sid, "file")
        if not quiet:
            self.events.emit("songs")
        return {"id": sid, "already": False}

    def _job_file(self, sid, ctx=None):
        s = self.store.song(sid)
        if not s or s.get("status") == "stopped" or sid in self.stopped:
            return
        src = Path(s.get("source_path") or "")
        if not src.is_file():
            self.store.save_song(sid, missing=1)
            raise file_error("FILE-MISSING", f"{src.name} isn't there any more.")
        self.store.save_song(sid, status="working")
        self.progress(sid, "Reading the file...", 0.02)
        info = read.read_tags(src)
        probe = vid.probe(src)
        if not probe.get("audio"):
            raise file_error("FILE-FORMAT", f"{src.name} has no sound in it.")
        is_video = read.is_video(src) and any(not v.get("cover") for v in probe.get("video", []))
        copy = bool(s.get("file_copy"))
        if copy:
            self._check_space(src.stat().st_size * (1.1 if is_video else 1.0))
        artist, title = read.names_from_file(src)
        title, artist = info["title"] or title, info["artist"] or artist
        given, kind = read.lyrics_beside(src)
        if not given and info["lyrics"]:
            given, kind = info["lyrics"], "tags"
        lang = s.get("lang") or "auto"
        if lang == "auto":
            lang = languages.detect(" ".join(t for t in (title, artist, given) if t)) or "auto"
        self.store.save_song(sid, title=title, artist=artist, album=info["album"], duration=probe.get("duration") or 0, lang=lang)
        self.events.emit("songs")
        AUDIO.mkdir(parents=True, exist_ok=True)
        video, audio = "", ""
        if is_video:
            self.progress(sid, "Copying the video..." if copy else "Reading the video...", 0.05)
            if copy:
                video = self._copy(src, vid.VIDEOS / f"{sid}{src.suffix.lower()}").name
            else:
                video = str(src)
            self._check(ctx)
            self.progress(sid, "Taking the sound from the video...", 0.1)
            audio = Path(vid.extract_audio(vid.VIDEOS / video, AUDIO / f"{sid}.m4a")).name
        else:
            self.progress(sid, "Copying the file..." if copy else "Reading the file...", 0.05)
            audio = self._copy(src, AUDIO / f"{sid}{src.suffix.lower()}").name if copy else str(src)
        if sid in self.stopped:
            return
        self._check(ctx)
        thumb = self._file_cover(sid, src, probe, video)
        self.store.save_song(sid, audio=audio, video=video or None, thumb=thumb)
        self.events.emit("songs")
        if given and self._file_lyrics(sid, given, kind):
            return
        if given:  # plain lyrics: lined up with the transcription once it's made (_given_lyrics)
            if is_video and self._file_subtitles(sid, src):
                return
            self.store.save_song(sid, lyrics_given=given)
            return self._queue_transcription(sid, None)
        found, how = self._lrclib_first(sid)
        self._check(ctx)
        if how == "synced":
            return self._use_found(sid, found)
        if is_video and self._file_subtitles(sid, src):
            return
        self._transcribe_with(sid, found)

    def _check_space(self, need):
        DATA.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(DATA).free
        if need + 200 * 1024 * 1024 > free:  # (some room left for the voice and the karaoke files)
            gb = lambda b: f"{b / 1024 ** 3:.1f} GB"  # noqa: E731
            raise file_error("DISK-FULL", f"Not enough room to copy it: it needs {gb(need)}, {gb(free)} is free on the library's drive.")

    @staticmethod
    def _copy(src, dest):
        """A copy that's whole or not there (F08: written under its .partial name, then named)."""
        with fs.writing(dest) as tmp:
            shutil.copyfile(src, tmp)
        return Path(dest)

    def _file_cover(self, sid, src, probe, video):
        import subprocess
        COVERS.mkdir(parents=True, exist_ok=True)
        dest = COVERS / f"{sid}.jpg"
        if any(v.get("cover") for v in probe.get("video", [])):  # the picture in the tags
            w = fs.writing(dest)
            p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-map", "0:v:0", "-frames:v", "1",
                                "-vf", "scale='min(640,iw)':-2", str(w.tmp)], capture_output=True, timeout=60,
                               creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            if p.returncode == 0 and w.tmp.exists():
                w.done()
                return dest.name
            w.drop()
        if video:
            f = vid.frame(vid.VIDEOS / video, min(30.0, (probe.get("duration") or 60) * 0.3), dest)
            return Path(f).name if f else ""
        return ""

    def _file_lyrics(self, sid, text, kind):
        """Timed lyrics (.lrc, or lines with times in the tags): used as they are, then each word timed from the
        song. False for plain lyrics."""
        lines = lyr.plain_to_lines(text)
        if not lines or not all(l["start"] is not None for l in lines):
            return False
        lyr.fill_gaps(lines, (self.store.song(sid) or {}).get("duration"))
        self.store.save_lines(sid, lines)
        self.store.save_song(sid, lyrics_source={"lrc": "Lyrics file (.lrc)", "txt": "Lyrics file"}.get(kind, "The file's lyrics"))
        self._ready_with_lyrics(sid)
        return True

    def _file_subtitles(self, sid, src):
        s = self.store.song(sid)
        lang = s.get("lang")
        probe = vid.probe(src)
        choices = [{"kind": "embedded", "n": x["n"], "lang": x["lang"], "label": f"track {x['n'] + 1}", "auto": False}
                   for x in probe.get("subs", []) if x.get("text")] + vid.sidecar_subs(src)
        if not choices:
            return False
        if lang not in languages.LANGUAGES and len({c["lang"] for c in choices if c["lang"] in languages.LANGUAGES}) == 1:
            lang = next(c["lang"] for c in choices if c["lang"] in languages.LANGUAGES)
            self.store.save_song(sid, lang=lang)
        ref = {"id": sid, "kind": "file", "ref": str(src), "extra": {}}
        target = self._choose_sub(choices, lang, "auto") if lang in languages.LANGUAGES else None
        cues = []
        if target:
            self.progress(sid, "Reading the subtitles...", 0.2)
            cues = self._sub_cues(ref, target)
        else:  # tracks whose language isn't named (a same-name .srt): their language read from their text
            for c in [c for c in choices if c["lang"] not in languages.LANGUAGES][:3]:
                got = self._sub_cues(ref, c)
                said = languages.detect(" ".join(x["text"] for x in got[:40]))
                if len(got) >= 3 and said in languages.LANGUAGES and lang in (said, "auto", "", None):
                    target, cues, lang = c, got, said
                    self.store.save_song(sid, lang=said)
                    break
        if not target or len(cues) < 3:
            return False
        self.store.save_lines(sid, [{"start": round(c["start"], 2), "end": round(c["end"], 2), "text": c["text"]} for c in cues])
        self.store.save_song(sid, lyrics_source=f"Subtitles ({target['label']})")
        self._ready_with_lyrics(sid)
        return True

    def _ready_with_lyrics(self, sid):
        self.analyze(sid)
        self.store.save_song(sid, status="ready", step="", error="")
        self._done(sid)
        threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
        self.events.emit("song", id=sid, status="ready")
        self.events.emit("songs")
        self._queue_timing(sid)  # each word's time, from the singing

    def _given_lyrics(self, sid, words):
        """After the transcription of a song whose plain lyrics came with its file: those lyrics, lined up with what
        was heard, in place of the transcription's own lines. -> True when used."""
        s = self.store.song(sid) or {}
        given = s.get("lyrics_given") or ""
        lines = lyr.plain_to_lines(given) if given else []
        if not lines:
            return False
        online = s.get("lyrics_source") == "LRCLIB"
        if online and lyr.heard_share(lines, words or []) < self.HEARD_ENOUGH:  # not this song's: the transcription's own
            log.say("lyrics", f"{sid}: LRCLIB's lyrics aren't what is sung; the transcription is used")
            self.store.save_song(sid, lyrics_given=None, lyrics_source=None, lyrics_page=None)
            return False
        lines = lyr.align(lines, words) if words else lines
        if online and words:
            lines = lyr.drop_unsung_end(lines, words, s.get("duration"))
        if not words:
            lyr.fill_gaps(lines, s.get("duration"))
        self.store.save_lines(sid, lines)
        self.store.save_song(sid, lyrics_given=None,
                             lyrics_source=("LRCLIB" if online else "Lyrics file") + " (timed from the transcription)")
        return True

    # ------------------------------------------------------------------ playing a file left where it is
    @staticmethod
    def media_url(s, which):
        """The window's address of a song's sound or video: in the library, or (a song left where its file is, F01)
        /media/own/<song>/<which>, which serves only that song's own file (FilesApi.own_media)."""
        name = s.get(which) or ""
        if not name:
            return ""
        if os.path.isabs(name):
            return f"/media/own/{s['id']}/{which}{os.path.splitext(name)[1].lower()}"
        return f"/media/{'audio' if which == 'audio' else 'videos'}/{urllib.parse.quote(name)}"

    def own_media(self, sid, which):
        """/media/own/<song>/<audio|video>: a song's own file left where it is (never any other path)."""
        s = self.store.song(sid) if sid else None
        if not s or which not in ("audio", "video"):
            return None
        val, src = s.get(which) or "", s.get("source_path") or ""
        if not val or val != src or not os.path.isabs(val):
            return None
        return Path(val) if os.path.isfile(val) else None

    # ------------------------------------------------------------------ a folder
    def add_folder(self, path, recursive=True, copy=None, tags=None):
        """Every supported file in a folder, as songs, in the background. -> {"files", "size", "batch"}.
        Events "import": progress, then a summary (added, already, skipped with the reason)."""
        root = Path(path or "")
        if not path or not root.is_dir():
            raise file_error("FILE-MISSING", f"{root.name or 'That folder'} isn't there any more.")
        found, files = read.songs_in(root, recursive)
        if found and not files:
            raise file_error("IN-LIBRARY", "This folder holds the app's own files: its songs are already here.")
        copy = copy_setting(self.settings, copy)
        stop = threading.Event()  # its own: Stop ends the imports running now, not one started after
        batch = f"{int(time.time())}|{root}"
        with self._files_lock:
            self._imports.add(stop)
            self._batches[batch] = stop
        threading.Thread(target=self._folder, args=(root, files, copy, tags, stop, batch), daemon=True, name="files-folder").start()
        return {"files": len(files), "size": sum(f.stat().st_size for f in files), "batch": batch}

    def folder_info(self, path, recursive=True):
        return read.folder_info(path, copy_setting(self.settings, None), recursive)

    def imports(self):
        """The folder imports that still have songs waiting or being made (also after a restart: songs.batch).
        -> [{"id", "folder", "started", "songs", "waiting", "ready", "adding": bool}]"""
        out = {}
        for r in self.store.q("SELECT batch, status, COUNT(*) AS n FROM songs WHERE COALESCE(batch, '') <> '' "
                              "GROUP BY batch, status"):
            b = out.setdefault(r["batch"], {"id": r["batch"], "songs": 0, "waiting": 0, "ready": 0})
            b["songs"] += r["n"]
            if r["status"] in WAITING:
                b["waiting"] += r["n"]
            elif r["status"] == "ready":
                b["ready"] += r["n"]
        with self._files_lock:
            adding = {b for b, stop in self._batches.items() if not stop.is_set() and stop in self._imports}
        for b in adding:
            out.setdefault(b, {"id": b, "songs": 0, "waiting": 0, "ready": 0})
        for b in out.values():
            started, _, folder = b["id"].partition("|")
            b.update(folder=folder, started=float(started) if started.isdigit() else None, adding=b["id"] in adding)
        rows = [b for b in out.values() if b["waiting"] or b["adding"]]
        return sorted(rows, key=lambda b: b["started"] or 0, reverse=True)

    def stop_import(self, batch=None, remove=False):
        """batch None: stops adding the folders being imported now (the songs already added carry on). A batch (from
        imports()): stops adding it, takes its songs out of every queue and stops their work, and with remove also
        takes the songs it added out of the library with their files in the library (your own files are never
        touched). Event "import" {id, stopped_songs, removed, finished} when done. -> {"songs": n}"""
        with self._files_lock:
            stops = list(self._imports) if batch is None else [self._batches.get(batch)]
            for stop in stops:
                if stop:
                    stop.set()
        if batch is None:
            return {"songs": 0}
        songs = self.store.q("SELECT id, status FROM songs WHERE batch = ?", (batch,))
        threading.Thread(target=self._stop_batch, args=(batch, songs, bool(remove)), daemon=True, name="files-stop").start()
        return {"songs": len(songs)}

    def _stop_batch(self, batch, songs, remove):
        stopped = removed = 0
        try:
            for s in songs:
                if s["status"] in WAITING or s["status"] == "new":
                    self.cancel(s["id"])
                    stopped += 1
            if remove:
                time.sleep(1)  # (the stopped jobs end and let go of their files)
                for s in songs:
                    try:
                        self.delete_song(s["id"])  # never a file outside the data folder (F08)
                        removed += 1
                    except Exception:
                        log.error("files", f"couldn't remove {s['id']}")
            else:
                self.store.x("UPDATE songs SET batch = NULL WHERE batch = ?", (batch,))  # (done: not listed again)
        finally:
            with self._files_lock:
                self._batches.pop(batch, None)
            self.events.emit("import", id=batch, stopped_songs=stopped, removed=removed, finished=True, stopped=True)
            self.events.emit("songs")

    def _folder(self, root, files, copy, tags, stop, batch):
        out = {"id": batch, "folder": str(root), "total": len(files), "done": 0, "added": 0, "already": 0, "skipped": []}
        try:
            new = []
            for f in files:  # what's new, and the room it needs
                try:
                    if self.store.song("file-" + read.file_hash(f)):
                        out["already"] += 1
                    else:
                        new.append(f)
                except OSError as e:
                    out["skipped"].append({"file": str(f), "reason": str(e)})
            if copy:
                try:
                    self._check_space(sum(f.stat().st_size for f in new))
                except UserError as e:
                    self.events.emit("import", **out, error=str(e), code="DISK-FULL", finished=True)
                    return
            out["done"] = out["already"]
            last = 0.0
            for f in new:
                if stop.is_set():
                    self.events.emit("import", **out, stopped=True, finished=True)
                    return
                try:
                    r = self.add_file(f, copy=copy, tags=tags, quiet=True, batch=batch)
                    out["added" if not r["already"] else "already"] += 1
                except UserError as e:
                    out["skipped"].append({"file": str(f), "reason": str(e), "code": getattr(e, "code", "")})
                out["done"] += 1
                if time.time() - last > 0.5:
                    last = time.time()
                    self.events.emit("import", **out)
                    self.events.emit("songs")
            self.events.emit("songs")
            self.events.emit("import", **out, finished=True)
        except Exception as e:
            traceback.print_exc()
            self.events.emit("import", **out, error=str(e), finished=True)
        finally:
            with self._files_lock:
                self._imports.discard(stop)

    # ------------------------------------------------------------------ the window's routes
    def add_files(self, paths, copy=None, tags=None):
        """-> [{"path", "id", "already"} or {"path", "error", "code"}], in the order given."""
        out = []
        for p in paths or []:
            try:
                out.append({"path": p, **self.add_file(p, copy=copy, tags=tags)})
            except FileError as e:
                out.append({"path": p, "error": str(e), "code": e.code})
        if any(x.get("id") for x in out):
            self.events.emit("songs")
        return out

    def drop_add(self, paths):
        """Files and folders dropped on the window: files added as songs, folders imported.
        -> {"files": [...add_files], "folders": [...add_folder]}"""
        paths = [p for p in paths or [] if isinstance(p, str) and p]
        files = [p for p in paths if not os.path.isdir(p)]
        folders = [p for p in paths if os.path.isdir(p)]
        return {"files": self.add_files(files) if files else [], "folders": [self.add_folder(f) for f in folders]}

    def handoff_files(self, paths):
        """Files another start of the app gave this one ("Open with", a second launch): added, and the window told
        (event "files", which shows them)."""
        got = self.drop_add(paths)
        self.events.emit("files", **got)
        return got

    def pick_songs(self, folder=False, ask=False):
        """The window's file (or folder) picker, then added in the background. -> {"picked": n, "added", "already",
        "skipped", "first"}; a folder with ask: {"picked": 0, "ask": folder_info}, nothing added (add_folder next)."""
        hook = self.hooks.get("pick_folder" if folder else "pick_songs")
        if not hook:
            raise UserError("Choosing files works in the app's window.")
        got = hook()
        if not got:
            return {"picked": 0}
        if folder and ask:
            return {"picked": 0, "ask": self.folder_info(got)}
        if folder:
            r = self.add_folder(got)
            if not r["files"]:
                raise UserError("No music or video files in that folder.")
            return {"picked": r["files"], "folder": True, "batch": r["batch"]}
        out = self.add_files(got if isinstance(got, list) else [got])
        bad = [x for x in out if x.get("error")]
        if bad and len(bad) == len(out):
            raise UserError(bad[0]["error"], bad[0].get("code"))
        return {"picked": len(out), "added": sum(1 for x in out if x.get("id") and not x.get("already")),
                "already": sum(1 for x in out if x.get("already")), "skipped": bad,
                "first": next((x["id"] for x in out if x.get("id")), None)}

    # ------------------------------------------------------------------ watched folders (F03)
    def watch_folders(self):
        return [w for w in (self.settings.get("watch_folders") or []) if isinstance(w, dict) and w.get("path")]

    def watch_add(self, path, copy=None, recursive=True):
        p = Path(path or "")
        if not path or not p.is_dir():
            raise UserError(f"{p} isn't a folder.")
        if read.library_of(p / "x.mp3"):
            raise UserError("That folder holds the app's own files.")
        ws = [w for w in self.watch_folders() if Path(w["path"]) != p]
        ws.append({"path": str(p), "copy": copy, "recursive": bool(recursive)})
        self.settings.update({"watch_folders": ws})
        threading.Thread(target=self.watch_scan, daemon=True).start()
        return self.watch_folders()

    def watch_remove(self, path):
        self.settings.update({"watch_folders": [w for w in self.watch_folders() if Path(w["path"]) != Path(path or "")]})
        return self.watch_folders()

    def watch_start(self):
        threading.Thread(target=self._watch_loop, daemon=True, name="files-watch").start()

    def _watch_loop(self):
        while not self.closing:
            try:
                self.check_missing()
                self.watch_scan()
            except Exception:
                log.error("files", "watched folders: a look failed")
            time.sleep(WATCH_EVERY)

    def watch_scan(self):
        """One look at every watched folder: files steady since the last look are added. -> how many were added."""
        with self._watch_lock:
            seen, now = {}, {}
            for w in self.watch_folders():
                root = Path(w["path"])
                if not root.is_dir():
                    continue
                for f in (root.rglob("*") if w.get("recursive", True) else root.glob("*")):
                    try:
                        if not f.is_file() or not read.supported(f) or read.is_partial(f):
                            continue
                        st = f.stat()
                    except OSError:
                        continue
                    key = (str(f), st.st_size, st.st_mtime)
                    now[str(f)] = key
                    if key in self._watch_done:
                        continue
                    if self._watch_seen.get(str(f)) == key and st.st_size > 0:  # steady since the last look
                        seen[str(f)] = (key, w.get("copy"))
            self._watch_seen = now
            added = 0
            for path, (key, copy) in seen.items():
                self._watch_done.add(key)
                try:
                    if not self.add_file(path, copy=copy, quiet=True)["already"]:
                        added += 1
                except UserError as e:
                    log.say("files", f"watched folder: {Path(path).name}: {e}")
            if added:
                self.events.emit("songs")
            return added

    def check_missing(self):
        """Songs left where they are: is each file still there? A gone file marks its song missing (never deleted)."""
        for s in self.store.q("SELECT id, source_path, missing FROM songs WHERE COALESCE(source_path, '') <> '' AND file_copy = 0"):
            here = os.path.isfile(s["source_path"])
            if not here and not s["missing"]:
                self.store.save_song(s["id"], missing=1)
                log.say("files", f"{s['id']}: its file is gone")
                self.events.emit("songs")
            elif here and s["missing"]:
                self.store.save_song(s["id"], missing=0)
                self.events.emit("songs")
