"""KM remote, the karaoke party (see __init__.py): the window's API methods (/api/party_*), mixed into server.Api, and
the guests' own calls (party_call), which only the phones' server (httpd.LanHandler) makes, for a guest it knows.
"""
import json
import re
import secrets
import threading
import time

import media
from infra.errors import UserError
from infra.routes import check_args

from . import FEATURE
from ..phone.api import lan_addresses, new_code, same_code

MAX_GUESTS = 40
SEARCH_SECS = 60


class PartyApi:
    _party = None  # {"code", "started", "guests": {key: {"name", "joined", "seen"}}, "now": song id}
    _party_lock = threading.Lock()

    # ------------------------------------------------------------------ the computer (Karaoke › Queue › Party)
    def party_start(self):
        """Starts a party: the phones' server comes on (if it wasn't), and a code any phone can join with."""
        try:
            self._lan_up(True)
        except OSError as e:
            raise UserError(f"Couldn't open the connection for phones: {e}")
        with self._party_lock:
            if not self._party:
                self._queue_untag()  # (names left by an earlier party)
                self._party = {"code": new_code(), "started": time.time(), "guests": {}, "now": None}
        self.events.emit("party")
        return self.party_status()

    def party_stop(self):
        """Ends the party: every guest is signed out. The phones' server stays only if Settings › Your phone is on."""
        with self._party_lock:
            self._party = None
        self._queue_untag()
        if not self.settings.get("phone_on"):
            self._lan_up(False)
        self.events.emit("party")
        return self.party_status()

    def party_status(self):
        p = self._party
        if not p or not self._lan:
            return {"on": False}
        port = self._lan.server_address[1]
        urls = [f"http://{a}:{port}/party.html" for a in lan_addresses(refresh=True)]  # (asked often)
        return {"on": True, "code": p["code"], "urls": urls, "join": [f"{u}?code={p['code']}" for u in urls],
                "guests": sorted((g["name"] for g in p["guests"].values()), key=str.lower)}

    def party_now(self, id=None, skip=None):
        """The song being sung now (the window tells it as a song starts), shown on the guests' phones, and whether its
        skip button shows ('intro': Skip the intro, 'break': Skip to the next line; None: nothing to skip)."""
        if self._party:
            self._party["now"] = id
            self._party["skip"] = skip if skip in ("intro", "break") else None
        return True

    PLAYER_KEYS = {"playing": bool, "t": float, "dur": float, "rate": float, "guide": float, "music": float, "key": int,
                   "mic": bool, "subsz": float, "full": bool, "step": float}

    def party_player(self, **st):
        """The Sing page's player as it is now (the window sends it every second or so while a party is on): shown on
        the guests' control bar, which moves its time on by itself in between."""
        if self._party:
            clean = {}
            for k, kind in self.PLAYER_KEYS.items():
                try:
                    clean[k] = kind(st[k]) if k in st and st[k] is not None else None
                except (TypeError, ValueError):
                    clean[k] = None
            self._party["player"] = {**clean, "at": time.time()}
        return True

    def _party_on(self):
        return bool(self._party)

    # ------------------------------------------------------------------ guests (httpd.LanHandler)
    def _party_join(self, code, name):
        """A guest with the party's code and a name tag: a key of its own, good until the party ends. None if not."""
        p = self._party
        name = re.sub(r"\s+", " ", str(name or "")).strip()[:24]
        if not p or not name or not same_code(code, p["code"]):
            return None
        with self._party_lock:
            if len(p["guests"]) >= MAX_GUESTS:
                return None
            key = secrets.token_urlsafe(24)
            p["guests"][key] = {"name": name, "joined": time.time(), "seen": time.time()}
        self.events.emit("party", joined=name)  # (the window says hello: parts/party-host.js)
        return key

    def _party_guest(self, key):
        """The guest's name tag for a key, or None (no party, or not one of its guests)."""
        p = self._party
        g = p and key and p["guests"].get(key)
        if not g:
            return None
        g["seen"] = time.time()
        return g["name"]

    GUEST_CALLS = tuple(FEATURE["guest"])  # listed in the manifest (the app's queue menu uses them too)

    def party_call(self, key, call, args):
        """A guest's call: one of GUEST_CALLS, with the name tag the computer knows for its key (never one it sends)."""
        name = self._party_guest(key)
        if not name:
            raise UserError("The party has ended, or this phone isn't in it.")
        if call not in self.GUEST_CALLS:
            raise UserError("Not something a guest can do.")
        fn = getattr(self, f"_guest_{call}")
        args = {k: v for k, v in (args or {}).items() if k in ("id", "to", "q", "url", "title", "tag", "semi", "pl", "plname", "what", "value")}
        try:
            check_args(args)
        except ValueError as e:
            raise UserError(f"Not something a guest can do ({e}).")
        return fn(name, key=key, **args)

    # the queue: Settings' kara_queue (song ids, in order) and who added each (kara_queue_by: {id: name tag})
    def _queue(self):
        return list(self.settings.get("kara_queue") or []), dict(self.settings.get("kara_queue_by") or {})

    def _queue_untag(self):
        """The queue's guests are gone: its songs stay, without their names."""
        if self.settings.get("kara_queue_by"):
            self._queue_save(self._queue()[0], {})

    def _queue_save(self, q, by):
        by = {k: v for k, v in by.items() if k in q}
        self.settings.update({"kara_queue": q, "kara_queue_by": by})
        self.events.emit("queue", queue=q, by=by)

    def _queue_rename(self, old, new):
        """A song downloaded from a link gets its real id: its place in the queue goes with it (processing)."""
        q, by = self._queue()
        if old not in q:
            return
        q = [new if x == old else x for x in q]
        q = [x for i, x in enumerate(q) if x not in q[:i]]
        if old in by:
            by.setdefault(new, by.pop(old))
        self._queue_save(q, by)

    def _song_row(self, s):
        sid = s["id"]
        live = self.live.get(sid) or {}
        busy = self.kara.get(sid)  # its karaoke version being made (after the download)
        kara = (s.get("kind") or "song") == "song" and bool(self._karaoke_ready(sid, s))
        status = "ready" if kara else "downloading" if s.get("status") in ("working", "queued") else \
            "failed" if s.get("status") == "failed" else "making"
        return {"id": sid, "title": s.get("title_native") or s.get("title") or "", "artist": s.get("artist_native") or s.get("artist") or "",
                "latin": " ".join(x for x in (s.get("title_latin"), s.get("artist_latin")) if x),
                "cover": f"/media/covers/{s['thumb']}" if s.get("thumb") else "", "status": status, "key": s.get("kara_key") or 0,
                "step": (busy or live).get("step") or "" if status != "ready" else "",
                "progress": (busy or live).get("progress") if status != "ready" else None}

    def _guest_state(self, name, key=None):
        p = self._party
        q, by = self._queue()
        rows = []
        for sid in q:
            s = self.store.song(sid)
            if s:
                rows.append({**self._song_row(s), "by": by.get(sid, "")})
        now = p and p.get("now") and self.store.song(p["now"])
        st = self.settings
        pl = p and p.get("player")
        if pl:  # how long ago the computer said it, so the phone moves the time on from there
            pl = {**pl, "age": round(time.time() - pl["at"], 2)}
        return {"name": name, "queue": rows, "now": self._song_row(now) if now else None, "skip": p and p.get("skip"), "player": pl,
                "look": {"palette": st.get("palette"), "theme": st.get("theme"), "accent": st.get("accent_custom") or ""}}

    def _guest_library(self, name, key=None):
        """Every song of the library (not clips), newest first."""
        rows = self.store.q("SELECT * FROM songs WHERE COALESCE(kind, 'song') = 'song' AND status != 'failed' ORDER BY COALESCE(opened, created) DESC")
        return [self._song_row(dict(s)) for s in rows]

    def _guest_add(self, name, id=None, key=None):
        s = self.store.song(id or "")
        if not s or (s.get("kind") or "song") != "song":
            raise UserError("That song isn't in the library.")
        q, by = self._queue()
        if id in q:
            raise UserError("It's already in the queue.")
        q.append(id)
        by[id] = name
        self._queue_save(q, by)
        if not self._karaoke_ready(id, s) and s.get("status") == "ready" and id not in self.kara:
            self._auto_karaoke(id, force=True)  # its karaoke version, made in the background
        return self._guest_state(name)

    def _guest_remove(self, name, id=None, key=None):
        q, by = self._queue()
        if id in q:
            q.remove(id)
            self._queue_save(q, by)
        return self._guest_state(name)

    def _guest_move(self, name, id=None, to=None, key=None):
        q, by = self._queue()
        if id in q:
            q.remove(id)
            q.insert(max(0, min(len(q), int(to or 0))), id)
            self._queue_save(q, by)
        return self._guest_state(name)

    def _guest_rename(self, name, tag=None, key=None):
        """A new name tag (the songs this guest added keep the old one)."""
        new = re.sub(r"\s+", " ", str(tag or "")).strip()[:24]
        if new and self._party and key in self._party["guests"]:
            self._party["guests"][key]["name"] = new
            self.events.emit("party")
        return self._guest_state(new or name)

    def _guest_search(self, name, q=None, key=None):
        return self.queue_search(q)

    def queue_search(self, q=None):
        """The queue's search (a guest's phone, and the queue panel beside the song being sung): YouTube results for a search (yt-dlp, about 8): title, channel, length, picture, link."""
        q = re.sub(r"\s+", " ", str(q or "")).strip()[:120]
        if len(q) < 2:
            return []
        code, out, err = media.run([*media.yt(), "-J", "--flat-playlist", "--no-warnings", f"ytsearch8:{q}"], timeout=SEARCH_SECS)
        if code != 0:
            raise UserError(media.friendly(err))
        try:
            entries = json.loads(out).get("entries") or []
        except ValueError:
            raise UserError("YouTube sent back something unexpected. Try again in a moment.")
        found = []
        for e in entries:
            vid = e.get("id")
            if not vid or e.get("live_status") == "is_live":
                continue
            thumbs = e.get("thumbnails") or []
            found.append({"url": f"https://www.youtube.com/watch?v={vid}", "title": e.get("title") or "",
                          "channel": e.get("channel") or e.get("uploader") or "", "duration": e.get("duration") or 0,
                          "thumb": (thumbs[-1].get("url") if thumbs else "") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"})
        return found

    def _guest_add_link(self, name, url=None, title=None, key=None):
        self._queue_link(url, name)
        return self._guest_state(name)

    def queue_add_link(self, url):
        """The same from the computer's own queue panel."""
        return self._queue_link(url)

    def _queue_link(self, url, name=None):
        """A YouTube song not in the library: downloaded and made into a karaoke version in the background, and in the
        queue at once (it's sung once it's ready)."""
        url = str(url or "")
        if not re.match(r"^https://(www\.|m\.)?(youtube\.com/watch\?v=|youtu\.be/)[\w\-]{6,}", url):
            raise UserError("Only YouTube links can be added here.")
        r = self.add_song(url, karaoke=True)
        sid = r["id"]
        q, by = self._queue()
        if sid not in q:
            q.append(sid)
        if name:
            by[sid] = name
        self._queue_save(q, by)
        return {"id": sid}

    # the app's queue menu (Karaoke › the queue's ⋯): play next, sing now, the key, a playlist
    def _guest_next(self, name, id=None, key=None):
        """Plays next: to the top of the queue (added from the library if it wasn't in it)."""
        if id not in self._queue()[0]:
            self._guest_add(name, id=id)
        return self._guest_move(name, id=id, to=0)

    def _guest_sing(self, name, id=None, key=None):
        """Sing now: the computer starts it (the window opens it, parts/party-host.js)."""
        s = self.store.song(id or "")
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Its karaoke version isn't ready yet.")
        q, by = self._queue()
        if id in q:
            q.remove(id)
            self._queue_save(q, by)
        self.events.emit("party_sing", id=id)
        return self._guest_state(name)

    def _guest_key(self, name, id=None, semi=0, key=None):
        r = self.set_key(id, semi)
        return {"key": r.get("key", semi), "ready": bool(r.get("ready")), "state": self._guest_state(name)}

    def _guest_playlists(self, name, key=None):
        return [{"id": p["id"], "name": p["name"], "n": len(p["songs"]), "songs": p["songs"]} for p in self.playlists()]

    def _guest_playlist_add(self, name, id=None, pl=None, key=None):
        self.playlist_add(int(pl), id)
        return True

    def _guest_playlist_new(self, name, id=None, plname=None, key=None):
        self.playlist_save(str(plname or "")[:60], [id] if id else [])
        return True

    def _guest_skip(self, name, key=None):
        """The Sing page's skip button, pressed from a phone: past the intro, or a long break, to the next line."""
        if self._party and self._party.get("skip"):
            self.events.emit("party_skip")
        return self._guest_state(name)

    CONTROLS = ("pp", "restart", "seek", "guide", "music", "speed", "key", "mic", "subsz", "back", "fwd", "stepsize")

    def _guest_control(self, name, what=None, value=None, key=None):
        """The Sing page's control bar from a phone (play or pause, from the start, a time, the sound, the key, the
        microphone, the lyrics' size): done by the window (parts/party-host.js)."""
        if what not in self.CONTROLS:
            raise UserError("Not a control.")
        try:
            value = float(value) if value is not None else None
        except (TypeError, ValueError):
            value = None
        self.events.emit("party_ctl", what=what, value=value)
        return True
