"""Japanese pitch accent and kanji details (report C item 2), from Kanjium (Uros O., CC BY-SA 4.0), whose kanji data
comes from KANJIDIC and KRADFILE (EDRDG, CC BY-SA 4.0).

Three of Kanjium's plain-text files are downloaded once, when the person asks (about 4.9 MB, F45: https only, size and
SHA-256 checked, .part names until complete), and turned into one SQLite file beside the other extra dictionaries,
data/dicts/ja-kanjium.db, listed in that folder's manifest.json and NOTICES.md (F36) with its source and licence. The
SQLite file is an adaptation of those files and is shared under the same licence, CC BY-SA 4.0. Nothing is shipped in
the installer and nothing is sent anywhere.

- accents.txt: word, reading (hiragana; empty for kana words), the mora after which the pitch drops (0 = it never
  drops: heiban), several separated by commas, some with a part of speech in brackets.
- kanjidict.txt (KANJIDIC through Kanjium): readings, meanings, strokes, grade, JLPT level, frequency.
- elements.txt (KRADFILE through Kanjium): the parts each kanji is made of.

Written for 2.0 (report C item 2); no engine code.
"""
import re
import sqlite3
import threading
from pathlib import Path

DB_NAME = "ja-kanjium.db"
BASE = "https://raw.githubusercontent.com/mifunetoshiro/kanjium/master/data/source_files/"
# (address, SHA-256, size) as read on 2026-12-19; the repository hasn't changed since 2022. A changed file is refused.
SOURCES = {
    "accents.txt": (BASE + "raw/accents.txt", "8bd0dd127dab32ceec94cb03ab1ba6b68858ea73421dfa1731af2f373deb4f20", 3226405),
    "kanjidict.txt": (BASE + "kanjidict.txt", "78afcdee20b3291268ef1a85595b2e33c415547beb98b02413097ac759886419", 1266390),
    "elements.txt": (BASE + "elements.txt", "bc8efa460a03a3d022771c71dd70a09b6b9e29cb034f8c3047ff3a1e5a6995e9", 441269),
}
TOTAL = sum(s[2] for s in SOURCES.values())
SOURCE = "Kanjium (Uros O.), with KANJIDIC and KRADFILE (EDRDG)"
LICENCE = "CC BY-SA 4.0"
ATTRIBUTION = ("The pitch accent notation and other additions or modifications to EDICT, KANJIDIC or KRADFILE were "
               "provided by Uros O. through his free database (Kanjium, https://github.com/mifunetoshiro/kanjium). "
               "KANJIDIC and KRADFILE are the property of the Electronic Dictionary Research and Development Group "
               "(https://www.edrdg.org/edrdg/licence.html), used under CC BY-SA 4.0. This file is adapted from those "
               "files and is shared under CC BY-SA 4.0.")

SMALL = set("ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ")
KANJI = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002ffff々]")


def hira(s):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in str(s or ""))


def morae(kana):
    """かっこう -> ["か", "っ", "こ", "う"]; small ゃゅょ join the kana before them."""
    out = []
    for c in str(kana or ""):
        if c in SMALL and out:
            out[-1] += c
        else:
            out.append(c)
    return out


def shape(kana, drop):
    """The pitch of each mora for a drop after mora `drop` (0: heiban, never drops), and of a particle after the word:
    -> {"morae": [{"m", "high"}], "drop": drop, "particle_high": bool, "kind": "heiban"|"atamadaka"|"nakadaka"|"odaka"}."""
    ms = morae(kana)
    n = len(ms)
    drop = int(drop)
    highs = [(i > 0 if drop == 0 else (i == 0 if drop == 1 else 0 < i < drop)) for i in range(n)]
    if n == 1 and drop == 0:
        highs = [False]
    kind = "heiban" if drop == 0 else "atamadaka" if drop == 1 else "odaka" if drop >= n else "nakadaka"
    return {"morae": [{"m": m, "high": h} for m, h in zip(ms, highs)], "drop": drop, "particle_high": drop == 0, "kind": kind}


def _accents(field):
    """"(副)0,(名)3" -> [(0, "副"), (3, "名")]"""
    out = []
    for tok in str(field or "").split(","):
        m = re.match(r"^\s*(?:\(([^)]*)\))?\s*(\d+)\s*$", tok)
        if m:
            out.append((int(m.group(2)), m.group(1) or ""))
    return out


def _list(field):
    """"ニチ(呉)、ジツ(漢)" -> ["ニチ", "ジツ"] (Kanjium's go-on/kan-on marks left out)"""
    return list(dict.fromkeys(x for x in (re.sub(r"\([^)]*\)", "", t).strip() for t in re.split(r"[、,]", field or "")) if x))


def _rows(path):
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if line:
                yield line.split("\t")


def build(files, dest):
    """files: {"accents.txt": path, "kanjidict.txt": path, "elements.txt": path} -> {"words", "kanji"}; writes dest."""
    dest = Path(dest)
    db = sqlite3.connect(dest)
    try:
        db.executescript("""
            CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE accents(word TEXT, reading TEXT, drop_at INTEGER, pos TEXT);
            CREATE TABLE kanji(c TEXT PRIMARY KEY, meanings TEXT, onyomi TEXT, kunyomi TEXT, nanori TEXT, strokes INTEGER,
                               grade TEXT, jlpt TEXT, freq INTEGER, radical TEXT, parts TEXT);
        """)
        words = 0
        for r in _rows(files["accents.txt"]):
            if len(r) < 3:
                continue
            word, reading = r[0], hira(r[1] or r[0])
            for drop, pos in _accents(r[2]):
                db.execute("INSERT INTO accents VALUES (?, ?, ?, ?)", (word, reading, drop, pos))
            words += 1
        parts = {}
        for r in _rows(files["elements.txt"]):
            if len(r) >= 7:
                parts[r[0]] = r[6]
        n = 0
        for r in _rows(files["kanjidict.txt"]):
            if len(r) < 18 or len(r[0]) != 1:
                continue
            num = lambda x: int(x) if str(x).strip().isdigit() else None  # noqa: E731
            db.execute("INSERT OR REPLACE INTO kanji VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (r[0], r[16], r[8], r[9], r[10], num(r[11]), r[12], r[13], num(r[15]), r[1], parts.get(r[0], "")))
            n += 1
        db.execute("CREATE INDEX accents_word ON accents(word)")
        db.execute("CREATE INDEX accents_reading ON accents(reading)")
        db.executemany("INSERT INTO meta VALUES (?, ?)", [("source", SOURCE), ("license", LICENCE),
                                                          ("attribution", ATTRIBUTION), ("words", str(words)),
                                                          ("kanji", str(n))])
        db.commit()
    finally:
        db.close()
    return {"words": words, "kanji": n}


def install(folder, tmp_dir, progress=None, download=None):
    """Downloads the three files (checked) into tmp_dir, builds folder/ja-kanjium.db under its temporary name, then
    names it. -> {"words", "kanji"}. download(url, dest, sha256, size, progress) defaults to infra.net.download."""
    from infra import fs
    if download is None:
        from infra import net
        download = lambda url, dest, sha256, size, progress: net.download(url, dest, sha256=sha256, size=size,  # noqa: E731
                                                                         progress=progress)
    tmp_dir = Path(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    got, done = {}, 0
    try:
        for name, (url, sha, size) in SOURCES.items():
            dest = tmp_dir / name
            step = (lambda d: lambda g, t: progress and progress((d + g) / TOTAL))(done)
            download(url, dest, sha, size, step)
            got[name] = dest
            done += size
        with fs.writing(Path(folder) / DB_NAME) as out:
            counts = build(got, out)
    finally:
        for p in got.values():
            fs.delete(p, queue=False)
    return counts


def manifest_entry():
    return {"lang": "ja", "kind": "kanji", "title": "Kanjium: pitch accent and kanji details", "source": SOURCE,
            "url": "https://github.com/mifunetoshiro/kanjium", "licence": LICENCE, "attribution": ATTRIBUTION}


_ONE = {}


def get(folder=None):
    """The Kanjium of the extra dictionaries folder (one per folder)."""
    if folder is None:
        from paths import EXTRA_DICTS as folder
    key = str(folder)
    if key not in _ONE:
        _ONE[key] = Kanjium(Path(folder) / DB_NAME)
    return _ONE[key]


class Kanjium:
    """Reads ja-kanjium.db through one connection shared by the threads (so remove() can close it before deleting the
    file, which Windows needs). Missing file: every answer is empty."""
    def __init__(self, path):
        self.path = Path(path)
        self._conn = None
        self._lock = threading.Lock()

    def ready(self):
        return self.path.is_file()

    def _q(self, sql, args):
        with self._lock:
            if self._conn is None:
                self._conn = sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
            return self._conn.execute(sql, args).fetchall()

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def pitch(self, word, reading=None):
        """[{"reading", "accents": [shape()...]}] for word (its reading first when given); [] when not known."""
        if not self.ready() or not word:
            return []
        want = hira(reading) if reading else None
        rows = self._q("SELECT reading, drop_at, pos FROM accents WHERE word = ? ORDER BY rowid", (word,))
        if not rows and not KANJI.search(word):  # a kana word written another way (カタカナ)
            rows = self._q("SELECT reading, drop_at, pos FROM accents WHERE reading = ? AND word = reading ORDER BY rowid",
                           (hira(word),))
        by = {}
        for r, d, pos in rows:
            by.setdefault(r, []).append({**shape(r, d), "pos": pos})
        out = [{"reading": r, "accents": a} for r, a in by.items()]
        if want:
            mine = [x for x in out if x["reading"] == want]
            out = mine if mine else []
        return out[:3]

    def kanji(self, text):
        """The kanji in text, each once: [{"c", "meanings", "on", "kun", "strokes", "grade", "jlpt", "freq", "parts",
        "radical"}]."""
        if not self.ready():
            return []
        out = []
        for c in dict.fromkeys(KANJI.findall(str(text or ""))):
            found = self._q("SELECT meanings, onyomi, kunyomi, strokes, grade, jlpt, freq, radical, parts FROM kanji "
                            "WHERE c = ?", (c,))
            if found:
                r = found[0]
                out.append({"c": c, "meanings": [m for m in (r[0] or "").split(";") if m][:6],
                            "on": _list(r[1]), "kun": _list(r[2]),
                            "strokes": r[3], "grade": r[4] or "", "jlpt": r[5] or "", "freq": r[6], "radical": r[7] or "",
                            "parts": [p for p in (r[8] or "").split(",") if p]})
        return out[:8]
