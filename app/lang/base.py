"""What every language module provides. Add a language by writing one module with a
Language subclass and adding it to lang/__init__.py; it needs a tokenizer and a dictionary
file (dicts/<code>.db, same layout as build/build_dicts.py writes).

A line of lyrics becomes a list of segments the window draws:
    {"t": surface text,
     "rb": [[text, ruby], ...] or absent   (ruby shown above the text),
     "w": [{"k": lemma, "p": part of speech, "n": True if a name}] or absent (clickable words)}
"""
import json
import math
import re
import sqlite3
import threading
import time
from pathlib import Path

# words that are never worth a card, in any language
NOISE = re.compile(r"^(?:[\W\d_]+|[A-Za-z' -]+)$")


class Language:
    code = ""
    name = ""
    native = ""
    script = re.compile(".")  # characters that belong to the language
    reading_name = "Reading"

    def __init__(self, dict_dir, extra_dir=None):
        self.dict_path = Path(dict_dir) / f"{self.code}.db"
        self.extra_path = Path(extra_dir) / f"{self.code}-extra.db" if extra_dir else None
        self._local = threading.local()
        self._facts, self._forms, self._best, self._stamp, self._checked = {}, {}, {}, None, -1.0
        self._lock, self._tool, self._tool_lock = threading.RLock(), None, threading.Lock()

    def tool(self, make):
        """The tokenizer, loaded when a text first needs it: from a hard disk that takes seconds, and the library or the
        dictionaries' list don't need it."""
        if self._tool is None:
            with self._tool_lock:
                if self._tool is None:
                    self._tool = (make(),)
        return self._tool[0]

    @classmethod
    def tool_files(cls):
        """The tokenizer's own big files (infra/warm.py reads them ahead)."""
        return []

    # --- to implement ---
    def analyze(self, text):
        """One line of lyrics -> segments (see the module docstring)."""
        raise NotImplementedError

    def word_forms(self, text):
        """lemma -> (the word as written in the line, part of speech, how, parts). Without inflection: the lemma itself."""
        out = {}
        for sg in self.analyze(text):
            for w in sg.get("w") or []:
                out.setdefault(w["k"], (w["k"] if w["k"] in sg["t"] else sg["t"], w.get("p", ""), "", ""))
        return out

    def line_forms(self, text):
        """word_forms, kept in memory: a song's page asks for the same lines each time it's opened."""
        with self._lock:
            self._check_stamp()
            if text not in self._forms:
                if len(self._forms) > 5000:
                    self._forms.clear()
                self._forms[text] = self.word_forms(text)
            return self._forms[text]

    def romanize(self, text):
        return ""

    def word_reading(self, lemma, entry=None, hint=None):
        return entry["reading"] if entry else (hint or "")

    def freq_keys(self, lemma):
        """How the frequency list writes a word: the first of these it knows counts."""
        return (lemma,)

    def spellings(self, lemma):
        """The ways lookup() tries a word."""
        return (lemma,)

    # --- shared ---
    def db(self):
        db = getattr(self._local, "db", None)
        if db is None and self.dict_path.exists():
            db = sqlite3.connect(f"file:{self.dict_path}?mode=ro", uri=True, check_same_thread=False)
            db.row_factory = sqlite3.Row
            self._local.db = db
        return db

    def extra_db(self):
        """A downloaded or imported dictionary (Wiktionary, Yomitan format), looked up first."""
        if not self.extra_path or not self.extra_path.exists():
            return None
        stamp = self.extra_path.stat().st_mtime
        if getattr(self._local, "extra_stamp", None) != stamp:
            db = sqlite3.connect(f"file:{self.extra_path}?mode=ro", uri=True, check_same_thread=False)
            db.row_factory = sqlite3.Row
            self._local.extra, self._local.extra_stamp = db, stamp
        return self._local.extra

    def lookup(self, word, limit=4, reading=None):
        if reading:
            found = self.lookup(word, max(limit, 8))
            found.sort(key=lambda e: 0 if self.same_reading(e.get("reading"), reading) else 1)
            return found[:limit]
        out = []
        for db in (self.extra_db(), self.db()):
            if db is None or len(out) >= limit:
                continue
            rows = db.execute(
                "SELECT e.* FROM forms f JOIN entries e ON e.id = f.id WHERE f.form = ? ORDER BY e.rank, e.id LIMIT ?",
                (word, limit - len(out))).fetchall()
            out += [{"head": r["head"], "reading": r["reading"], "pos": r["pos"], "glosses": json.loads(r["glosses"])}
                    for r in rows]
        return out

    def same_reading(self, a, b):
        return (a or "") == (b or "")

    def zipf(self, lemma):
        """How common a word is: about 7 for the most common words, 1 for very rare ones, 0 if unknown."""
        return self.facts([lemma])[lemma][0]

    def _check_stamp(self):
        """Another dictionary file (downloaded, imported, removed): what was kept in memory is read again."""
        if time.monotonic() - self._checked < 0.5:
            return
        self._checked = time.monotonic()

        def sig(p):
            try:
                st = p.stat()
                return st.st_mtime_ns, st.st_size
            except (OSError, AttributeError):
                return None
        now = (sig(self.dict_path), sig(self.extra_path))
        if now != self._stamp:
            self._facts.clear()
            self._forms.clear()
            self._best.clear()
            self._stamp = now

    def facts(self, lemmas):
        """{lemma: (zipf, whether a dictionary has it)}, kept in memory.
        All the words are asked for at once, each answer in one row: sqlite lets the other threads run at every row, and
        with several of them busy, a song's 200 words asked for one by one took 20 s instead of 0.01 (29 Dec)."""
        with self._lock:
            self._check_stamp()
            new = [w for w in dict.fromkeys(lemmas) if w not in self._facts]
            if new:
                ranks = self._ranks(self.dict_path, {f for w in new for f in self.spellings(w)})
                extra = self._ranks(self.extra_path, {f for w in new for f in self.spellings(w)})
                common = self._ask(self.dict_path, "SELECT group_concat(word || char(31) || zipf, char(30)) FROM freq "
                                                   "WHERE word IN ({})", {k for w in new for k in self.freq_keys(w)})
                for w in new:
                    z = next((float(common[k]) for k in self.freq_keys(w) if float(common.get(k) or 0)), 0.0)
                    self._facts[w] = (z, any(f in ranks or f in extra for f in self.spellings(w)))
            return {w: self._facts[w] for w in lemmas}

    def _ranks(self, path, forms):
        got = self._ask(path, "SELECT group_concat(form || char(31) || best, char(30)) FROM (SELECT f.form form, "
                              "MIN(COALESCE(e.rank, 0)) best FROM forms f JOIN entries e ON e.id = f.id "
                              "WHERE f.form IN ({}) GROUP BY f.form)", forms)
        return {f: int(r) for f, r in got.items()}

    @staticmethod
    def _ask(path, sql, keys):
        """{key: value} of a query that answers with one row, 400 keys at a time."""
        out, keys = {}, sorted(k for k in keys if "\x1e" not in k and "\x1f" not in k)  # (the separators below)
        if not path or not path.exists() or not keys:
            return out
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            for i in range(0, len(keys), 400):
                part = keys[i:i + 400]
                row = db.execute(sql.format(",".join("?" * len(part))), part).fetchone()
                out.update(p.split("\x1f") for p in (row[0] or "").split("\x1e") if p)
        except sqlite3.OperationalError:  # (an older file without a frequency list)
            pass
        finally:
            db.close()
        return out

    def in_script(self, text):
        return bool(self.script.search(text or ""))

    def ready(self, lemmas):
        """Before is_noise on many words: what it needs to know of them, asked for at once."""

    def is_noise(self, lemma):
        return bool(NOISE.match(lemma)) or not self.in_script(lemma)

    def dict_info(self):
        out = {"installed": False}
        db = self.db()
        if db is not None:
            meta = dict(db.execute("SELECT key, value FROM meta").fetchall())
            out = {"installed": True, "source": meta.get("source", ""), "license": meta.get("license", ""),
                   "entries": db.execute("SELECT COUNT(*) FROM entries").fetchone()[0]}
        ex = self.extra_db()
        if ex is not None:
            meta = dict(ex.execute("SELECT key, value FROM meta").fetchall())
            out["extra"] = {"source": meta.get("source", ""), "license": meta.get("license", ""),
                            "entries": ex.execute("SELECT COUNT(*) FROM entries").fetchone()[0]}
        return out


def zipf_from_freq(f):
    return round(math.log10(f * 1e9), 2) if f > 0 else 0.0
