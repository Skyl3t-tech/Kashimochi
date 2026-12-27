"""Everything the app keeps: songs, lyrics lines, known words, decks, notes, cards and reviews.
One SQLite file in the data folder."""
import contextlib
import json
import sqlite3
import threading
import time
from pathlib import Path

import migrations
from infra import fs, log
from migrations import FORMAT, LibraryTooNew, MigrationFailed

SCHEMA = """
CREATE TABLE IF NOT EXISTS songs(
    id TEXT PRIMARY KEY, url TEXT, title TEXT, artist TEXT, lang TEXT, duration REAL, thumb TEXT, audio TEXT,
    status TEXT, step TEXT, error TEXT, lyrics_source TEXT, lyrics_page TEXT, created REAL, opened REAL);
CREATE TABLE IF NOT EXISTS lines(
    song_id TEXT, idx INTEGER, start REAL, end REAL, text TEXT, segs TEXT, PRIMARY KEY(song_id, idx));
CREATE TABLE IF NOT EXISTS transcripts(song_id TEXT PRIMARY KEY, words TEXT, model TEXT, created REAL);
CREATE TABLE IF NOT EXISTS vocab(lang TEXT, lemma TEXT, status TEXT, updated REAL, PRIMARY KEY(lang, lemma));
CREATE TABLE IF NOT EXISTS decks(
    id INTEGER PRIMARY KEY, name TEXT, lang TEXT, kinds TEXT, created REAL, anki_deck TEXT);
CREATE TABLE IF NOT EXISTS notes(
    id INTEGER PRIMARY KEY, deck_id INTEGER, lang TEXT, lemma TEXT, reading TEXT, meaning TEXT, pos TEXT,
    example TEXT, example_reading TEXT, song_id TEXT, line_idx INTEGER, audio TEXT, tags TEXT,
    created REAL, modified REAL, anki_id INTEGER, anki_mod REAL);
CREATE INDEX IF NOT EXISTS notes_word ON notes(lang, lemma);
CREATE TABLE IF NOT EXISTS cards(
    id INTEGER PRIMARY KEY, note_id INTEGER, kind TEXT, fsrs TEXT, due TEXT, state INTEGER, suspended INTEGER DEFAULT 0,
    reps INTEGER DEFAULT 0, first_review TEXT, created REAL);
CREATE INDEX IF NOT EXISTS cards_due ON cards(due);
CREATE TABLE IF NOT EXISTS playlists(id INTEGER PRIMARY KEY, name TEXT, songs TEXT, created REAL);
CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, card_id INTEGER, rating INTEGER, at TEXT, ms INTEGER);
CREATE TABLE IF NOT EXISTS word_times(song_id TEXT, idx INTEGER, text TEXT, words TEXT, PRIMARY KEY(song_id, idx));
"""


BUSY_TRIES = 6  # "database is locked/busy" (another program, a backup): tried again this many times, a little later each time


def busy(e):
    return isinstance(e, sqlite3.OperationalError) and any(w in str(e).lower() for w in ("locked", "busy"))


def retry_busy(fn):
    """Store calls wait for a busy library instead of failing at once: up to BUSY_TRIES more tries (about 3 s on top of
    SQLite's own 5 s wait). What a failed try began is rolled back first, so nothing is written twice. After that the
    error goes up (the job runner then queues the step again a little later, F09)."""
    import functools

    @functools.wraps(fn)
    def wrapper(self, *a, **kw):
        for n in range(BUSY_TRIES + 1):
            try:
                return fn(self, *a, **kw)
            except sqlite3.OperationalError as e:
                if not busy(e) or n == BUSY_TRIES or getattr(self, "_batch", 0):  # (in a batch: the whole batch fails)
                    raise
                with self.lock:
                    try:
                        if self.db.in_transaction:
                            self.db.rollback()
                    except sqlite3.Error:
                        pass
                time.sleep(0.05 * 2 ** n)
    return wrapper


def pos_kind(pos):
    """A dictionary's part of speech ("Ichidan verb, intransitive verb", "noun, counter") -> one plain kind (verb, noun…)."""
    p = (pos or "").lower()
    for kind in ("na-adjective", "pronoun", "adverb", "adjective", "auxiliary", "verb", "noun", "determiner", "name"):
        if kind in p:
            return kind
    return p.split(",")[0].strip()


class Store:
    """The library. Opening it checks its format (PRAGMA user_version, app/migrations, spec §4): a library made by a
    newer version is refused and never changed (F08); an older one is copied to data/backups first, then brought up
    to date one numbered step at a time."""
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.gone = set()  # songs deleted while this run lasts: a job still running can't bring them back (save_song)
        self._open()

    def _open(self):
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        v = migrations.version(self.db)
        if v > FORMAT:
            self.db.close()
            raise LibraryTooNew(migrations.too_new_message(v))
        old = migrations.has_tables(self.db)
        self.backup = None
        if old and v < FORMAT:  # a copy first (data/backups), checked; no copy, no migration
            try:
                self.backup = migrations.backup_before(self.path, self.path.parent / "backups", v)
                log.say("library", f"format {v} -> {FORMAT}: copy made first, {self.backup.name}")
            except Exception:
                self.db.close()
                raise
        self.db.row_factory = sqlite3.Row
        self.db.create_function("pos_kind", 1, pos_kind, deterministic=True)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.migrate()  # 1.10's own column additions: any 1.x library reaches format 1
        try:
            migrations.upgrade(self.db, max(v, 1), {"data": self.path.parent})
        except MigrationFailed:
            self.db.close()
            raise

    def swap(self, change):
        """Another library takes this one's place while the app runs (server.put_in_place): this one is closed,
        change() puts the new file there, and it's opened (brought up to date if it's older). Every other thread waits
        meanwhile. When change() or the opening fails, change(undo=True) puts the old one back, and the error goes up."""
        if not self.lock.acquire(timeout=10):
            raise TimeoutError("the library is in use")
        try:
            if self._batch:
                raise TimeoutError("the library is in use")
            before = {r["id"] for r in self.q("SELECT id FROM songs")}
            self.db.commit()
            self.db.close()
            try:
                change()
                self._open()
            except BaseException:
                self.db.close()
                change(undo=True)
                self._open()
                raise
            # songs only the old library had: what a late thread still writes for them is dropped (save_song)
            now = {r["id"] for r in self.q("SELECT id FROM songs")}
            self.gone = (self.gone | before) - now
            self.guard_orphans()
        finally:
            self.lock.release()

    def migrate(self):
        """Columns added after the first version."""
        add = {"songs": [("kind", "TEXT DEFAULT 'song'"), ("video", "TEXT"), ("source_id", "TEXT"), ("clip_start", "REAL"),
                         ("clip_end", "REAL"), ("source_title", "TEXT"), ("tr_choice", "TEXT"), ("position", "REAL"), ("view", "TEXT"), ("tags", "TEXT"), ("sync", "REAL"), ("kara_key", "INTEGER"), ("best_score", "REAL"), ("auto_kara", "INTEGER"), ("genre", "TEXT"), ("sung_count", "INTEGER"), ("sung_at", "REAL"), ("title_latin", "TEXT"), ("artist_latin", "TEXT"), ("title_native", "TEXT"), ("artist_native", "TEXT"), ("genre_tagged", "INTEGER"), ("outro", "REAL"), ("sections", "TEXT"), ("bpm", "REAL"), ("beat0", "REAL"), ("song_key", "TEXT"), ("meter", "TEXT"), ("grid_div", "TEXT"), ("swing", "REAL"), ("tempos", "TEXT"), ("tidy", "TEXT"), ("tr_shown", "TEXT"), ("hint", "TEXT"), ("video_map", "TEXT")],
               "notes": [("kind", "TEXT DEFAULT 'word'"), ("image", "TEXT"), ("translation", "TEXT"),
                         # the word as it is in the lyrics, and how (e.g. "noun form"); fmt 2 shows them, fmt 1 is the older lemma-only card;
                         # fmt_pending marks cards just updated (until kept or reverted), pos_auto a part of speech filled in by that update
                         ("form", "TEXT"), ("form_how", "TEXT"), ("form_parts", "TEXT"), ("fmt", "INTEGER DEFAULT 1"), ("fmt_pending", "INTEGER"), ("pos_auto", "INTEGER"), ("pos_old", "TEXT")],
               "cards": [("buried", "TEXT")]}
        for table, cols in add.items():
            have = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for name, decl in cols:
                if name not in have:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        # song names: the main title and artist are in the alphabet, the native script is apart (a test build had it
        # the other way round, with *_latin)
        for k in ("title", "artist"):
            self.db.execute(f"UPDATE songs SET {k}_native = {k}, {k} = {k}_latin, {k}_latin = NULL WHERE COALESCE({k}_latin, '') <> ''")
        # genres became tags: a genre found before is added to the song's tags, once
        for r in self.db.execute("SELECT id, genre, tags FROM songs WHERE COALESCE(genre, '') <> '' AND genre_tagged IS NULL").fetchall():
            try:
                tags = json.loads(r[2] or "[]")
            except ValueError:
                tags = []
            if r[1] not in tags:
                tags.append(r[1])
            self.db.execute("UPDATE songs SET tags = ?, genre_tagged = 1 WHERE id = ?", (json.dumps(tags, ensure_ascii=False), r[0]))
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY, kind TEXT, ref TEXT, title TEXT, duration REAL,
                preview TEXT, playable INTEGER, subs TEXT, audio TEXT, extra TEXT, status TEXT, step TEXT, error TEXT,
                created REAL);
            CREATE TABLE IF NOT EXISTS translations(song_id TEXT PRIMARY KEY, cues TEXT, label TEXT);
            CREATE TABLE IF NOT EXISTS mt(target TEXT, src TEXT, text TEXT, PRIMARY KEY(target, src));
            -- dictionary meanings translated from English into the language learnt from, where no dictionary has them
            CREATE TABLE IF NOT EXISTS gloss_mt(lang TEXT, head TEXT, reading TEXT, base TEXT, glosses TEXT,
                                                PRIMARY KEY(lang, head, reading, base));
            CREATE TABLE IF NOT EXISTS collections(name TEXT PRIMARY KEY, url TEXT, created REAL);
            -- what a song means, explained by the local AI in the language learnt from (Review the song)
            CREATE TABLE IF NOT EXISTS song_meaning(song_id TEXT, base TEXT, data TEXT, created REAL,
                                                    PRIMARY KEY(song_id, base));
            -- lookups by deck, note and card: without them, large decks (thousands of words) are slow to count and delete
            CREATE INDEX IF NOT EXISTS notes_deck ON notes(deck_id);
            CREATE INDEX IF NOT EXISTS cards_note ON cards(note_id);
            CREATE INDEX IF NOT EXISTS reviews_card ON reviews(card_id);
        """)
        self.db.commit()
        self._orphans_guarded = False

    @retry_busy
    def q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    @retry_busy
    def x(self, sql, args=()):
        with self.lock:
            cur = self.db.execute(sql, args)
            if not self._batch:
                self.db.commit()
            return cur.lastrowid

    _batch = 0

    @contextlib.contextmanager
    def batch(self):
        """with store.batch(): many x() calls written in one commit (a deck import of thousands of notes: review,
        22 Dec), or none of them when the block fails. Other threads wait for the library meanwhile."""
        with self.lock:
            self._batch += 1
            try:
                yield self
            except BaseException:
                self._batch -= 1
                if not self._batch and self.db.in_transaction:
                    self.db.rollback()
                raise
            self._batch -= 1
            if not self._batch:
                self.db.commit()

    @retry_busy
    def delete_notes(self, ids):
        """Some notes, their cards and their review history, in one go."""
        if not ids:
            return
        marks = ",".join("?" * len(ids))
        with self.lock:
            self.db.execute(f"DELETE FROM reviews WHERE card_id IN (SELECT id FROM cards WHERE note_id IN ({marks}))", ids)
            self.db.execute(f"DELETE FROM cards WHERE note_id IN ({marks})", ids)
            self.db.execute(f"DELETE FROM notes WHERE id IN ({marks})", ids)
            self.db.commit()

    @retry_busy
    def many(self, sql, rows):
        with self.lock:
            self.db.executemany(sql, rows)
            self.db.commit()

    # --- songs ---
    def song(self, sid):
        return self.one("SELECT * FROM songs WHERE id = ?", (sid,))

    def save_song(self, sid, **fields):
        with self.lock:
            if not self.song(sid):
                if sid in self.gone and "kind" not in fields:  # deleted: a late write from its job is dropped
                    return None  # (only a new song, which names its kind, or revive() brings the id back)
                self.gone.discard(sid)
                self.x("INSERT INTO songs(id, created, status) VALUES(?, ?, 'new')", (sid, time.time()))
            if fields:
                cols = ", ".join(f"{k} = ?" for k in fields)
                self.x(f"UPDATE songs SET {cols} WHERE id = ?", (*fields.values(), sid))
        return self.song(sid)

    def revive(self, sid):
        """The song is being added again on purpose (a file or link added by you): save_song may create it."""
        self.gone.discard(sid)

    SONG_PARTS = ("lines", "transcripts", "translations", "word_times", "song_prints", "lookalikes", "song_meaning")

    def guard_orphans(self):
        """A song's parts (lyrics, transcript, translation…) written for a song that isn't there (deleted while a job
        still ran) are dropped by the library itself, whatever wrote them; parts left so by earlier versions go.
        Called once the library's tables are all made (server start), and again by delete_song."""
        with self.lock:
            have = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for t in self.SONG_PARTS:
                if t not in have:
                    continue
                self.db.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_orphan AFTER INSERT ON {t} "
                                f"WHEN NOT EXISTS (SELECT 1 FROM songs WHERE id = NEW.song_id) "
                                f"BEGIN DELETE FROM {t} WHERE rowid = NEW.rowid; END")
                if not self._orphans_guarded:
                    self.db.execute(f"DELETE FROM {t} WHERE song_id NOT IN (SELECT id FROM songs)")
            self.db.commit()
            self._orphans_guarded = True

    @retry_busy
    def delete_song(self, sid):
        if not self._orphans_guarded:
            self.guard_orphans()
        with self.lock:
            self.gone.add(sid)
            for t in ("lines", "transcripts", "translations", "word_times", "song_prints", "lookalikes"):
                self.db.execute(f"DELETE FROM {t} WHERE song_id = ?", (sid,))
            self.db.execute("UPDATE songs SET same_as = NULL WHERE same_as = ?", (sid,))  # (F06: its other versions)
            self.db.execute("DELETE FROM songs WHERE id = ?", (sid,))
            self.db.commit()

    @retry_busy
    def clear_song_text(self, sid):
        """The lyrics, timings and translations of a song (to make them again)."""
        with self.lock:
            for t in ("lines", "transcripts", "translations", "word_times"):
                self.db.execute(f"DELETE FROM {t} WHERE song_id = ?", (sid,))
            self.db.commit()

    def lines(self, sid):
        rows = self.q("SELECT * FROM lines WHERE song_id = ? ORDER BY idx", (sid,))
        for r in rows:
            r["segs"] = json.loads(r["segs"] or "[]")
        return rows

    @retry_busy
    def save_lines(self, sid, lines):
        with self.lock:
            self.db.execute("DELETE FROM lines WHERE song_id = ?", (sid,))
            self.db.executemany("INSERT INTO lines VALUES(?,?,?,?,?,?)", [
                (sid, i, l.get("start"), l.get("end"), l["text"], json.dumps(l.get("segs", []), ensure_ascii=False))
                for i, l in enumerate(lines)])
            self.db.commit()

    # words timed by hand in the Studio: per line, [start, end] for each word (seg); kept while the line's text is the same
    def word_times(self, sid):
        return {r["idx"]: (r["text"], json.loads(r["words"])) for r in self.q("SELECT * FROM word_times WHERE song_id = ?", (sid,))}

    def set_word_times(self, sid, idx, text, words):
        if words is None:
            self.x("DELETE FROM word_times WHERE song_id = ? AND idx = ?", (sid, idx))
        else:
            self.x("INSERT OR REPLACE INTO word_times VALUES(?,?,?,?)", (sid, idx, text, json.dumps(words)))

    def transcript(self, sid):
        r = self.one("SELECT * FROM transcripts WHERE song_id = ?", (sid,))
        return json.loads(r["words"]) if r else None

    def transcript_time(self, sid):
        r = self.one("SELECT * FROM transcripts WHERE song_id = ?", (sid,))
        return list(dict(r).values())[3] if r else None

    def save_transcript(self, sid, words, model):
        self.x("INSERT OR REPLACE INTO transcripts VALUES(?,?,?,?)", (sid, json.dumps(words, ensure_ascii=False), model,
                                                                     time.time()))

    # --- known words ---
    def vocab(self, lang):
        return {r["lemma"]: r["status"] for r in self.q("SELECT lemma, status FROM vocab WHERE lang = ?", (lang,))}

    @retry_busy
    def set_vocab(self, lang, lemmas, status):
        with self.lock:
            if status in ("", None, "new"):
                self.db.executemany("DELETE FROM vocab WHERE lang = ? AND lemma = ?", [(lang, l) for l in lemmas])
            else:
                self.db.executemany("INSERT OR REPLACE INTO vocab VALUES(?,?,?,?)",
                                    [(lang, l, status, time.time()) for l in lemmas])
            self.db.commit()

    def in_decks(self, lang):
        return {r["lemma"] for r in self.q("SELECT DISTINCT lemma FROM notes WHERE lang = ?", (lang,))}

    # --- settings ---


SETTINGS_FORMAT = 1


class Settings:
    DEFAULTS = {
        "theme": "auto", "accent": "blue", "show_readings": True, "show_romanization": False, "readings": {}, "karaoke": False, "lyric_sites": None,
        "model": "turbo", "gpu": "auto", "new_per_day": 20, "retention": 0.9, "bury_siblings": True,
        "level": {"ko": "beginner", "ja": "beginner", "zh": "beginner", "en": "beginner"}, "picks": 12, "include_names": False,
        "kinds": ["recognition", "cloze"], "anki_url": "http://127.0.0.1:8765", "anki_profile": "", "anki_known_days": 21,
        "export_folder": "", "check_lrclib": True, "no_lyrics": "ask", "font_size": 100, "parallel": 1,
        "video_quality": 720, "prefer_subs": True, "show_translation": True, "auto_pause": False,
        "keep_sources": False,
        "deepl_key": "", "deepl_target": "EN-US", "deepl_auto": False, "tr_default": "deepl",
        "ms_key": "", "ms_region": "", "last_deck": {}, "song_video": True, "song_view": "video", "llm_url": "http://127.0.0.1:11434", "llm_model": "qwen3:8b",
        "ui_lang": "", "ui_lang_auto": "", "setup_done": False, "clean_vocals": False, "onscreen_lyrics": "standard", "sub_scale": 1.0, "sub_pos": "bottom", "sub_xy": [50, 82], "sub_bg": 0.62, "kara_fill": "#ffd84d", "kara_rest": "#ffffff", "lyrics_font": "default", "guide_vocal": 0.0, "section": "study", "mic_monitor": False, "mic_echo": 0.3, "mic_vol": 1.0, "mic_clean": True, "mic_device": "", "mic_channel": "both", "sing_pitch": True, "kara_queue": [], "mic_engine": "app", "mic_asio": False, "mic_dev_app": None, "mic_chans": [0], "mic_roundtrip": {}, "mic_take_offset": {}, "mic_exclusive": False, "mic_split": True, "mic_out_name": "", "mic_dev_key": "", "phone_on": False, "phone_port": 47280, "phone_devices": [], "pull_from": {}, "app_id": "", "android_setup": False, "android_mt": False, "iphone_cache_gb": 2, "kara_queue_by": {}, "step_secs": 10, "music_vol": 1.0, "kara_sort": "added", "song_names": "both", "kara_font": "karaoke", "palette": "tobiume", "accent_custom": "", "roundness": 1.2, "kara_style": "outline", "kara_outline": 1.0, "kara_shadow": 1.0, "sub_rt": 1.0, "sub_ro": 1.0, "sub_tr": 1.0, "sing_tr": False, "sing_lyrics": True, "video_dim": 0.0, "lang_speed": {}, "look_profiles": None, "look_study": None, "look_karaoke": None, "precise_timing": True, "sync_reset": False, "base_lang": "", "learn_langs": [], "kara_edge": "#1b2a6b", "next_offset": 1, "prac_mem": 0, "prac_fade": False, "prac_ramp": False, "prac_reps": 3, "prac_gap": False, "prac_click": False, "tour_done": False, "crash_seen": 0, "news_seen": "", "mochi_cheer": "always", "section_asked": False, "update_check": True, "missing_kept": [], "job_rates": {}, "file_copy": True, "watch_folders": [], "speak_rate": 0.9,
        # steps done once (V's log, 20 Dec: without these keys update() dropped them, so they ran at every start)
        "file_tags": 0, "ja_readings_v2": False, "tobiume_look": False, "ko_words": False, "ui_lang_set": False,
    }

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.data = {}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(self.data, dict):
                    raise ValueError("not a settings object")
            except Exception as e:  # unreadable: kept aside as settings.bad (not lost, not overwritten), defaults used (F08)
                self.data = {}
                bad = self.path.with_name(self.path.stem + ".bad")
                try:
                    fs.move(self.path, bad)
                    log.say("settings", f"{self.path.name} couldn't be read ({e}); kept as {bad.name}, starting from the defaults")
                except OSError:
                    log.error("settings", f"{self.path.name} couldn't be read or kept aside")
        if self.data.get("format", 1) > SETTINGS_FORMAT:
            log.say("settings", f"settings.json is from a newer version (format {self.data.get('format')}); unknown keys are kept")
        if not isinstance(self.data.get("format"), int):
            self.data["format"] = SETTINGS_FORMAT
        self.from_file = set(self.data)  # the keys settings.json held at this start (the rest are defaults)
        for k, v in self.DEFAULTS.items():
            self.data.setdefault(k, v)
        # 0.5.2: Tobiume is the default flavour. settings.json always names one, so a copy still on the old default gets
        # it once; a flavour or a colour picked by hand stays, and so does Sakura when it's picked from here on
        if self.from_file and not self.data["tobiume_look"] and self.data["palette"] == "sakura" and not self.data["accent_custom"]:
            self.data["palette"] = "tobiume"
        self.data["tobiume_look"] = True
        self._secrets = {}
        moved = {k: self.data[k] for k in self.SECRETS if self.data.get(k)}
        if moved:  # keys from before (1.10 kept them in settings.json): into the computer's credential store (F33)
            kept = [k for k, v in moved.items() if self._keep_secret(k, v)]
            if kept:
                self.update({})
                log.say("settings", f"{len(kept)} keys moved to the computer's credential store")

    # keys kept in the computer's credential store (keystore.py, F33): settings.json holds "" for them; the window gets
    # SECRET_MASK when one is kept, never the key, and a mask sent back changes nothing
    SECRETS = ("deepl_key", "ms_key")
    SECRET_MASK = "••••••••"

    def _keep_secret(self, k, v):
        import keystore
        v = str(v or "").strip()
        if not keystore.put(k, v, self.path.parent):
            self.data[k] = v  # (no credential store that works here: it stays where it was)
            return False
        self._secrets[k] = v
        self.data[k] = ""
        return True

    def get(self, k):
        if k in self.SECRETS:
            if self.data.get(k):  # (a credential store that refused it)
                return self.data[k]
            if k not in self._secrets:
                import keystore
                self._secrets[k] = keystore.get(k, self.path.parent)
            return self._secrets[k]
        return self.data.get(k, self.DEFAULTS.get(k))

    def shown(self):
        """The settings for the window: the keys masked (only whether one is kept)."""
        return {**self.data, **{k: self.SECRET_MASK if self.get(k) else "" for k in self.SECRETS}}

    def update(self, values):
        values = dict(values)
        for k in self.SECRETS:
            if k in values:
                v = values.pop(k)
                if v != self.SECRET_MASK:
                    self._keep_secret(k, v)
        with self.lock:
            for k, v in values.items():
                if k in self.DEFAULTS:
                    self.data[k] = v
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        return self.data
