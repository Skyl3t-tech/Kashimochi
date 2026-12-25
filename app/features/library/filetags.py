"""The song's names written into the library's own copy of its sound (V, 19 Dec: in File Explorer, Youtube-….m4a
said nothing about which song it is). Title, artist and album go into the file's tags with ffmpeg, without
re-encoding; only files inside the library's audio folder, never your own files where they were added from.
A file that is in use (playing) is left as it is: it's written again the next time the details change.

Written for 2.0; no engine code.
"""
import os
import threading

from infra import fs, log
from paths import AUDIO

_lock = threading.Lock()


def _names(s):
    title = (s.get("title_native") or s.get("title") or "").strip()
    artist = (s.get("artist_native") or s.get("artist") or "").strip()
    return title, artist, (s.get("album") or "").strip()


def write(P, s):
    """Writes the song's names into its library sound file. -> True when written."""
    name = s.get("audio") or ""
    if not name or "/" in name or "\\" in name:
        return False
    f = AUDIO / name
    if not f.is_file() or not fs.is_inside(f, AUDIO):
        return False
    title, artist, album = _names(s)
    if not title:
        return False
    tmp = f.with_name(f"{f.stem}.tags.partial{f.suffix}")  # (swept at start if left: fs)
    args = [P.tools.ffmpeg(), "-v", "error", "-y", "-i", str(f), "-map", "0", "-c", "copy", "-map_metadata", "0",
            "-metadata", f"title={title}", "-metadata", f"artist={artist}", "-metadata", f"album={album}", str(tmp)]
    with _lock:
        try:
            r = P.procs.run(args, timeout=120)
            if r.code != 0 or not tmp.is_file() or tmp.stat().st_size < f.stat().st_size * 0.9:
                log.say("filetags", f"{s.get('id')}: not written ({str(r.err)[-200:]})")
                return False
            st = f.stat()
            fs.move(tmp, f)
            # the file keeps its old time: what was made from it (karaoke version, beats) is compared with it and
            # would look out of date (V, 19 Dec: every karaoke version looked unmade after the first write)
            os.utime(f, (st.st_atime, st.st_mtime))
            return True
        except Exception as e:  # (the file is playing: next time)
            log.say("filetags", f"{s.get('id')}: not written now ({e})")
            return False
        finally:
            if tmp.exists():
                fs.delete(tmp)


def write_soon(P, store, sid):
    """In the background, after the details changed or the song became ready."""
    def go():
        s = store.song(sid)
        if s:
            write(P, s)
    threading.Thread(target=go, daemon=True, name="filetags").start()


def write_all_once(P, store, settings):
    """At start, once: the songs already in the library get their names in their files too (then "file_tags": 1)."""
    if settings.get("file_tags"):
        return
    n = 0
    for s in store.q("SELECT * FROM songs WHERE status = 'ready' AND audio IS NOT NULL"):
        try:
            n += write(P, s)
        except Exception:
            log.error("filetags", s.get("id"))
    settings.update({"file_tags": 1})
    log.say("filetags", f"names written into {n} library sound files")
