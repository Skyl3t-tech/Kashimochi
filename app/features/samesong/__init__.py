"""The same song twice (F06): asked when a new song sounds or is named like another; the whole library checked."""
FEATURE = dict(
    name="samesong",
    routes=["same_pending", "same_answer", "versions_of", "dupes_scan", "dupes_stop"],
    phone=[],  # asked in the computer's window
    data=["library.db: lookalikes (questions not answered yet), song_pairs, song_prints, songs.same_as"],
    emits=["same_ask", "dupes", "songs", "song"],
    tier="core",
)
