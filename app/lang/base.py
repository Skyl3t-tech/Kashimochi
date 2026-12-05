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
from pathlib import Path

LATIN = re.compile(r"[A-Za-z]")
# words that are never worth a card, in any language
NOISE = re.compile(r"^(?:[\W\d_]+|[A-Za-z' -]+)$")


class Language:
    code = ""
    name = ""
    native = ""
    script = re.compile(".")  # characters that belong to the language
    reading_name = "Reading"
    romanization_name = "Romanization"

    def __init__(self, dict_dir, extra_dir=None):
        self.dict_path = Path(dict_dir) / f"{self.code}.db"
        self.extra_path = Path(extra_dir) / f"{self.code}-extra.db" if extra_dir else None
        self._local = threading.local()

    # --- to implement ---
    def analyze(self, text):
        """One line of lyrics -> segments (see the module docstring)."""
        raise NotImplementedError

    def word_forms(self, text):
        """lemma -> (the word as written in the line, part of speech). Languages without inflection: the lemma itself."""
        out = {}
        for sg in self.analyze(text):
            for w in sg.get("w") or []:
                out.setdefault(w["k"], (w["k"] if w["k"] in sg["t"] else sg["t"], w.get("p", ""), "", ""))
        return out

    def romanize(self, text):
        return ""

    def word_reading(self, lemma, entry=None, hint=None):
        return entry["reading"] if entry else (hint or "")

    def freq_key(self, lemma):
        return lemma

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
        db = self.db()
        if db is None:
            return 0.0
        try:
            row = db.execute("SELECT zipf FROM freq WHERE word = ?", (self.freq_key(lemma),)).fetchone()
        except sqlite3.OperationalError:
            return 0.0
        return row[0] if row else 0.0

    def in_script(self, text):
        return bool(self.script.search(text or ""))

    def share_in_script(self, text):
        chars = [c for c in text if not c.isspace() and c.isalpha()]
        return sum(1 for c in chars if self.script.match(c)) / len(chars) if chars else 0.0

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
