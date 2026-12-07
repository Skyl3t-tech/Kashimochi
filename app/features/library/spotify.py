"""Spotify links: the songs of a public playlist, album or track, read from Spotify's embed page (the one sites use to
show a playlist; no account, no developer key), each matched to a YouTube video, which is what gets downloaded.
The embed page lists up to 100 songs of a playlist."""
import json
import re
import unicodedata
import urllib.request

import media

LINK = re.compile(r"open\.spotify\.com/(?:intl-[\w-]+/)?(?:embed/)?(playlist|album|track)/([A-Za-z0-9]{22})")
EMBED = "https://open.spotify.com/embed/{}/{}"
EMBED_MAX = 100
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
# versions of a song that aren't the song itself, unless the Spotify title says so too
OTHER = ("live", "cover", "remix", "karaoke", "instrumental", "inst", "sped up", "slowed", "nightcore", "8d", "reaction",
         "dance practice", "lyrics video", "1 hour", "loop", "teaser", "concert", "fancam", "acoustic", "piano")


def parse(url):
    """('playlist' | 'album' | 'track', id), or None for a link that isn't Spotify's."""
    m = LINK.search(url or "")
    return (m.group(1), m.group(2)) if m else None


def entity_from_html(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise ValueError("no data in the page")
    return json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]


def read(kind, sid):
    """{'title', 'owner', 'tracks': [{'title', 'artist', 'duration'}]} for a public playlist, album or track."""
    req = urllib.request.Request(EMBED.format(kind, sid), headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=20) as r:
        e = entity_from_html(r.read().decode("utf-8", "replace"))
    return tracks_of(e)


def tracks_of(e):
    if e.get("type") == "track" or not e.get("trackList"):
        artists = ", ".join(a.get("name", "") for a in e.get("artists") or []) or e.get("subtitle") or ""
        items = [{"title": e.get("title") or e.get("name") or "", "subtitle": artists, "duration": e.get("duration") or 0}]
    else:
        items = e.get("trackList") or []
    tracks = [{"title": t.get("title") or "", "artist": (t.get("subtitle") or "").split(",")[0].strip(),
               "artists": t.get("subtitle") or "", "duration": round((t.get("duration") or 0) / 1000)}
              for t in items if t.get("title")]
    return {"title": e.get("name") or e.get("title") or "Spotify", "owner": e.get("subtitle") or "", "tracks": tracks}


def _norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"\((?:feat|ft|with)\.?[^)]*\)|\[(?:feat|ft)\.?[^\]]*\]", " ", s)
    return re.sub(r"[^\w]+", " ", s).strip()


def score(track, e):
    """How likely a YouTube search result is this song: the title and artist in it, the official channel, a length
    close to Spotify's, and not another version (live, cover...) unless the song is one."""
    title, artist = _norm(track["title"]), _norm(track["artist"])
    vt, ch = _norm(e.get("title")), _norm(e.get("channel") or e.get("uploader"))
    s = 0.0
    if title and title in vt:
        s += 3
    elif title and set(title.split()) <= set(vt.split()):
        s += 2
    if artist and (artist in vt or artist in ch):
        s += 2
    if ch.endswith(" topic") or "official" in ch or (artist and ch.startswith(artist)):
        s += 1.5
    d, want = e.get("duration") or 0, track.get("duration") or 0
    if d and want:
        gap = abs(d - want)
        s += 2 if gap <= 3 else 1 if gap <= 10 else 0 if gap <= 40 else -2  # a music video can run longer
    for w in OTHER:
        if re.search(rf"\b{re.escape(w)}\b", vt) and not re.search(rf"\b{re.escape(w)}\b", title):
            s -= 3
    return s


def match(track, n=6):
    """The YouTube video that's most likely this song, or None when nothing looks right."""
    q = f"{track['artist']} {track['title']}".strip()
    code, out, err = media.run([media.tool("yt-dlp"), "-J", "--flat-playlist", "--no-warnings", f"ytsearch{n}:{q}"], timeout=90)
    if code != 0:
        return None
    try:
        entries = [e for e in (json.loads(out).get("entries") or []) if e and e.get("id")]
    except ValueError:
        return None
    return best(track, entries)


def best(track, entries):
    ranked = sorted(((score(track, e), -i, e) for i, e in enumerate(entries)), key=lambda x: (x[0], x[1]), reverse=True)
    if not ranked or ranked[0][0] < 3:
        return None
    e = ranked[0][2]
    return {"url": f"https://www.youtube.com/watch?v={e['id']}", "id": e["id"], "title": e.get("title") or "",
            "channel": e.get("channel") or e.get("uploader") or "", "duration": e.get("duration") or 0}
