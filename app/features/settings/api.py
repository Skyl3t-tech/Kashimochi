"""Settings, and what the window needs to start (boot). The window's API methods (/api/<name>), mixed into server.Api."""
import json
import sys

import lang as languages
import scoring
import srs
from lyric_fonts import LYRIC_FONTS
from paths import DATA, DICTS
from infra import log, warm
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


def speech_models():
    """The speech models Settings offers: the computer's list, or on a phone the ones its build lists (sherpa-onnx
    int8 exports, with their download sizes from the build's manifest)."""
    from plat import P
    ids = P.ml.whisper_models()
    if not ids:
        return [{"id": k, "size": v} for k, v in __import__("transcribe").SIZES.items()]
    try:
        from plat.android_ml import SHERPA_NAMES, manifest
        man = manifest()
    except Exception:
        SHERPA_NAMES, man = {}, {}

    def size(k):
        b = (man.get(SHERPA_NAMES.get(k, k)) or {}).get("size") or 0
        return f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB" if b else ""
    return [{"id": k, "size": size(k)} for k in ids]



DICT_INFO = DATA / "dict-info.json"  # what boot says about each dictionary, kept while its files don't change


def dict_infos():
    """Each language's dictionary: installed, source, licence and how many entries. Counting the entries of the big
    dictionaries took most of boot's 0.9 s at every start (review, 20 Dec), so the answer is kept in DICT_INFO and
    counted again only when a dictionary file changes (size or time)."""
    from infra import fs

    def sig(p):
        try:
            st = p.stat()
            return [st.st_size, st.st_mtime_ns]
        except (OSError, TypeError, AttributeError):
            return None
    try:
        kept = json.loads(DICT_INFO.read_text(encoding="utf-8"))
        kept = kept if isinstance(kept, dict) else {}
    except (OSError, ValueError):
        kept = {}
    out, changed = {}, False
    for c in languages.LANGUAGES:
        if not (DICTS / f"{c}.db").exists():
            out[c] = {"installed": False}
            continue
        L = languages.LANGUAGES[c].reader(DICTS, languages.EXTRA_DIR)
        now = [sig(L.dict_path), sig(L.extra_path)]
        k = kept.get(c) or {}
        if k.get("sig") == now and isinstance(k.get("info"), dict):
            out[c] = k["info"]
            continue
        out[c] = L.dict_info()
        kept[c] = {"sig": now, "info": out[c]}
        changed = True
    if changed:
        try:
            fs.atomic_write(DICT_INFO, json.dumps(kept))
        except OSError:
            pass
    return out

class SettingsApi:
    def _warm(self):
        """Once the window has started: the dictionaries and tokenizers of the library's languages, the most used first."""
        if self.__dict__.setdefault("_warmed", False) or __import__("plat").P.procs.in_process:  # (a phone has no slow disk)
            return
        self._warmed = True
        rows = self.store.q("SELECT lang, COUNT(*) n FROM songs GROUP BY lang ORDER BY n DESC")
        steps = []
        for c in (r["lang"] for r in rows if r["lang"] in languages.LANGUAGES):
            L = languages.LANGUAGES[c].reader(DICTS, languages.EXTRA_DIR)
            steps.append((L.name, lambda L=L: [p for p in (L.dict_path, L.extra_path, *L.tool_files()) if p],
                          lambda c=c: languages.get(c, DICTS)))
        warm.later(steps)

    def boot(self):
        steps = log.Steps()
        dicts = dict_infos()
        steps.mark("dictionaries")
        gpu, models = self.gpu_status(), speech_models()
        steps.mark("models")
        summary = self.summary()
        steps.mark("summary")
        steps.done("boot")
        self._warm()
        return {"settings": for_caller(self.settings.shown()), "languages": languages.choices(), "other_languages": languages.other_choices(), "levels": scoring.LEVELS, "fonts": LYRIC_FONTS,
                "kinds": srs.KINDS, "word_kinds": srs.WORD_KINDS, "version": VERSION, "app": {"name": appname.NAME, "native": appname.NAME_NATIVE, "homepage": appname.HOMEPAGE}, "platform": sys.platform, "android": __import__("plat").NAME == "android", "dev": __import__("features.dev.api", fromlist=["dev_on"]).dev_on(),
                "dicts": dicts,
                "kanjium": {"ready": __import__("lang.kanjium", fromlist=["get"]).get().ready(),
                            "size": __import__("lang.kanjium", fromlist=["TOTAL"]).TOTAL},
                "reading_names": {c: L.reading_name for c, L in languages.LANGUAGES.items()},
                "gpu": gpu, "models": models, "summary": summary}

    def settings_update(self, values):
        if not isinstance(values, dict):
            raise UserError("Nothing to change.")
        if caller()[0] != "window":  # a phone changes only its own kind of settings (F44)
            values = {k: v for k, v in values.items() if k in self.settings.DEFAULTS and k not in PHONE_NO_WRITE}
        if isinstance(values.get("kara_queue"), list):  # a song out of the queue loses its party guest's name (V, 25 Dec)
            by = self.settings.get("kara_queue_by") or {}
            values = {**values, "kara_queue_by": {k: v for k, v in by.items() if k in values["kara_queue"]}}
        self.settings.update(values)
        out = for_caller(self.settings.shown())
        if {"base_lang", "learn_langs", "ui_lang"} & set(values):
            self.meanings_get()  # the meaning dictionaries for the language learnt from, in the background
        if "parallel" in values:
            self.jobs.poke()  # more (or fewer) transcriptions at once: the waiting songs are told their place
        return out
