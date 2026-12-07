"""Song links: whether a link is music, and one key per song whatever form its link takes."""
import re

MUSIC_HOSTS = ("music.youtube.com", "soundcloud.com", "bandcamp.com", "spotify.com", "music.apple.com")


MUSIC_WORDS = re.compile(r"(\bm/?v\b|official (audio|video|music video)|music video|\blyrics?\b|lyric video|\bcover\b|live clip|"
                         r"performance video|dance practice|歌ってみた|歌詞|가사|뮤직비디오|音乐|歌曲)", re.I)


def looks_like_song(info, url=""):
    """True if the link is clearly music, False if the site files it under something else, None if we can't tell."""
    url = (info.get("webpage_url") or url or "").lower()
    if any(h in url for h in MUSIC_HOSTS) or info.get("track") or info.get("artist"):
        return True
    cats = [c.lower() for c in info.get("categories") or [] if c]
    if any("music" in c for c in cats) or (info.get("channel") or info.get("uploader") or "").endswith(" - Topic"):
        return True
    if MUSIC_WORDS.search(info.get("title") or ""):
        return True
    return False if cats else None


def link_key(url):
    """The same song pasted as youtu.be, youtube.com, music.youtube.com or a shorts link gets one key."""
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|embed/|live/)|youtu\.be/)([\w-]{11})", url or "")
    return f"Youtube-{m.group(1)}" if m else (url or "").split("#")[0].rstrip("/")
