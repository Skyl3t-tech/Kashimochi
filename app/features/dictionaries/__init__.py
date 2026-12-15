"""Extra dictionaries: downloading, importing (Yomitan) and removing them."""
FEATURE = dict(
    name="dictionaries",
    routes=["dict_download", "dict_import", "dict_remove"],
    phone=["dict_download", "dict_import", "dict_remove"],
    data=["dicts/"],
    emits=["dict"],
    tier="core",
)
