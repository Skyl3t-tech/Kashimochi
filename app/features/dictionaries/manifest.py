"""Each dictionary folder the app writes to (data/dicts for the extra dictionaries, data/meanings for the meaning
dictionaries) holds a manifest.json and a NOTICES.md beside the dictionaries (F36):

- manifest.json lists every dictionary file there: where it came from (a download's address, or "your file"), its
  licence and attribution, its size and SHA-256 when it was installed, and its entry count. Written after each install
  and remove (under a temporary name, then renamed).
- check() compares the files with it: "ok", "changed" (another size or SHA-256: damaged, or replaced outside the app),
  "missing" (listed, not there) or "unlisted" (there, not listed: from before 2.0, or copied in by hand). An unlisted
  dictionary is taken into the manifest with what its own meta table says (adopt), so a library from 1.10 gets one.
- NOTICES.md says, in plain words, each dictionary's source, licence and attribution, as the licences ask (CC BY-SA:
  credit and the licence named next to the data). Rewritten from the manifest each time.

Nothing here deletes a dictionary: a changed one is reported, and the person removes or downloads it again.

Written for 2.0 (F36 "rewrite"); no engine code
"""
import hashlib
import json
import sqlite3
import time
from pathlib import Path

from infra import fs

MANIFEST, NOTICES = "manifest.json", "NOTICES.md"
VERSION = 1
SUFFIX = ".db"
# what is known of the sources the app downloads from itself
WIKTIONARY = {"source": "Wiktionary, extracted by kaikki.org (kaikki-to-yomitan)", "licence": "CC BY-SA 4.0 and GFDL",
              "attribution": "Wiktionary contributors; wiktextract and kaikki.org by Tatu Ylonen; kaikki-to-yomitan by the Yomitan project"}
MEANINGS = {"source": "This project's \"Meaning dictionaries\" release", "licence": "CC BY-SA 4.0",
            "attribution": "JMdict (EDRDG) through jmdict-simplified; the French, Spanish, Japanese, Korean and Chinese "
                           "Wiktionaries (Wiktionary contributors), extracted by kaikki.org; Chinese converted with OpenCC"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read(folder):
    """The manifest of a folder: {"version", "files": {name: entry}}; an empty one when there's none or it can't be read."""
    p = Path(folder) / MANIFEST
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(m, dict) and isinstance(m.get("files"), dict):
            return m
    except (OSError, ValueError):
        pass
    return {"version": VERSION, "files": {}}


def _meta(path):
    """What a dictionary file says about itself (its meta table: source, license, words), or {}."""
    try:
        db = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
        try:
            return {str(k): str(v) for k, v in db.execute("SELECT key, value FROM meta").fetchall()}
        finally:
            db.close()
    except sqlite3.Error:
        return {}


def _entries(path):
    try:
        db = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
        try:
            for table in ("entries", "meanings"):
                try:
                    return int(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                except sqlite3.Error:
                    continue
        finally:
            db.close()
    except sqlite3.Error:
        pass
    return 0


def _save(folder, m):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    m["version"] = VERSION
    fs.atomic_write(folder / MANIFEST, json.dumps(m, ensure_ascii=False, indent=1, sort_keys=True))
    fs.atomic_write(folder / NOTICES, notices(m))


def record(folder, name, lang="", kind="extra", source="", url="", licence="", attribution="", title=""):
    """A dictionary just installed (folder/name): listed with its size, SHA-256 and entries; NOTICES.md written again.
    -> its entry."""
    p = Path(folder) / name
    meta = _meta(p)
    entry = {"lang": lang, "kind": kind, "title": title or meta.get("source", "") or name,
             "source": source or meta.get("source", ""), "url": url, "licence": licence or meta.get("license", "") or "As its maker gives it",
             "attribution": attribution, "size": p.stat().st_size, "sha256": sha256(p), "entries": _entries(p),
             "installed": time.strftime("%Y-%m-%d")}
    m = read(folder)
    m["files"][name] = entry
    _save(folder, m)
    return entry


def forget(folder, name):
    """A dictionary removed: out of the manifest and NOTICES.md."""
    m = read(folder)
    if m["files"].pop(name, None) is not None or (Path(folder) / MANIFEST).exists():
        _save(folder, m)


def check(folder, full=True, adopt=True):
    """Each dictionary file of the folder against the manifest -> [{"file", "lang", "kind", "title", "state"}].
    full: the SHA-256 is worked out again (else size only, for a quick look at start). adopt: unlisted files are taken
    into the manifest (their state stays "unlisted" in this answer)."""
    folder = Path(folder)
    m = read(folder)
    files = m["files"]
    out = []
    for name, e in sorted(files.items()):
        p = folder / name
        if not p.is_file():
            state = "missing"
        elif p.stat().st_size != e.get("size") or (full and sha256(p) != e.get("sha256")):
            state = "changed"
        else:
            state = "ok"
        out.append({"file": name, "lang": e.get("lang", ""), "kind": e.get("kind", ""), "title": e.get("title", ""), "state": state})
    # (a name with a dash: "<lang>-extra.db", "<lang>-<base>.db"; the built-in "<lang>.db" ones ship with the app and
    # are credited in its THIRD_PARTY_NOTICES.md, also where they share the folder, as on Android)
    unlisted = sorted(p for p in folder.glob(f"*-*{SUFFIX}") if p.is_file() and p.name not in files) if folder.is_dir() else []
    for p in unlisted:
        lang = p.stem.split("-")[0]
        out.append({"file": p.name, "lang": lang, "kind": "", "title": p.name, "state": "unlisted"})
        if adopt:
            meta = _meta(p)
            files[p.name] = {"lang": lang, "kind": "meanings" if folder.name == "meanings" else "extra",
                             "title": meta.get("source", "") or p.name, "source": meta.get("source", "") or "Added before this version",
                             "url": "", "licence": meta.get("license", "") or "As its maker gives it", "attribution": "",
                             "size": p.stat().st_size, "sha256": sha256(p), "entries": _entries(p),
                             "installed": time.strftime("%Y-%m-%d", time.localtime(p.stat().st_mtime))}
    if adopt and unlisted:
        _save(folder, m)
    return out


def notices(m):
    """NOTICES.md for a manifest: each dictionary's source, licence and attribution."""
    lines = ["# Dictionaries in this folder", "",
             "かしもち installed these dictionaries. Each one keeps its own licence; this file names them, as the licences ask.",
             "manifest.json beside it lists the same files with their size and SHA-256 when they were installed.", ""]
    if not m["files"]:
        lines.append("No dictionaries here yet.")
    for name, e in sorted(m["files"].items()):
        lines += [f"## {e.get('title') or name}", "", f"- File: {name}" + (f" ({e['lang']})" if e.get("lang") else ""),
                  f"- Source: {e.get('source') or 'unknown'}" + (f" <{e['url']}>" if e.get("url") else ""),
                  f"- Licence: {e.get('licence') or 'unknown'}"]
        if e.get("attribution"):
            lines.append(f"- Attribution: {e['attribution']}")
        lines += [f"- Installed: {e.get('installed', '')}, {int(e.get('entries') or 0):,} entries", ""]
    return "\n".join(lines).rstrip() + "\n"
