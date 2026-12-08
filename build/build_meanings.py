"""Dictionaries with meanings in other languages than English, one per pair: <learnt language>-<language learnt from>.db
(ja-fr, ko-es, en-ja, zh-ko…), each with one table: meanings(head, reading, glosses, rank). The app looks a word's
dictionary entries up as usual, then takes their meanings from here when the pair has them (by headword and reading),
and translates the English meanings otherwise.

Sources (all CC BY-SA):
  - JMdict (EDRDG), the French and Spanish meanings, through jmdict-simplified's "all languages" file: ja-fr, ja-es
  - Wiktionary in French, Spanish, Japanese, Korean and Chinese, extracted by kaikki.org (wiktextract): the
    Japanese, Korean, Chinese and English words each of these editions describes, with meanings in its language.
    Chinese meanings are put into Simplified and Traditional characters with OpenCC.
  - The English Wiktionary's translation tables (kaikki.org's raw wiktextract data, streamed, not kept): each
    table lists one English meaning's words in many languages, so a Japanese, Korean or Chinese word and the
    French, Spanish… words in the same table mean the same thing. This fills the words the editions above don't
    describe (Spanish especially: its edition has few Korean and no Chinese words). Ranked after the editions.

usage: python build_meanings.py OUT_DIR [--work DIR]     (downloads what it needs; run by .github/workflows/meanings.yml)
"""
import argparse
import html
import json
import os
import re
import sqlite3
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

LEARN = ("ja", "ko", "zh", "en")
BASES = ("fr", "es", "ja", "ko", "zh-Hans", "zh-Hant")
SAME = {"ja": "ja", "ko": "ko", "zh-Hans": "zh", "zh-Hant": "zh"}
# what each Wiktionary edition calls the languages its pages describe
EDITIONS = {
    "fr": {"ja": ["Japonais"], "ko": ["Coréen"], "zh": ["Chinois", "Mandarin"], "en": ["Anglais"]},
    "es": {"ja": ["Japonés"], "ko": ["Coreano"], "zh": ["Chino", "Mandarín", "Chino mandarín"], "en": ["Inglés"]},
    "ja": {"ko": ["朝鮮語", "韓国語"], "zh": ["中国語"], "en": ["英語"]},
    "ko": {"ja": ["일본어"], "zh": ["중국어"], "en": ["영어"]},
    "zh": {"ja": ["日語", "日语"], "ko": ["朝鮮語", "朝鲜语", "韓語", "韩语"], "en": ["英語", "英语"]},
}
UA = {"User-Agent": "Kashimochi-build (github.com/Skyl3t-tech/Kashimochi)"}


def fetch(url, dest=None, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            if os.environ.get("GITHUB_TOKEN") and "api.github.com" in url:
                req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
            with urllib.request.urlopen(req, timeout=120) as r:
                if dest is None:
                    return r.read()
                with open(dest, "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                return dest
        except Exception as e:
            print(f"  {url}: {e} (try {i + 1})", flush=True)
            time.sleep(5 * (i + 1))
    return None


# ---------------------------------------------------------------- JMdict, French and Spanish meanings
def jmdict_all(work):
    rel = json.loads(fetch("https://api.github.com/repos/scriptin/jmdict-simplified/releases/latest") or b"{}")
    asset = next((a for a in rel.get("assets", []) if re.match(r"jmdict-all-.*\.json\.(zip|tgz)$", a["name"])), None)
    if not asset:
        print("jmdict-all: not found in the latest jmdict-simplified release")
        return None
    path = work / asset["name"]
    if not path.exists():
        print("downloading", asset["name"], flush=True)
        fetch(asset["browser_download_url"], path)
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            return json.loads(z.read(next(n for n in z.namelist() if n.endswith(".json"))))
    with tarfile.open(path) as t:
        m = next(m for m in t.getmembers() if m.name.endswith(".json"))
        return json.load(t.extractfile(m))


def from_jmdict(d, lang3):
    """(head, reading, glosses, rank) for each entry with meanings in that language; the same head and reading as the
    app's Japanese dictionary (first kanji form, first kana)."""
    out = []
    for w in d["words"]:
        kanji = [k["text"] for k in w["kanji"]]
        kana = [k["text"] for k in w["kana"]]
        glosses = []
        for s in w["sense"]:
            g = "; ".join(x["text"] for x in s["gloss"] if x["lang"] == lang3)
            if g and g not in glosses:
                glosses.append(g)
        if glosses and (kanji or kana):
            out.append((kanji[0] if kanji else kana[0], kana[0] if kana else "", glosses[:6], 0))
    return out


# ---------------------------------------------------------------- Wiktionary (kaikki.org)
def kaikki_jsonl(ed, names, work):
    """The JSONL of one language's words in one Wiktionary edition, found from the edition's index page."""
    root = f"https://kaikki.org/{ed}wiktionary/"
    index = (fetch(root + "index.html") or b"").decode("utf-8", "replace")
    page = None
    for name in names:
        for href, text in re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', index):
            if html.unescape(text).strip().split(" (")[0] == name:
                page = urllib.request.urljoin(root, href)
                break
        if page:
            break
    if not page:
        print(f"  {ed}: no page for {names}")
        return None
    body = (fetch(page) or b"").decode("utf-8", "replace")
    link = next((urllib.request.urljoin(page, h) for h in re.findall(r'href="([^"]+\.jsonl(?:\.gz)?)"', body)), None)
    if not link:
        print(f"  {ed}: no JSONL link on {page}")
        return None
    dest = work / f"{ed}-{re.sub(r'[^A-Za-z0-9]+', '_', names[0])}-{Path(link).name}"
    if not dest.exists():
        print("  downloading", link, flush=True)
        if not fetch(link, dest):
            return None
    return dest


KANA = re.compile(r"^[ぁ-ゟ゠-ヿー]+$")


def from_wiktionary(path, learn, conv=None):
    import gzip
    opener = gzip.open if str(path).endswith(".gz") else open
    out, rank = [], {}
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            word = (e.get("word") or "").strip()
            if not word or " " in word and learn != "en":
                continue
            glosses = []
            for s in e.get("senses") or []:
                tags = set(s.get("tags") or [])
                if tags & {"form-of", "alt-of", "abbreviation", "obsolete", "archaic"} or not s.get("glosses"):
                    continue
                g = s["glosses"][-1].strip()
                if g.endswith(".") and not g.endswith(".."):
                    g = g[:-1]
                if conv:
                    g = conv(g)
                if g and g not in glosses and len(g) < 200:
                    glosses.append(g)
            if not glosses:
                continue
            reading = ""
            if learn == "ja":
                for fm in e.get("forms") or []:
                    t = fm.get("form", "")
                    if KANA.match(t):
                        reading = t
                        break
                if not reading and KANA.match(word):
                    reading = word
            r = rank.get(word, 0)
            rank[word] = r + 1
            out.append((word, reading, glosses[:6], 1 + r))
    return out


# ---------------------------------------------------------------- the English Wiktionary's translation tables
RAW = "https://kaikki.org/dictionary/raw-wiktextract-data.jsonl.gz"
TR_CODE = {"ja": ("ja",), "ko": ("ko",), "zh": ("cmn", "zh")}   # the languages learnt, as the tables name them
TR_BASE = {"fr": ("fr",), "es": ("es",), "ja": ("ja",), "ko": ("ko",), "zh-Hans": ("cmn", "zh"), "zh-Hant": ("cmn", "zh")}


def table_groups(lines):
    """For each English word's translation tables: {code: [words]} per meaning."""
    for line in lines:
        if b'"translations"' not in line or (b'"lang_code": "en"' not in line and b'"lang_code":"en"' not in line):
            continue  # only English entries with translations (most of the 25 GB is skipped without parsing)
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("lang_code") != "en":
            continue
        trs = list(e.get("translations") or [])
        for sense in e.get("senses") or []:
            trs += sense.get("translations") or []
        groups = {}
        for t in trs:
            w, code = (t.get("word") or "").strip(), t.get("code") or t.get("lang_code") or ""
            if w and code:
                g = groups.setdefault(t.get("sense") or "", {}).setdefault(code, [])
                if w not in g:
                    g.append(w)
        yield from groups.values()


def from_tables(groups, t2s, s2t):
    """{pair: {head: [glosses]}}: each learnt-language word of a table gets the base language's words of that table."""
    out = {}
    for g in groups:
        for learn, codes in TR_CODE.items():
            heads = [w for c in codes for w in g.get(c, []) if " " not in w and len(w) <= 12]
            if learn == "zh":
                heads = [t2s(w) for w in heads]
            if not heads:
                continue
            for base, bcodes in TR_BASE.items():
                if SAME.get(base) == learn:
                    continue
                words = [w for c in bcodes for w in g.get(c, [])]
                if base == "zh-Hans":
                    words = [t2s(w) for w in words]
                elif base == "zh-Hant":
                    words = [s2t(w) for w in words]
                words = list(dict.fromkeys(w for w in words if len(w) < 60))[:4]
                if not words:
                    continue
                gloss = "; ".join(words)
                for h in dict.fromkeys(heads):
                    got = out.setdefault(f"{learn}-{base}", {}).setdefault(h, [])
                    if gloss not in got and len(got) < 6:
                        got.append(gloss)
    return out


def raw_lines(url):
    """The raw data's lines, streamed and unzipped on the way (nothing kept on disk)."""
    import gzip
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r, gzip.GzipFile(fileobj=r) as z:
        yield from z


def write(out_dir, pair, rows, sources):
    path = Path(out_dir) / f"{pair}.db"
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript("CREATE TABLE meanings(head TEXT, reading TEXT, glosses TEXT, rank INTEGER);"
                     "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);")
    db.executemany("INSERT INTO meanings VALUES(?,?,?,?)",
                   [(h, r, json.dumps(g, ensure_ascii=False), k) for h, r, g, k in rows])
    db.execute("CREATE INDEX meanings_head ON meanings(head)")
    heads = db.execute("SELECT COUNT(DISTINCT head) FROM meanings").fetchone()[0]
    db.executemany("INSERT INTO meta VALUES(?,?)", [("source", "; ".join(sources)), ("license", "CC BY-SA"),
                                                    ("words", str(heads)), ("built", time.strftime("%Y-%m-%d"))])
    db.commit()
    db.execute("VACUUM")
    db.close()
    with zipfile.ZipFile(Path(out_dir) / f"{pair}.db.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(path, path.name)
    path.unlink()
    print(f"{pair}: {heads} words", flush=True)
    return heads


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--work", default="meanings-work")
    a = ap.parse_args()
    out, work = Path(a.out), Path(a.work)
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    import opencc
    t2s, s2t = opencc.OpenCC("t2s"), opencc.OpenCC("s2twp")
    rows = {f"{l}-{b}": [] for l in LEARN for b in BASES if SAME.get(b) != l}
    sources = {k: [] for k in rows}

    d = jmdict_all(work)
    if d:
        for lang3, b in (("fre", "fr"), ("spa", "es")):
            got = from_jmdict(d, lang3)
            rows[f"ja-{b}"] += got
            sources[f"ja-{b}"].append(f"JMdict (EDRDG) {d.get('dictDate', '')}".strip())
            print(f"JMdict {lang3}: {len(got)}", flush=True)
        del d

    for ed, langs in EDITIONS.items():
        targets = ["zh-Hans", "zh-Hant"] if ed == "zh" else [ed]
        for learn, names in langs.items():
            path = kaikki_jsonl(ed, names, work)
            if not path:
                continue
            for b in targets:
                conv = (t2s.convert if b == "zh-Hans" else s2t.convert) if ed == "zh" else None
                got = from_wiktionary(path, learn, conv)
                if learn == "zh":  # the app's Chinese dictionary is headed in Simplified characters
                    got = [(t2s.convert(h), r, g, k) for h, r, g, k in got]
                rows[f"{learn}-{b}"] += got
                sources[f"{learn}-{b}"].append(f"{ed}.wiktionary.org via kaikki.org")
                print(f"{ed} wiktionary {learn} → {b}: {len(got)}", flush=True)

    try:
        n = 0
        for pair, heads in from_tables(table_groups(raw_lines(RAW)), t2s.convert, s2t.convert).items():
            if pair in rows:
                rows[pair] += [(h, "", g, 100) for h, g in heads.items()]
                sources[pair].append("en.wiktionary.org translation tables via kaikki.org")
                n += len(heads)
        print(f"translation tables: {n} words", flush=True)
    except Exception as e:  # the rest is still worth publishing
        print("translation tables failed:", e, flush=True)

    made = {}
    for pair, r in rows.items():
        if r:
            made[pair] = write(out, pair, r, sources[pair])
    (out / "meanings.json").write_text(json.dumps(made, indent=1))
    print(json.dumps(made, indent=1))
    if not made:
        sys.exit("nothing built")


if __name__ == "__main__":
    main()
