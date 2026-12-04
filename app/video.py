"""Video clips: sources (a link, a file on this PC, or a Jellyfin item), a preview to pick the
parts from, cutting clips, and the subtitles that come with a source (target language and English)."""
import html
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from media import MediaError, friendly, run
from paths import DATA, NO_WINDOW, env, tool

SOURCES = DATA / "sources"
VIDEOS = DATA / "videos"
FRAMES = DATA / "frames"
LANG3 = {"kor": "ko", "jpn": "ja", "chi": "zh", "zho": "zh", "cmn": "zh", "eng": "en", "ko": "ko", "ja": "ja",
         "zh": "zh", "en": "en", "yue": "zh"}
PLAYABLE = {".mp4", ".m4v", ".webm", ".mov"}
VIDEO_EXT = {".mp4", ".m4v", ".webm", ".mov", ".mkv", ".avi", ".ts", ".m2ts", ".wmv", ".flv"}


def norm_lang(code):
    code = (code or "").lower().replace("_", "-")
    base = code.split("-")[0]
    return LANG3.get(base, base)


# ---------------------------------------------------------------- subtitles
def _ts(t):
    t = t.strip().replace(",", ".")
    parts = t.split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return float(parts[0])
    except ValueError:
        return None


def clean_cue(text):
    text = re.sub(r"\{[^}]*\}", "", text)        # ASS override tags
    text = text.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
    text = re.sub(r"<[^>]+>", "", text)          # html / vtt tags
    text = html.unescape(text)
    lines = [re.sub(r"\s+", " ", l).strip() for l in text.split("\n")]
    return " ".join(l for l in lines if l)


def parse_subs(text):
    """SRT, WebVTT or ASS -> [{start, end, text}] sorted, duplicates (rolling captions) merged."""
    text = text.replace("\r", "").lstrip("﻿")
    cues = []
    if "[Events]" in text or re.search(r"^Dialogue:", text, re.M):
        fmt = None
        for line in text.split("\n"):
            if line.startswith("Format:") and fmt is None and "Text" in line:
                fmt = [f.strip().lower() for f in line[7:].split(",")]
            elif line.startswith("Dialogue:"):
                f = fmt or ["layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text"]
                vals = line[9:].split(",", len(f) - 1)
                row = dict(zip(f, vals))
                style = row.get("style", "").lower()
                if any(k in style for k in ("sign", "song", "op", "ed", "karaoke", "title")) and "default" not in style:
                    continue
                a, b = _ts(row.get("start", "")), _ts(row.get("end", ""))
                t = clean_cue(row.get("text", ""))
                if a is not None and b is not None and t:
                    cues.append({"start": a, "end": b, "text": t})
    else:
        for block in re.split(r"\n\s*\n", text):
            m = re.search(r"(\d[\d:.,]*)\s*-->\s*(\d[\d:.,]*)", block)
            if not m:
                continue
            a, b = _ts(m.group(1)), _ts(m.group(2))
            body = block[m.end():].split("\n", 1)
            t = clean_cue(body[1] if len(body) > 1 else "")
            if a is not None and b is not None and t:
                cues.append({"start": a, "end": b, "text": t})
    cues.sort(key=lambda c: c["start"])
    out = []
    for c in cues:  # rolling YouTube captions repeat the previous line: keep the new part only
        if out and c["text"].startswith(out[-1]["text"]) and c["start"] - out[-1]["end"] < 0.5:
            rest = c["text"][len(out[-1]["text"]):].strip()
            if not rest:
                out[-1]["end"] = max(out[-1]["end"], c["end"])
                continue
            c = {**c, "text": rest}
        if out and c["text"] == out[-1]["text"] and c["start"] - out[-1]["end"] < 0.5:
            out[-1]["end"] = max(out[-1]["end"], c["end"])
            continue
        out.append(dict(c))
    return out


def window(cues, a, b):
    """Cues inside [a, b], moved so the clip starts at 0."""
    out = []
    for c in cues:
        if c["end"] <= a or c["start"] >= b:
            continue
        out.append({"start": round(max(0.0, c["start"] - a), 2), "end": round(min(b, c["end"]) - a, 2), "text": c["text"]})
    return out


def translations_for(lines, cues):
    """English line for each lyric line: the cues that overlap it most."""
    out = []
    for l in lines:
        s, e = l.get("start"), l.get("end")
        if s is None or e is None:
            out.append("")
            continue
        hits = [c["text"] for c in cues if min(e, c["end"]) - max(s, c["start"]) > 0.25 * max(0.3, min(e - s, c["end"] - c["start"]))]
        out.append(" ".join(dict.fromkeys(hits)))
    return out


# ---------------------------------------------------------------- probing local files
def probe(path_or_url):
    """Duration and streams from ffmpeg's own report (no ffprobe needed)."""
    code, out, err = run([tool("ffmpeg"), "-hide_banner", "-i", str(path_or_url)], timeout=60)
    info = {"duration": 0.0, "video": [], "audio": [], "subs": []}
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", err)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    n_sub = n_aud = 0
    for m in re.finditer(r"Stream #\d+:(\d+)(?:\[\w+\])?(?:\((\w+)\))?: (Video|Audio|Subtitle): (\w+)", err):
        idx, lang, kind, codec = m.groups()
        if kind == "Video":
            info["video"].append({"codec": codec})
        elif kind == "Audio":
            info["audio"].append({"n": n_aud, "lang": norm_lang(lang), "codec": codec})
            n_aud += 1
        else:
            text_sub = codec in ("subrip", "ass", "ssa", "webvtt", "mov_text", "text")
            info["subs"].append({"n": n_sub, "lang": norm_lang(lang), "codec": codec, "text": text_sub})
            n_sub += 1
    return info


def sidecar_subs(path):
    """Subtitle files next to a video: Episode 01.ja.srt, Episode 01.ass..."""
    p = Path(path)
    out = []
    for f in p.parent.glob(p.stem + "*"):
        if f.suffix.lower() in (".srt", ".ass", ".ssa", ".vtt") and f.is_file():
            tag = f.name[len(p.stem):-len(f.suffix)].strip(".").split(".")
            lang = next((norm_lang(t) for t in tag if norm_lang(t) in ("ko", "ja", "zh", "en")), "")
            out.append({"kind": "file", "path": str(f), "lang": lang, "label": f.name, "auto": False})
    return out


def extract_embedded(path, n, dest):
    code, _, err = run([tool("ffmpeg"), "-y", "-v", "error", "-i", str(path), "-map", f"0:s:{n}", "-f", "srt", str(dest)], timeout=300)
    if code != 0:
        raise MediaError("Couldn't read the subtitles in this file.")
    return dest


# ---------------------------------------------------------------- links (yt-dlp)
def link_info(url):
    code, out, err = run([tool("yt-dlp"), "-J", "--no-playlist", "--no-warnings", url], timeout=120)
    if code != 0:
        raise MediaError(friendly(err))
    return json.loads(out)


def link_sub_choices(info):
    """Subtitle tracks a video offers: people-made ones, and the site's automatic ones."""
    out = []
    for key, auto in (("subtitles", False), ("automatic_captions", True)):
        for code in (info.get(key) or {}):
            lang = norm_lang(code)
            if lang not in ("ko", "ja", "zh", "en") or code.endswith("-orig") and not auto:
                continue
            # automatic English for a foreign video is a machine translation; automatic target language is the
            # site's own speech recognition (Whisper is usually better), so only keep it as a last resort
            out.append({"kind": "link", "code": code, "lang": lang, "auto": auto,
                        "label": f"{code}{' (automatic)' if auto else ''}"})
    return out


def download_link_preview(url, sid, progress=None, on_start=None):
    """Small preview (480p at most) to pick the parts from."""
    SOURCES.mkdir(parents=True, exist_ok=True)
    args = [tool("yt-dlp"), "-f", "b[height<=480][ext=mp4]/bv*[height<=480][ext=mp4]+ba[ext=m4a]/b[height<=480]/b",
            "--merge-output-format", "mp4", "--no-playlist", "--newline", "--no-warnings",
            "-o", str(SOURCES / f"{sid}.%(ext)s"), "--print", "after_move:filepath", url]
    return _ytdlp(args, progress, on_start)


def download_link_subs(url, sid, choices):
    SOURCES.mkdir(parents=True, exist_ok=True)
    got = []
    for c in choices:
        args = [tool("yt-dlp"), "--skip-download", "--no-playlist", "--no-warnings", "--sub-format", "vtt/srt/best",
                "--write-auto-subs" if c["auto"] else "--write-subs", "--sub-langs", c["code"],
                "-o", str(SOURCES / f"{sid}.%(ext)s"), url]
        code, out, err = run(args, timeout=120)
        files = sorted(SOURCES.glob(f"{sid}.{c['code']}.*"))
        if files:
            got.append({**c, "path": str(files[0])})
    return got


def cut_link(url, a, b, dest, height=720, progress=None, on_start=None):
    """Only the part [a, b] is downloaded."""
    fmt = (f"bv*[height<={height}][vcodec^=avc1]+ba[ext=m4a]/bv*[height<={height}]+ba/"
           f"b[height<={height}]/bv*+ba/b")
    args = [tool("yt-dlp"), "-f", fmt, "--download-sections", f"*{a:.2f}-{b:.2f}", "--force-keyframes-at-cuts",
            "--merge-output-format", "mp4", "--no-playlist", "--newline", "--no-warnings", "-o", str(dest),
            "--print", "after_move:filepath", url]
    path = _ytdlp(args, progress, on_start)
    p = Path(path) if Path(path).is_absolute() else Path(dest).parent / path
    if p.suffix.lower() != ".mp4" or not _is_h264(p):
        fixed = Path(dest).with_name(Path(dest).stem + "-h264.mp4")
        _ffmpeg_cut(p, 0, None, fixed, height, progress, on_start)
        p.unlink(missing_ok=True)
        fixed.replace(dest)
        return str(dest)
    if str(p) != str(dest):
        p.replace(dest)
    return str(dest)


def download_video(url, dest, height=720, progress=None, on_start=None):
    """A whole song's video (mp4, H.264 when the site has it so the window can play it)."""
    fmt = (f"bv*[height<={height}][vcodec^=avc1]+ba[ext=m4a]/bv*[height<={height}][ext=mp4]+ba/"
           f"b[height<={height}][ext=mp4]/bv*[height<={height}]+ba/b[height<={height}]/b")
    args = [tool("yt-dlp"), "-f", fmt, "--merge-output-format", "mp4", "--no-playlist", "--newline", "--no-warnings",
            "-o", str(dest), "--print", "after_move:filepath", url]
    path = _ytdlp(args, progress, on_start)
    p = Path(path) if Path(path).is_absolute() else Path(dest).parent / path
    if str(p) != str(dest) and p.exists():
        p.replace(dest)
    return str(dest)


def _is_h264(p):
    info = probe(p)
    return bool(info["video"]) and info["video"][0]["codec"] == "h264"


def _ytdlp(args, progress, on_start):
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace", env=env(), creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    if on_start:
        on_start(p)
    path, tail = "", []
    for line in p.stdout:
        line = line.strip()
        m = re.search(r"\[download\]\s+([\d.]+)%", line)
        if m and progress:
            e = re.search(r"ETA\s+(?:(\d+):)?(\d+):(\d+)", line)
            eta = (int(e.group(1) or 0) * 3600 + int(e.group(2)) * 60 + int(e.group(3))) if e else -1
            progress(float(m.group(1)) / 100, eta)
        elif line and not line.startswith("[") and not line.startswith("WARNING"):
            path = line
        tail.append(line)
    if p.wait() != 0 or not path:
        raise MediaError(friendly("\n".join(tail[-20:])))
    return path


# ---------------------------------------------------------------- ffmpeg cutting and previews
def _ffmpeg_cut(src, a, b, dest, height=720, progress=None, on_start=None, audio_track=0, preview=False):
    dur = (b - a) if b is not None else None
    args = [tool("ffmpeg"), "-y", "-v", "error", "-progress", "pipe:1", "-nostats"]
    if a:
        args += ["-ss", f"{a:.3f}"]
    args += ["-i", str(src)]
    if dur:
        args += ["-t", f"{dur:.3f}"]
    args += ["-map", "0:v:0", "-map", f"0:a:{audio_track}?", "-sn", "-dn",
             "-vf", f"scale=-2:'min({height},ih)':flags=bicubic,format=yuv420p",
             "-c:v", "libx264", "-preset", "ultrafast" if preview else "veryfast", "-crf", "30" if preview else "21",
             "-c:a", "aac", "-b:a", "96k" if preview else "160k", "-ac", "2", "-movflags", "+faststart", str(dest)]
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                         errors="replace", env=env(), creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    if on_start:
        on_start(p)
    total = dur or probe(src)["duration"] or 0
    t0 = time.time()
    for line in p.stdout:
        if line.startswith("out_time_ms=") and progress and total:
            try:
                done = int(line.split("=")[1]) / 1e6
            except ValueError:
                continue
            f = min(1.0, done / total)
            spent = time.time() - t0
            progress(f, spent * (1 - f) / f if f > 0.03 else -1)
    err = p.stderr.read()
    if p.wait() != 0:
        raise MediaError("Couldn't cut the video: " + (err.strip().splitlines() or ["unknown error"])[-1][:300])
    return str(dest)


def make_preview(src, dest, progress=None, on_start=None):
    """Light 360p copy of a file or Jellyfin item that the window can't play as it is."""
    return _ffmpeg_cut(src, 0, None, dest, 360, progress, on_start, preview=True)


def cut_file(src, a, b, dest, height=720, progress=None, on_start=None, audio_track=0):
    return _ffmpeg_cut(src, a, b, dest, height, progress, on_start, audio_track)


def extract_audio(video, dest):
    code, _, err = run([tool("ffmpeg"), "-y", "-v", "error", "-i", str(video), "-vn", "-c:a", "aac", "-b:a", "160k",
                        str(dest)], timeout=600)
    if code != 0:
        raise MediaError("Couldn't take the sound out of the clip.")
    return str(dest)


def frame(video, t, dest, width=640):
    FRAMES.mkdir(parents=True, exist_ok=True)
    code, _, _ = run([tool("ffmpeg"), "-y", "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", str(video), "-frames:v", "1",
                      "-vf", f"scale={width}:-2", "-q:v", "4", str(dest)], timeout=60)
    return str(dest) if code == 0 and Path(dest).exists() else ""


# ---------------------------------------------------------------- Jellyfin
class Jellyfin:
    def __init__(self, url, key):
        self.url = (url or "").rstrip("/")
        self.key = key or ""
        self._user = None

    def get(self, path, **params):
        if not self.url or not self.key:
            raise MediaError("Add your Jellyfin address and API key in Settings first.")
        q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(f"{self.url}{path}{'?' + q if q else ''}",
                                     headers={"X-Emby-Token": self.key, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise MediaError("Jellyfin turned down the API key. Check it in Settings.")
            raise MediaError(f"Jellyfin answered with an error ({e.code}).")
        except OSError:
            raise MediaError("Couldn't reach Jellyfin. Check the address in Settings and that the server is on.")
        return json.loads(body) if body else {}

    def user(self):
        if not self._user:
            users = self.get("/Users")
            admin = next((u for u in users if u.get("Policy", {}).get("IsAdministrator")), None)
            self._user = (admin or users[0])["Id"] if users else None
        return self._user

    def search(self, term="", parent=None):
        uid = self.user()
        if parent:
            res = self.get(f"/Shows/{parent}/Episodes", userId=uid, Fields="Overview,MediaSources")
        else:
            res = self.get("/Items", userId=uid, Recursive="true", searchTerm=term or None,
                           IncludeItemTypes="Series,Movie,Episode,Video,MusicVideo", Limit=60,
                           SortBy="DatePlayed,SortName" if not term else "SortName",
                           SortOrder="Descending" if not term else "Ascending", Fields="Overview")
        out = []
        for it in res.get("Items", []):
            name = it.get("Name", "")
            if it.get("Type") == "Episode":
                name = f"S{it.get('ParentIndexNumber', 0):02d}E{it.get('IndexNumber', 0):02d} · {name}"
            out.append({"id": it["Id"], "name": name, "type": it.get("Type"), "series": it.get("SeriesName", ""),
                        "year": it.get("ProductionYear"), "duration": (it.get("RunTimeTicks") or 0) / 1e7,
                        "image": f"{self.url}/Items/{it['Id']}/Images/Primary?maxHeight=220&api_key={self.key}"})
        return out

    def item(self, iid):
        it = self.get(f"/Users/{self.user()}/Items/{iid}")
        src = (it.get("MediaSources") or [{}])[0]
        subs, audio = [], []
        for s in src.get("MediaStreams", []):
            if s.get("Type") == "Subtitle" and s.get("IsTextSubtitleStream", s.get("Codec") in ("subrip", "ass", "srt", "ssa", "webvtt")):
                subs.append({"kind": "jellyfin", "index": s["Index"], "lang": norm_lang(s.get("Language")),
                             "label": s.get("DisplayTitle") or s.get("Language") or f"Track {s['Index']}", "auto": False})
            if s.get("Type") == "Audio":
                audio.append({"n": len(audio), "lang": norm_lang(s.get("Language")), "label": s.get("DisplayTitle", "")})
        title = it.get("Name", "")
        if it.get("SeriesName"):
            title = f"{it['SeriesName']} {title}"
        return {"title": title, "duration": (it.get("RunTimeTicks") or 0) / 1e7, "media_source": src.get("Id", iid),
                "container": src.get("Container", ""), "subs": subs, "audio": audio,
                "stream": f"{self.url}/Videos/{iid}/stream?static=true&mediaSourceId={src.get('Id', iid)}&api_key={self.key}",
                "image": f"{self.url}/Items/{iid}/Images/Primary?maxHeight=400&api_key={self.key}"}

    def subtitle(self, iid, media_source, index, dest):
        url = f"{self.url}/Videos/{iid}/{media_source}/Subtitles/{index}/0/Stream.srt?api_key={self.key}"
        req = urllib.request.Request(url, headers={"X-Emby-Token": self.key})
        with urllib.request.urlopen(req, timeout=60) as r:
            Path(dest).write_bytes(r.read())
        return dest
