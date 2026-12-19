"""Format 6: readings, the furigana you corrected on a song (F20): {line text: {word index: kana}}, kept over the ones
the app works out, also after the song is analysed again."""


def up(db, ctx):
    if "readings" not in {r[1] for r in db.execute("PRAGMA table_info(songs)")}:
        db.execute("ALTER TABLE songs ADD COLUMN readings TEXT")
