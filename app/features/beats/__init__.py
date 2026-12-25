"""Where a song's beats and bars fall (Beat This!, report C item 5), worked out once and kept beside its karaoke files."""
FEATURE = dict(
    name="beats",
    routes=["song_beats", "song_parts"],
    phone=["song_beats", "song_parts"],
    data=["karaoke/<id>.beats.json", "karaoke/<id>.parts.json", "models/beats/"],
    tier="core",
)
