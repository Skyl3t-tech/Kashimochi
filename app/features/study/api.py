"""Studying a song's words: picking them, looking them up, known words, meanings in the language learnt from, and Review the song. The window's API methods (/api/<name>), mixed into server.Api."""
import difflib
import json
import re
import threading
import time
import traceback
import unicodedata

import bases
import lang as languages
import ollama_engine as oe
import scoring
from deepl import DeepL
from appname import REPO
from infra import fs, net
from infra.errors import UserError
from paths import MEANINGS_DIR
from store import pos_kind
from translators import LANG_NAMES, Microsoft, TranslateError, explain_song

MEANINGS_URL = f"https://github.com/{REPO}/releases/download/meanings/"


class StudyApi:
    def pick_words(self, s, lines):
        L = self.lang(s["lang"])
        lvl = (self.settings.get("level") or {}).get(s["lang"], "beginner")
        return scoring.pick(L, lines, self.store.vocab(s["lang"]), self.store.in_decks(s["lang"]), lvl,
                            int(self.settings.get("picks") or 12), bool(self.settings.get("include_names")))

    def _word_forms(self, s, lines, words):
        """Each word as it's written in its first line, with its kind (form, kind, how, parts)."""
        try:
            L, by_idx, forms = self.lang(s["lang"]), {l["idx"]: l for l in lines}, {}
            for w in words:
                li = (w.get("lines") or [None])[0]
                if li in by_idx:
                    if li not in forms:
                        forms[li] = L.word_forms(by_idx[li]["text"])
                    got = forms[li].get(w["lemma"])
                    if got:
                        w["form"], w["kind"], w["how"], w["parts"] = got
        except Exception:
            traceback.print_exc()

    @staticmethod
    def _norm_line(t):
        t = unicodedata.normalize("NFKC", t or "").lower()
        return "".join(c for c in t if c.isalnum())

    def _key_parts(self, s, lines, words):
        """The lines and words that matter most to the song, found without AI: the lines it repeats (chorus, hook),
        the lines with its title, the lines full of stand-out words; the words it repeats, in its title or chorus.
        -> (lines: [{idx, count, reasons, score}], words: [{lemma, ..., reasons, score}])"""
        norm = [self._norm_line(l["text"]) for l in lines]
        groups = []  # [first line index in lines, [positions]]
        for i, n in enumerate(norm):
            if len(n) < 2:
                continue
            for g in groups:
                m = norm[g[0]]
                if n == m or (min(len(n), len(m)) >= 6 and difflib.SequenceMatcher(None, n, m).ratio() >= 0.85):
                    g[1].append(i)
                    break
            else:
                groups.append([i, [i]])
        title = self._norm_line(re.sub(r"\(.*?\)|\[.*?\]|\s[-–]\s.*$", "", s.get("title") or ""))
        picked = {w["lemma"] for w in words if w.get("picked")}
        func = ("pronoun", "determiner", "particle", "conjunction", "auxiliary", "interjection", "preposition", "number")
        content = {w["lemma"] for w in words if not w.get("name") and pos_kind(w.get("pos")) not in func}
        chorus = set()
        out = []
        for first, pos in groups:
            l = lines[first]
            lem = {w["k"] for seg in l["segs"] for w in seg.get("w", [])}
            reasons, score = [], 0.0
            if len(pos) > 1:
                reasons.append("repeated")
                score += 1.6 * min(len(pos) - 1, 3)
                chorus.update(lines[i]["idx"] for i in pos)
            if len(title) >= 2 and title in norm[first]:
                reasons.append("title")
                score += 2.5
            k = len(lem & picked)
            if k:
                reasons.append("words")
                score += 0.9 * min(k, 3)
            score += 0.15 * min(len(lem & content), 5)
            out.append({"idx": l["idx"], "count": len(pos), "reasons": reasons, "score": round(score, 2)})
        key_lines = sorted([x for x in out if x["reasons"]], key=lambda x: -x["score"])[:6]
        kw = []
        for w in words:
            if w.get("name") or not w.get("has_entry") or w["lemma"] not in content:
                continue
            reasons, score = [], 0.35 * min(w["count"], 6) + (0.6 if w.get("picked") else 0)
            if w["count"] > 1:
                reasons.append("repeated")
            if any(i in chorus for i in w["lines"]):
                reasons.append("chorus")
                score += 1.0
            if len(title) >= 2 and self._norm_line(w.get("surface") or w["lemma"]) in title:
                reasons.append("title")
                score += 1.5
            if pos_kind(w.get("pos")) in ("noun", "verb", "adjective", "na-adjective"):
                score += 0.5
            score += 0.4 * max(0.0, 1.0 - abs((w.get("zipf") or 4) - 4.0) / 2.5)  # neither the commonest nor rare
            kw.append({**w, "reasons": reasons, "score": round(score, 2)})
        kw.sort(key=lambda w: -w["score"])
        return key_lines, kw[:10]

    def song_review(self, id):
        """Review the song: what it means (from the local AI, when there is one), its key lines and key words."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        lines = self.store.lines(id)
        if s.get("lang") not in languages.LANGUAGES or not lines:
            raise UserError("This song has no lyrics split into words yet.")
        _, label, trs = self._line_translations(s, lines)
        for l, t in zip(lines, trs):
            l["tr"] = t
        words = self.pick_words(s, lines)
        self._word_forms(s, lines, words)
        key_lines, key_words = self._key_parts(s, lines, words)
        base = bases.base_of(self.settings)
        row = self.store.one("SELECT data FROM song_meaning WHERE song_id = ? AND base = ?", (id, base))
        ai = json.loads(row["data"]) if row else None
        if ai:  # the AI's lines and words first, with why they matter; the others fill in
            by_n = {i: l["idx"] for i, l in enumerate(lines)}
            mine = {x["idx"]: x for x in key_lines}
            merged = []
            for x in ai.get("lines", []):
                idx = by_n.get(x["n"])
                if idx is None:
                    continue
                m = mine.pop(idx, {"idx": idx, "count": 1, "reasons": [], "score": 0})
                merged.append({**m, "why": x.get("why", "")})
            merged += sorted(mine.values(), key=lambda x: -x["score"])[:max(0, 7 - len(merged))]
            key_lines = merged
            seg_of = {}
            for l in lines:
                for seg in l["segs"]:
                    if seg.get("w"):
                        seg_of.setdefault(seg["t"], seg["w"][0]["k"])
            by_lemma = {w["lemma"]: w for w in words}
            mine = {w["lemma"]: w for w in key_words}
            merged = []
            for x in ai.get("words", []):
                lemma = seg_of.get(x["word"]) or next((k for t, k in seg_of.items() if x["word"] in t), None)
                if lemma and lemma in by_lemma and lemma not in [m.get("lemma") for m in merged]:
                    merged.append({**mine.pop(lemma, by_lemma[lemma]), "why": x.get("why", "")})
                elif not lemma:
                    merged.append({"word": x["word"], "why": x.get("why", "")})
            merged += list(mine.values())[:max(0, 10 - len(merged))]
            key_words = merged
        key_lines.sort(key=lambda x: x["idx"])
        return {"song": self.song_summary(s), "audio": self.media_url(s, "audio"),
                "lines": lines, "words": words, "key_lines": key_lines, "key_words": key_words,
                "translation": label, "meaning": ai, "base": base,
                "meaning_busy": id in self._meaning_busy, "ai": self._ai_available()}

    def _ai_available(self):
        if oe.installed():
            return True
        try:
            return bool(self._llm(start=False).status().get("has_model"))
        except Exception:
            return False

    def song_meaning(self, id):
        """Asks the local AI what the song means (in the background; a "meaning" event says when it's done)."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        if id in self._meaning_busy:
            return True
        self._meaning_busy.add(id)
        base = bases.base_of(self.settings)

        def work():
            try:
                lines = [l["text"] for l in self.store.lines(id)]
                data = explain_song(self._llm(), lines, s.get("lang"), base, s.get("title") or "", s.get("artist") or "",
                                    video=s.get("kind") == "video")
                self.store.x("INSERT OR REPLACE INTO song_meaning VALUES(?,?,?,?)",
                             (id, base, json.dumps(data, ensure_ascii=False), time.time()))
                self.events.emit("meaning", id=id, done=True)
            except TranslateError as e:
                self.events.emit("meaning", id=id, error=str(e))
            except Exception as e:
                traceback.print_exc()
                self.events.emit("meaning", id=id, error=str(e))
            finally:
                self._meaning_busy.discard(id)
        threading.Thread(target=work, daemon=True).start()
        return True

    def _pair_db(self, lang, base):
        """A dictionary with meanings of `lang` words written in `base` (downloaded or built), or None."""
        f = MEANINGS_DIR / f"{lang}-{base}.db"
        if not f.exists():
            return None
        cache = getattr(self, "_pairs", None) or {}
        self._pairs = cache
        key = (lang, base, f.stat().st_mtime)
        if key not in cache:
            import sqlite3
            db = sqlite3.connect(f"file:{f}?mode=ro", uri=True, check_same_thread=False)
            cache[key] = db
        return cache[key]

    def _pairs_wanted(self):
        base = bases.base_of(self.settings)
        if base == "en":
            return []
        learn = [l for l in (self.settings.get("learn_langs") or []) if l in languages.LANGUAGES] or list(languages.LANGUAGES)
        return [f"{l}-{base}" for l in learn if bases.SAME.get(base) != l]

    def _pairs_available(self):
        """The pairs the "meanings" release has ({pair: words}), asked once per run."""
        if getattr(self, "_pairs_avail", None) is None:
            try:
                self._pairs_avail = net.fetch_json(MEANINGS_URL + "meanings.json")
            except Exception as e:
                print("meaning dictionaries:", e)
                return {}
        return self._pairs_avail

    def meanings_status(self):
        """For Settings › Your languages: each learnt language's meanings in the language learnt from."""
        import sqlite3
        out = []
        for pair in self._pairs_wanted():
            f = MEANINGS_DIR / f"{pair}.db"
            words = 0
            if f.exists():
                try:
                    db = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
                    words = int(dict(db.execute("SELECT key, value FROM meta").fetchall()).get("words") or 0)
                    db.close()
                except Exception:
                    words = 0
            out.append({"pair": pair, "lang": pair.split("-")[0], "words": words, "busy": pair in getattr(self, "_mean_busy", set())})
        return {"base": bases.base_of(self.settings), "pairs": out}

    def meanings_get(self):
        """Downloads the meaning dictionaries the languages learnt and the language learnt from need (a few MB each),
        and again when the release has a bigger one than the one here (the dictionaries grow as sources are added)."""
        want = self._pairs_wanted()
        busy = self.__dict__.setdefault("_mean_busy", set())
        want = [p for p in want if p not in busy]
        if not want:
            return False
        busy.update(want)

        def work():
            import zipfile
            try:
                avail = self._pairs_available()
                MEANINGS_DIR.mkdir(parents=True, exist_ok=True)
                have = {x["pair"]: x["words"] for x in self.meanings_status()["pairs"]}
                for pair in want:
                    if pair not in avail or (have.get(pair) and have[pair] >= int(avail[pair] or 0)):
                        continue  # not built, or the one here is as big as the release's
                    part = MEANINGS_DIR / f"{pair}.db.zip.part"
                    try:  # checked against the SHA-256 GitHub publishes for the release file (F45)
                        url, sha, size = net.github_asset(REPO, "meanings", f"{pair}.db.zip")
                        if not sha:
                            raise net.BadDownload("the release publishes no SHA-256 for it")
                        net.download(url, part, sha256=sha, size=size, max_size=512 << 20)
                        with zipfile.ZipFile(part) as z:
                            tmp = MEANINGS_DIR / f"{pair}.db.tmp"
                            tmp.write_bytes(z.read(f"{pair}.db"))
                        for k in [k for k in (getattr(self, "_pairs", None) or {}) if f"{k[0]}-{k[1]}" == pair]:
                            self._pairs.pop(k).close()  # the old one is open: Windows won't replace an open file
                        fs.move(tmp, MEANINGS_DIR / f"{pair}.db")
                        from features.dictionaries import manifest  # listed with its source and licence (F36)
                        manifest.record(MEANINGS_DIR, f"{pair}.db", lang=pair, kind="meanings", url=url,
                                        title=f"Meanings {pair}", **manifest.MEANINGS)
                        self.events.emit("meanings", pair=pair, done=True)
                    except Exception as e:
                        print(f"meaning dictionary {pair}:", e)
                    finally:
                        fs.delete(part)
            finally:
                busy.difference_update(want)
                self.events.emit("meanings", finished=True)
        threading.Thread(target=work, daemon=True).start()
        return True

    def _in_base(self, lang, lemma, entries, translate=True):
        """The dictionary entries with their meanings in the language learnt from: from a dictionary in that language
        when there is one (marked "src": "dict"), otherwise the English meanings translated by the translation service
        and kept (marked "src": "mt"), otherwise English as it is."""
        base = bases.base_of(self.settings)
        if base == "en" or bases.SAME.get(base) == lang:
            return entries
        pair, out = self._pair_db(lang, base), []
        if pair is not None and not any(pair.execute("SELECT 1 FROM meanings WHERE head = ? LIMIT 1", (e["head"],)).fetchone()
                                        for e in entries):
            rows = pair.execute("SELECT head, reading, glosses FROM meanings WHERE head = ? ORDER BY rank LIMIT 3", (lemma,)).fetchall()
            if rows:  # in the pair's dictionary under the form looked up (or only there), not under the entries' heads
                pos = entries[0].get("pos", "") if entries else ""
                return [{"head": h, "reading": r, "pos": pos, "glosses": json.loads(g), "src": "dict"} for h, r, g in rows]
        if not entries:
            return entries
        for i, e in enumerate(entries):
            got = None
            if pair is not None:
                row = pair.execute("SELECT glosses FROM meanings WHERE head = ? AND (reading = ? OR reading = '' OR ? = '') "
                                   "ORDER BY rank LIMIT 1", (e["head"], e.get("reading") or "", e.get("reading") or "")).fetchone()
                if row:
                    got = {**e, "glosses": json.loads(row[0]), "src": "dict"}
            if got is None:
                row = self.store.one("SELECT glosses FROM gloss_mt WHERE lang = ? AND head = ? AND reading = ? AND base = ?",
                                     (lang, e["head"], e.get("reading") or "", base))
                if row:
                    got = {**e, "glosses": json.loads(row["glosses"]), "src": "mt"}
                elif translate and i < 2:  # the first meanings are the ones shown and put on cards
                    tr = self._translate_glosses(lang, e, base)
                    if tr:
                        got = {**e, "glosses": tr, "src": "mt"}
            out.append(got or {**e, "src": "en"})
        return out

    def _translate_glosses(self, lang, e, base):
        glosses = [g for g in e.get("glosses") or [] if g][:4]
        if not glosses:
            return None
        st, prov = self.settings, self.settings.get("tr_default") or "deepl"
        ctx = f"Dictionary meanings of the {LANG_NAMES.get(lang, lang)} word {e['head']}" + \
            (f" ({e['reading']})" if e.get("reading") and e["reading"] != e["head"] else "")
        try:
            if prov == "deepl" and st.get("deepl_key"):
                out = DeepL(st.get("deepl_key")).translate(glosses, "en", bases.DEEPL[base], context=ctx)
            elif prov == "ms" and st.get("ms_key"):
                out = Microsoft(st.get("ms_key"), st.get("ms_region")).translate(glosses, "en", base)
            elif prov == "llm" or oe.installed():
                out = self._llm().translate(glosses, "en", base, context=ctx, kind="gloss")
            else:
                return None
        except Exception as ex:  # no service, no key, nothing running: the English meanings stay
            print("meanings:", ex)
            return None
        out = [o.strip() for o in out if o and o.strip()]
        if len(out) != len(glosses):
            return None
        self.store.x("INSERT OR REPLACE INTO gloss_mt VALUES(?,?,?,?,?)",
                     (lang, e["head"], e.get("reading") or "", base, json.dumps(out, ensure_ascii=False)))
        return out

    def word(self, lang, lemma, reading=None):
        L = self.lang(lang)
        entries = self._in_base(lang, lemma, L.lookup(lemma, 6, reading or None))
        st = self.store.vocab(lang).get(lemma, "new")
        notes = self.store.q("SELECT n.*, d.name deck FROM notes n LEFT JOIN decks d ON d.id = n.deck_id "
                             "WHERE n.lang = ? AND n.lemma = ?", (lang, lemma))
        if notes:
            st = "deck"
        songs = []
        for s in self.store.q("SELECT id, title, artist FROM songs WHERE lang = ? AND status = 'ready'", (lang,)):
            hit = self.store.one("SELECT idx, text FROM lines WHERE song_id = ? AND segs LIKE ? LIMIT 1",
                                 (s["id"], f'%"k": {json.dumps(lemma, ensure_ascii=False)}%'))
            if hit:
                songs.append({**s, "line": hit["text"], "idx": hit["idx"]})
        out = {"lemma": lemma, "entries": entries, "status": st, "notes": notes, "songs": songs[:8],
               "reading": L.word_reading(lemma, entries[0] if entries else None, reading), "zipf": L.zipf(lemma)}
        if lang == "ja":  # pitch accent and kanji details (Kanjium, report C item 2), once downloaded
            from lang import kanjium
            K = kanjium.get()
            out["kanjium"] = K.ready()
            out["pitch"] = K.pitch(lemma, out["reading"]) or K.pitch(lemma) if K.ready() else []
            out["kanji"] = K.kanji(lemma)
        return out

    def set_word_status(self, lang, lemmas, status):
        self.store.set_vocab(lang, lemmas, status)
        self.events.emit("vocab", lang=lang)
        return True

    def known_words(self, lang, status="known"):
        return self.store.q("SELECT lemma, status, updated FROM vocab WHERE lang = ? AND status = ? ORDER BY updated DESC",
                            (lang, status))
