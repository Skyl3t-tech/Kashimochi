"""Extra dictionaries: downloading, importing (Yomitan) and removing them."""
FEATURE = dict(
    name="dictionaries",
    routes=["dict_download", "dict_import", "dict_remove", "dict_check", "dict_queue", "kanji_download", "kanji_remove"],
    phone=["dict_download", "dict_import", "dict_remove", "dict_check", "dict_queue", "kanji_download", "kanji_remove"],
    data=["dicts/"],
    emits=["dict"],
    tier="core",
)
