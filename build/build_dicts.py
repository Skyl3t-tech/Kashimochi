"""Builds the offline dictionaries the app ships with, one SQLite file per language.

usage: python build_dicts.py OUT_DIR JMDICT_JSON CEDICT_GZ KENGDIC_TSV
"""
import gzip
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from lang.pinyin import numbered_to_marks  # noqa: E402

SCHEMA = """
CREATE TABLE entries(id INTEGER PRIMARY KEY, head TEXT, reading TEXT, pos TEXT, glosses TEXT, rank INTEGER);
CREATE TABLE forms(form TEXT, id INTEGER);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
"""


def new_db(path):
    path = Path(path)
    if path.exists():
        path.unlink()
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def finish(db, source, license_):
    db.execute("CREATE INDEX forms_form ON forms(form)")
    db.executemany("INSERT INTO meta VALUES(?,?)", [("source", source), ("license", license_)])
    db.commit()
    db.execute("VACUUM")
    db.close()


def build_ja(out, src):
    d = json.load(open(src, encoding="utf-8"))
    tags = d["tags"]
    db = new_db(Path(out) / "ja.db")
    rows, forms = [], []
    for w in d["words"]:
        eid = int(w["id"])
        kanji = [k["text"] for k in w["kanji"]]
        kana = [k["text"] for k in w["kana"]]
        common = any(k.get("common") for k in w["kanji"] + w["kana"])
        glosses, pos = [], []
        for s in w["sense"][:6]:
            g = "; ".join(x["text"] for x in s["gloss"] if x["lang"] == "eng")
            if g:
                glosses.append(g)
            for p in s["partOfSpeech"]:
                name = tags.get(p, p).split(" (")[0]
                if name not in pos:
                    pos.append(name)
        if not glosses:
            continue
        head = kanji[0] if kanji else kana[0]
        rows.append((eid, head, kana[0] if kana else "", ", ".join(pos[:2]), json.dumps(glosses, ensure_ascii=False),
                     0 if common else 1))
        for f in dict.fromkeys(kanji + kana):
            forms.append((f, eid))
    db.executemany("INSERT INTO entries VALUES(?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO forms VALUES(?,?)", forms)
    finish(db, f"JMdict (EDRDG), jmdict-simplified {d['version']}, {d['dictDate']}", "CC BY-SA 4.0")
    return len(rows)


CEDICT_LINE = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/\s*$")


def build_zh(out, src):
    db = new_db(Path(out) / "zh.db")
    rows, forms, n, date = [], [], 0, ""
    with gzip.open(src, "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                if "date=" in line:
                    date = line.split("date=")[1].strip()
                continue
            m = CEDICT_LINE.match(line)
            if not m:
                continue
            trad, simp, pin, defs = m.groups()
            glosses = [g for g in defs.split("/") if g and not g.startswith("CL:")]
            if not glosses:
                continue
            n += 1
            # surnames and variant-only entries go last
            rank = 2 if all(g.startswith(("surname", "variant of", "old variant", "see ")) for g in glosses) else 0
            rows.append((n, simp, numbered_to_marks(pin), "", json.dumps(glosses, ensure_ascii=False), rank))
            for form in dict.fromkeys((simp, trad)):
                forms.append((form, n))
    db.executemany("INSERT INTO entries VALUES(?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO forms VALUES(?,?)", forms)
    finish(db, f"CC-CEDICT (MDBG) {date}".strip(), "CC BY-SA 4.0")
    return n


def build_ko(out, src):
    db = new_db(Path(out) / "ko.db")
    groups = {}
    with open(src, encoding="utf-8") as f:
        next(f)
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            surface, hanja, gloss = parts[1].strip(), parts[2].strip(), re.sub(r"\s+", " ", parts[3]).strip()
            if not surface or not gloss or len(surface) > 20:
                continue
            g = groups.setdefault(surface, {"hanja": hanja, "glosses": []})
            if gloss.lower() not in (x.lower() for x in g["glosses"]):
                g["glosses"].append(gloss)
            if hanja and not g["hanja"]:
                g["hanja"] = hanja
    rows, forms = [], []
    for n, (surface, g) in enumerate(groups.items(), 1):
        rank = 0 if " " not in surface else 1
        rows.append((n, surface, g["hanja"], "", json.dumps(g["glosses"][:8], ensure_ascii=False), rank))
        forms.append((surface, n))
        if surface.endswith("다") and " " not in surface:
            pass
    db.executemany("INSERT INTO entries VALUES(?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO forms VALUES(?,?)", forms)
    finish(db, "Kengdic (Joe Speigle, garfieldnate/kengdic)", "MPL 2.0 / LGPL 2.0+")
    return len(rows)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    print("ja", build_ja(out, sys.argv[2]))
    print("zh", build_zh(out, sys.argv[3]))
    print("ko", build_ko(out, sys.argv[4]))
