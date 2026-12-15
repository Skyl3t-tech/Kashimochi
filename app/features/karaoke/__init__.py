"""Karaoke: the song without the singer, keys, sync, and saving the instrumental or a karaoke video."""
FEATURE = dict(
    name="karaoke",
    routes=["set_sync", "make_karaoke", "set_key", "export_instrumental", "export_karaoke_pack", "export_karaoke_video",
            "stop_karaoke_video", "song_sung", "stop_karaoke", "iphone_space"],
    phone=["set_sync", "make_karaoke", "set_key", "export_instrumental", "export_karaoke_pack",
           "export_karaoke_video", "stop_karaoke_video", "song_sung", "stop_karaoke", "iphone_space"],
    data=["karaoke/", "vocals/"],
    emits=["kara", "key", "kvid", "timing"],
    tier="core",
)
