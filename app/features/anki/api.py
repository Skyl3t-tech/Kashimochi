"""Anki: syncing decks with Anki (through AnkiConnect when Anki is open, straight into its collection when it's closed:
ankidirect.py), and importing Anki decks. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import time

import lang as languages
import video as vid
from ankidirect import DirectAnki, peek, profiles
from ankifiles import AnkiConnect, anki_engine, anki_deck_name, guess_mapping, note_fields, note_key, strip_html
from core.cards import song_label
from infra.errors import UserError
from paths import CLIPS


class AnkiApi:
    def anki(self, write=False):
        """AnkiConnect when Anki is open with it; else Anki's collection itself (Anki closed). close() it when done."""
        a = AnkiConnect(self.settings.get("anki_url") or "http://127.0.0.1:8765")
        try:
            if not a.listening():
                raise ConnectionError("Couldn't reach Anki. Open Anki, and make sure the AnkiConnect add-on "
                                      "(code 2055492159) is installed.")
            a("version", _timeout=2)
            return a
        except ConnectionError as e:
            if not anki_engine():
                raise
            try:
                return DirectAnki(self.settings.get("anki_profile") or "", write=write)
            except ConnectionError:
                raise
            except Exception as e2:  # the engine couldn't open it: say what AnkiConnect said
                print("anki direct:", e2)
                raise e from None

    def anki_status(self):
        """Quick: AnkiConnect's answer, or a look at the collection's decks (Anki closed) without opening it."""
        found = [n for n, _ in profiles()] if anki_engine() else []
        a = AnkiConnect(self.settings.get("anki_url") or "http://127.0.0.1:8765")
        try:
            if not a.listening():
                raise ConnectionError("Couldn't reach Anki. Open Anki, and make sure the AnkiConnect add-on "
                                      "(code 2055492159) is installed.")
            return {"ok": True, "via": "ankiconnect", "version": a("version", _timeout=3), "decks": a("deckNames"), "profiles": found}
        except Exception as e:
            if not found:
                return {"ok": False, "error": str(e), "profiles": found}
            try:
                return {"ok": True, "via": "direct", **peek(self.settings.get("anki_profile") or ""), "profiles": found}
            except Exception as e2:
                return {"ok": False, "error": str(e2), "profiles": found}

    def anki_sync(self, id):
        """Sends new and changed words to Anki, brings back meanings edited in Anki, and marks words
        Anki already knows well (interval of N days or more) as known here."""
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (id,))
        try:
            a = self.anki(write=True)
        except (ConnectionError, RuntimeError) as e:
            raise UserError(str(e))
        try:
            a.ensure_model()
            target = deck.get("anki_deck") or anki_deck_name(deck["name"])
            if target.startswith("Lyricards::"):
                target = self._anki_rename_deck(a, target, "Kashimochi::" + target[len("Lyricards::"):])
            a("createDeck", deck=target)
            self.store.x("UPDATE decks SET anki_deck = ? WHERE id = ?", (target, id))
            notes = self.deck_notes(id)
            sent = updated = pulled = 0
            # Anki side first: edits made there win when our copy didn't change since the last sync
            linked = [n for n in notes if n.get("anki_id")]
            info = {i["noteId"]: i for i in (a("notesInfo", notes=[n["anki_id"] for n in linked]) if linked else []) if i}
            for n in linked:
                i = info.get(n["anki_id"])
                if not i:
                    self.store.x("UPDATE notes SET anki_id = NULL WHERE id = ?", (n["id"],))
                    n["anki_id"] = None
                    continue
                f = {k: v["value"] for k, v in i["fields"].items()}
                anki_mod = i.get("mod", 0)
                if n["modified"] <= (n["anki_mod"] or 0) and anki_mod > (n["anki_mod"] or 0):
                    self.store.x("UPDATE notes SET meaning = ?, reading = ?, anki_mod = ?, modified = ? WHERE id = ?",
                                 (strip_html(f.get("Meaning", n["meaning"])), strip_html(f.get("Reading", n["reading"])),
                                  anki_mod, anki_mod, n["id"]))
                    pulled += 1
                elif n["modified"] > (n["anki_mod"] or 0):
                    audio = a.store_media(CLIPS / n["audio"]) if n.get("audio") and (CLIPS / n["audio"]).exists() else ""
                    image = a.store_media(vid.FRAMES / n["image"]) if n.get("image") and (vid.FRAMES / n["image"]).exists() else ""
                    a("updateNoteFields", note={"id": n["anki_id"], "fields": note_fields(
                        n, [c["kind"] for c in n["cards"] if c["suspended"] != 2], audio, song_label(n), image)})
                    self.store.x("UPDATE notes SET anki_mod = ? WHERE id = ?", (time.time() + 1, n["id"]))
                    updated += 1
            for n in notes:
                if n.get("anki_id"):
                    continue
                audio = a.store_media(CLIPS / n["audio"]) if n.get("audio") and (CLIPS / n["audio"]).exists() else ""
                image = a.store_media(vid.FRAMES / n["image"]) if n.get("image") and (vid.FRAMES / n["image"]).exists() else ""
                fields = note_fields(n, [c["kind"] for c in n["cards"] if c["suspended"] != 2], audio, song_label(n), image)
                try:
                    nid = a("addNote", note={"deckName": target, "modelName": a.model, "fields": fields,
                                             "tags": ["kashimochi"] + (n.get("tags") or "").split(),
                                             "options": {"allowDuplicate": False}})
                except RuntimeError as e:
                    if "duplicate" not in str(e).lower():
                        raise
                    found = a("findNotes", query=f'"deck:{target}" "LyricardsId:{note_key(n)}"')
                    nid = found[0] if found else None
                if nid:
                    self.store.x("UPDATE notes SET anki_id = ?, anki_mod = ? WHERE id = ?", (nid, time.time() + 1, n["id"]))
                    sent += 1
            known = self._anki_known(a, f'"deck:{target}"', deck["lang"], field="Word")
            return {"sent": sent, "updated": updated, "pulled": pulled, "known": known, "deck": target, "via": a.via}
        except (ConnectionError, RuntimeError) as e:
            raise UserError(str(e))
        finally:
            a.close()

    def _anki_rename_deck(self, a, old, new):
        """A deck synced under the former name (Lyricards::…) moved to Kashimochi::…, with its cards and their
        reviews; the old deck (and the Lyricards parent, once empty) removed. On any trouble, the old one stays used."""
        try:
            a("createDeck", deck=new)
            cids = a("findCards", query=f'"deck:{old}" -"deck:{old}::*"')
            if cids:
                a("changeDeck", cards=cids, deck=new)
                nids = list({c["note"] for c in a("cardsInfo", cards=cids)})
                try:
                    a("replaceTags", notes=nids, tag_to_replace="lyricards", replace_with_tag="kashimochi")
                except RuntimeError:
                    pass
            names = a("deckNames")
            if not a("findCards", query=f'"deck:{old}"') and not any(d.startswith(old + "::") for d in names):
                a("deleteDecks", decks=[old], cardsToo=True)
            names = a("deckNames")
            if "Lyricards" in names and not any(d.startswith("Lyricards::") for d in names) and not a("findCards", query='"deck:Lyricards"'):
                a("deleteDecks", decks=["Lyricards"], cardsToo=True)
            return new
        except RuntimeError as e:
            print("anki: couldn't move the deck to its new name:", e)
            return old

    def _anki_known(self, a, query, lang, field):
        days = int(self.settings.get("anki_known_days") or 21)
        cids = a("findCards", query=f"{query} prop:ivl>={days}")
        if not cids:
            return 0
        nids = list({c["note"] for c in a("cardsInfo", cards=cids)})
        words = []
        for i in a("notesInfo", notes=nids):
            f = i.get("fields", {})
            name = field if field in f else (list(f)[0] if f else None)
            if name:
                words.append(strip_html(f[name]["value"]))
        words = [w for w in words if w]
        self.store.set_vocab(lang, words, "known")
        return len(words)

    def anki_deck_fields(self, deck):
        a = None
        try:
            a = self.anki()
            nids = a("findNotes", query=f'"deck:{deck}"')
            if not nids:
                return {"count": 0, "models": []}
            infos = a("notesInfo", notes=nids[:2000])
        except (ConnectionError, RuntimeError) as e:
            raise UserError(str(e))
        finally:
            a and a.close()
        models = {}
        for i in infos:
            m = models.setdefault(i["modelName"], {"name": i["modelName"], "fields": list(i["fields"]), "count": 0, "sample": []})
            m["count"] += 1
            if len(m["sample"]) < 3:
                m["sample"].append([strip_html(i["fields"][f]["value"])[:80] for f in m["fields"]])
        for m in models.values():
            m["mapping"] = guess_mapping(m["fields"])
            m["id"] = m["name"]
        text = " ".join(strip_html(v["value"]) for i in infos[:100] for v in i["fields"].values())
        return {"count": len(nids), "models": list(models.values()), "lang": languages.detect(text)}

    def anki_import(self, deck, model, mapping, lang, mode="known", target_deck_id=None):
        """mode 'known': only mark the words as known here. mode 'cards': also copy them into a deck."""
        a = None
        try:
            a = self.anki()
            nids = a("findNotes", query=f'"deck:{deck}" "note:{model}"')
            infos = a("notesInfo", notes=nids)
        except (ConnectionError, RuntimeError) as e:
            raise UserError(str(e))
        finally:
            a and a.close()
        names = None
        words, added = [], 0
        if mode == "cards" and not target_deck_id:
            target_deck_id = self.create_deck(deck.split("::")[-1], lang)["id"]
        kinds = json.loads((self.store.one("SELECT kinds FROM decks WHERE id = ?", (target_deck_id,)) or {"kinds": "[]"})["kinds"] or "[]")
        for i in infos:
            names = names or list(i["fields"])

            def get(role):
                idx = mapping.get(role)
                return strip_html(i["fields"][names[int(idx)]]["value"]) if idx not in (None, "", -1) and int(idx) < len(names) else ""
            w = get("word")
            if not w:
                continue
            words.append(w)
            if mode == "cards" and not self.store.one("SELECT id FROM notes WHERE deck_id = ? AND lemma = ?", (target_deck_id, w)):
                nid = self.store.x("INSERT INTO notes(deck_id, lang, lemma, reading, meaning, example, created, modified) "
                                   "VALUES(?,?,?,?,?,?,?,?)", (target_deck_id, lang, w, get("reading"), get("meaning"),
                                                              get("example"), time.time(), time.time()))
                self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
                added += 1
        if mode == "known":
            self.store.set_vocab(lang, words, "known")
        self.events.emit("decks")
        self.events.emit("vocab", lang=lang)
        return {"words": len(words), "added": added}
