"""Finding a song's details (report C item 3): MusicBrainz for the title, artist and album in the original script,
the Cover Art Archive for the cover (kept in the library's covers folder for this song only), Wikidata for a genre.
Only when the person asks, from the song's details sheet. The window's API methods, mixed into server.Api.

Written for 2.0 (report C item 3); no engine code.
"""
import re

import musicbrainz as mb
from infra import fs, log
from infra.errors import UserError
from paths import COVERS

MBID = re.compile(r"^[0-9a-f-]{36}$")


def _text(v, n=300):
    return " ".join(str(v or "").split())[:n]


class SongMetaApi:
    def mb_search(self, id, title=None, artist=None):
        """-> [{"title", "artist", "artist_alphabet", "album", "year", "length", "release_id", "release_group_id",
        "artist_id"}] from MusicBrainz, best first (at most 6)."""
        s = self.store.song(id)
        if not s:
            raise UserError("That song isn't in the library anymore.")
        names = [(title, artist), (s.get("title_native"), s.get("artist_native")), (s.get("title"), s.get("artist"))]
        try:
            for t, a in dict.fromkeys((_text(t, 120), _text(a, 120)) for t, a in names):
                if t and not t.startswith("http"):
                    found = mb.search(t, a, s.get("duration"))
                    if found:
                        return found
        except (OSError, ValueError) as e:
            raise UserError(f"Couldn't reach MusicBrainz ({e}). Check your internet connection.")
        return []

    def mb_apply(self, id, pick, cover=True):
        """Keeps the picked recording's album and, when cover is true, its cover for this song; looks up a genre on
        Wikidata through the artist when the song has none. -> {"title", "artist", "title_native", "artist_native",
        "album", "genre", "cover": saved or not}: the names go into the details sheet, saved with its Save button."""
        s = self.store.song(id)
        if not s:
            raise UserError("That song isn't in the library anymore.")
        if not isinstance(pick, dict):
            raise UserError("Pick one of the songs found.")
        title, artist, album = _text(pick.get("title")), _text(pick.get("artist")), _text(pick.get("album"))
        ids = {k: str(pick.get(k) or "") for k in ("release_id", "release_group_id", "artist_id")}
        ids = {k: v if MBID.match(v) else "" for k, v in ids.items()}
        out = {"album": album, "genre": None, "cover": False}
        if mb.NATIVE.search(title):
            out["title_native"] = title
        else:
            out["title"] = title
        if mb.NATIVE.search(artist):
            out["artist_native"] = artist
            if pick.get("artist_alphabet"):
                out["artist"] = _text(pick["artist_alphabet"])
        else:
            out["artist"] = artist
        fields = {"album": album} if album else {}
        if cover and (ids["release_id"] or ids["release_group_id"]):
            try:
                img = mb.cover(ids["release_id"], ids["release_group_id"])
            except (OSError, ValueError):
                img = None
            if img:
                name = f"{id}{'.png' if img[:4] == bytes([0x89, 0x50, 0x4E, 0x47]) else '.jpg'}"
                COVERS.mkdir(parents=True, exist_ok=True)
                with fs.writing(COVERS / name) as tmp:
                    tmp.write_bytes(img)
                old = s.get("thumb")
                if old and old != name and "/" not in old and "\\" not in old:
                    fs.delete(COVERS / old)
                fields["thumb"] = name
                out["cover"] = True
        if not (s.get("genre") or "").strip() and ids["artist_id"]:
            try:
                import genre
                qid = mb.artist_wikidata(ids["artist_id"])
                out["genre"] = genre.genre_of_item(qid) if qid else None
            except (OSError, ValueError):
                log.error("songmeta", "wikidata genre")
        if fields:
            self.store.save_song(id, **fields)
            self.events.emit("songs")
        return out
