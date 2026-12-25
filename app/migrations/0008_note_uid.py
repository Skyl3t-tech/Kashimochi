"""Format 8: each word (note) has a permanent id, notes.uid, that Anki knows it by (its id field and the
note's guid in exports). Before, that was the note's number in this library, so two libraries (the computer and the
Android app, or a library started again) sending to one Anki could update or link the wrong words (review, 22 Dec).

Words already there keep their number as their id, so the notes already in Anki stay matched with their reviews.
New words get 16 random hex characters (a trigger fills it in, whichever code adds the note)."""


def up(db, ctx):
    if "uid" not in {r[1] for r in db.execute("PRAGMA table_info(notes)")}:
        db.execute("ALTER TABLE notes ADD COLUMN uid TEXT")
    db.execute("UPDATE notes SET uid = CAST(id AS TEXT) WHERE uid IS NULL OR uid = ''")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS notes_uid ON notes(uid)")
    db.execute("CREATE TRIGGER IF NOT EXISTS notes_uid_new AFTER INSERT ON notes WHEN NEW.uid IS NULL OR NEW.uid = '' "
               "BEGIN UPDATE notes SET uid = lower(hex(randomblob(8))) WHERE id = NEW.id; END")
