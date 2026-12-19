"""Where a song's beats and bars fall (Beat This!, report C item 5), worked out once and kept beside its karaoke files."""
FEATURE = dict(
    name="beats",
    routes=["song_beats"],
    phone=["song_beats"],
    data=["karaoke/<id>.beats.json", "models/beats/"],
    tier="core",
)
