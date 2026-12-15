-- A small library made by Kashimochi 1.10.2's own store.py (main 7d0221a), dumped with sqlite3 iterdump.
-- Used by tests/test_migrations.py and tests/test_oldlib.py. user_version 0, as 1.10.2 leaves it.
BEGIN TRANSACTION;
CREATE TABLE cards(
    id INTEGER PRIMARY KEY, note_id INTEGER, kind TEXT, fsrs TEXT, due TEXT, state INTEGER, suspended INTEGER DEFAULT 0,
    reps INTEGER DEFAULT 0, first_review TEXT, created REAL, buried TEXT);
INSERT INTO "cards" VALUES(1,1,'recognition','{}','2026-12-01',2,0,0,NULL,1.0,NULL);
INSERT INTO "cards" VALUES(2,2,'recognition','{}','2026-12-02',2,0,0,NULL,1.0,NULL);
CREATE TABLE collections(name TEXT PRIMARY KEY, url TEXT, created REAL);
CREATE TABLE decks(
    id INTEGER PRIMARY KEY, name TEXT, lang TEXT, kinds TEXT, created REAL, anki_deck TEXT);
INSERT INTO "decks" VALUES(1,'Japanese','ja','["recognition"]',1.0,NULL);
CREATE TABLE gloss_mt(lang TEXT, head TEXT, reading TEXT, base TEXT, glosses TEXT,
                                                PRIMARY KEY(lang, head, reading, base));
CREATE TABLE lines(
    song_id TEXT, idx INTEGER, start REAL, end REAL, text TEXT, segs TEXT, PRIMARY KEY(song_id, idx));
INSERT INTO "lines" VALUES('s1',0,1.0,2.0,'君の名は','[]');
INSERT INTO "lines" VALUES('s2',0,1.0,2.0,'사랑해','[]');
CREATE TABLE mt(target TEXT, src TEXT, text TEXT, PRIMARY KEY(target, src));
CREATE TABLE notes(
    id INTEGER PRIMARY KEY, deck_id INTEGER, lang TEXT, lemma TEXT, reading TEXT, meaning TEXT, pos TEXT,
    example TEXT, example_reading TEXT, song_id TEXT, line_idx INTEGER, audio TEXT, tags TEXT,
    created REAL, modified REAL, anki_id INTEGER, anki_mod REAL, kind TEXT DEFAULT 'word', image TEXT, translation TEXT, form TEXT, form_how TEXT, form_parts TEXT, fmt INTEGER DEFAULT 1, fmt_pending INTEGER, pos_auto INTEGER, pos_old TEXT);
INSERT INTO "notes" VALUES(1,1,'ja','君',NULL,'you',NULL,NULL,NULL,'s1',0,'C:\Users\v\AppData\Local\Programs\Kashimochi\data\clips\s1-0.mp3',NULL,1.0,NULL,NULL,NULL,'word',NULL,NULL,NULL,NULL,NULL,1,NULL,NULL,NULL);
INSERT INTO "notes" VALUES(2,1,'ja','名',NULL,'name',NULL,NULL,NULL,'s1',0,'s1-0.mp3',NULL,1.0,NULL,NULL,NULL,'word',NULL,NULL,NULL,NULL,NULL,1,NULL,NULL,NULL);
CREATE TABLE playlists(id INTEGER PRIMARY KEY, name TEXT, songs TEXT, created REAL);
CREATE TABLE reviews(id INTEGER PRIMARY KEY, card_id INTEGER, rating INTEGER, at TEXT, ms INTEGER);
INSERT INTO "reviews" VALUES(1,1,3,'2026-11-30',2000);
CREATE TABLE song_meaning(song_id TEXT, base TEXT, data TEXT, created REAL,
                                                    PRIMARY KEY(song_id, base));
CREATE TABLE songs(
    id TEXT PRIMARY KEY, url TEXT, title TEXT, artist TEXT, lang TEXT, duration REAL, thumb TEXT, audio TEXT,
    status TEXT, step TEXT, error TEXT, lyrics_source TEXT, lyrics_page TEXT, created REAL, opened REAL, kind TEXT DEFAULT 'song', video TEXT, source_id TEXT, clip_start REAL, clip_end REAL, source_title TEXT, tr_choice TEXT, position REAL, view TEXT, tags TEXT, sync REAL, kara_key INTEGER, best_score REAL, auto_kara INTEGER, genre TEXT, sung_count INTEGER, sung_at REAL, title_latin TEXT, artist_latin TEXT, title_native TEXT, artist_native TEXT, genre_tagged INTEGER, outro REAL, sections TEXT, bpm REAL, beat0 REAL, song_key TEXT, meter TEXT, grid_div TEXT, swing REAL, tempos TEXT, tidy TEXT, tr_shown TEXT, hint TEXT, video_map TEXT);
INSERT INTO "songs" VALUES('s1',NULL,'Song one','A','ja',NULL,'s1.jpg','s1.m4a','ready',NULL,NULL,NULL,NULL,1.0,NULL,'song',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
INSERT INTO "songs" VALUES('s2',NULL,'Song two','B','ko',NULL,'/Users/v/Library/Application Support/Lyricards/data/covers/s2.jpg','C:\Users\v\AppData\Local\Programs\Kashimochi\data\audio\s2.m4a','ready',NULL,NULL,NULL,NULL,2.0,NULL,'song','C:\Users\v\AppData\Local\Programs\Kashimochi\data\videos\s2.mp4',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
INSERT INTO "songs" VALUES('s3',NULL,'Own file','C','en',NULL,NULL,'D:\Music\mine.mp3','ready',NULL,NULL,NULL,NULL,3.0,NULL,'song',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
CREATE TABLE sources(id TEXT PRIMARY KEY, kind TEXT, ref TEXT, title TEXT, duration REAL,
                preview TEXT, playable INTEGER, subs TEXT, audio TEXT, extra TEXT, status TEXT, step TEXT, error TEXT,
                created REAL);
CREATE TABLE transcripts(song_id TEXT PRIMARY KEY, words TEXT, model TEXT, created REAL);
CREATE TABLE translations(song_id TEXT PRIMARY KEY, cues TEXT, label TEXT);
CREATE TABLE vocab(lang TEXT, lemma TEXT, status TEXT, updated REAL, PRIMARY KEY(lang, lemma));
INSERT INTO "vocab" VALUES('ja','君','known',1.0);
CREATE TABLE word_times(song_id TEXT, idx INTEGER, text TEXT, words TEXT, PRIMARY KEY(song_id, idx));
CREATE INDEX notes_word ON notes(lang, lemma);
CREATE INDEX cards_due ON cards(due);
CREATE INDEX notes_deck ON notes(deck_id);
CREATE INDEX cards_note ON cards(note_id);
CREATE INDEX reviews_card ON reviews(card_id);
COMMIT;
