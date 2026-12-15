"""The library: songs and videos, tags, playlists, opening, editing, deleting and resetting a song."""
FEATURE = dict(
    name="library",
    routes=["songs", "add_song", "check_links", "add_batch", "set_tags", "tags", "rename_tag", "delete_song", "reset_song", "song",
            "song_summary", "progress", "set_view", "save_position", "set_language", "update_song", "romanize_names", "find_genre",
            "find_missing_genres", "playlists", "playlist_save", "playlist_add", "playlist_delete", "song_meta", "missing_songs", "missing_fix"],
    phone=["songs", "add_song", "check_links", "add_batch", "set_tags", "tags", "rename_tag", "delete_song",
           "reset_song", "song", "set_view", "save_position", "set_language", "update_song", "romanize_names",
           "find_genre", "find_missing_genres", "playlists", "playlist_save", "playlist_add", "playlist_delete", "missing_songs", "missing_fix"],
    data=["library.db: songs, tags, playlists", "audio/", "covers/"],
    emits=["songs", "song", "links"],
    tier="core",
)
