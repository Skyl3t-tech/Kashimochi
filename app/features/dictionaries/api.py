"""Extra dictionaries: downloading, importing (Yomitan) and removing them, each listed in the folder's manifest.json
and NOTICES.md (F36, manifest.py). The window's API methods (/api/<name>), mixed into server.Api."""
import tempfile
import threading
import time
from pathlib import Path

import lang as languages
from core.fmt import eta_words
from infra import fs
from infra.errors import UserError
from paths import DICTS, EXTRA_DICTS, MEANINGS_DIR

from . import manifest


class DictionariesApi:
    _dict_lock = threading.Lock()

    def _dict_run(self, what, work):
        """One dictionary at a time: another one asked for meanwhile waits its turn (V, 23 Dec: it was refused).
        what: the language, or "ja-kanji"; the same one twice counts once."""
        with self._dict_lock:
            q = self.__dict__.setdefault("_dict_q", [])
            if any(w == what for w, _ in q):
                return True
            q.append((what, work))
            first = len(q) == 1
            self._dict_busy = True
        if not first:
            self.events.emit("dict", lang=what, progress=0, step="Waiting: it downloads after the dictionary before it.")
            return True

        def run():
            while True:
                what, work = q[0]
                try:
                    work()
                except Exception as e:
                    self.events.emit("dict", lang=what, error=True, step=f"Couldn't set up the dictionary: {e}")
                with self._dict_lock:
                    q.pop(0)
                    if not q:
                        self._dict_busy = False
                        return
        threading.Thread(target=run, daemon=True, name="dictionaries").start()
        return True

    def dict_queue(self):
        """The dictionaries being set up, in order: the first one now, the others waiting."""
        with self._dict_lock:
            return [w for w, _ in self.__dict__.get("_dict_q", [])]

    def dict_download(self, lang):
        """Downloads the Wiktionary dictionary for a language (kaikki-to-yomitan) and builds it."""
        import yomitan
        if lang not in languages.LANGUAGES:
            raise UserError("Pick a language from the list.")

        def work():
            zpath = Path(tempfile.gettempdir()) / f"kashimochi-{lang}-dict.zip"
            try:
                rep = lambda f, t: self.events.emit("dict", lang=lang, progress=f, step=t)  # noqa: E731
                t0 = time.time()
                def dl(f, t):
                    spent = time.time() - t0
                    left = spent * (1 - f) / f if f > 0.03 and spent > 2 else -1
                    rep(f * 0.6, t + (f" — about {eta_words(left)} left" if left >= 0 else ""))
                yomitan.download(yomitan.WIKTIONARY.format(code=lang), zpath, dl)
                EXTRA_DICTS.mkdir(parents=True, exist_ok=True)
                n = yomitan.build(zpath, EXTRA_DICTS / f"{lang}-extra.db", lambda f, t: rep(0.6 + f * 0.4, t))
                manifest.record(EXTRA_DICTS, f"{lang}-extra.db", lang=lang, url=yomitan.WIKTIONARY.format(code=lang),
                                title=f"Wiktionary ({lang})", **manifest.WIKTIONARY)
                self.events.emit("dict", lang=lang, done=True, step=f"Wiktionary dictionary ready: {n:,} entries.")
            except Exception as e:
                self.events.emit("dict", lang=lang, error=True, step=f"Couldn't set up the dictionary: {e}")
            finally:
                fs.delete(zpath)
        return self._dict_run(lang, work)

    def dict_import(self, token, lang):
        import yomitan
        if lang not in languages.LANGUAGES:
            raise UserError("Pick a language from the list.")
        up = self.uploads.get(token)
        if not up:
            raise UserError("The file is gone. Pick it again.")
        EXTRA_DICTS.mkdir(parents=True, exist_ok=True)
        try:
            n = yomitan.build(up["path"], EXTRA_DICTS / f"{lang}-extra.db")
            manifest.record(EXTRA_DICTS, f"{lang}-extra.db", lang=lang, source=f"Your file: {up.get('name') or 'a Yomitan .zip'}")
        except (ValueError, KeyError) as e:
            raise UserError(f"Couldn't read this dictionary: {e}")
        except Exception as e:
            raise UserError(f"Couldn't read this dictionary (is it a Yomitan .zip?): {e}")
        return {"entries": n}

    def dict_remove(self, lang):
        if lang not in languages.LANGUAGES:
            raise UserError("Pick a language from the list.")
        p = EXTRA_DICTS / f"{lang}-extra.db"
        L = languages.get(lang, DICTS)
        ex = getattr(L._local, "extra", None)
        if ex is not None:
            ex.close()
            L._local.extra = None
            L._local.extra_stamp = None
        fs.delete(p)
        manifest.forget(EXTRA_DICTS, p.name)
        return True

    def dict_check(self, full=True):
        """Each added dictionary against its folder's manifest (F36): {"files": [{"file", "lang", "kind", "title",
        "state": ok | changed | missing | unlisted}], "notices": the NOTICES.md to show}. Unlisted ones (from 1.10)
        are taken into the manifest."""
        files = manifest.check(EXTRA_DICTS, full=bool(full)) + manifest.check(MEANINGS_DIR, full=bool(full))
        notices = EXTRA_DICTS / manifest.NOTICES
        if not notices.exists() and (MEANINGS_DIR / manifest.NOTICES).exists():
            notices = MEANINGS_DIR / manifest.NOTICES
        return {"files": files, "notices": str(notices) if notices.exists() else ""}

    # ------------------------------------------------------------------ pitch accent and kanji details (report C item 2)
    def kanji_download(self):
        """Downloads Kanjium's pitch accent and kanji files (checked), builds data/dicts/ja-kanjium.db and lists it in
        the folder's manifest and NOTICES.md. Progress and the end come as "dict" events with lang "ja-kanji"."""
        from lang import kanjium

        def work():
            rep = lambda **x: self.events.emit("dict", lang="ja-kanji", **x)  # noqa: E731
            try:
                rep(progress=0, step="Downloading pitch accent and kanji details…")
                counts = kanjium.install(EXTRA_DICTS, Path(tempfile.gettempdir()) / "km-kanjium",
                                         lambda f: rep(progress=f, step=f"Downloading pitch accent and kanji details… {int(f * 100)}%"))
                kanjium.get(EXTRA_DICTS).close()
                manifest.record(EXTRA_DICTS, kanjium.DB_NAME, **kanjium.manifest_entry())
                rep(done=True, step=f"Pitch accent and kanji details ready: {counts['words']:,} words, {counts['kanji']:,} kanji.")
            except Exception as e:
                rep(error=True, step=f"Couldn't set up pitch accent and kanji details: {e}")
        return self._dict_run("ja-kanji", work)

    def kanji_remove(self):
        from lang import kanjium
        kanjium.get(EXTRA_DICTS).close()
        fs.delete(EXTRA_DICTS / kanjium.DB_NAME)
        manifest.forget(EXTRA_DICTS, kanjium.DB_NAME)
        return True
