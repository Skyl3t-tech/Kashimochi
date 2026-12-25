"""Processing songs: the job queue and workers (download, subtitles, transcription, timing, precise alignment), retrying, re-analysing and cancelling."""
FEATURE = dict(
    name="processing",
    routes=["retry_song", "retranscribe", "reanalyze_song", "reanalyze", "retime_check", "analyze_song", "analyze",
            "cancel"],
    phone=["retry_song", "retranscribe", "reanalyze_song", "reanalyze", "retime_check", "cancel"],
    data=["audio/", "partial/", "models/aligner/"],
    emits=["align", "lighter_model", "reanalyze", "song", "songs", "timing"],
    tier="core",
)
