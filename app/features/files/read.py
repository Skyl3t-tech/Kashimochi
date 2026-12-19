"""Reading your own sound and video files before they become songs (F01, F02, F05): which files can be songs, a file's
identity from its content, its tags, the names its file name gives, lyrics in a same-name file beside it, and what a
folder holds before it is added.

Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/files.py lines 37–167 and 506–509, tobi_engine/pipeline/folder_info.py lines 16–37, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F01 "publish")
Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/files.py lines 128–152 (names_from_file), written by V; published under this repo's GPL-3.0 on 2026-12-19 (F05 "publish")
Adapted: the app's own folders (data, models, tools, GPU libraries) in library_of() in place of the shared library's;
errors carry the app's codes in UserError; ffmpeg through paths.tool. Nothing else of the engine came along.
"""
import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import paths
from infra.errors import UserError
from paths import NO_WINDOW, tool

AUDIO_EXT = {".mp3", ".m4a", ".aac", ".flac", ".ogg", ".oga", ".opus", ".wav"}
VIDEO_EXT = {".mp4", ".m4v", ".mkv", ".webm", ".mov"}
PARTIAL_EXT = {".part", ".tmp", ".crdownload", ".download", ".partial"}
CHUNK = 1 << 20


class FileError(UserError):
    """A file that can't become a song; .code names why (FILE-FORMAT, FILE-PROTECTED, FILE-MISSING, IN-LIBRARY,
    DISK-FULL)."""
    def __init__(self, msg, code):
        super().__init__(msg, code)


def file_error(code, msg):
    return FileError(msg, code)


def library_of(path):
    """The app's own folder (data, models, tools, GPU libraries) or another song library (a folder with library.db)
    a file belongs to, or None. Their files are the app's working files (karaoke versions, separated voices, takes,
    the songs' sound): never added as songs."""
    try:
        f = Path(path).resolve()
    except OSError:
        return None
    for own in (paths.DATA, paths.MODELS, paths.TOOLS, paths.GPU_LIBS):
        try:
            f.relative_to(Path(own).resolve())
            return Path(own)
        except (ValueError, OSError):
            pass
    for parent in list(f.parents)[:4]:
        if (parent / "library.db").is_file():
            return parent
    return None


def supported(path):
    p = Path(path)
    return p.suffix.lower() in AUDIO_EXT | VIDEO_EXT and not p.name.startswith(".")


def looks_like_text(path):
    """An empty file, or one that is plain text (a .txt renamed .mp3): refused when it's added, before any work.
    Sound and video files always have binary bytes in their first 4 KB; the rest is caught when the file is read."""
    with open(path, "rb") as f:
        head = f.read(4096)
    if not head:
        return True
    if b"\0" in head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as e:
        return e.start >= len(head) - 4  # (only cut off mid-letter at the end: still text)
    return True


def is_video(path):
    return Path(path).suffix.lower() in VIDEO_EXT


def is_partial(path):
    """A file still being written by another program (its name says so)."""
    return Path(path).suffix.lower() in PARTIAL_EXT or Path(str(path)).name.startswith("~$")


def file_hash(path):
    """The file's identity, from its content: its size and three 1 MB pieces (start, middle, end), so a large video
    is read in milliseconds. -> 20 hex characters."""
    p = Path(path)
    size = p.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with open(p, "rb") as f:
        for at in sorted({0, max(0, size // 2 - CHUNK // 2), max(0, size - CHUNK)}):
            f.seek(at)
            h.update(f.read(CHUNK))
    return h.hexdigest()[:20]


def _ffmetadata(path, stream=False):
    args = [tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path)] + (["-map_metadata", "0:s:a:0"] if stream else []) + \
        ["-f", "ffmetadata", "-"]
    p = subprocess.run(args, capture_output=True, timeout=60, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    out, err = p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    tags, key, val = {}, None, []
    for line in out.splitlines()[1:]:
        if key is None:
            if not line or line.startswith((";", "#", "[")) or "=" not in line:
                continue
            key, _, rest = line.partition("=")
            val = [rest]
        else:
            val.append(line)
        if val[-1].endswith("\\") and not val[-1].endswith("\\\\"):  # the value goes on on the next line
            val[-1] = val[-1][:-1]
            continue
        text = "\n".join(val)
        tags[key.strip().lower()] = re.sub(r"\\(.)", r"\1", text).strip()
        key, val = None, []
    return tags, p.returncode, err


def read_tags(path):
    """Title, artist, album, lyrics from the file's tags (the file's and its audio's: Ogg and Opus keep them there).
    Raises FILE-FORMAT or FILE-PROTECTED."""
    tags, code, err = _ffmetadata(path)
    low = err.lower()
    if code != 0:
        if "encrypt" in low or "drm" in low or "protected" in low:
            raise file_error("FILE-PROTECTED", f"{Path(path).name} is copy-protected, so it can't be used.")
        raise file_error("FILE-FORMAT", f"{Path(path).name} isn't a sound or video file that can be read.")
    more, _, _ = _ffmetadata(path, stream=True)
    for k, v in more.items():
        tags.setdefault(k, v)
    lyrics = next((v for k, v in tags.items() if (k.startswith("lyrics") or k in ("unsyncedlyrics", "©lyr", "uslt")) and v.strip()), "")
    return {"title": tags.get("title", ""), "artist": tags.get("artist") or tags.get("album_artist", ""),
            "album": tags.get("album", ""), "lyrics": lyrics}


VIDEO_ID = re.compile(r"\s*\[[A-Za-z0-9_-]{11}\]\s*$")  # yt-dlp's "[id]" at the end
NOISE = re.compile(r"\s*[\[(][^\])]*\b(official|lyrics?|audio|mv|m/v|video|visuali[sz]er|hd|hq|4k|8k|1080p|720p|upgrade|"
                   r"remaster(ed)?|live|color coded|eng|sub)\b[^\])]*[\])]", re.I)


def names_from_file(path):
    """("Artist", "Title") from a file name like "Artist - Title (Official Video) [4K] [xxxxxxxxxxx].mp4"; when the
    folders around it name a side of " - " (Artist\\Title\\file), the side named further up is the artist. ("", name)
    when the name doesn't say."""
    p = Path(path)
    stem = VIDEO_ID.sub("", p.stem)
    stem = NOISE.sub("", stem)
    stem = re.sub(r"^\d{1,3}[\s.\-_]+", "", stem).replace("_", " ")  # a track number
    stem = re.sub(r"\s+", " ", stem).strip(" -")
    if " - " not in stem:
        return "", stem
    a, t = (x.strip() for x in stem.split(" - ", 1))
    key = lambda x: re.sub(r"\W+", "", x).lower()  # noqa: E731
    up = [key(x.name) for x in list(p.parents)[:4]]  # the folders around it, nearest first
    depth = lambda x: up.index(key(x)) if key(x) in up else -1  # noqa: E731
    # "Title - Artist": the artist's folder further up (Artist\\Title\\file); the folder right above the file alone is
    # more often the album or the song than the artist
    if (depth(a) >= 0 and depth(t) > depth(a)) or (depth(a) < 0 and depth(t) >= 1):
        a, t = t, a
    return a, t


def lyrics_beside(path):
    """Lyrics in a same-name .lrc or .txt next to the file: (text, "lrc" | "txt") or ("", "")."""
    p = Path(path)
    for ext in (".lrc", ".LRC", ".txt", ".TXT"):
        f = p.with_suffix(ext)
        if f.is_file():
            raw = f.read_bytes()
            for enc in ("utf-8-sig", "utf-16", "cp949", "shift_jis", "gb18030", "cp1252"):
                try:
                    return raw.decode(enc), ext.lower()[1:]
                except UnicodeDecodeError:
                    continue
    return "", ""


def songs_in(root, recursive=True):
    """The files in a folder that can be songs (never the app's own files), sorted."""
    root = Path(root)
    found = sorted(f for f in (root.rglob("*") if recursive else root.glob("*")) if f.is_file() and supported(f))
    return found, [f for f in found if not library_of(f)]


def folder_info(path, copy, recursive=True):
    """-> {"path", "files": songs it holds, "size": their bytes, "copy": whether they'd be copied into the library,
    "free": the library drive's free bytes (None if unknown), "fits": False when copying needs more room than is free}"""
    root = Path(path)
    if not root.is_dir():
        raise file_error("FILE-MISSING", f"{root.name} isn't there any more.")
    _, files = songs_in(root, recursive)
    size = 0
    for f in files:
        try:
            size += f.stat().st_size
        except OSError:
            pass
    try:
        free = shutil.disk_usage(next(p for p in (Path(paths.DATA), *Path(paths.DATA).parents) if p.exists())).free
    except (OSError, StopIteration, TypeError):
        free = None
    return {"path": str(root), "files": len(files), "size": size, "copy": bool(copy), "free": free,
            "fits": not (copy and free is not None and size > free)}
