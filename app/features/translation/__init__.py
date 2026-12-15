"""Translations and the local AI: which services are set up, translating a song, the shown translations, and installing local AI models."""
FEATURE = dict(
    name="translation",
    routes=["translate_song", "set_shown", "deepl_usage", "ms_test", "llm_status", "llm_install",
            "llm_remove", "llm_pull"],
    phone=["translate_song", "set_shown", "deepl_usage", "ms_test", "llm_status", "llm_install", "llm_remove",
           "llm_pull"],
    data=["library.db: translations, mt (cache)"],
    emits=["llm", "song"],
    tier="core",
)
