"""Anki without AnkiConnect: when Anki is closed, かしもち opens its collection itself with Anki's own engine (the
"anki" package) and answers the same calls AnkiConnect would (the subset features/anki uses), so syncing works the
same either way. Before writing, a copy of the collection is kept (the last two, in data/anki-backup).
Anki's folder: %APPDATA%/Anki2 (Windows), ~/Library/Application Support/Anki2 (Mac), ~/.local/share/Anki2 (Linux),
or ANKI_BASE. The profile: the one picked in Settings › Anki, else the one used last (its collection changed last)."""
import base64
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

from ankifiles import AnkiConnect
from infra import fs
from paths import DATA

BACKUPS = DATA / "anki-backup"


def anki_base():
    if os.environ.get("ANKI_BASE"):
        return Path(os.environ["ANKI_BASE"])
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / "Anki2"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Anki2"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Anki2"


def profiles():
    """[(name, collection path)], the one used last first."""
    base = anki_base()
    if not base.is_dir():
        return []
    found = [(d.name, d / "collection.anki2") for d in base.iterdir() if (d / "collection.anki2").is_file()]
    return sorted(found, key=lambda x: -x[1].stat().st_mtime)


def is_open(path):
    """Anki keeps its collection locked while it's open."""
    try:
        db = sqlite3.connect(str(path), timeout=0)
        try:
            db.execute("BEGIN IMMEDIATE")
            db.rollback()
            return False
        finally:
            db.close()
    except sqlite3.OperationalError:
        return True


def pick(profile=""):
    """(name, collection path) of the profile to use; ConnectionError when there's no Anki or it's open."""
    found = profiles()
    if not found:
        raise ConnectionError("Couldn't find Anki on this computer. Install Anki and open it once, or "
                              "set the AnkiConnect address in Settings › Anki.")
    name, path = ([p for p in found if p[0] == profile] or found)[0]
    if is_open(path):
        raise ConnectionError("Anki is open, but its AnkiConnect add-on didn't answer. Close Anki (かしもち then "
                              "writes to it directly), or install AnkiConnect (code 2055492159).")
    return name, path


def peek(profile=""):
    """The profile and its deck names, read without opening the collection (a quick look for the window)."""
    name, path = pick(profile)
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        try:
            decks = [r[0].replace("\x1f", "::") for r in db.execute("SELECT name FROM decks")]
        except sqlite3.OperationalError:  # an older collection: the decks are JSON in col
            import json
            decks = [d["name"] for d in json.loads(db.execute("SELECT decks FROM col").fetchone()[0]).values()]
    finally:
        db.close()
    return {"profile": name, "decks": sorted(decks)}


class DirectAnki(AnkiConnect):
    """Same calls as AnkiConnect, on the collection file. close() when done."""
    via = "direct"

    def __init__(self, profile="", write=False):
        super().__init__("")
        from anki.collection import Collection  # fails without Anki's engine (older Macs)
        self.profile, self.path = pick(profile)
        if write:
            self._backup()
        self.col = Collection(str(self.path))

    def _backup(self):
        BACKUPS.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.path, BACKUPS / f"{self.profile}-{time.strftime('%Y%m%d-%H%M%S')}.anki2")
        for old in sorted(BACKUPS.glob(f"{self.profile}-*.anki2"))[:-2]:
            fs.delete(old)

    def close(self):
        if getattr(self, "col", None):
            self.col.close()
            self.col = None

    def _model(self, name):
        m = self.col.models.by_name(name)
        if not m:
            raise RuntimeError(f"Anki said: model was not found: {name}")
        return m

    def __call__(self, action, _timeout=30, **p):
        col = self.col
        mm = col.models
        if action == "version":
            return "direct"
        if action == "deckNames":
            return [d.name for d in col.decks.all_names_and_ids()]
        if action == "createDeck":
            return col.decks.id(p["deck"], create=True)
        if action == "deleteDecks":
            ids = [col.decks.id_for_name(d) for d in p["decks"]]
            col.decks.remove([i for i in ids if i])
            return None
        if action == "findNotes":
            return list(col.find_notes(p["query"]))
        if action == "findCards":
            return list(col.find_cards(p["query"]))
        if action == "cardsInfo":
            return [{"cardId": c, "note": col.get_card(c).nid} for c in p["cards"]]
        if action == "changeDeck":
            col.set_deck(p["cards"], col.decks.id(p["deck"], create=True))
            return None
        if action == "replaceTags":
            col.tags.find_and_replace(p["notes"], p["tag_to_replace"], p["replace_with_tag"], regex=False, match_case=False)
            return None
        if action == "notesInfo":
            out = []
            for nid in p["notes"]:
                try:
                    n = col.get_note(nid)
                except Exception:
                    out.append({})
                    continue
                names = mm.field_names(n.note_type())
                out.append({"noteId": n.id, "modelName": n.note_type()["name"], "tags": n.tags, "mod": n.mod,
                            "fields": {k: {"value": v, "order": i} for i, (k, v) in enumerate(zip(names, n.fields))}})
            return out
        if action == "updateNoteFields":
            n = col.get_note(p["note"]["id"])
            for k, v in p["note"]["fields"].items():
                if k in n:
                    n[k] = v
            col.update_note(n)
            return None
        if action == "addNote":
            q = p["note"]
            n = col.new_note(self._model(q["modelName"]))
            for k, v in q["fields"].items():
                if k in n:
                    n[k] = v
            n.tags = list(q.get("tags") or [])
            if not (q.get("options") or {}).get("allowDuplicate") and n.fields_check() == 2:  # 2: a duplicate
                raise RuntimeError("Anki said: cannot create note because it is a duplicate")
            col.add_note(n, col.decks.id(q["deckName"], create=True))
            return n.id
        if action == "modelNames":
            return [m.name for m in mm.all_names_and_ids()]
        if action == "modelFieldNames":
            return mm.field_names(self._model(p["modelName"]))
        if action == "modelFieldAdd":
            m = self._model(p["modelName"])
            mm.add_field(m, mm.new_field(p["fieldName"]))
            mm.update_dict(m)
            return None
        if action == "modelTemplates":
            return {t["name"]: {"Front": t["qfmt"], "Back": t["afmt"]} for t in self._model(p["modelName"])["tmpls"]}
        if action in ("createModel", "modelTemplateAdd"):
            new = action == "createModel"
            m = mm.new(p["modelName"]) if new else self._model(p["modelName"])
            if new:
                for f in p["inOrderFields"]:
                    mm.add_field(m, mm.new_field(f))
                m["css"] = p.get("css") or m["css"]
            for t in (p["cardTemplates"] if new else [p["template"]]):
                tt = mm.new_template(t["Name"])
                tt["qfmt"], tt["afmt"] = t["Front"], t["Back"]
                mm.add_template(m, tt)
            mm.add_dict(m) if new else mm.update_dict(m)
            return None
        if action == "updateModelStyling":
            m = self._model(p["model"]["name"])
            m["css"] = p["model"]["css"]
            mm.update_dict(m)
            return None
        if action == "storeMediaFile":
            return col.media.write_data(p["filename"], base64.b64decode(p["data"]))
        raise RuntimeError(f"Anki said: unsupported action {action}")

    def store_media(self, path):
        return self.col.media.write_data("kashimochi_" + Path(path).name, Path(path).read_bytes())
