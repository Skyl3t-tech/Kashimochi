"""Videos and study clips: a song's video, opening a video source, cutting clips from it, and frames for lines."""
FEATURE = dict(
    name="video",
    routes=["add_video", "stop_video", "source_open", "source", "source_proxy", "source_cancel", "make_clips",
            "recent_sources", "pick_file", "line_frame"],
    data=["videos/", "clips/", "library.db: sources"],
    emits=["song", "songs", "source", "vdl"],
    tier="core",
)
