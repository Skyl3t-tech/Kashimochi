"""Adds a word-frequency table (from the wordfreq project) to each dictionary, keyed the way the
app looks words up: Japanese by dictionary form, Korean by stem, Chinese by simplified word, English by
the lowercase word.

usage: python build_freq.py DICT_DIR
"""
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import wordfreq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from lang.base import zipf_from_freq  # noqa: E402


def write(db_path, freqs):
    db = sqlite3.connect(db_path)
    db.execute("DROP TABLE IF EXISTS freq")
    db.execute("CREATE TABLE freq(word TEXT PRIMARY KEY, zipf REAL)")
    db.executemany("INSERT INTO freq VALUES(?,?)", [(w, zipf_from_freq(f)) for w, f in freqs.items() if f > 0])
    db.execute("INSERT OR REPLACE INTO meta VALUES('freq', 'wordfreq 3 (Robyn Speer), CC BY-SA 4.0')")
    db.commit()
    db.execute("VACUUM")
    db.close()
    return len(freqs)


def ja():
    import fugashi
    tagger = fugashi.Tagger()
    out = defaultdict(float)
    for word, f in wordfreq.get_frequency_dict("ja").items():
        ws = list(tagger(word))
        if len(ws) == 1:
            ft = ws[0].feature
            base = ft.orthBase if ft.orthBase and ft.orthBase != "*" else word
            out[base] += f
            if base != word:
                out[word] += 0  # keep the surface too, at its own value below
        out[word] = max(out[word], f)
    return out


def main(d):
    d = Path(d)
    print("ko", write(d / "ko.db", wordfreq.get_frequency_dict("ko")))
    print("zh", write(d / "zh.db", wordfreq.get_frequency_dict("zh")))
    print("ja", write(d / "ja.db", ja()))
    if (d / "en.db").exists():
        print("en", write(d / "en.db", wordfreq.get_frequency_dict("en")))


if __name__ == "__main__" and sys.argv[1] == "--en":
    print("en", write(Path(sys.argv[2]) / "en.db", wordfreq.get_frequency_dict("en")))
elif __name__ == "__main__":
    main(sys.argv[1])
