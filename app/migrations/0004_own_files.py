"""Format 4: songs from your own files (F01–F03). Where the file is (source_path), its size and date when added, whether
it was copied into the library (file_copy), its content key (file_hash), whether it is gone (missing), the album from
its tags, the folder import it came with (batch, for Stop) and plain lyrics found beside it (lyrics_given, lined up
with the transcription once it is made). 1.10 ignores these columns."""

COLUMNS = (("source_path", "TEXT"), ("file_size", "INTEGER"), ("file_mtime", "REAL"), ("file_copy", "INTEGER"),
           ("file_hash", "TEXT"), ("missing", "INTEGER DEFAULT 0"), ("album", "TEXT"), ("batch", "TEXT"),
           ("lyrics_given", "TEXT"))


def up(db, ctx):
    have = {r[1] for r in db.execute("PRAGMA table_info(songs)")}
    for name, decl in COLUMNS:
        if name not in have:
            db.execute(f"ALTER TABLE songs ADD COLUMN {name} {decl}")
