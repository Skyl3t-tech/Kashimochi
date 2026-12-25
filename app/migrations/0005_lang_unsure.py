"""Format 5: lang_unsure, set when the parts of a song didn't agree on its language (F13); the window then asks."""


def up(db, ctx):
    if "lang_unsure" not in {r[1] for r in db.execute("PRAGMA table_info(songs)")}:
        db.execute("ALTER TABLE songs ADD COLUMN lang_unsure INTEGER DEFAULT 0")
