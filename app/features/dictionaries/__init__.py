"""Extra dictionaries: downloading, importing (Yomitan) and removing them."""
FEATURE = dict(
    name="dictionaries",
    routes=["dict_download", "dict_import", "dict_remove", "dict_check"],
    phone=["dict_download", "dict_import", "dict_remove", "dict_check"],
    data=["dicts/"],
    emits=["dict"],
    tier="core",
)
