"""Which sound a karaoke version was made from (V, 19 Dec: "is there a better way than a date check?"). When it's made,
<id>.from.json beside it keeps a fingerprint of the song's sound: an MD5 of the sound itself (ffmpeg's audio packets,
copied, not decoded), so new names written into the file's tags don't count as a new sound, while a sound downloaded
or added again does. The file's size and time are kept too: while they're the same, nothing is read again.
Versions made before this have no .from.json: for them, the old rule (made after the sound's file) still applies.

Written for 2.0; no engine code.
"""
import json
import re
import subprocess
import threading

from infra import fs
from paths import KARAOKE_DIR, NO_WINDOW
import media


def _note(sid):
    return KARAOKE_DIR / f"{sid}.from.json"


def sound_md5(src):
    """MD5 of the sound's packets (tags and pictures left out), or "" when it can't be read."""
    try:
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(src), "-map", "0:a:0", "-c", "copy",
                            "-f", "md5", "-"], capture_output=True, text=True, timeout=120, creationflags=NO_WINDOW,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"MD5=([0-9a-f]{32})", p.stdout or "")
    return m.group(1) if m else ""


def remember(sid, src):
    """After the karaoke version is made from src."""
    st = src.stat()
    fs.atomic_write_json(_note(sid), {"sound": sound_md5(src), "name": src.name, "size": st.st_size, "mtime": st.st_mtime})


def made_from(sid, src, music):
    """True when the karaoke version (music) is from this sound."""
    note = _note(sid)
    if not note.exists():  # made before .from.json: the old rule, and its note written in the background for next time
        ok = music.stat().st_mtime >= src.stat().st_mtime
        if ok:
            threading.Thread(target=lambda: note.exists() or remember(sid, src), daemon=True, name="madefrom").start()
        return ok
    try:
        n = json.loads(note.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return music.stat().st_mtime >= src.stat().st_mtime
    st = src.stat()
    if n.get("name") == src.name and n.get("size") == st.st_size and n.get("mtime") == st.st_mtime:
        return True  # (untouched since: nothing to read)
    same = bool(n.get("sound")) and sound_md5(src) == n["sound"]
    if same:  # the same sound (only its tags changed): noted, so it isn't read again
        fs.atomic_write_json(note, {**n, "name": src.name, "size": st.st_size, "mtime": st.st_mtime})
    return same


def forget(sid):
    fs.delete(_note(sid))
