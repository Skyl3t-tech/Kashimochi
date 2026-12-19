"""Song details from MusicBrainz, covers from the Cover Art Archive and genres from Wikidata, when asked (report C item 3)."""
FEATURE = dict(
    name="songmeta",
    routes=["mb_search", "mb_apply"],
    phone=["mb_search", "mb_apply"],  # like update_song: a paired phone edits song details too
    data=["library.db: songs (album, thumb)", "covers/"],
    emits=["songs"],
    tier="core",
)
