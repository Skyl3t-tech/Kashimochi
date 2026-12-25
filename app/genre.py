"""A song's genre from Wikidata (CC0 data, no account; F22): the song's own genre when an item for the song names the
artist as its performer, else the artist's first genre. The only genre source since 2.0 (decision D6: Apple's iTunes
Search dropped); genre_of_item() answers for an item MusicBrainz links to (report C item 3).

Provenance: tobi-engine 0.72.0, tobi_engine/server/songinfo.py lines 59–61 and 499–548, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F22 "publish")
(adapted: this app's User-Agent; network errors give None).
"""
import json
import re
import urllib.parse
import urllib.request

from appname import USER_AGENT

WIKIDATA = "https://www.wikidata.org/w/api.php"
# what an artist is (P31): human, band, musical group, girl/boy group, duo, rapper, singer-songwriter...
ARTIST_KINDS = {"Q5", "Q215380", "Q5741069", "Q2088357", "Q9212979", "Q281643", "Q16010345", "Q56816954", "Q19464263"}


def _wd(params):
    q = urllib.parse.urlencode({**params, "format": "json"})
    req = urllib.request.Request(f"{WIKIDATA}?{q}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _search(text, lang):
    """Wikidata items whose name matches text (in the song's language, then English). -> [id]"""
    ids = []
    for language in dict.fromkeys([lang, "en"]):
        for hit in _wd({"action": "wbsearchentities", "search": text, "language": language, "uselang": language,
                        "type": "item", "limit": 7}).get("search") or []:
            if hit.get("id") not in ids:
                ids.append(hit["id"])
    return ids


def _entities(ids):
    return _wd({"action": "wbgetentities", "ids": "|".join(ids[:50]), "props": "claims"}).get("entities") or {} if ids else {}


def _values(e, prop):
    """The item ids of a statement, preferred ones first."""
    out = []
    for c in sorted(((e.get("claims") or {}).get(prop) or []), key=lambda c: c.get("rank") != "preferred"):
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        if isinstance(v, dict) and v.get("id") and c.get("rank") != "deprecated":
            out.append(v["id"])
    return out


def _label(qid):
    e = (_wd({"action": "wbgetentities", "ids": qid, "props": "labels", "languages": "en"}).get("entities") or {}).get(qid) or {}
    name = ((e.get("labels") or {}).get("en") or {}).get("value") or ""
    name = re.sub(r"\s+music$", "", name).strip()  # ("pop music" -> "pop")
    return name[:1].upper() + name[1:] if name else ""


def wikidata_genre(title, artist, lang="en"):
    """The genre of a song by artist: the song's own (an item performed by the artist), else the artist's first one."""
    if not artist:
        return None
    lang = lang if lang and lang != "auto" else "en"
    try:
        found = _entities(_search(artist, lang))
        artists = [q for q, e in found.items() if set(_values(e, "P31")) & ARTIST_KINDS and _values(e, "P136")]
        if not artists:
            return None
        if title:
            for q, e in _entities(_search(title, lang)).items():
                if set(_values(e, "P175")) & set(artists) and _values(e, "P136"):
                    return _label(_values(e, "P136")[0]) or None
        return _label(_values(found[artists[0]], "P136")[0]) or None
    except (OSError, ValueError) as e:
        print("genre lookup (Wikidata):", e)
        return None


def genre_of_item(qid):
    """The first genre of a Wikidata item (an artist MusicBrainz links to), or None."""
    if not re.fullmatch(r"Q\d+", str(qid or "")):
        return None
    try:
        g = _values((_entities([qid]) or {}).get(qid) or {}, "P136")
        return (_label(g[0]) or None) if g else None
    except (OSError, ValueError) as e:
        print("genre lookup (Wikidata):", e)
        return None
