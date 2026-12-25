"""Lyrics: finding them (LRCLIB, sites, a page), using and editing them, their timing by hand, subtitles out, and lyrics read from a video."""
FEATURE = dict(
    name="lyrics",
    routes=["set_line_times", "set_word_times", "lrclib", "search_lrclib", "page_lyrics", "lyric_sites",
            "save_lyric_sites", "site_template", "site_lyrics", "use_lyrics", "edit_line", "export_srt",
            "video_text_status", "read_video_text", "lyrics_text"],
    phone=["search_lrclib", "page_lyrics", "lyric_sites", "save_lyric_sites", "site_template", "site_lyrics",
           "use_lyrics", "edit_line", "export_srt", "video_text_status", "read_video_text", "lyrics_text"],
    data=["library.db: lines", "lyric sites in settings"],
    emits=["ocr", "song", "songs", "timing"],
    tier="core",
)
