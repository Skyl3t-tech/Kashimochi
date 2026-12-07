"""Extra dictionaries in Yomitan format (a zip of term_bank_*.json files), such as the
Wiktionary-based ones from kaikki-to-yomitan. They are turned into the same SQLite layout as the
built-in dictionaries and looked up first."""
import json
import re
import sqlite3
import urllib.request
import zipfile
from pathlib import Path

from infra import fs

WIKTIONARY = "https://pub-c3d38cca4dc2403b88934c56748f5144.r2.dev/releases/latest/kty-{code}-en.zip"
SKIP_DATA = re.compile(r"example|extra|backlink|preamble|attribution|forms|info|etymology|tag|summary", re.I)


def _text(node, out):
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, list):
        for n in node:
            _text(n, out)
    elif isinstance(node, dict):
        data = node.get("data") or {}
        if any(SKIP_DATA.search(str(v)) for v in data.values()) or node.get("tag") in ("summary", "rt", "rp", "img", "details"):
            return
        if node.get("tag") in ("br",):
            out.append(" ")
        _text(node.get("content"), out)
        if node.get("tag") in ("li", "div", "p", "td"):
            out.append(" ")


def _items(node, out):
    """Glosses: the text of each list item that isn't an example or a note."""
    if isinstance(node, list):
        for n in node:
            _items(n, out)
    elif isinstance(node, dict):
        data = node.get("data") or {}
        if any(SKIP_DATA.search(str(v)) for v in data.values()) or node.get("tag") in ("details", "summary"):
            return
        if node.get("tag") == "li":
            parts = []
            for kid in (node.get("content") if isinstance(node.get("content"), list) else [node.get("content")]):
                if isinstance(kid, dict) and kid.get("tag") in ("ul", "ol"):
                    _items(kid, out)  # sub-senses
                else:
                    _text(kid, parts)
            t = re.sub(r"\s+", " ", "".join(parts)).strip()
            if t:
                out.append(t)
            return
        _items(node.get("content"), out)


def glosses(glossary):
    out = []
    for g in glossary or []:
        if isinstance(g, str):
            out.append(g.strip())
        elif isinstance(g, dict) and g.get("type") == "text":
            out.append(g.get("text", "").strip())
        elif isinstance(g, dict) and g.get("type") == "structured-content":
            items = []
            _items(g.get("content"), items)
            if not items:
                parts = []
                _text(g.get("content"), parts)
                t = re.sub(r"\s+", " ", "".join(parts)).strip()
                if t:
                    items.append(t)
            out.extend(items)
        elif isinstance(g, list):  # deinflection entries: [base, [rules]]
            continue
    return [g for g in dict.fromkeys(out) if g]


def build(zip_path, out_db, report=None):
    out_db = Path(out_db)
    tmp = out_db.with_suffix(".building")
    if tmp.exists():
        fs.delete(tmp)
    db = sqlite3.connect(tmp)
    db.executescript("CREATE TABLE entries(id INTEGER PRIMARY KEY, head TEXT, reading TEXT, pos TEXT, glosses TEXT, rank INTEGER);"
                     "CREATE TABLE forms(form TEXT, id INTEGER); CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);")
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        index = json.loads(z.read("index.json")) if "index.json" in z.namelist() else {}
        tags = {}
        for name in z.namelist():
            if re.match(r"tag_bank_\d+\.json$", name):
                for t in json.loads(z.read(name)):
                    tags[t[0]] = t[3] if len(t) > 3 else t[0]
        banks = sorted(nm for nm in z.namelist() if re.match(r"term_bank_\d+\.json$", nm))
        for bi, name in enumerate(banks):
            rows, forms = [], []
            for e in json.loads(z.read(name)):
                if len(e) < 6:
                    continue
                term, reading, def_tags, _rules, score, glossary = e[:6]
                gl = glosses(glossary)
                if not gl:
                    continue
                n += 1
                pos = ", ".join(dict.fromkeys(tags.get(t, t) for t in (def_tags or "").split() if t))[:60]
                rows.append((n, term, reading if reading != term else "", pos, json.dumps(gl[:8], ensure_ascii=False),
                             -int(score or 0)))
                forms.append((term, n))
                if reading and reading != term:
                    forms.append((reading, n))
            db.executemany("INSERT INTO entries VALUES(?,?,?,?,?,?)", rows)
            db.executemany("INSERT INTO forms VALUES(?,?)", forms)
            if report:
                report((bi + 1) / len(banks), f"Building the dictionary... {n:,} entries")
    db.execute("CREATE INDEX forms_form ON forms(form)")
    db.executemany("INSERT INTO meta VALUES(?,?)", [("source", index.get("title", Path(zip_path).stem) + " " + str(index.get("revision", ""))),
                                                    ("license", index.get("attribution", "") or index.get("url", ""))])
    db.commit()
    db.close()
    if n == 0:
        fs.delete(tmp)
        raise ValueError("No dictionary entries were found in this file.")
    tmp.replace(out_db)
    return n


def download(url, dest, report=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Kashimochi"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            done += len(b)
            if report:
                report(done / total if total else 0, f"Downloading the dictionary... {done / 1e6:.0f} MB")
    return dest
