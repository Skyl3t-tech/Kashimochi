"""Builds the offline dictionaries the app ships with, one SQLite file per language.

usage: python build_dicts.py OUT_DIR JMDICT_JSON CEDICT_GZ KENGDIC_TSV
       python build_dicts.py --en OUT_DIR OEWN_XML_GZ    (English only, from Open English WordNet)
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


# English words WordNet leaves out (it has only nouns, verbs, adjectives and adverbs): the small words of every line
FUNCTION_WORDS = {
    "pronoun": {"i": "first person singular: the one speaking", "me": "object form of I", "my": "belonging to me",
                "mine": "the one(s) belonging to me", "myself": "me (reflexive or for emphasis)",
                "you": "the person or people spoken to", "your": "belonging to you", "yours": "the one(s) belonging to you",
                "yourself": "you (reflexive or for emphasis)", "he": "that man or boy", "him": "object form of he",
                "his": "belonging to him", "himself": "him (reflexive or for emphasis)", "she": "that woman or girl",
                "her": "object form of she; belonging to her", "hers": "the one(s) belonging to her",
                "herself": "her (reflexive or for emphasis)", "it": "that thing", "its": "belonging to it",
                "itself": "it (reflexive or for emphasis)", "we": "the speaker and others", "us": "object form of we",
                "our": "belonging to us", "ours": "the one(s) belonging to us", "ourselves": "us (reflexive or for emphasis)",
                "they": "those people or things", "them": "object form of they", "their": "belonging to them",
                "theirs": "the one(s) belonging to them", "themselves": "them (reflexive or for emphasis)",
                "this": "the thing here or now", "that": "the thing there or then; which", "these": "plural of this",
                "those": "plural of that", "who": "which person", "whom": "object form of who", "whose": "belonging to which person",
                "what": "which thing", "which": "what one (of a set)", "someone": "some person", "somebody": "some person",
                "something": "some thing", "anyone": "any person", "anything": "any thing", "everyone": "every person",
                "everybody": "every person", "everything": "all things", "nobody": "no person", "nothing": "not anything",
                "no one": "no person"},
    "preposition": {"in": "inside; during", "on": "touching the top of; at (a time)", "at": "in a place or time",
                    "to": "toward; until", "from": "starting at", "with": "together with; using", "without": "not having",
                    "of": "belonging to; made of", "for": "meant for; because of", "by": "next to; done by",
                    "about": "concerning; around", "into": "to the inside of", "onto": "to a position on",
                    "over": "above; across", "under": "below", "through": "from one side to the other of",
                    "across": "from one side to the other", "between": "in the space separating two", "among": "in the middle of (many)",
                    "against": "touching; opposed to", "before": "earlier than; in front of", "after": "later than; following",
                    "until": "up to (a time)", "till": "until", "since": "from (a time) until now", "around": "on every side of",
                    "behind": "at the back of", "beside": "next to", "beyond": "farther than", "near": "close to",
                    "inside": "within", "outside": "not inside", "toward": "in the direction of", "towards": "in the direction of",
                    "upon": "on", "within": "inside", "like": "similar to", "except": "but not"},
    "conjunction": {"and": "joins words or clauses", "or": "joins alternatives", "but": "however; except",
                    "so": "therefore", "because": "for the reason that", "if": "on the condition that", "when": "at the time that",
                    "while": "during the time that", "though": "despite the fact that", "although": "despite the fact that",
                    "unless": "except if", "than": "used in comparisons", "whether": "if (one or the other)",
                    "as": "in the way that; while; because", "once": "as soon as", "nor": "and not"},
    "determiner": {"the": "the particular one", "a": "one; any", "an": "one; any (before a vowel sound)",
                   "every": "each one of all", "each": "every one, taken separately", "some": "a certain amount of",
                   "any": "one or some, no matter which", "no": "not any", "all": "the whole of; every one",
                   "both": "the two", "either": "one or the other", "neither": "not one nor the other", "another": "one more; a different one"},
    "auxiliary": {"be": "exist; used to form tenses and the passive", "have": "own; used to form perfect tenses",
                  "do": "perform; used in questions and negatives", "will": "used for the future", "would": "past of will; used for wishes and conditions",
                  "shall": "used for the future (formal)", "should": "ought to", "can": "be able to", "could": "past of can; might be able to",
                  "may": "be allowed to; might", "might": "possibly will", "must": "have to", "ought": "should"},
    "adverb": {"not": "used to make a negative", "n't": "not", "too": "also; more than enough", "very": "to a great degree",
               "just": "only; exactly; a moment ago", "now": "at this time", "then": "at that time; next", "here": "in this place",
               "there": "in that place", "never": "not ever", "always": "at all times", "ever": "at any time", "again": "once more",
               "still": "even now", "yet": "until now", "already": "before now", "also": "too; as well", "only": "nothing more than",
               "even": "used for emphasis", "how": "in what way", "why": "for what reason", "where": "in what place",
               "away": "to another place", "back": "to where it was", "up": "toward a higher place", "down": "toward a lower place",
               "out": "away from the inside", "off": "away; not on", "tonight": "on this night", "today": "on this day",
               "tomorrow": "on the day after today", "yesterday": "on the day before today", "forever": "for all time"},
    "interjection": {"oh": "expresses surprise or emotion", "yeah": "yes", "yes": "used to agree", "hey": "used to call attention",
                     "baby": "darling (to a loved one)", "ooh": "expresses pleasure or surprise", "whoa": "expresses surprise", "la": "a sung syllable",
                     "na": "a sung syllable", "uh": "a hesitation", "woah": "expresses surprise", "okay": "all right", "ok": "all right"},
}
# common sung contractions: what they stand for (for the card's "how it's written" line)
CONTRACTIONS = {"gonna": "going to", "wanna": "want to", "gotta": "got to", "gimme": "give me", "lemme": "let me",
                "kinda": "kind of", "sorta": "sort of", "outta": "out of", "lotta": "lot of", "dunno": "do not know",
                "ain't": "am not / is not", "y'all": "you all", "'cause": "because", "cause": "because", "cuz": "because",
                "'til": "until", "til": "until", "tryna": "trying to", "gotcha": "got you", "ya": "you"}
WN_POS = {"n": "noun", "v": "verb", "a": "adjective", "s": "adjective", "r": "adverb"}


def build_en(out, src):
    """Open English WordNet (CC BY 4.0): each word with its senses' definitions, its irregular forms, plus the small
    words WordNet leaves out."""
    import xml.etree.ElementTree as ET
    defs, entries = {}, []
    with gzip.open(src) as f:
        for _, el in ET.iterparse(f, events=("end",)):
            if el.tag == "Synset":
                d = el.find("Definition")
                if d is not None and d.text:
                    defs[el.get("id")] = d.text.strip()
                el.clear()
            elif el.tag == "LexicalEntry":
                lem = el.find("Lemma")
                entries.append((lem.get("writtenForm"), WN_POS.get(lem.get("partOfSpeech"), ""),
                                [s.get("synset") for s in el.findall("Sense")], [x.get("writtenForm") for x in el.findall("Form")]))
                el.clear()
    db = new_db(Path(out) / "en.db")
    by_word = {}
    for head, pos, synsets, forms in entries:
        k = (head, pos)
        e = by_word.setdefault(k, {"synsets": [], "forms": set()})
        e["synsets"] += synsets
        e["forms"].update(forms)
    rows, forms, n = [], [], 0
    sense_count = {}
    for (head, pos), e in by_word.items():
        sense_count[head.lower()] = sense_count.get(head.lower(), 0) + len(e["synsets"])
    for (head, pos), e in sorted(by_word.items(), key=lambda kv: (kv[0][0].lower(), -len(kv[1]["synsets"]))):
        glosses = list(dict.fromkeys(defs[s] for s in e["synsets"] if s in defs))[:6]
        if not glosses:
            continue
        n += 1
        rank = 0 if len(e["synsets"]) * 2 >= sense_count[head.lower()] else 1  # a word's main part of speech first
        rows.append((n, head, "", pos, json.dumps(glosses, ensure_ascii=False), rank))
        for f in {head.lower()} | {x.lower() for x in e["forms"]}:
            forms.append((f, n))
    for pos, words in FUNCTION_WORDS.items():
        for w, g in words.items():
            n += 1
            rows.append((n, w, "", pos, json.dumps([g]), -1))
            forms.append((w, n))
    db.executemany("INSERT INTO entries VALUES(?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO forms VALUES(?,?)", forms)
    finish(db, "Open English WordNet 2024 (english-wordnet contributors)", "CC BY 4.0")
    return n


if __name__ == "__main__" and sys.argv[1] == "--en":
    Path(sys.argv[2]).mkdir(parents=True, exist_ok=True)
    print("en", build_en(sys.argv[2], sys.argv[3]))
elif __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    print("ja", build_ja(out, sys.argv[2]))
    print("zh", build_zh(out, sys.argv[3]))
    print("ko", build_ko(out, sys.argv[4]))
