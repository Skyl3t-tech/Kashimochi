"""Song links -> details and audio, with yt-dlp (works with YouTube and most video and music sites).
Also cuts the short audio clip of a lyric line for a card."""
import json
import re
import time

from infra import fs
from paths import AUDIO, CLIPS, COVERS, tool
from plat import P

NOISE = re.compile(r"\s*[\(\[【「](?:[^\)\]】」]*(?:official|mv|m/v|music video|lyric|lyrics|audio|video|teaser|performance|"
                   r"color coded|eng|han|rom|kan|sub|4k|hd|live|visualizer|歌詞|가사|뮤직비디오)[^\)\]】」]*)[\)\]】」]\s*", re.I)


class MediaError(Exception):
    pass


SETTINGS = None  # the app's Settings (server.py); only yt_browser is read here
BROWSERS = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium", "safari")


def yt():
    """yt-dlp, with the sign-in of the browser picked in Settings › Downloader when there is one (YouTube sometimes
    asks a connection to prove it isn't a bot). The cookies are read by yt-dlp from that browser for each call and
    never stored by the app."""
    b = (SETTINGS.get("yt_browser") if SETTINGS else "") or ""
    return [tool("yt-dlp")] + (["--cookies-from-browser", b] if b in BROWSERS else [])


def run(args, timeout=None):
    """A tool to its end -> (code, out, err). On a timeout it is ended with everything it started (plat Procs)."""
    r = P.procs.run(args, timeout=timeout)
    return r.code, r.out, r.err


def friendly(err):
    low = err.lower()
    if "unsupported url" in low:
        return "This link isn't from a site the downloader knows. Try the song's YouTube link."
    if "not a bot" in low:  # YouTube's bot check on this connection (a VPN server often triggers it)
        return ("YouTube asked to confirm you're not a bot. If you use a VPN, try another server or turn it off. "
                "Otherwise, pick your browser in Settings › Downloader so it can use your YouTube sign-in.")
    if "could not copy" in low and "cookie" in low:
        return "Couldn't read the browser's sign-in. Close that browser and try again, or pick another one in Settings › Downloader."
    if "private video" in low or "sign in" in low:
        return "This video needs a sign-in, so it can't be downloaded. Try another upload of the song."
    if "not available" in low or "unavailable" in low:
        return "This video isn't available (removed, or blocked in your country)."
    if "getaddrinfo" in low or "network" in low or "timed out" in low:
        return "Couldn't reach the site. Check your internet connection."
    last = [l for l in err.strip().splitlines() if l.strip()]
    return (last[-1] if last else "The download failed.")[:300]


def song_id(info):
    return re.sub(r"[^\w-]", "_", f"{info.get('extractor_key', 'web')}-{info.get('id', int(time.time()))}")[:80]


def split_title(info):
    """'ARTIST - Song (Official MV)' -> (song, artist), using the site's own track/artist fields first."""
    title = info.get("track") or info.get("title") or "Untitled"
    artist = info.get("artist") or info.get("creator") or ""
    if not info.get("track"):
        t = NOISE.sub(" ", title).strip()
        m = re.match(r"^(.+?)\s+[-–—|]\s+(.+)$", t)
        if m:
            artist, title = artist or m.group(1).strip(), m.group(2).strip()
        else:
            title = t
            m = re.search(r"[『「\"'“](.+?)[』」\"'”]", t)
            if m:
                title = m.group(1)
        title = re.sub(r"\s*[\(\[].*?[\)\]]\s*$", "", title).strip() or t
    if not artist:
        artist = re.sub(r"\s*(?:- Topic|VEVO|Official.*|オフィシャル.*|公式.*)$", "", info.get("uploader") or "", flags=re.I)
    artist = artist.split(",")[0].strip()
    return title.strip(" \"'"), artist.strip()


def fetch_info(url):
    code, out, err = run([*yt(), "-J", "--no-playlist", "--no-warnings", url], timeout=120)
    if code != 0:  # the downloader's own words go to the log with the traceback, the short message to the window
        raise MediaError(friendly(err)) from RuntimeError("yt-dlp: " + err.strip()[-1500:])
    try:
        info = json.loads(out)
    except ValueError:
        raise MediaError("The site sent back something unexpected. Try again in a moment.")
    title, artist = split_title(info)
    return {"id": song_id(info), "url": info.get("webpage_url") or url, "title": title, "artist": artist,
            "duration": info.get("duration") or 0, "thumb": info.get("thumbnail") or "",
            "full_title": info.get("title") or "", "language": info.get("language") or "",
            "subtitles": info.get("subtitles") or {}, "automatic_captions": info.get("automatic_captions") or {}}


def download_audio(url, sid, progress=None, on_start=None):
    """Best audio track, kept as the site sends it (no re-encoding). Returns the file name."""
    AUDIO.mkdir(parents=True, exist_ok=True)
    args = [*yt(), "-f", "bestaudio[ext=m4a]/bestaudio/best", "--no-playlist", "--newline", "--no-warnings",
            "-o", str(AUDIO / f"{sid}.%(ext)s"), "--print", "after_move:filepath", url]
    p = P.procs.spawn(args)  # a Stop ends yt-dlp and the ffmpeg it started
    if on_start:
        on_start(p)
    path, tail = "", []
    for line in p.lines():
        line = line.strip()
        m = re.search(r"\[download\]\s+([\d.]+)%", line)
        if m and progress:
            e = re.search(r"ETA\s+(?:(\d+):)?(\d+):(\d+)", line)
            eta = (int(e.group(1) or 0) * 3600 + int(e.group(2)) * 60 + int(e.group(3))) if e else -1
            progress(float(m.group(1)) / 100, eta)
        elif line and not line.startswith("["):
            path = line
        tail.append(line)
    if p.wait() != 0 or not path:
        raise MediaError(friendly("\n".join(tail[-20:])))
    return path.replace("\\", "/").split("/")[-1]


def save_cover(url, sid):
    if not url:
        return ""
    COVERS.mkdir(parents=True, exist_ok=True)
    ext = ".webp" if ".webp" in url else ".jpg"
    dest = COVERS / f"{sid}{ext}"
    try:
        from infra import net  # at most 8 MB; http allowed for a picture only (some sites still serve covers so)
        fs.atomic_write(dest, net.fetch_bytes(url, headers={"User-Agent": "Mozilla/5.0"}, allow_http=True))
    except Exception:
        return ""
    # a jpg copy for Anki and older viewers
    jpg = COVERS / f"{sid}.jpg"
    if ext != ".jpg":
        w = fs.writing(jpg)
        code, _, _ = run([tool("ffmpeg"), "-y", "-v", "error", "-i", str(dest), str(w.tmp)], timeout=60)
        w.done() if code == 0 and w.tmp.exists() else w.drop()
        if code == 0 and jpg.exists():
            fs.delete(dest)
            return jpg.name
    return dest.name


def cut_clip(audio_path, start, end, name):
    """mp3 clip of one lyric line (a little padding on each side), for cards and Anki."""
    CLIPS.mkdir(parents=True, exist_ok=True)
    dest = CLIPS / name
    if dest.exists():
        return dest.name
    a = max(0.0, (start or 0) - 0.25)
    dur = max(0.8, (end or a + 4) - a + 0.35)
    w = fs.writing(dest)  # a clip cut off half-way never keeps the name (cut_clip reuses what's there)
    code, _, err = run([tool("ffmpeg"), "-y", "-v", "error", "-ss", f"{a:.2f}", "-t", f"{dur:.2f}", "-i", str(audio_path),
                        "-vn", "-ac", "1", "-b:a", "96k", "-af", "afade=t=in:d=0.08,areverse,afade=t=in:d=0.15,areverse",
                        str(w.tmp)], timeout=120)
    w.done() if code == 0 and w.tmp.exists() else w.drop()
    if code != 0:
        raise MediaError("Couldn't cut the audio clip: " + friendly(err))
    return dest.name
