"""Decks and their cards: making, filling, editing and formatting them, and .apkg files in and out. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import re
import threading
import time
import traceback
from pathlib import Path

import bases
import lang as languages
import media
import srs
import video as vid
from ankifiles import export_apkg, guess_mapping, read_apkg, sound_of, strip_html
from core.cards import surface_tag, tag_surface
from infra import fs, ops
from infra.errors import UserError
from paths import AUDIO, CLIPS
from store import pos_kind



WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def file_name(name):
    """A deck's name as a file name every system takes: no <>:"/\\|?* or control characters, no dots or spaces at
    the end (Windows drops them), not a name Windows reserves (CON, NUL…)."""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name or "").strip().rstrip(". ")
    if not safe or safe.split(".")[0].lower() in WINDOWS_RESERVED:
        safe = (safe + " deck").strip() if safe else "deck"
    return safe[:120]


def unique_path(path):
    """path, or "<name> 2.<ext>", "<name> 3.<ext>"… when a file has that name already."""
    n, p = 2, path
    while p.exists():
        p = path.with_name(f"{path.stem} {n}{path.suffix}")
        n += 1
    return p

class DecksApi:
    def decks(self):
        now = srs.iso(srs.now())
        rows = self.store.q("SELECT * FROM decks ORDER BY name COLLATE NOCASE")
        for d in rows:
            d["kinds"] = json.loads(d["kinds"] or "[]")
            if d["id"] in getattr(self, "deleting", {}):
                d.update(deleting=self.deleting[d["id"]], notes=0, due=0, new=0)
                continue
            d["notes"] = self.store.one("SELECT COUNT(*) n FROM notes WHERE deck_id = ?", (d["id"],))["n"]
            d["due"] = self.store.one("SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.deck_id = ? "
                                      "AND c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND c.reps > 0 AND c.due <= ?", (d["id"], now))["n"]
            d["new"] = self.store.one("SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.deck_id = ? "
                                      "AND c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND c.reps = 0", (d["id"],))["n"]
        return rows

    def create_deck(self, name, lang, kinds=None):
        name = (name or "").strip()
        if not name:
            raise UserError("Give the deck a name.")
        if self.store.one("SELECT id FROM decks WHERE name = ? COLLATE NOCASE", (name,)):
            raise UserError("There's already a deck with that name.")
        did = self.store.x("INSERT INTO decks(name, lang, kinds, created) VALUES(?,?,?,?)",
                           (name, lang, json.dumps(kinds or self.settings.get("kinds")), time.time()))
        self.events.emit("decks")
        return {"id": did}

    def copy_decks_to_base(self, ids):
        """Copies of these decks with the meanings in the language learnt from (Settings › Your languages): new decks
        named "<deck> (<language>)", new cards (the progress starts again), and the original decks left as they are.
        Runs in the background; "deck_copy" events tell how far it is."""
        base = bases.base_of(self.settings)
        decks = [d for d in (self.store.one("SELECT * FROM decks WHERE id = ?", (i,)) for i in ids or []) if d]
        if not decks:
            raise UserError("Choose one.")
        if getattr(self, "_copying", False):
            raise UserError("Wait until it's done, then try again.")
        self._copying = True
        name = bases.NATIVE[base]

        def work():
            try:
                cols = [r["name"] for r in self.store.q("PRAGMA table_info(notes)") if r["name"] not in ("id", "anki_id", "anki_mod", "uid")]  # (a copy is a new word: its own uid)
                total = sum(self.store.one("SELECT COUNT(*) n FROM notes WHERE deck_id = ?", (d["id"],))["n"] for d in decks)
                done = 0
                for d in decks:
                    new = f"{d['name']} ({name})"
                    k = 2
                    while self.store.one("SELECT id FROM decks WHERE name = ? COLLATE NOCASE", (new,)):
                        new, k = f"{d['name']} ({name} {k})", k + 1
                    did = self.store.x("INSERT INTO decks(name, lang, kinds, created) VALUES(?,?,?,?)",
                                       (new, d["lang"], d["kinds"], time.time()))
                    kinds = json.loads(d["kinds"] or "null") or self.settings.get("kinds")
                    L = self.lang(d["lang"]) if d["lang"] in languages.LANGUAGES else None
                    for n in self.store.q("SELECT * FROM notes WHERE deck_id = ? ORDER BY created, id", (d["id"],)):
                        row = dict(n)
                        if L is not None and (row.get("kind") or "word") == "word":
                            entries = self._in_base(d["lang"], row["lemma"], L.lookup(row["lemma"], 3, row.get("reading") or None))
                            if entries and entries[0].get("src") in ("dict", "mt"):
                                row["meaning"] = "; ".join(entries[0]["glosses"][:3])
                        row.update(deck_id=did, created=time.time(), modified=time.time())
                        nid = self.store.x(f"INSERT INTO notes({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                           tuple(row.get(c) for c in cols))
                        self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
                        done += 1
                        if done % 20 == 0:
                            self.events.emit("deck_copy", progress=done / max(1, total), step=f"{done} / {total}")
                self.events.emit("deck_copy", done=True)
                self.events.emit("decks")
            except Exception as e:
                traceback.print_exc()
                self.events.emit("deck_copy", error=str(e))
            finally:
                self._copying = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def update_deck(self, id, name=None, kinds=None):
        if name is not None:  # the same checks as a new deck (review, 22 Dec)
            name = name.strip()
            if not name:
                raise UserError("Give the deck a name.")
            if self.store.one("SELECT id FROM decks WHERE name = ? COLLATE NOCASE AND id <> ?", (name, id)):
                raise UserError("There's already a deck with that name.")
            self.store.x("UPDATE decks SET name = ? WHERE id = ?", (name, id))
        if kinds is not None:
            self.store.x("UPDATE decks SET kinds = ? WHERE id = ?", (json.dumps(kinds), id))
            for n in self.store.q("SELECT * FROM notes WHERE deck_id = ?", (id,)):
                self._sync_cards(n, kinds)
        self.events.emit("decks")
        return True

    def delete_deck(self, id):
        """Deletes a deck in the background, a few hundred words at a time (the rest of the app keeps working
        meanwhile), with "deck_delete" events for its progress. The deck shows as being deleted until it's gone."""
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (id,))
        if not deck:
            return True
        if not hasattr(self, "deleting"):
            self.deleting = {}
        if id in self.deleting:
            return True
        self.deleting[id] = 0.0
        token = ops.begin("decks.delete", id=id)  # a stop midway: the deck is deleted again at the next start

        def work():
            try:
                ids = [r["id"] for r in self.store.q("SELECT id FROM notes WHERE deck_id = ?", (id,))]
                total = len(ids) or 1
                for i in range(0, len(ids), 400):
                    self.store.delete_notes(ids[i:i + 400])
                    self.deleting[id] = min(1, (i + 400) / total)
                    self.events.emit("deck_delete", id=id, progress=self.deleting[id])
                    time.sleep(0.02)  # room for the rest of the app between two batches
                self.store.delete_notes([r["id"] for r in self.store.q("SELECT id FROM notes WHERE deck_id = ?", (id,))])  # any added meanwhile
                self.store.x("DELETE FROM decks WHERE id = ?", (id,))
                self.events.emit("deck_delete", id=id, done=True, name=deck["name"])
                ops.end(token)
            except Exception as e:
                traceback.print_exc()
                self.events.emit("deck_delete", id=id, error=f"Couldn't delete the deck: {e}")
            finally:
                self.deleting.pop(id, None)
                self.events.emit("decks")
        threading.Thread(target=work, daemon=True).start()
        return True

    def deck_for(self, lang):
        last = (self.settings.get("last_deck") or {}).get(lang)
        if last and self.store.one("SELECT id FROM decks WHERE id = ?", (last,)):
            return last
        d = self.store.one("SELECT id FROM decks WHERE lang = ? ORDER BY id LIMIT 1", (lang,))
        if d:
            return d["id"]
        name = {"ko": "Korean", "ja": "Japanese", "zh": "Chinese", "en": "English"}.get(lang, lang) + " lyrics"
        return self.create_deck(name, lang)["id"]

    def _sync_cards(self, note, kinds):
        have = {c["kind"]: c for c in self.store.q("SELECT * FROM cards WHERE note_id = ?", (note["id"],))}
        if note.get("kind") == "sentence":  # sentence notes: read the line, and (from videos) a scene to listen to
            kinds = ["sentence"] + (["scene"] if note.get("image") and note.get("audio") else [])
        else:
            kinds = [k for k in kinds if k not in ("sentence", "scene")]
        for k in kinds:
            if k == "listening" and not note.get("audio"):
                continue
            if k == "cloze" and not note.get("example"):
                continue
            if k not in have:
                js, due, state = srs.new_card()
                self.store.x("INSERT INTO cards(note_id, kind, fsrs, due, state, created) VALUES(?,?,?,?,?,?)",
                             (note["id"], k, js, due, state, time.time()))
            elif have[k]["suspended"] == 2:  # turned off earlier, now back on
                self.store.x("UPDATE cards SET suspended = 0 WHERE id = ?", (have[k]["id"],))
        for k, c in have.items():
            if k not in kinds and c["suspended"] == 0:
                self.store.x("UPDATE cards SET suspended = 2 WHERE id = ?", (c["id"],))

    def add_cards(self, song_id, items, deck_id=None):
        s = self.store.song(song_id)
        L = self.lang(s["lang"])
        deck_id = deck_id or self.deck_for(s["lang"])
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (deck_id,))
        # the deck used last becomes the default next time (per language)
        self.settings.update({"last_deck": {**(self.settings.get("last_deck") or {}), s["lang"]: deck_id}})
        kinds = json.loads(deck["kinds"] or "[]") or self.settings.get("kinds")
        lines = {l["idx"]: l for l in self.store.lines(song_id)}
        _, _, trs = self._line_translations(s, list(lines.values()))
        for l, t in zip(lines.values(), trs):
            l["tr"] = t
        added, skipped = 0, 0
        for it in items:
            if it.get("sentence"):
                line = lines.get(it.get("line_idx"))
                if not line:
                    continue
                if self.store.one("SELECT id FROM notes WHERE deck_id = ? AND kind = 'sentence' AND song_id = ? AND line_idx = ?",
                                  (deck_id, song_id, line["idx"])):
                    skipped += 1
                    continue
                clip = ""
                if line.get("start") is not None and s.get("audio"):
                    try:
                        clip = media.cut_clip(AUDIO / s["audio"], line["start"], line["end"], f"{song_id}-{line['idx']}.mp3")
                    except Exception:
                        clip = ""
                image = self.line_frame(song_id, line["idx"])
                nid = self.store.x(
                    "INSERT INTO notes(deck_id, lang, lemma, reading, meaning, pos, example, example_reading, song_id, line_idx, "
                    "audio, tags, created, modified, kind, image, translation) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (deck_id, s["lang"], line["text"], L.romanize(line["text"]), it.get("meaning") or line.get("tr", ""),
                     "sentence", line["text"], L.romanize(line["text"]), song_id, line["idx"], clip, "", time.time(),
                     time.time(), "sentence", image, line.get("tr", "")))
                self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
                added += 1
                continue
            lemma = it["lemma"]
            if self.store.one("SELECT id FROM notes WHERE deck_id = ? AND lemma = ?", (deck_id, lemma)):
                skipped += 1
                continue
            entries = self._in_base(s["lang"], lemma, L.lookup(lemma, 3, it.get("hint") or None))
            meaning = it.get("meaning") or ("; ".join(entries[0]["glosses"][:3]) if entries else "")
            reading = it.get("reading") if it.get("reading") is not None else L.word_reading(lemma, entries[0] if entries else None, it.get("hint"))
            line = lines.get(it.get("line_idx"))
            if line is None:
                line = next((l for l in lines.values() if any(w["k"] == lemma for sg in l["segs"] for w in sg.get("w", []))), None)
            surface = it.get("surface") or ""
            if line and not surface:
                surface = next((sg["t"] for sg in line["segs"] for w in sg.get("w", []) if w["k"] == lemma), lemma)
            clip = ""
            if line and line.get("start") is not None and s.get("audio"):
                try:
                    clip = media.cut_clip(AUDIO / s["audio"], line["start"], line["end"], f"{song_id}-{line['idx']}.mp3")
                except Exception:
                    clip = ""
            form, fpos, how, parts = (L.word_forms(line["text"]).get(lemma) if line else None) or (surface or lemma, "", "", "")
            pos = pos_kind(it.get("pos") or fpos or (entries[0]["pos"] if entries else ""))
            image = self.line_frame(song_id, line["idx"]) if line and s.get("video") else ""
            nid = self.store.x(
                "INSERT INTO notes(deck_id, lang, lemma, reading, meaning, pos, example, example_reading, song_id, line_idx, "
                "audio, tags, created, modified, kind, image, translation, form, form_how, form_parts, fmt) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,2)",
                (deck_id, s["lang"], lemma, reading, meaning, pos, line["text"] if line else "",
                 L.romanize(line["text"]) if line else "", song_id, line["idx"] if line else None, clip,
                 surface_tag(surface), time.time(), time.time(), "word", image, line.get("tr", "") if line else "", form, how, parts))
            self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
            added += 1
        self.events.emit("decks")
        self.events.emit("vocab", lang=s["lang"])
        return {"added": added, "skipped": skipped, "deck_id": deck_id}

    def deck_notes(self, id):
        rows = self.store.q("SELECT n.*, s.title song_title, s.artist song_artist FROM notes n "
                            "LEFT JOIN songs s ON s.id = n.song_id WHERE n.deck_id = ? ORDER BY n.created DESC", (id,))
        for n in rows:
            cards = self.store.q("SELECT id, kind, due, reps, suspended, fsrs FROM cards WHERE note_id = ?", (n["id"],))
            for c in cards:
                c["stability"] = round(srs.stability(c.pop("fsrs")), 1)
            n["cards"] = cards
            n["surface"] = tag_surface(n.get("tags"))
        return rows

    def update_note(self, id, **fields):
        allowed = {k: v for k, v in fields.items() if k in ("lemma", "reading", "meaning", "pos", "example", "example_reading")}
        if allowed:
            cols = ", ".join(f"{k} = ?" for k in allowed)
            self.store.x(f"UPDATE notes SET {cols}, modified = ? WHERE id = ?", (*allowed.values(), time.time(), id))
        if "deck_id" in fields:
            self.store.x("UPDATE notes SET deck_id = ?, modified = ? WHERE id = ?", (fields["deck_id"], time.time(), id))
        self.events.emit("decks")
        return self.store.one("SELECT * FROM notes WHERE id = ?", (id,))

    def delete_notes(self, ids):
        for i in ids:
            self.store.x("DELETE FROM cards WHERE note_id = ?", (i,))
            self.store.x("DELETE FROM notes WHERE id = ?", (i,))
        self.events.emit("decks")
        return True

    def suspend_cards(self, ids, on=True):
        for i in ids:
            self.store.x("UPDATE cards SET suspended = ? WHERE id = ?", (1 if on else 0, i))
        self.events.emit("decks")
        return True

    def reset_cards(self, note_ids):
        for nid in note_ids:
            for c in self.store.q("SELECT id FROM cards WHERE note_id = ?", (nid,)):
                js, due, state = srs.new_card()
                self.store.x("UPDATE cards SET fsrs = ?, due = ?, state = ?, reps = 0, first_review = NULL WHERE id = ?",
                             (js, due, state, c["id"]))
        self.events.emit("decks")
        return True

    def word_form(self, song_id, line_idx, lemma):
        """How a word appears in a line (for the Add cards window): its form there, part of speech, and how."""
        s = self.store.song(song_id)
        line = self.store.one("SELECT text FROM lines WHERE song_id = ? AND idx = ?", (song_id, line_idx)) if line_idx is not None else None
        if not s or not line:
            return {"form": lemma, "pos": "", "how": "", "parts": ""}
        form, pos, how, parts = self.lang(s["lang"]).word_forms(line["text"]).get(lemma) or (lemma, "", "", "")
        return {"form": form, "pos": pos, "how": how, "parts": parts}

    def format_status(self):
        old = self.store.one("SELECT COUNT(*) n FROM notes WHERE kind = 'word' AND COALESCE(fmt, 1) < 2 AND COALESCE(example, '') != '' "
                             "AND lang IN ('ko', 'ja')")["n"]
        pending = self.store.one("SELECT COUNT(*) n FROM notes WHERE fmt_pending = 1")["n"]
        return {"old": old, "pending": pending}

    def _form_for(self, n):
        try:
            got = self.lang(n["lang"]).word_forms(n["example"]).get(n["lemma"])
        except Exception:
            got = None
        if got:
            return got
        surf = tag_surface(n.get("tags")) or n["lemma"]
        return (surf, "", "", "")

    def format_preview(self, limit=4):
        """A few older cards as they are, and as they'd look in the new format."""
        rows = self.store.q("SELECT * FROM notes WHERE kind = 'word' AND COALESCE(fmt, 1) < 2 AND COALESCE(example, '') != '' "
                            "AND lang IN ('ko', 'ja') ORDER BY created DESC LIMIT ?", (limit,))
        out = []
        for n in rows:
            form, pos, how, parts = self._form_for(n)
            out.append({"lang": n["lang"], "lemma": n["lemma"], "meaning": n["meaning"], "form": form, "pos": pos or pos_kind(n["pos"]), "how": how, "parts": parts})
        return out

    def format_update(self):
        """Older Korean and Japanese cards -> the new format. Kept as 'pending' until format_keep or format_revert."""
        rows = self.store.q("SELECT * FROM notes WHERE kind = 'word' AND COALESCE(fmt, 1) < 2 AND COALESCE(example, '') != '' "
                            "AND lang IN ('ko', 'ja')")
        for n in rows:
            form, pos, how, parts = self._form_for(n)
            # the kind of word as used in the line, else the dictionary's, made plain; the old one is kept for Revert
            self.store.x("UPDATE notes SET form = ?, form_how = ?, form_parts = ?, fmt = 2, fmt_pending = 1, pos_old = pos, pos = ?, pos_auto = 1 WHERE id = ?",
                         (form, how, parts, pos or pos_kind(n["pos"]), n["id"]))
        self.events.emit("decks")
        return {"updated": len(rows)}

    def format_keep(self):
        self.store.x("UPDATE notes SET fmt_pending = NULL, pos_auto = NULL, pos_old = NULL WHERE fmt_pending = 1")
        return True

    def format_revert(self):
        self.store.x("UPDATE notes SET pos = COALESCE(pos_old, '') WHERE fmt_pending = 1 AND pos_auto = 1")
        self.store.x("UPDATE notes SET fmt = 1, fmt_pending = NULL, pos_auto = NULL, pos_old = NULL WHERE fmt_pending = 1")
        self.events.emit("decks")
        return True

    def export_deck(self, id, with_progress=True):
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (id,))
        notes = self.deck_notes(id)
        for n in notes:
            n["song"] = " — ".join(x for x in (n.get("song_title"), n.get("song_artist")) if x)
        folder = Path(self.settings.get("export_folder") or Path.home() / "Downloads")  # the computer's own choice (F39)
        folder.mkdir(parents=True, exist_ok=True)
        path = unique_path(folder / f"{file_name(deck['name'])}.apkg")  # never over an earlier export (review, 22 Dec)
        kinds = json.loads(deck["kinds"] or "[]")
        progress = {(c["note_key"], c["kind"]): c for c in self.store.q(  # (keyed as the Anki id field: ankifiles.note_key)
            "SELECT COALESCE(NULLIF(n.uid, ''), CAST(n.id AS TEXT)) note_key, c.kind, c.fsrs, c.reps, c.suspended "
            "FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.deck_id = ?", (id,))}
        export_apkg(deck["name"], id, notes, path, CLIPS,
                    lambda n: [c["kind"] for c in n["cards"] if c["suspended"] != 2] or kinds, vid.FRAMES,
                    progress=progress if with_progress else None)
        return {"path": str(path), "count": len(notes)}

    def import_preview(self, token):
        up = self.uploads.get(token)
        if not up:
            raise UserError("The file is gone. Pick it again.")
        # the deck's media wait beside the upload until the import is confirmed (a cancelled import left them in the
        # clips folder: review, 22 Dec); the start-up sweep of uploads removes them otherwise
        staging = Path(up["path"]).with_name(Path(up["path"]).name + "-media")
        fs.delete(staging)
        up["media_dir"] = str(staging)
        try:
            data = read_apkg(up["path"], staging)
        except ValueError as e:
            raise UserError(str(e))
        except Exception as e:
            raise UserError(f"Couldn't read this deck ({e}).")
        up["data"] = data
        models = []
        for mid, m in data["models"].items():
            notes = [n for n in data["notes"] if n["mid"] == mid]
            if not notes:
                continue
            models.append({"id": mid, "name": m["name"], "fields": m["fields"], "count": len(notes),
                           "sample": [[strip_html(f)[:80] for f in n["fields"]] for n in notes[:3]],
                           "mapping": guess_mapping(m["fields"])})
        text = " ".join(" ".join(n["fields"]) for n in data["notes"][:200])
        return {"name": up["name"], "models": models, "lang": languages.detect(text)}

    def import_commit(self, token, model_id, mapping, lang, deck_id=None, deck_name="", mark_known=False):
        up = self.uploads.get(token)
        if not up or "data" not in up:
            raise UserError("The file is gone. Pick it again.")
        if not deck_id:
            deck_id = self.create_deck(deck_name or Path(up["name"]).stem, lang)["id"]
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (deck_id,))
        kinds = json.loads(deck["kinds"] or "[]")
        media_map = up["data"]["media"]

        def field(n, role):
            i = mapping.get(role)
            return strip_html(n["fields"][int(i)]) if i not in (None, "", -1) and int(i) < len(n["fields"]) else ""

        staging = Path(up.get("media_dir") or "")

        def bring(name):  # a sound the import uses: from beside the upload into the clips folder
            src = staging / name
            if up.get("media_dir") and src.is_file():
                CLIPS.mkdir(parents=True, exist_ok=True)
                fs.move(src, CLIPS / name)
            return name if (CLIPS / name).is_file() else ""

        with self.store.batch():  # one commit for the whole deck
            added, lemmas = self._import_notes(up, model_id, deck_id, lang, kinds, media_map, field, bring)
        if up.get("media_dir"):
            fs.delete(staging)
        if mark_known and lemmas:
            self.store.set_vocab(lang, lemmas, "known")
        self.events.emit("decks")
        return {"added": added, "deck_id": deck_id}

    def _import_notes(self, up, model_id, deck_id, lang, kinds, media_map, field, bring):
        added, lemmas = 0, []
        for n in up["data"]["notes"]:
            if n["mid"] != str(model_id):
                continue
            word = field(n, "word")
            if not word or self.store.one("SELECT id FROM notes WHERE deck_id = ? AND lemma = ?", (deck_id, word)):
                continue
            audio = ""
            for f in n["fields"]:
                snd = sound_of(f)
                if snd and snd in media_map:
                    audio = bring(media_map[snd])
                    break
            nid = self.store.x("INSERT INTO notes(deck_id, lang, lemma, reading, meaning, pos, example, example_reading, "
                               "audio, tags, created, modified) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                               (deck_id, lang, word, field(n, "reading"), field(n, "meaning"), "", field(n, "example"), "",
                                audio, n["tags"], time.time(), time.time()))
            self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
            lemmas.append(word)
            added += 1
        return added, lemmas
