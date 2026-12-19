"""Editing a song: its details, lyrics one line a row, furigana, and the sections found from its lyrics (B5)."""
FEATURE = dict(
    name="songinfo",
    routes=[],
    phone=[],
    data=["library.db: songs, lines"],
    emits=["songs", "song"],
    tier="core",
)
