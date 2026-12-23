"""One library added to another (V, 23 Dec: "an option to add to the library or to replace the library"): the
computer's songs added to the phone's, or the songs a replaced library held (data/before-restore-<date>) brought back.

What is here wins: a song in both stays as it is here. Words are matched by deck and word: a word in both keeps its
text from here, and the review progress of whichever was reviewed last, with both histories. Everything else is added.
All of it is written in one go, or nothing is; a copy of the library is made first (data/backups)."""
import json
import sqlite3
import time
from pathlib import Path

import migrations
from infra import fs, log
from paths import AUDIO, DATA

COPIES = "library-before-adding"  # data/backups/<this>-<time>.db, the last few kept
ADDED = "added-back.json"  # in a before-restore folder: its songs were brought back, it isn't offered again
WORK = "transfer-in/kept"  # where a replaced library is copied to be read (the replaced one is never changed)
# a song's rows that come with it ("lookalikes" are worked out again)
PARTS = ("lines", "transcripts", "translations", "word_times", "song_prints", "song_meaning")
# kept by what they are about: a row that is here already stays
SHARED = ("mt", "gloss_mt", "collections", "sources", "song_pairs")


def _columns(db, table, skip=()):
    return [r[1] for r in db.execute(f"PRAGMA table_info({table})") if r[1] not in skip]


def _insert(db, table, row, verb="INSERT"):
    cols = [c for c in _columns(db, table) if c in row]
    return db.execute(f"{verb} INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                      [row[c] for c in cols]).lastrowid


def _rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args)]


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def kept_file(name, here):
    """Is this file (a plain name) one of a song in `here` (ids)? "<id>.k+1.m4a", "own-<id>.mp3", "<id>.align.json"."""
    base = name[4:] if name.startswith("own-") else name
    return any(base[:i] in here for i, c in enumerate(base) if c == ".")


def add_library(store, path):
    """Adds the library in the file `path` (brought up to date there if it's older) to the open one.
    -> {"songs", "words"}: how many were added."""
    from store import Store
    backups = Path(store.path).parent / "backups"
    migrations.copy_db(store.path, backups / f"{COPIES}-{time.strftime('%Y%m%d-%H%M%S')}.db")
    for old in sorted(backups.glob(COPIES + "*.db"))[:-migrations.KEEP]:
        fs.delete(old)
    Store(path).db.close()  # (its format is this app's from here on; a newer one is refused)
    other = sqlite3.connect(str(path))
    other.row_factory = sqlite3.Row
    try:
        with store.batch():
            songs = _add_songs(store.db, other)
            words = _add_decks(store.db, other)
            _add_playlists(store.db, other)
            for r in _rows(other, "SELECT * FROM vocab"):  # the last choice made about a word counts
                mine = store.db.execute("SELECT updated FROM vocab WHERE lang = ? AND lemma = ?", (r["lang"], r["lemma"])).fetchone()
                if not mine or (r["updated"] or 0) > (mine[0] or 0):
                    _insert(store.db, "vocab", r, "INSERT OR REPLACE")
            both = _tables(store.db) & _tables(other)
            for t in SHARED:
                for r in _rows(other, f"SELECT * FROM {t}") if t in both else ():
                    _insert(store.db, t, r, "INSERT OR IGNORE")
            store.gone.difference_update(songs)  # (deleted here earlier in this run, and back now)
    finally:
        other.close()
    log.say("transfer", f"added {len(songs)} songs and {words} words to the library")
    return {"songs": len(songs), "words": words}


def _add_songs(db, other):
    here = {r[0] for r in db.execute("SELECT id FROM songs")}
    new = [r for r in _rows(other, "SELECT * FROM songs") if r["id"] not in here]
    every = here | {r["id"] for r in new}
    for r in new:
        if r.get("same_as") not in every:
            r["same_as"] = None
        _insert(db, "songs", r)
    both = _tables(db) & _tables(other)
    for t in PARTS:
        if t in both:
            for s in new:
                for r in _rows(other, f"SELECT * FROM {t} WHERE song_id = ?", (s["id"],)):
                    _insert(db, t, r, "INSERT OR REPLACE")
    return [r["id"] for r in new]


def _add_decks(db, other):
    """-> how many words were added."""
    added = 0
    for d in _rows(other, "SELECT * FROM decks"):
        mine = db.execute("SELECT id FROM decks WHERE name = ? COLLATE NOCASE AND lang IS ?", (d["name"], d["lang"])).fetchone()
        if mine:
            did = mine[0]
        else:
            name, k = d["name"], 2  # (deck names are unique: the same name for another language gets a number)
            while db.execute("SELECT 1 FROM decks WHERE name = ? COLLATE NOCASE", (name,)).fetchone():
                name, k = f"{d['name']} ({k})", k + 1
            did = _insert(db, "decks", {**{c: v for c, v in d.items() if c != "id"}, "name": name})
        for n in _rows(other, "SELECT * FROM notes WHERE deck_id = ? ORDER BY id", (d["id"],)):
            same = db.execute("SELECT id FROM notes WHERE deck_id = ? AND lang IS ? AND lemma IS ? AND "
                              "COALESCE(kind, 'word') = COALESCE(?, 'word') AND (COALESCE(kind, 'word') = 'word' OR song_id IS ?)",
                              (did, n["lang"], n["lemma"], n.get("kind"), n["song_id"])).fetchone()  # (a line: of the same song)
            if same:
                nid = same[0]
            else:
                row = {**{c: v for c, v in n.items() if c != "id"}, "deck_id": did}
                if db.execute("SELECT 1 FROM notes WHERE uid = ?", (n["uid"],)).fetchone():
                    # another word's id (older words are known by their number in their own library): a new one, and
                    # it's no longer linked to a note in Anki, which would be the other word's
                    row.update(uid=None, anki_id=None, anki_mod=None)
                nid = _insert(db, "notes", row)
                added += 1
            for c in _rows(other, "SELECT * FROM cards WHERE note_id = ?", (n["id"],)):
                _add_card(db, other, nid, c)
    return added


def _last(db, card_id):
    return db.execute("SELECT MAX(at) FROM reviews WHERE card_id = ?", (card_id,)).fetchone()[0] or ""


def _add_card(db, other, nid, card):
    mine = db.execute("SELECT id FROM cards WHERE note_id = ? AND kind IS ?", (nid, card["kind"])).fetchone()
    row = {k: v for k, v in card.items() if k not in ("id", "note_id")}
    if not mine:
        cid = _insert(db, "cards", {**row, "note_id": nid})
    else:
        cid = mine[0]
        if _last(other, card["id"]) > _last(db, cid):  # reviewed later there: that progress counts
            cols = [c for c in _columns(db, "cards", ("id", "note_id", "created")) if c in row]
            db.execute(f"UPDATE cards SET {', '.join(c + ' = ?' for c in cols)} WHERE id = ?", [*(row[c] for c in cols), cid])
    have = {r[0] for r in db.execute("SELECT at FROM reviews WHERE card_id = ?", (cid,))}
    for r in _rows(other, "SELECT * FROM reviews WHERE card_id = ? ORDER BY id", (card["id"],)):
        if r["at"] not in have:
            _insert(db, "reviews", {**{k: v for k, v in r.items() if k != "id"}, "card_id": cid})


def _add_playlists(db, other):
    for p in _rows(other, "SELECT * FROM playlists"):
        mine = db.execute("SELECT id, songs FROM playlists WHERE name = ?", (p["name"],)).fetchone()
        if mine:
            songs = list(dict.fromkeys(json.loads(mine[1] or "[]") + json.loads(p["songs"] or "[]")))
            db.execute("UPDATE playlists SET songs = ? WHERE id = ?", (json.dumps(songs), mine[0]))
        else:
            _insert(db, "playlists", {k: v for k, v in p.items() if k != "id"})


# ---------------------------------------------------------------- the songs a replaced library held
def _kept():
    """The replaced libraries still to bring back, the newest first."""
    return [d for d in sorted(DATA.glob("before-restore-*"), reverse=True)
            if (d / "library.db").is_file() and not (d / ADDED).exists()]


class KeptApi:
    def kept_songs(self):
        """Songs and words in the libraries an import replaced: {"songs": those not in the library now, "words"}."""
        here = {r["id"] for r in self.store.q("SELECT id FROM songs")}
        songs, words = set(), 0
        for d in _kept():
            try:
                db = sqlite3.connect(str(d / "library.db"))
                try:
                    songs |= {r[0] for r in db.execute("SELECT id FROM songs")} - here
                    words += db.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
                finally:
                    db.close()
            except sqlite3.Error as e:
                log.say("transfer", f"{d.name} can't be read: {e}")
        return {"songs": len(songs), "words": words}

    def kept_add(self):
        """Brings them back: added to the library as it is now. The replaced libraries stay where they are.
        -> {"songs", "words", "missing": those songs whose sound file isn't on the phone any more}."""
        had = {r["id"] for r in self.store.q("SELECT id FROM songs")}
        out = {"songs": 0, "words": 0}
        for d in _kept():
            work = DATA / WORK
            fs.delete(work)
            try:
                migrations.copy_db(d / "library.db", work / "library.db")
                got = add_library(self.store, work / "library.db")
            finally:
                fs.delete(work)
            out = {k: out[k] + got[k] for k in out}
            fs.atomic_write_json(d / ADDED, {"added": time.time(), **got})
        out["missing"] = sum(1 for r in self.store.q("SELECT id, audio FROM songs WHERE COALESCE(audio, '') <> ''")
                             if r["id"] not in had and not (AUDIO / r["audio"]).is_file())  # (a full path stays one)
        self._library_grew()
        return out

    def _library_grew(self):
        self._requeue_midway()
        self.events.emit("songs")
        self.events.emit("decks")
