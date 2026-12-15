"""Studying a song's words: picking them, looking them up, known words, meanings in the language learnt from, and Review the song."""
FEATURE = dict(
    name="study",
    routes=["pick_words", "song_review", "song_meaning", "meanings_status", "meanings_get", "word",
            "set_word_status", "known_words"],
    phone=["song_review", "song_meaning", "meanings_status", "word", "set_word_status", "known_words"],
    data=["library.db: vocab, song_meaning", "meanings/"],
    emits=["meaning", "meanings", "vocab"],
    tier="core",
)
