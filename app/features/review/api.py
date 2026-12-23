"""Reviewing cards: what's due, answering, undoing, and the stats and forecast. The window's API methods (/api/<name>), mixed into server.Api."""
import urllib.request
from datetime import datetime, timedelta

import lang as languages
import srs
from core.cards import tag_surface

WORD_GROUPS = {"nouns": ["noun", "pronoun", "name"], "verbs": ["verb", "auxiliary"], "adjectives": ["adjective", "na-adjective"],
               "adverbs": ["adverb"]}


class ReviewApi:
    def _new_today(self):
        start = srs.iso(srs.today_start_utc())
        return self.store.one("SELECT COUNT(*) n FROM cards WHERE first_review >= ?", (start,))["n"]

    def _review_where(self, deck_id=None, group=None, lang=None):
        where, args = ("AND n.deck_id = ?", [deck_id]) if deck_id else ("", [])
        if lang:
            where += " AND n.lang = ?"
            args.append(lang)
        if group == "sentences":
            where += " AND n.kind = 'sentence'"
        elif group in WORD_GROUPS:
            kinds = WORD_GROUPS[group]
            where += f" AND n.kind = 'word' AND pos_kind(n.pos) IN ({','.join('?' * len(kinds))})"
            args += kinds
        elif group == "other":
            known = [k for ks in WORD_GROUPS.values() for k in ks]
            where += f" AND n.kind = 'word' AND pos_kind(n.pos) NOT IN ({','.join('?' * len(known))})"
            args += known
        return where, args

    def review_groups(self, deck_id=None, lang=None):
        """How many cards are waiting today in each kind of word (for the Review filters)."""
        out = {}
        for g in [*WORD_GROUPS, "other", "sentences"]:
            c = self.queue_counts(deck_id, g, lang)
            out[g] = c["due"] + c["new"]
        return out

    def queue_counts(self, deck_id=None, group=None, lang=None):
        now = srs.iso(srs.now())
        where, args = self._review_where(deck_id, group, lang)
        args = tuple(args)
        due = self.store.one(f"SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') "
                             f"AND c.reps > 0 AND c.due <= ? {where}", (now, *args))["n"]
        new_left = max(0, int(self.settings.get("new_per_day") or 20) - self._new_today())
        new = self.store.one(f"SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') "
                             f"AND c.reps = 0 {where}", args)["n"]
        return {"due": due, "new": min(new, new_left), "new_total": new}

    def review_next(self, deck_id=None, skip=None, group=None, lang=None):
        now = srs.iso(srs.now())
        where, args = self._review_where(deck_id, group, lang)
        skip_sql = f"AND c.id NOT IN ({','.join('?' * len(skip))})" if skip else ""
        skip_args = list(skip or [])
        cands = self.store.q(f"SELECT c.*, n.lang || ':' || n.lemma wkey FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND c.reps > 0 "
                             f"AND c.due <= ? {where} {skip_sql} ORDER BY c.due LIMIT 8", (now, *args, *skip_args))
        last = getattr(self, "_last_lemma", None)
        card = next((x for x in cands if x["wkey"] != last), cands[0] if cands else None)
        counts = self.queue_counts(deck_id, group, lang)
        if not card and counts["new"] > 0:
            # new cards: one word at a time, in the order they were added (recognition before cloze)
            order = "CASE c.kind WHEN 'recognition' THEN 0 WHEN 'listening' THEN 1 WHEN 'cloze' THEN 2 ELSE 3 END"
            card = self.store.one(f"SELECT c.* FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') "
                                  f"AND c.reps = 0 {where} {skip_sql} ORDER BY n.created, n.id, {order} LIMIT 1",
                                  (*args, *skip_args))
        if not card:
            # learning steps due in the next 20 minutes: show them now rather than end the session
            soon = srs.iso(srs.now() + timedelta(minutes=20))
            cands = self.store.q(f"SELECT c.*, n.lang || ':' || n.lemma wkey FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND "
                                  f"c.reps > 0 AND c.state != 2 AND c.due <= ? {where} {skip_sql} ORDER BY c.due LIMIT 8",
                                 (soon, *args, *skip_args))
            card = next((x for x in cands if x["wkey"] != last), cands[0] if cands else None)
        if not card:
            return {"card": None, "counts": counts}
        note = self.store.one("SELECT n.*, s.title song_title, s.artist song_artist FROM notes n LEFT JOIN songs s "
                              "ON s.id = n.song_id WHERE n.id = ?", (card["note_id"],))
        note["surface"] = tag_surface(note.get("tags"))
        note["audio_url"] = f"/media/clips/{urllib.parse.quote(note['audio'])}" if note.get("audio") else ""
        note["image_url"] = f"/media/frames/{urllib.parse.quote(note['image'])}" if note.get("image") else ""
        if (note.get("audio") or "").startswith("anki_"):
            note["audio_url"] = f"/media/clips/{urllib.parse.quote(note['audio'])}"
        # the card's own line, as it was when the card was made (the song's lyrics may have been redone since,
        # and the line at the same position can then be a different one)
        note["segs"] = []
        if note.get("example"):
            try:
                note["segs"] = self.lang(note["lang"]).analyze(note["example"])
            except Exception:
                note["segs"] = []
        if card["kind"] == "cloze":
            note["choices"] = self._cloze_choices(note)
        return {"card": {"id": card["id"], "kind": card["kind"], "new": card["reps"] == 0,
                         "preview": srs.preview(card["fsrs"], self.settings.get("retention") or 0.9)},
                "note": note, "counts": counts}

    def _cloze_choices(self, note):
        """Four words for a fill-in card: the one in the line, and three others of the same language to pick from."""
        import random
        answer = note.get("surface") or next((sg["t"] for sg in note["segs"] for w in sg.get("w") or [] if w.get("k") == note["lemma"]), note["lemma"])
        seen = {answer, note["lemma"]}
        in_line = lambda w: w in (note.get("example") or "")  # noqa: E731  words seen in the line are too easy to rule out
        pool = []
        rows = self.store.q("SELECT lemma, tags, pos FROM notes WHERE lang = ? AND kind = 'word' AND id != ? ORDER BY RANDOM() LIMIT 60",
                            (note["lang"], note["id"]))
        same_pos = [r for r in rows if note.get("pos") and r["pos"] == note["pos"]]
        for r in same_pos + rows:  # words of the same kind first, so the wrong answers aren't obviously wrong
            w = tag_surface(r["tags"]) or r["lemma"]
            if w and w not in seen and not in_line(w):
                seen.add(w)
                pool.append(w)
        if len(pool) < 3 and note.get("song_id") is not None:  # few cards yet: words from the same song
            for l in self.store.lines(note["song_id"]):
                for sg in l["segs"]:
                    if sg.get("w") and len(sg["t"]) >= 2 and sg["t"] not in seen and not in_line(sg["t"]):
                        seen.add(sg["t"])
                        pool.append(sg["t"])
        picks = pool[:3] + [answer]
        random.shuffle(picks)
        return {"options": picks, "answer": answer}

    def answer(self, card_id, rating, ms=None):
        c = self.store.one("SELECT * FROM cards WHERE id = ?", (card_id,))
        js, due, state, _ = srs.review(c["fsrs"], rating, self.settings.get("retention") or 0.9, ms)
        at = srs.iso(srs.now())
        self.store.x("UPDATE cards SET fsrs = ?, due = ?, state = ?, reps = reps + 1, first_review = COALESCE(first_review, ?) "
                     "WHERE id = ?", (js, due, state, at, card_id))
        self.store.x("INSERT INTO reviews(card_id, rating, at, ms) VALUES(?,?,?,?)", (card_id, int(rating), at, ms))
        if self.settings.get("bury_siblings") is not False:
            # the same word's other cards (other card types, other lines it was saved from) wait until tomorrow,
            # so one word doesn't come back several times in a row; cards already being learned aren't touched
            until = srs.today_start_utc() + timedelta(days=1)
            self.store.x("UPDATE cards SET buried = ? WHERE id != ? AND (reps = 0 OR state = 2) AND due < ? AND note_id IN "
                         "(SELECT n2.id FROM notes n1 JOIN notes n2 ON n2.lang = n1.lang AND n2.lemma = n1.lemma "
                         "WHERE n1.id = ?)", (until.strftime("%Y-%m-%d %H:%M:%S"), card_id, srs.iso(until), c["note_id"]))
        self._last_lemma = self.store.one("SELECT lang || ':' || lemma k FROM notes WHERE id = ?", (c["note_id"],))["k"]
        return True

    def undo_answer(self, card_id, card_json, due, state, reps, first_review):
        c = self.store.one("SELECT note_id FROM cards WHERE id = ?", (card_id,))
        if c:
            self.store.x("UPDATE cards SET buried = NULL WHERE buried > datetime('now') AND note_id IN (SELECT n2.id FROM notes n1 "
                         "JOIN notes n2 ON n2.lang = n1.lang AND n2.lemma = n1.lemma WHERE n1.id = ?)", (c["note_id"],))
        self.store.x("UPDATE cards SET fsrs = ?, due = ?, state = ?, reps = ?, first_review = ? WHERE id = ?",
                     (card_json, due, state, reps, first_review, card_id))
        self.store.x("DELETE FROM reviews WHERE id = (SELECT MAX(id) FROM reviews WHERE card_id = ?)", (card_id,))
        return True

    def card_state(self, card_id):
        return self.store.one("SELECT fsrs, due, state, reps, first_review FROM cards WHERE id = ?", (card_id,))

    def summary(self):
        counts = self.queue_counts()
        return {**counts, "songs": self.store.one("SELECT COUNT(*) n FROM songs")["n"],
                "words": self.store.one("SELECT COUNT(*) n FROM notes")["n"], "streak": self.streak()}

    def streak(self):
        days = {datetime.fromisoformat(r["at"]).astimezone().date() for r in
                self.store.q("SELECT at FROM reviews WHERE at >= ?", (srs.iso(srs.now() - timedelta(days=400)),))}
        d = datetime.now().astimezone().date()
        if d not in days:
            d -= timedelta(days=1)
        n = 0
        while d in days:
            n += 1
            d -= timedelta(days=1)
        return n

    def stats(self):
        since = srs.now() - timedelta(days=29)
        per_day = {}
        for r in self.store.q("SELECT at, rating FROM reviews WHERE at >= ?", (srs.iso(since),)):
            day = datetime.fromisoformat(r["at"]).astimezone().date().isoformat()
            per_day.setdefault(day, [0, 0])
            per_day[day][0] += 1
            per_day[day][1] += r["rating"] > 1
        days = []
        for i in range(30):
            d = (datetime.now().astimezone().date() - timedelta(days=29 - i)).isoformat()
            n, ok = per_day.get(d, [0, 0])
            days.append({"day": d, "reviews": n, "correct": ok})
        by_lang = []
        for c in languages.LANGUAGES:
            known = self.store.one("SELECT COUNT(*) n FROM vocab WHERE lang = ? AND status = 'known'", (c,))["n"]
            learning = self.store.one("SELECT COUNT(*) n FROM notes WHERE lang = ?", (c,))["n"]
            mature = 0
            for row in self.store.q("SELECT c.fsrs FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.lang = ? "
                                    "AND c.kind IN ('recognition') AND c.reps > 0", (c,)):
                if srs.stability(row["fsrs"]) >= 21:
                    mature += 1
            songs = self.store.one("SELECT COUNT(*) n FROM songs WHERE lang = ?", (c,))["n"]
            by_lang.append({"lang": c, "known": known, "learning": learning, "mature": mature, "songs": songs})
        total = self.store.one("SELECT COUNT(*) n FROM reviews")["n"]
        right = self.store.one("SELECT COUNT(*) n FROM reviews WHERE rating > 1")["n"]
        # a calendar of the last 20 weeks, best streak, today
        all_days = {}
        for r in self.store.q("SELECT at, ms FROM reviews WHERE at >= ?", (srs.iso(srs.now() - timedelta(days=400)),)):
            d = datetime.fromisoformat(r["at"]).astimezone().date()
            v = all_days.setdefault(d, [0, 0])
            v[0] += 1
            v[1] += min(r["ms"] or 0, 60000)
        today = datetime.now().astimezone().date()
        heat = [{"day": (today - timedelta(days=139 - i)).isoformat(), "n": all_days.get(today - timedelta(days=139 - i), [0])[0]}
                for i in range(140)]
        best, run = 0, 0
        for i in range(400, -1, -1):
            run = run + 1 if (today - timedelta(days=i)) in all_days else 0
            best = max(best, run)
        start = srs.iso(srs.today_start_utc())
        today_n = self.store.one("SELECT COUNT(*) n, COALESCE(SUM(MIN(COALESCE(ms, 0), 60000)), 0) t FROM reviews WHERE at >= ?", (start,))
        # words per song: how many of a song's saved words are well learned
        songs = []
        for r in self.store.q("SELECT n.song_id, s.title, s.artist, s.thumb, s.lang, COUNT(DISTINCT n.lemma) words FROM notes n "
                              "JOIN songs s ON s.id = n.song_id GROUP BY n.song_id ORDER BY words DESC LIMIT 12"):
            mature = 0
            for c in self.store.q("SELECT n.lemma, MAX(COALESCE(json_extract(c.fsrs, '$.stability'), 0)) st FROM notes n JOIN cards c "
                                  "ON c.note_id = n.id WHERE n.song_id = ? AND c.reps > 0 GROUP BY n.lemma", (r["song_id"],)):
                mature += (c["st"] or 0) >= 21
            songs.append({**r, "mature": mature, "cover": f"/media/covers/{r['thumb']}" if r.get("thumb") else ""})
        hard = self.store.q("SELECT n.lang, n.lemma, n.reading, n.meaning, COUNT(*) misses FROM reviews r JOIN cards c ON c.id = r.card_id "
                            "JOIN notes n ON n.id = c.note_id WHERE r.rating = 1 AND r.at >= ? GROUP BY n.lang, n.lemma "
                            "ORDER BY misses DESC LIMIT 8", (srs.iso(srs.now() - timedelta(days=60)),))
        return {"days": days, "langs": by_lang, "streak": self.streak(), "best_streak": best, "reviews": total,
                "accuracy": round(right / total, 3) if total else None, "summary": self.summary(),
                "forecast": self.forecast(), "heat": heat, "today": {"reviews": today_n["n"], "minutes": round(today_n["t"] / 60000)},
                "songs": songs, "hard": hard}

    def forecast(self):
        out = []
        today = srs.today_start_utc()
        for i in range(14):
            a, b = today + timedelta(days=i), today + timedelta(days=i + 1)
            n = self.store.one("SELECT COUNT(*) n FROM cards WHERE suspended = 0 AND reps > 0 AND due < ? AND due >= ?",
                               (srs.iso(b), srs.iso(a) if i else "0"))["n"]
            out.append({"day": a.astimezone().date().isoformat(), "due": n})
        return out
