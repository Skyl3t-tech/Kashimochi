"""The same song twice (F06), mixed into server.Api; songmatch.py does the finding, web/parts/same-song.js asks.

    _check_lookalikes(sid)   a song just became ready: if it looks like others, kept (table lookalikes) until answered,
                             and the event "same_ask" {id, title, artist, others}
    same_pending()           -> the questions not answered yet: [{id, title, artist, others}] (asked after a start)
    same_answer(a, b, same)  your answer, kept (songmatch.answer): "same" shows the newer song as the older
    versions_of(id)          -> the songs shown as one with it: [{id, title, artist, cover, from}]
    dupes_scan() / dupes_stop()  the whole library checked in the background: events "dupes" {progress}, then
                             {done, groups: [[{id, title, artist, cover, from}, ...], ...]} or {stopped} or {error}

Provenance: tobi-engine 0.72.0, tobi_engine/server/samesong.py lines 1–154 and tobi_engine/pipeline/__init__.py lines 249–272 (check_lookalikes), written by V; published under this repo's GPL-3.0 on 2026-12-19 (F06 "publish")
Adapted: this app's store and events; the shared library's "own songs" filter and the per-app extra fields left out.
"""
import json
import threading
import time

import songmatch
from infra import log
from infra.errors import UserError


class SameSongApi:
    _dupes = None  # {"stop": Event} while the whole library is checked (one at a time)

    def _same_row(self, sid):
        s = self.store.song(sid)
        if not s:
            return None
        return {"id": sid, "title": s.get("title") or "", "artist": s.get("artist") or "",
                "cover": f"/media/covers/{s['thumb']}" if s.get("thumb") else "",
                "from": "link" if s.get("url") else "file"}

    # ---------------------------------------------------------------- asking
    def _check_lookalikes(self, sid):
        """(In a thread, once a song is ready.) The same song already in the library, by sound or by its names?"""
        try:
            s = self.store.song(sid)
            if not s or (s.get("kind") or "song") != "song":
                return []
            others = songmatch.lookalikes(self.store, sid)
        except Exception:
            log.error("library", "same song")
            return []
        if others:
            self.store.x("INSERT OR REPLACE INTO lookalikes(song_id, others, at) VALUES(?, ?, ?)",
                         (sid, json.dumps(others, ensure_ascii=False), time.time()))
            ask = self._same_ask(sid)
            if ask:
                self.events.emit("same_ask", **ask)
        return others

    def _same_ask(self, sid):
        """One song's question, without the songs already answered or gone; None (and forgotten) when nothing's left."""
        r = self.store.one("SELECT others FROM lookalikes WHERE song_id = ?", (sid,))
        s = self.store.song(sid)
        if not r or not s:
            self.store.x("DELETE FROM lookalikes WHERE song_id = ?", (sid,))
            return None
        answered = {x["b"] if x["a"] == sid else x["a"]
                    for x in self.store.q("SELECT a, b FROM song_pairs WHERE a = ? OR b = ?", (sid, sid))}
        others = []
        for o in json.loads(r["others"] or "[]"):
            oid = o.get("id")
            if oid == sid or oid in answered:
                continue
            row = self._same_row(oid)
            if row and (self.store.song(oid) or {}).get("same_as") != sid:
                others.append({**row, "how": o.get("how")})
        if not others:
            self.store.x("DELETE FROM lookalikes WHERE song_id = ?", (sid,))
            return None
        return {"id": sid, "title": s.get("title") or "", "artist": s.get("artist") or "",
                "from": "link" if s.get("url") else "file", "others": others}

    def same_pending(self):
        return [a for a in (self._same_ask(r["song_id"]) for r in self.store.q("SELECT song_id FROM lookalikes ORDER BY at")) if a]

    def same_answer(self, a, b, same):
        if not self.store.song(a) or not self.store.song(b):
            raise UserError("That song isn't in your songs any more.")
        songmatch.answer(self.store, a, b, bool(same))
        self._same_ask(a)  # (forgets the question once nothing is left to ask)
        self._same_ask(b)
        self.events.emit("songs")
        self.events.emit("song", id=a)
        return True

    def versions_of(self, id):
        s = self.store.song(id) or {}
        root = s.get("same_as") or id
        rows = self.store.q("SELECT id FROM songs WHERE id = ? OR same_as = ?", (root, root))
        return [x for x in (self._same_row(r["id"]) for r in rows if r["id"] != id) if x]

    # ---------------------------------------------------------------- the whole library
    def dupes_scan(self):
        if SameSongApi._dupes:
            return True  # (already running: its events keep coming)
        job = SameSongApi._dupes = {"stop": threading.Event()}
        threading.Thread(target=self._dupes_run, args=(job,), daemon=True, name="dupes").start()
        return True

    def dupes_stop(self):
        if SameSongApi._dupes:
            SameSongApi._dupes["stop"].set()
        return True

    def _dupes_run(self, job):
        ev = self.events
        try:
            groups = songmatch.scan(self.store, progress=lambda f: ev.emit("dupes", progress=round(f, 3)),
                                    stop=job["stop"].is_set)
            if job["stop"].is_set():
                ev.emit("dupes", stopped=True)
                return
            out = []
            for g in groups:
                rows = [x for x in (self._same_row(sid) for sid in g) if x]
                if len(rows) > 1:
                    out.append(rows)
            ev.emit("dupes", done=True, groups=out)
        except Exception as e:
            log.error("library", "same song scan")
            ev.emit("dupes", error=f"Couldn't look for the same song twice: {e}")
        finally:
            SameSongApi._dupes = None
