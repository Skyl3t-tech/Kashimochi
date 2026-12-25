"""Format 7: the same song twice (F06). songs.same_as: the older song this one is the same as (you said so; the
library shows them as one); song_prints: each song's sound fingerprint, made once; song_pairs: your answers, so a
pair isn't asked again; lookalikes: questions not answered yet (asked again after a restart)."""


def up(db, ctx):
    if "same_as" not in {r[1] for r in db.execute("PRAGMA table_info(songs)")}:
        db.execute("ALTER TABLE songs ADD COLUMN same_as TEXT")
    db.execute("CREATE TABLE IF NOT EXISTS song_prints(song_id TEXT PRIMARY KEY, print BLOB, made REAL)")
    db.execute("CREATE TABLE IF NOT EXISTS song_pairs(a TEXT, b TEXT, same INTEGER, at REAL, PRIMARY KEY(a, b))")
    db.execute("CREATE TABLE IF NOT EXISTS lookalikes(song_id TEXT PRIMARY KEY, others TEXT, at REAL)")
