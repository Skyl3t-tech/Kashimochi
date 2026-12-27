"""Anki: export decks as .apkg, import .apkg files, and sync with a running Anki through the
AnkiConnect add-on (code 2055492159)."""
import base64
import json
import re
import shutil
import sqlite3
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from infra import fs

FIELDS = ["Word", "Reading", "Meaning", "PartOfSpeech", "Example", "ExampleReading", "Cloze", "Audio", "Song",
          "LyricardsId", "CardRecognition", "CardProduction", "CardListening", "CardCloze", "Image", "Translation",
          "CardSentence", "CardScene"]
MODEL_NAME = "Kashimochi"
OLD_MODEL_NAME = "Lyricards"  # the note type made before the new name: still used if it's there (rename it in Anki to switch)
MODEL_ID = 1795800000017
CSS = """.card{font-family:"Segoe UI","Malgun Gothic","Yu Gothic UI","Microsoft YaHei UI",sans-serif;font-size:22px;
text-align:center;color:#1b1b1f;background:#f6f6f9;padding:24px}
.word{font-size:46px;font-weight:600}.reading{color:#5b6170;font-size:20px;margin-top:6px}
.meaning{font-size:24px;margin-top:14px}.pos{color:#7a8090;font-size:15px}.ex{margin-top:22px;font-size:22px}
.exr{color:#7a8090;font-size:16px}.song{color:#9aa0ad;font-size:13px;margin-top:18px}
.blank{color:#3e6ff4;font-weight:600}.tr{color:#5b6170;font-size:17px;margin-top:6px}
.img img{max-width:100%;max-height:320px;border-radius:14px;margin-top:14px}.night_mode .card{background:#17181c;color:#eceef3}"""
BACK = """<hr id=answer><div class=word>{{Word}}</div><div class=reading>{{Reading}}</div>
<div class=meaning>{{Meaning}}</div><div class=pos>{{PartOfSpeech}}</div>
<div class=ex>{{Example}}</div><div class=exr>{{ExampleReading}}</div><div class=tr>{{Translation}}</div>
{{#Image}}<div class=img>{{Image}}</div>{{/Image}}{{Audio}}<div class=song>{{Song}}</div>"""
TEMPLATES = [
    ("Word → meaning", "{{#CardRecognition}}<div class=word>{{Word}}</div>{{/CardRecognition}}"),
    ("Meaning → word", "{{#CardProduction}}<div class=meaning>{{Meaning}}</div><div class=pos>{{PartOfSpeech}}</div>{{/CardProduction}}"),
    ("Listen → word", "{{#CardListening}}{{#Audio}}{{Audio}}<div class=pos>What word do you hear?</div>{{/Audio}}{{/CardListening}}"),
    ("Fill in the lyric", "{{#CardCloze}}<div class=ex>{{Cloze}}</div><div class=pos>{{Meaning}}</div>{{/CardCloze}}"),
    ("Read the line", "{{#CardSentence}}<div class=ex>{{Word}}</div>{{/CardSentence}}"),
    ("Watch → line", "{{#CardScene}}<div class=img>{{Image}}</div>{{Audio}}<div class=pos>What's being said?</div>{{/CardScene}}"),
]
KIND_FIELD = {"recognition": "CardRecognition", "production": "CardProduction", "listening": "CardListening",
              "cloze": "CardCloze", "sentence": "CardSentence", "scene": "CardScene"}


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def cloze_html(example, surface):
    if surface and surface in (example or ""):
        return esc(example).replace(esc(surface), "<span class=blank>[ … ]</span>", 1)
    return esc(example)


def note_key(note):
    """The id Anki knows a word by: its permanent id (notes.uid, format 8), else its number (words made before it
    keep that number as their id)."""
    return str(note.get("uid") or note["id"])


def note_fields(note, kinds, audio_name="", song="", image_name=""):
    surface = note.get("surface") or note["lemma"]
    return {
        "Word": esc(note["lemma"]), "Reading": esc(note.get("reading")), "Meaning": esc(note.get("meaning")).replace("\n", "<br>"),
        "PartOfSpeech": esc(note.get("pos")),
        "Example": esc(note.get("example")).replace(esc(surface), f"<b>{esc(surface)}</b>", 1) if note.get("example") else "",
        "ExampleReading": esc(note.get("example_reading")), "Cloze": cloze_html(note.get("example"), surface),
        "Audio": f"[sound:{audio_name}]" if audio_name else "", "Song": esc(song), "LyricardsId": note_key(note),
        "Image": f'<img src="{image_name}">' if image_name else "", "Translation": esc(note.get("translation")),
        **{KIND_FIELD[k]: ("y" if k in kinds else "") for k in KIND_FIELD},
    }


# ---------- .apkg export ----------
def export_apkg(deck_name, deck_id, notes, path, media_dir, kinds_of, frames_dir=None, progress=None):
    """The deck as an .apkg (made with genanki: the same note type and ids every time, so importing it again updates
    the notes). progress: {(note id, card kind): card} from this app's reviews; with Anki's engine, the cards then
    arrive in Anki where they are in their reviews (FSRS memory, next date) instead of as new cards."""
    import genanki
    model = genanki.Model(MODEL_ID, MODEL_NAME, fields=[{"name": f} for f in FIELDS],
                          templates=[{"name": n, "qfmt": q, "afmt": "{{FrontSide}}" + BACK} for n, q in TEMPLATES],
                          css=CSS, sort_field_index=0)
    deck = genanki.Deck(1795800000000 + int(deck_id), deck_name)
    media = []
    for n in notes:
        audio = n.get("audio") or ""
        if audio and (Path(media_dir) / audio).exists():
            media.append(str(Path(media_dir) / audio))
        else:
            audio = ""
        image = n.get("image") or ""
        if image and frames_dir and (Path(frames_dir) / image).exists():
            media.append(str(Path(frames_dir) / image))
        else:
            image = ""
        f = note_fields(n, kinds_of(n), audio, n.get("song", ""), image)
        deck.add_note(genanki.Note(model=model, fields=[f[k] for k in FIELDS], guid=genanki.guid_for("lyricards", note_key(n)),
                                   tags=[t for t in (n.get("tags") or "").split() if t]))
    pkg = genanki.Package(deck)
    pkg.media_files = media
    if progress and anki_engine():
        raw = Path(str(path) + ".plain.apkg")
        pkg.write_to_file(str(raw))
        try:
            _with_progress(raw, path, progress)
            fs.delete(raw)
            return len(notes)
        except Exception as e:
            print("export with progress failed, plain deck instead:", e)
            raw.replace(path)
            return len(notes)
    pkg.write_to_file(str(path))
    return len(notes)


def _with_progress(src, out, progress):
    """src imported into a scratch collection, each card given its review state from this app, exported again."""
    import json
    from datetime import datetime, timezone

    from anki.collection import Collection, ExportAnkiPackageOptions, ImportAnkiPackageOptions, ImportAnkiPackageRequest
    from anki.import_export_pb2 import ExportLimit
    from anki.cards import FSRSMemoryState
    tmp = Path(tempfile.mkdtemp(prefix="kashimochi-anki-"))
    col = None
    try:
        col = Collection(str(tmp / "collection.anki2"))
        col.import_anki_package(ImportAnkiPackageRequest(package_path=str(src), options=ImportAnkiPackageOptions(with_scheduling=True)))
        now = datetime.now(timezone.utc)
        for cid in col.find_cards(""):
            card = col.get_card(cid)
            note = card.note()
            kind = CARD_KINDS[card.ord] if card.ord < len(CARD_KINDS) else None
            c = progress.get((str(note["LyricardsId"]) if "LyricardsId" in note else "", kind))
            if not c:
                continue
            if c.get("suspended") == 1:
                card.queue = -1
            f = json.loads(c.get("fsrs") or "{}")
            if c.get("reps") and f.get("state") == 2 and f.get("stability"):
                due = datetime.fromisoformat(f["due"])
                last = datetime.fromisoformat(f["last_review"]) if f.get("last_review") else now
                card.type = 2
                if card.queue != -1:
                    card.queue = 2
                card.ivl = max(1, round((due - last).total_seconds() / 86400))
                card.due = col.sched.today + max(0, round((due - now).total_seconds() / 86400))
                card.reps = int(c["reps"])
                card.memory_state = FSRSMemoryState(stability=float(f["stability"]), difficulty=float(f["difficulty"]))
            col.update_card(card)
        col.export_anki_package(out_path=str(out), limit=ExportLimit(),
                                options=ExportAnkiPackageOptions(with_scheduling=True, with_deck_configs=False, with_media=True, legacy=True))
    finally:
        if col:
            col.close()
        fs.delete(tmp)


# ---------- .apkg import ----------
def _varint(buf, i):
    shift = result = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7


def _media_names(blob):
    """Newer exports: the 'media' file is a protobuf list of entries whose field 1 is the file name."""
    names, i = [], 0
    while i < len(blob):
        key, i = _varint(blob, i)
        if key & 7 != 2:
            return names
        size, i = _varint(blob, i)
        entry, i = blob[i:i + size], i + size
        j, name = 0, ""
        while j < len(entry):
            k, j = _varint(entry, j)
            if k & 7 == 2:
                n, j = _varint(entry, j)
                if k >> 3 == 1:
                    name = entry[j:j + n].decode("utf-8", "replace")
                j += n
            elif k & 7 == 0:
                _, j = _varint(entry, j)
            else:
                break
        names.append(name)
    return names


def _zstd(data):
    import zstandard
    return zstandard.ZstdDecompressor().stream_reader(data).read() if data[:4] == b"\x28\xb5\x2f\xfd" else data


# ---------- Anki's own engine (the "anki" package), when it's there ----------
MEDIA_RX = re.compile(r"\.(mp3|ogg|m4a|wav|opus|webm|flac|jpg|jpeg|png|gif|webp)$", re.I)
CARD_KINDS = ["recognition", "production", "listening", "cloze", "sentence", "scene"]  # in TEMPLATES order


def anki_engine():
    """Anki's collection engine, or None (older Macs; or not installed): the files are then read by hand."""
    try:
        import anki.collection as engine
        return bool(engine)
    except Exception:
        return False


def _read_apkg_engine(path, media_out):
    from anki.collection import Collection, ImportAnkiPackageOptions, ImportAnkiPackageRequest
    tmp = Path(tempfile.mkdtemp(prefix="kashimochi-anki-"))
    col = None
    try:
        col = Collection(str(tmp / "collection.anki2"))
        col.import_anki_package(ImportAnkiPackageRequest(package_path=str(path), options=ImportAnkiPackageOptions(with_scheduling=False)))
        notes, used = [], set()
        for nid in col.find_notes(""):
            n = col.get_note(nid)
            notes.append({"mid": str(n.mid), "fields": list(n.fields), "tags": " ".join(n.tags)})
            used.add(n.mid)
        models = {str(m["id"]): {"name": m["name"], "fields": [f["name"] for f in m["flds"]]} for m in col.models.all() if m["id"] in used}
        saved = {}
        mdir = Path(col.media.dir())
        if media_out and mdir.exists():
            Path(media_out).mkdir(parents=True, exist_ok=True)
            for f in mdir.iterdir():
                if f.is_file() and MEDIA_RX.search(f.name):
                    dest = Path(media_out) / ("anki_" + re.sub(r"[^\w.\-]", "_", f.name))
                    shutil.copyfile(f, dest)
                    saved[f.name] = dest.name
        return {"models": models, "notes": notes, "media": saved}
    finally:
        if col:
            col.close()
        fs.delete(tmp)


def read_apkg(path, media_out=None):
    """-> {"models": {mid: {"name", "fields"}}, "notes": [{mid, fields: [..], tags}], "media": {old_name: saved_name}}
    With Anki's own engine (any Anki version's file, its media); without it, read here."""
    if anki_engine():
        try:
            return _read_apkg_engine(path, media_out)
        except Exception as e:
            print("anki engine import failed, reading it by hand:", e)
    return _read_apkg_by_hand(path, media_out)


def _read_apkg_by_hand(path, media_out=None):
    tmp = Path(tempfile.mkdtemp(prefix="kashimochi-apkg-"))
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            for cand in ("collection.anki21b", "collection.anki21", "collection.anki2"):
                if cand in names:
                    data = z.read(cand)
                    if cand.endswith("b"):
                        data = _zstd(data)
                    (tmp / "col.db").write_bytes(data)
                    break
            else:
                raise ValueError("This file isn't an Anki deck package (.apkg).")
            media_map = {}
            if "media" in names:
                raw = z.read("media")
                try:
                    media_map = json.loads(raw.decode("utf-8"))  # older format: {"0": "name.mp3"}
                except (UnicodeDecodeError, ValueError):
                    media_map = {str(i): n for i, n in enumerate(_media_names(_zstd(raw)))}
            saved = {}
            if media_out:
                Path(media_out).mkdir(parents=True, exist_ok=True)
                for num, name in media_map.items():
                    if num in names and name and re.search(r"\.(mp3|ogg|m4a|wav|opus|webm|flac|jpg|jpeg|png|gif|webp)$", name, re.I):
                        safe = re.sub(r"[^\w.\-]", "_", name)
                        dest = Path(media_out) / ("anki_" + safe)
                        dest.write_bytes(_zstd(z.read(num)))
                        saved[name] = dest.name
        db = sqlite3.connect(tmp / "col.db")
        models = {}
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "notetypes" in tables:
            for mid, name in db.execute("SELECT id, name FROM notetypes"):
                fields = [r[0] for r in db.execute("SELECT name FROM fields WHERE ntid = ? ORDER BY ord", (mid,))]
                models[str(mid)] = {"name": name, "fields": fields}
        if not models:
            raw = db.execute("SELECT models FROM col").fetchone()[0]
            for mid, m in json.loads(raw).items():
                models[str(mid)] = {"name": m["name"], "fields": [f["name"] for f in sorted(m["flds"], key=lambda f: f["ord"])]}
        notes = [{"mid": str(mid), "fields": flds.split("\x1f"), "tags": tags.strip()}
                 for mid, flds, tags in db.execute("SELECT mid, flds, tags FROM notes")]
        db.close()
        if notes and all("Please update to the latest Anki" in " ".join(n["fields"]) for n in notes[:3]):
            raise ValueError("This deck was exported in a format this app can't read. In Anki, export again with "
                             "'Support older Anki versions' ticked.")
        return {"models": models, "notes": notes, "media": saved}
    finally:
        fs.delete(tmp)


def strip_html(s):
    s = re.sub(r"<br\s*/?>", "; ", s or "", flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\[sound:[^\]]+\]", "", s)
    return re.sub(r"\s+", " ", s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")).strip()


def sound_of(s):
    m = re.search(r"\[sound:([^\]]+)\]", s or "")
    return m.group(1) if m else ""


GUESS = {"word": re.compile(r"^(word|front|expression|vocab|vocabulary|korean|japanese|chinese|hangul|kanji|hanzi|simplified|traditional|term|单词|단어|単語)", re.I),
         "meaning": re.compile(r"^(meaning|back|english|definition|gloss|translation|뜻|意味|意思)", re.I),
         "reading": re.compile(r"^(reading|pinyin|furigana|kana|romanization|romaji|pronunciation|발음|読み|拼音)", re.I),
         "example": re.compile(r"^(example|sentence|context|예문|例文|例句)", re.I)}


def guess_mapping(fields):
    out = {}
    for role, rx in GUESS.items():
        for i, f in enumerate(fields):
            if rx.search(f) and i not in out.values():
                out[role] = i
                break
    out.setdefault("word", 0)
    if "meaning" not in out and len(fields) > 1:
        out["meaning"] = 1 if out["word"] != 1 else 0
    return out


# ---------- AnkiConnect ----------
class AnkiConnect:
    via = "ankiconnect"

    def __init__(self, url="http://127.0.0.1:8765"):
        self.url = url
        self.model = MODEL_NAME

    def close(self):
        pass

    def listening(self):
        """Is anything answering at the address? Quick: on Windows a refused connection to a closed port takes ~2 s."""
        import socket
        u = urllib.parse.urlsplit(self.url)
        try:
            with socket.create_connection((u.hostname or "127.0.0.1", u.port or 8765), timeout=0.4):
                return True
        except OSError:
            return False

    def __call__(self, action, _timeout=30, **params):
        body = json.dumps({"action": action, "version": 6, "params": params}).encode()
        try:
            # no proxy: a system proxy would otherwise be asked for 127.0.0.1 too
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(urllib.request.Request(self.url, body, {"Content-Type": "application/json"}),
                             timeout=_timeout) as r:
                res = json.loads(r.read())
        except OSError:
            raise ConnectionError("Couldn't reach Anki. Open Anki, and make sure the AnkiConnect add-on "
                                  "(code 2055492159) is installed.")
        if res.get("error"):
            raise RuntimeError(f"Anki said: {res['error']}")
        return res["result"]

    def ensure_model(self):
        names = self("modelNames")
        self.model = MODEL_NAME if MODEL_NAME in names or OLD_MODEL_NAME not in names else OLD_MODEL_NAME
        if self.model in names:
            have = self("modelFieldNames", modelName=self.model)
            for f in FIELDS:
                if f not in have:
                    self("modelFieldAdd", modelName=self.model, fieldName=f, index=len(have))
                    have.append(f)
            self.ensure_templates()
            return
        self("createModel", modelName=self.model, inOrderFields=FIELDS, css=CSS, isCloze=False,
             cardTemplates=[{"Name": n, "Front": q, "Back": "{{FrontSide}}" + BACK} for n, q in TEMPLATES])
        return

    def ensure_templates(self):
        """Card types added in later versions (sentence and scene cards)."""
        have = set(self("modelTemplates", modelName=self.model))
        for n, q in TEMPLATES:
            if n not in have:
                try:
                    self("modelTemplateAdd", modelName=self.model, template={"Name": n, "Front": q, "Back": "{{FrontSide}}" + BACK})
                except RuntimeError:
                    pass
        try:
            self("updateModelStyling", model={"name": self.model, "css": CSS})
        except RuntimeError:
            pass

    def store_media(self, path):
        name = "kashimochi_" + Path(path).name
        data = base64.b64encode(Path(path).read_bytes()).decode()
        self("storeMediaFile", filename=name, data=data)
        return name


def anki_deck_name(name):
    return f"Kashimochi::{name}"
