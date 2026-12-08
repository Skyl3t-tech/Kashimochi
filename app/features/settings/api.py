"""Settings, and what the window needs to start (boot). The window's API methods (/api/<name>), mixed into server.Api."""
import sys

import lang as languages
import scoring
import srs
from lyric_fonts import LYRIC_FONTS
from paths import DICTS
from version import VERSION


class SettingsApi:
    def boot(self):
        return {"settings": self.settings.data, "languages": languages.choices(), "other_languages": languages.other_choices(), "levels": scoring.LEVELS, "fonts": LYRIC_FONTS,
                "kinds": srs.KINDS, "word_kinds": srs.WORD_KINDS, "version": VERSION, "platform": sys.platform, "dev": __import__("features.dev.api", fromlist=["dev_on"]).dev_on(),
                "dicts": {c: languages.get(c, DICTS).dict_info() if (DICTS / f"{c}.db").exists() else {"installed": False}
                          for c in languages.LANGUAGES},
                "reading_names": {c: L.reading_name for c, L in languages.LANGUAGES.items()},
                "gpu": self.gpu_status(), "models": [{"id": k, "size": v} for k, v in
                                                     __import__("transcribe").SIZES.items()],
                "summary": self.summary()}

    def settings_update(self, values):
        out = self.settings.update(values)
        if {"base_lang", "learn_langs", "ui_lang"} & set(values):
            self.meanings_get()  # the meaning dictionaries for the language learnt from, in the background
        if "parallel" in values:
            with self.tcond:
                self._announce_queue()
                self.tcond.notify_all()
        return out
