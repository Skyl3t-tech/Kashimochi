"""Editing a song: its details, lyrics one line a row, furigana, and the sections found from its lyrics (B5)."""
FEATURE = dict(
    name="songinfo",
    routes=["song_details", "song_show_file", "lyrics_edit", "readings_save", "reading_choices"],
    phone=["song_details", "lyrics_edit", "readings_save", "reading_choices"],
    data=["library.db: songs, lines"],
    emits=["songs", "song"],
    tier="core",
)
