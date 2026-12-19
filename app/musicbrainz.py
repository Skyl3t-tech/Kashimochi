"""Song details from MusicBrainz, covers from the Cover Art Archive, genres from Wikidata (report C item 3).

Asked only when the person presses "Find the details" in a song's details sheet; nothing is looked up by itself.
- MusicBrainz (core data CC0): recordings matching the title and artist; titles and artist names come in the
  original script (MusicBrainz's style), the artist's sort name gives the alphabet form. Its rules are kept: a
  User-Agent naming the app, its version and its repository as the contact (no personal e-mail), and at most one
  request a second (one lock for the whole app). Tags and ratings (CC BY-NC-SA) are never asked for or stored.
- Cover Art Archive: the front cover of the release picked, at 500 pixels, saved in the library's covers folder for
  that one song. Covers belong to their owners: they are shown in the app and never put in a shared pack.
- Wikidata (CC0): the genre of the artist's Wikidata item, when MusicBrainz links one (genre.py).

All requests go through infra.net (https only, size caps). FETCH can be swapped by the tests.

Written for 2.0 (report C item 3); no engine code.
"""
import difflib
import re
import threading
import time
import urllib.parse

import appname
from version import VERSION

MB = "https://musicbrainz.org/ws/2/"
CAA = "https://coverartarchive.org/"
USER_AGENT = f"{appname.SLUG}/{VERSION} ( {appname.HOMEPAGE} )"
NATIVE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")
MAX_COVER = 4 << 20

_lock = threading.Lock()
_last = [0.0]


def _fetch(url, headers, binary=False, max_size=4 << 20):
    from infra import net
    data = net.fetch_bytes(url, max_size=max_size, timeout=20, headers=headers)
    return data if binary else __import__("json").loads(data)


FETCH = _fetch  # (url, headers, binary=False, max_size=...) -> parsed JSON or bytes
SLEEP, CLOCK = time.sleep, time.monotonic


class Busy(OSError):
    """MusicBrainz answered 503: too many requests at once (its own limit, or the server is busy)."""


def _mb(path, params):
    """One MusicBrainz request, waiting so that two are never less than a second apart. A 503 (MusicBrainz busy or
    asking to slow down) is tried again twice, 2 then 4 seconds later; still busy: Busy."""
    q = urllib.parse.urlencode({**params, "fmt": "json"})
    for attempt in range(3):
        with _lock:
            wait = _last[0] + 1.0 - CLOCK()
            if wait > 0:
                SLEEP(wait)
            try:
                return FETCH(f"{MB}{path}?{q}", {"User-Agent": USER_AGENT, "Accept": "application/json"})
            except OSError as e:
                if "503" not in str(e) and getattr(e, "code", None) != 503:
                    raise
                if attempt == 2:
                    raise Busy("MusicBrainz is busy") from e
                SLEEP(2.0 * (attempt + 1))
            finally:
                _last[0] = CLOCK()


def _lucene(s):
    """A phrase for MusicBrainz's search: quotes and backslashes escaped."""
    return '"' + re.sub(r'(["\\])', r"\\\1", " ".join(str(s or "").split())[:120]) + '"'


def _sim(a, b):
    a, b = str(a or "").lower(), str(b or "").lower()
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def alphabet_name(sort_name):
    """"Yonezu, Kenshi" -> "Kenshi Yonezu"; a name already in that order is kept."""
    s = str(sort_name or "").strip()
    if NATIVE.search(s):
        return ""
    if s.count(",") == 1:
        last, first = (x.strip() for x in s.split(","))
        return f"{first} {last}".strip() if first else last
    return s


def search(title, artist="", duration=None, limit=6):
    """Recordings that match -> [{"recording_id", "title", "artist", "artist_id", "artist_alphabet", "album",
    "release_id", "release_group_id", "year", "length", "score"}], best first."""
    title = str(title or "").strip()
    if not title:
        return []
    q = f"recording:{_lucene(title)}" + (f" AND artist:{_lucene(artist)}" if str(artist or "").strip() else "")
    found = _mb("recording", {"query": q, "limit": 15})
    out = []
    for r in found.get("recordings") or []:
        credit = r.get("artist-credit") or []
        name = "".join((c.get("name") or (c.get("artist") or {}).get("name") or "") + (c.get("joinphrase") or "") for c in credit)
        first = (credit[0].get("artist") or {}) if credit else {}
        rels = r.get("releases") or []
        # the album the song first came out on: an official album or single, the earliest date
        rels = sorted(rels, key=lambda x: ((x.get("status") or "") != "Official",
                                           ((x.get("release-group") or {}).get("primary-type") or "") not in ("Album", "Single", "EP"),
                                           x.get("date") or "9999"))
        rel = rels[0] if rels else {}
        length = (r.get("length") or 0) / 1000 or None
        score = (int(r.get("score") or 0) / 100) * 0.5 + _sim(r.get("title"), title) * 0.3 + \
                (max(_sim(name, artist), _sim(first.get("sort-name"), artist)) if artist else 0.5) * 0.2
        if duration and length:
            score -= min(0.3, abs(float(duration) - length) / 60)
        out.append({"recording_id": r.get("id"), "title": r.get("title") or "", "artist": name,
                    "artist_id": first.get("id") or "", "artist_alphabet": alphabet_name(first.get("sort-name")),
                    "album": rel.get("title") or "", "release_id": rel.get("id") or "",
                    "release_group_id": (rel.get("release-group") or {}).get("id") or "",
                    "year": (rel.get("date") or "")[:4], "length": length, "score": round(score, 3)})
    seen, best = set(), []
    for c in sorted(out, key=lambda c: -c["score"]):
        key = (c["title"].lower(), c["artist"].lower(), c["album"].lower())
        if key not in seen:
            seen.add(key)
            best.append(c)
    return best[:limit]


def artist_wikidata(artist_id):
    """The Wikidata item id (Q…) MusicBrainz links to the artist, or ""."""
    if not re.fullmatch(r"[0-9a-f-]{36}", str(artist_id or "")):
        return ""
    a = _mb(f"artist/{artist_id}", {"inc": "url-rels"})
    for rel in a.get("relations") or []:
        u = ((rel.get("url") or {}).get("resource") or "")
        m = re.search(r"wikidata\.org/wiki/(Q\d+)$", u)
        if rel.get("type") == "wikidata" and m:
            return m.group(1)
    return ""


def _is_image(b):
    return b[:3] == b"\xff\xd8\xff" or b[:8] == b"\x89PNG\r\n\x1a\n"


def cover(release_id, release_group_id=""):
    """The front cover (JPEG or PNG bytes) of the release, else of its release group; None when there's none."""
    for kind, mbid in (("release", release_id), ("release-group", release_group_id)):
        if not re.fullmatch(r"[0-9a-f-]{36}", str(mbid or "")):
            continue
        try:
            b = FETCH(f"{CAA}{kind}/{mbid}/front-500", {"User-Agent": USER_AGENT}, binary=True, max_size=MAX_COVER)
        except Exception:
            continue
        if b and _is_image(b):
            return b
    return None
