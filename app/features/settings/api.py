"""Settings, and what the window needs to start (boot). The window's API methods (/api/<name>), mixed into server.Api."""
import sys

import lang as languages
import scoring
import srs
from lyric_fonts import LYRIC_FONTS
from paths import DICTS
from infra.errors import UserError
from infra.routes import caller
from version import VERSION
import appname

from . import FEATURE

SECRET = frozenset(FEATURE["secret"])
PHONE_NO_WRITE = frozenset(FEATURE["phone_no_write"])


def for_caller(data):
    """The settings as the caller may see them: a phone gets every secret empty (F44); the window gets the keys masked
    (they're in the computer's credential store, F33)."""
    if caller()[0] == "window":
        return data
    return {k: ("" if isinstance(v, str) else type(v)()) if k in SECRET else v for k, v in data.items()}


class SettingsApi:
    def boot(self):
        return {"settings": for_caller(self.settings.shown()), "languages": languages.choices(), "other_languages": languages.other_choices(), "levels": scoring.LEVELS, "fonts": LYRIC_FONTS,
                "kinds": srs.KINDS, "word_kinds": srs.WORD_KINDS, "version": VERSION, "app": {"name": appname.NAME, "native": appname.NAME_NATIVE, "homepage": appname.HOMEPAGE}, "platform": sys.platform, "android": __import__("plat").NAME == "android", "dev": __import__("features.dev.api", fromlist=["dev_on"]).dev_on(),
                "dicts": {c: languages.get(c, DICTS).dict_info() if (DICTS / f"{c}.db").exists() else {"installed": False}
                          for c in languages.LANGUAGES},
                "kanjium": {"ready": __import__("lang.kanjium", fromlist=["get"]).get().ready(),
                            "size": __import__("lang.kanjium", fromlist=["TOTAL"]).TOTAL},
                "reading_names": {c: L.reading_name for c, L in languages.LANGUAGES.items()},
                "gpu": self.gpu_status(), "models": [{"id": k, "size": v} for k, v in
                                                     __import__("transcribe").SIZES.items()],
                "summary": self.summary()}

    def settings_update(self, values):
        if not isinstance(values, dict):
            raise UserError("Nothing to change.")
        if caller()[0] != "window":  # a phone changes only its own kind of settings (F44)
            values = {k: v for k, v in values.items() if k in self.settings.DEFAULTS and k not in PHONE_NO_WRITE}
        self.settings.update(values)
        out = for_caller(self.settings.shown())
        if {"base_lang", "learn_langs", "ui_lang"} & set(values):
            self.meanings_get()  # the meaning dictionaries for the language learnt from, in the background
        if "parallel" in values:
            self.jobs.poke()  # more (or fewer) transcriptions at once: the waiting songs are told their place
        return out
