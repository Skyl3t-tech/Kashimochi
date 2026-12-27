"""The library: songs and videos, tags, playlists, opening, editing, deleting and resetting a song. The window's API methods (/api/<name>), mixed into server.Api.
"""
import json
import re
import secrets
import subprocess
import threading
import time
import traceback
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import bases
import lang as languages
import media
import scoring
import video as vid
from core.timing import apply_word_times, karaoke_times, mark_guessed, melody_times, melody_times_syllables, snap_to_voice, spread
from features.library import filetags
from infra import fs, log, ops
from plat import P
from infra.errors import UserError
from paths import AUDIO, CLIPS, COVERS, DATA, KARAOKE_DIR, TAKES_DIR, VOCALS_DIR

from . import spotify
from .links import link_key, looks_like_song


def library_file(f):
    """True for a file in one of the library's own folders. On Android the sounds, voices, karaoke versions, clips and
    takes are in the app's media folder, outside DATA (review, 20 Dec: deleting a song freed nothing there)."""
    return any(fs.is_inside(f, d) for d in (DATA, AUDIO, VOCALS_DIR, KARAOKE_DIR, CLIPS, TAKES_DIR, COVERS, vid.VIDEOS))

class LibraryApi:
    def progress(self, sid, step, frac=None, eta=None):
        """Job progress: also kept in memory so a page opened later shows the same bar and time left."""
        self.store.save_song(sid, step=step)
        live = self.live.setdefault(sid, {"started": time.time()})
        live.update(step=step, progress=frac, eta=eta if eta is not None and eta >= 0 else None, at=time.time())
        self.events.emit("song", id=sid, status="working", **live)

    def song_summary(self, s, vocab_cache=None):
        out = dict(s)
        out["cover"] = f"/media/covers/{s['thumb']}" if s.get("thumb") else ""
        try:
            out["tags"] = json.loads(s.get("tags") or "[]")
        except ValueError:
            out["tags"] = []
        out["known"] = None
        if s.get("lang") in languages.LANGUAGES and s.get("status") == "ready":
            L = self.lang(s["lang"])
            cache = vocab_cache if vocab_cache is not None else {}
            if s["lang"] not in cache:
                cache[s["lang"]] = (self.store.vocab(s["lang"]), self.store.in_decks(s["lang"]))
            vocab, decks = cache[s["lang"]]
            out["known"] = scoring.known_share(L, self.store.lines(s["id"]), vocab, decks)
        if s["id"] in self.live and s.get("status") in ("working", "queued"):
            out["live"] = self.live[s["id"]]
        out["cards"] = self.store.one("SELECT COUNT(*) n FROM notes WHERE song_id = ?", (s["id"],))["n"]
        out["no_lyrics"] = self._no_lyrics(s)
        if out["no_lyrics"]:
            out["known"] = None
        out["kara"] = (s.get("kind") or "song") == "song" and bool(self._karaoke_ready(s["id"], s))
        if s["id"] in self.kara:
            out["kara_busy"] = {k: v for k, v in self.kara[s["id"]].items() if k != "stopped"}
        return out

    def songs(self):
        cache = {}
        out = [self.song_summary(s, cache) for s in self.store.q("SELECT * FROM songs ORDER BY COALESCE(opened, created) DESC")]
        try:  # the Processing list in the order songs joined the line (a song tried again or added goes last)
            order = {sid: i for i, sid in enumerate(self.jobs.order())}
            waiting, running = self.jobs.snapshot()
            step = {}
            for sid, name, _ in running + waiting:  # its running step, else the next one (a ready song's timing...)
                step.setdefault(sid, name)
            for x in out:
                if x["id"] in order:
                    x["queue_at"], x["job"] = order[x["id"]], step.get(x["id"])
        except AttributeError:
            pass
        return out

    def add_song(self, url, lang="auto", tags=None, karaoke=False, title="", artist=""):
        """title and artist: the song's own names when they're known better than the video's (from a Spotify list)."""
        url = (url or "").strip()
        if not re.match(r"^https?://", url):
            raise UserError("Paste a link that starts with http:// or https://")
        if spotify.parse(url):  # a Spotify song: the YouTube video that matches it
            it = self._check_spotify(url, *spotify.parse(url))
            if it["kind"] != "song":
                raise UserError(it.get("error") or "Paste a Spotify playlist or album link in Batch links.")
            url, title, artist = it["url"], title or it["title"], artist or it["artist"]
        have = self._library_keys()
        key = link_key(url)
        if key in have:
            sid = have[key]
            if tags:
                self._add_tags(sid, tags)
            if karaoke:
                self._auto_karaoke(sid, force=True)
            return {"id": sid, "existing": True}
        tmp_id = "pending-" + secrets.token_hex(4)
        hint = json.dumps({"title": title, "artist": artist}, ensure_ascii=False) if title else None
        self.store.save_song(tmp_id, url=url, title=title or url, artist=artist or None, hint=hint, lang=lang, status="queued",
                             tags=json.dumps(tags or [], ensure_ascii=False),
                             auto_kara=1 if karaoke else 0,
                             step="Waiting to download..." if self.active else "Starting...")
        self.events.emit("songs")
        self.jobs.submit(tmp_id, "song")
        return {"id": tmp_id}

    def _library_keys(self):
        out = {}
        for r in self.store.q("SELECT id, url FROM songs WHERE COALESCE(kind, 'song') = 'song'"):
            out[r["id"]] = r["id"]
            if r.get("url"):
                out[link_key(r["url"])] = r["id"]
        return out

    def check_links(self, text):
        """Finds every link in the pasted text and looks each one up: a song, a playlist (with its songs),
        or a link that won't work. Marks what's already in the library."""
        urls = list(dict.fromkeys(u.rstrip(").,;]>'\"") for u in re.findall(r"https?://[^\s<>\"']+", text or "")))
        if not urls:
            raise UserError("No links found. Paste one link per line.")
        if len(urls) > 300:
            raise UserError("That's more than 300 links. Add them in a few rounds.")
        with ThreadPoolExecutor(4) as ex:
            items = list(ex.map(self._check_link, urls))
        have = self._library_keys()
        seen = set()
        for it in items:
            for e in ([it] if it["kind"] == "song" else it.get("entries", [])):
                k = e.get("id") or link_key(e["url"])
                e["in_library"] = k in have or link_key(e["url"]) in have
                e["repeat"] = k in seen
                seen.add(k)
        return {"items": items}

    def _check_link(self, url):
        sp = spotify.parse(url)
        if sp:
            return self._check_spotify(url, *sp)
        mix = re.search(r"[?&]list=(RD|UL|LL|WL)", url)  # radio mixes and personal lists: just the one song
        plist = re.search(r"[?&]list=", url) and not mix
        args = [*media.yt(), "-J", "--flat-playlist", "--no-warnings",
                "--yes-playlist" if plist else "--no-playlist", url]
        try:
            code, out, err = media.run(args, timeout=180)
        except subprocess.TimeoutExpired:
            return {"url": url, "kind": "error", "error": "The site took too long to answer."}
        if code != 0:
            return {"url": url, "kind": "error", "error": media.friendly(err)}
        try:
            info = json.loads(out)
        except ValueError:
            return {"url": url, "kind": "error", "error": "The site sent back something unexpected."}
        if info.get("_type") == "playlist":
            entries = []
            for e in info.get("entries") or []:
                if not e:
                    continue
                eurl = e.get("url") or e.get("webpage_url") or ""
                if e.get("ie_key") == "Youtube" or (e.get("id") and "youtube" in (eurl or url)):
                    eurl = f"https://www.youtube.com/watch?v={e['id']}"
                title, artist = media.split_title({**e, "uploader": e.get("uploader") or e.get("channel") or ""})
                gone = (e.get("title") or "").strip("[]").lower() in ("private video", "deleted video") or \
                    e.get("availability") in ("private", "needs_auth", "subscriber_only")
                entries.append({"url": eurl, "id": media.song_id({"extractor_key": e.get("ie_key") or info.get("extractor_key"),
                                                                   "id": e.get("id")}) if e.get("id") else "",
                                "title": (e.get("title") or "").strip("[]") if gone else title, "artist": artist, "duration": e.get("duration") or 0, "unavailable": gone})
            v = re.search(r"[?&]v=([\w-]{11})", url)
            return {"url": url, "kind": "playlist", "title": info.get("title") or "Playlist",
                    "uploader": info.get("uploader") or info.get("channel") or "", "entries": entries,
                    "single": next((e for e in entries if v and e["url"].endswith(v.group(1))), None)}
        title, artist = media.split_title(info)
        return {"url": info.get("webpage_url") or url, "kind": "song", "id": media.song_id(info), "title": title,
                "artist": artist, "duration": info.get("duration") or 0, "lang": info.get("language") or "",
                "music": looks_like_song(info, url), "category": ((info.get("categories") or [""])[0] or "")}

    def _check_spotify(self, url, kind, sid):
        """A Spotify playlist, album or song: its songs, each matched to a YouTube video (Spotify's own audio can't be
        downloaded). Songs with no good match are listed as not found."""
        try:
            info = spotify.read(kind, sid)
        except urllib.error.HTTPError:
            return {"url": url, "kind": "error", "error": "Spotify didn't share this link. Only public playlists, albums and songs can be read."}
        except (urllib.error.URLError, OSError):
            return {"url": url, "kind": "error", "error": "Couldn't reach Spotify. Check the internet connection and try again."}
        except (ValueError, KeyError, TypeError):
            return {"url": url, "kind": "error", "error": "Spotify's page has changed and can't be read. Please report it on GitHub."}
        if not info["tracks"]:
            return {"url": url, "kind": "error", "error": "This Spotify link has no songs."}
        with ThreadPoolExecutor(6) as ex:
            found = list(ex.map(spotify.match, info["tracks"]))
        entries = []
        for t, m in zip(info["tracks"], found):
            entries.append({"url": m["url"] if m else "", "id": media.song_id({"extractor_key": "Youtube", "id": m["id"]}) if m else "",
                            "title": t["title"], "artist": t["artist"], "duration": t["duration"], "unavailable": not m,
                            "not_found": not m, "match": f"{m['title']} · {m['channel']}" if m else "",
                            "hint": {"title": t["title"], "artist": t["artist"]}})
        if kind == "track":
            e = entries[0]
            if e["not_found"]:
                return {"url": url, "kind": "error", "error": f"Couldn't find \"{e['title']}\" on YouTube."}
            return {**e, "kind": "song", "music": True, "source": "spotify"}
        return {"url": url, "kind": "playlist", "title": info["title"], "uploader": info["owner"], "entries": entries,
                "single": None, "source": "spotify", "capped": kind == "playlist" and len(info["tracks"]) >= spotify.EMBED_MAX}

    def add_batch(self, urls, lang="auto", collection="", collection_url=""):
        collection = (collection or "").strip()[:80]
        if collection:
            self.store.x("INSERT OR IGNORE INTO collections VALUES(?,?,?)", (collection, collection_url or "", time.time()))
        added, existing = 0, 0
        for u in urls:  # a link, or {url, title, artist} for a song matched from Spotify
            u = u if isinstance(u, dict) else {"url": u}
            r = self.add_song(u["url"], lang, [collection] if collection else None, title=u.get("title") or "", artist=u.get("artist") or "")
            existing += bool(r.get("existing"))
            added += not r.get("existing")
        self.events.emit("songs")
        return {"added": added, "existing": existing}

    def _tags(self, sid):
        s = self.store.song(sid) or {}
        try:
            return json.loads(s.get("tags") or "[]")
        except ValueError:
            return []

    def _add_tags(self, sid, tags):
        cur = self._tags(sid)
        self.store.save_song(sid, tags=json.dumps(cur + [t for t in tags if t and t not in cur], ensure_ascii=False))
        self.events.emit("songs")

    def set_tags(self, id, tags):
        clean = list(dict.fromkeys(t.strip()[:40] for t in tags if t and t.strip()))
        self.store.save_song(id, tags=json.dumps(clean, ensure_ascii=False))
        self.events.emit("songs")
        return clean

    def tags(self):
        counts = {}
        for r in self.store.q("SELECT tags FROM songs WHERE tags IS NOT NULL AND tags != '[]'"):
            for t in json.loads(r["tags"] or "[]"):
                counts[t] = counts.get(t, 0) + 1
        cols = {r["name"]: r["url"] for r in self.store.q("SELECT * FROM collections")}
        return [{"name": t, "count": n, "playlist": t in cols, "url": cols.get(t, "")}
                for t, n in sorted(counts.items(), key=lambda kv: kv[0].lower())]

    def rename_tag(self, old, new):
        new = (new or "").strip()[:40]
        for r in self.store.q("SELECT id, tags FROM songs WHERE tags LIKE ?", (f"%{json.dumps(old, ensure_ascii=False)[1:-1]}%",)):
            t = json.loads(r["tags"] or "[]")
            if old in t:
                t = [x for x in t if x != old]
                if new and new not in t:
                    t.append(new)
                self.store.save_song(r["id"], tags=json.dumps(t, ensure_ascii=False))
        if new:
            self.store.x("UPDATE OR IGNORE collections SET name = ? WHERE name = ?", (new, old))
        self.store.x("DELETE FROM collections WHERE name = ?", (old,))
        self.events.emit("songs")
        return True

    def _song_files(self, id, s):
        files = [VOCALS_DIR / f"{id}.flac"] + (list(KARAOKE_DIR.glob(f"{id}.*")) if KARAOKE_DIR.exists() else [])
        if s.get("audio"):
            files.append(AUDIO / s["audio"])
        if s.get("video"):
            files.append(vid.VIDEOS / s["video"])
            files += list(vid.VIDEOS.glob(f"{id}.*ios-*.mp4"))  # its copies for iPhones (features/karaoke/ios.py)
        return files

    def delete_song(self, id):
        s = self.store.song(id)
        if not s:
            return True
        files = self._song_files(id, s) + ([COVERS / s["thumb"]] if s.get("thumb") else [])
        ops.run("library.delete_song", id=id, files=[str(f) for f in files])
        return True

    def _delete_song_op(self, id, files):
        """Journalled (infra/ops.py): safe to run again after a stop midway. Files still open (Windows: the video the
        window was playing) are retried in the background, then at the next start."""
        fs.delete_soon([f for f in files if library_file(f)])  # never a file of yours outside the library (F08)
        self.store.delete_song(id)
        self.events.emit("songs")

    def _repair_missing(self):
        """At start: songs whose sound file is gone are only noted (F07). They're listed in the window, which asks what
        to do (missing_songs, missing_fix); nothing is reset or downloaded again by itself."""
        n = len(self.missing_songs())
        if n:
            log.say("library", f"{n} songs have no sound file; the window asks what to do")
            self.events.emit("missing", count=n)

    def missing_songs(self):
        """Songs ready before whose sound file is gone, except the ones you chose to keep as they are."""
        kept = set(self.settings.get("missing_kept") or [])
        out = []
        for s in self.store.q("SELECT id, title, artist, audio, url, kind FROM songs WHERE status = 'ready' AND audio IS NOT NULL"):
            if (s.get("kind") or "song") == "song" and s["id"] not in kept and not (AUDIO / s["audio"]).exists():
                out.append({"id": s["id"], "title": s.get("title") or "", "artist": s.get("artist") or "", "can_download": bool(s.get("url"))})
        return out

    def missing_fix(self, ids, action):
        """What you chose for songs without their sound: "again" (download again, songs from links), "remove" (out of
        the library; cards stay), "keep" (leave them as they are and stop asking)."""
        if action not in ("again", "remove", "keep"):
            raise UserError("Choose what to do with these songs.")
        missing = {s["id"]: s for s in self.missing_songs()}
        ids = [i for i in ids or [] if i in missing]
        done = 0
        for i in ids:
            try:
                if action == "again" and missing[i]["can_download"]:
                    self.reset_song(i)
                elif action == "remove":
                    self.delete_song(i)
                elif action == "keep":
                    self.settings.update({"missing_kept": sorted(set(self.settings.get("missing_kept") or []) | {i})})
                else:
                    continue
                done += 1
            except UserError as e:
                log.say("library", f"missing sound, {action} {i}: {e}")
        self.events.emit("songs")
        return {"done": done, "left": len(self.missing_songs())}

    def reset_song(self, id):
        """Starts a song over, as if it had just been added: its sound, video, lyrics, timings, translations and
        karaoke version are made again. Cards, takes and playlists stay."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        if s.get("status") in ("working", "queued") or id in self.kara:
            raise UserError("Wait until it's done, then start over.")
        if (s.get("kind") or "song") != "song" or not (s.get("url") or s.get("source_path")):
            raise UserError("Only songs added from a link or a file can start over.")
        ops.run("library.reset_song", id=id, files=[str(f) for f in self._song_files(id, s)])
        return True

    def _reset_song_op(self, id, files):
        """Journalled: the files go, the text is cleared and the song is queued again, also after a stop midway."""
        fs.delete_soon([f for f in files if library_file(f)])  # only the library's own files (F08)
        s = self.store.song(id)
        if not s or s.get("status") == "queued":  # deleted since, or already queued again (the start-up queues it)
            return True
        self.store.clear_song_text(id)
        self.store.save_song(id, status="queued", step="Waiting to download..." if s.get("url") else "Waiting to be added...",
                             error="", audio=None, video=None, lyrics_source=None, sync=0, kara_key=0, view=None, position=0,
                             auto_kara=0)
        self.stopped.discard(id)
        self.events.emit("songs")
        self.events.emit("song", id=id, status="queued")
        self.jobs.submit(id, "song")
        return True

    def song(self, id):
        steps = log.Steps()
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        self.store.x("UPDATE songs SET opened = ? WHERE id = ?", (time.time(), id))
        lines = self.store.lines(id)
        if any(l["text"].strip() and not l["segs"] for l in lines) and s.get("lang") not in languages.LANGUAGES:
            for l in lines:  # lyrics of a language not studied yet, made before they got their plain pieces
                l["segs"] = l["segs"] or languages.plain(l["text"])
            self.store.save_lines(id, lines)
        out = {"song": self.song_summary(s), "lines": lines, "words": [], "sections_auto": self._sections_auto(s, lines),
               "audio": self.media_url(s, "audio"), "video": self.media_url(s, "video"),
               "has_transcript": self.store.transcript(id) is not None, "translation": ""}
        steps.mark("lines")
        shown = self._shown(s)
        labels = []
        for i, c in enumerate(shown):
            _, label, trs = self._line_translations({**s, "tr_choice": c}, out["lines"])
            labels.append(label)
            for l, t in zip(out["lines"], trs):
                l["tr" if i == 0 else "tr2"] = t
        if not shown:
            for l in out["lines"]:
                l["tr"] = ""
        out["translation"], out["tr_choice"], out["tr_shown"] = " · ".join(labels), shown[0] if shown else "off", shown
        out["tr_available"] = self._tr_available(s, out["lines"])
        out["tr_providers"] = self._tr_providers()
        out["tr_langs"] = [{"code": c, "name": n, "native": bases.NATIVE[c]} for c, n in bases.BASES.items()
                           if bases.SAME.get(c) != s.get("lang")]
        out["tr_base"] = bases.base_of(self.settings)
        steps.mark("translations")
        kara = self._karaoke_ready(id, s)
        out["karaoke"] = {"ready": bool(kara), "busy": self.kara.get(id)}
        if kara:
            # once made, the song plays from its two parts: the voice's volume makes it the original or the karaoke
            # each file's time in its address: a karaoke version made again (Re-analyze, start over) is a new address,
            # so the window loads it instead of keeping the old one (the guide voice stayed silent until a restart)
            v = lambda f: int((KARAOKE_DIR / f).stat().st_mtime) if (KARAOKE_DIR / f).exists() else 0  # noqa: E731
            out["stems"] = {"music": f"/media/karaoke/{id}.m4a?v={v(f'{id}.m4a')}", "voice": f"/media/karaoke/{id}.voice.m4a?v={v(f'{id}.voice.m4a')}"}
            # Karaoke can be in another key (made once per key); Video and Audio stay in the song's own key
            key = int(s.get("kara_key") or 0)
            if key and self._key_ready(id, key):
                tag = self._key_tag(key)
                vf = KARAOKE_DIR / f"{id}{tag}.voice.m4a"
                out["stems_key"] = {"music": f"/media/karaoke/{id}{tag}.m4a?v={v(f'{id}{tag}.m4a')}",
                                    "voice": f"/media/karaoke/{id}{tag}.voice.m4a?v={int(vf.stat().st_mtime)}"}
        out["karaoke"]["key"] = int(s.get("kara_key") or 0) if kara else 0
        out["karaoke_view"] = bool(kara) and s.get("view") == "karaoke"
        if out["karaoke_view"] and id not in self.kara:
            k = out["karaoke"]["key"]
            if k and not self._key_ready(id, k):  # its key isn't made (yet, or anymore): make it first, it loads when ready
                self.key_want[id] = k
                self._queue_keys(id, [k], first=True)
            self._queue_keys(id, [k + 1, k - 1] + ([1, -1, 2, -2] if k == 0 else []))
        steps.mark("karaoke")
        if s.get("lang") in languages.LANGUAGES and out["lines"]:
            out["words"] = self.pick_words(s, out["lines"])
            steps.mark("words")
            self._word_forms(s, out["lines"], out["words"])  # as written in its first line (the stand-out words list)
        steps.mark("word forms")
        try:
            heard = self.store.transcript(id) or []
            karaoke_times(out["lines"], heard)
            keep = {} if spread(heard) else self._heard_kept(s, out["lines"])  # lyrics you gave keep what the transcription heard (F18)
            self._apply_alignment(id, out["lines"])
            (melody_times_syllables if s.get("lang") == "en" else melody_times)(out["lines"], self._melody_notes(id))
            self._keep_heard(out["lines"], keep)
            snap_to_voice(out["lines"], self._voice_gaps(id))  # nothing starts where nobody sings (F17)
            apply_word_times(out["lines"], self.store.word_times(id))
            if spread(heard) or (not heard and self.settings.get("android_setup")):
                mark_guessed(out["lines"])
            if not heard and self.settings.get("karaoke") and s.get("audio") and s.get("status") == "ready" and out["lines"]:
                self._queue_timing(id)  # lyrics from subtitles or pasted: listen once in the background for word timings
        except Exception:
            traceback.print_exc()
        out["song"]["sync"] = s.get("sync") or 0
        if id in self.vdl:
            out["vdl"] = {k: self.vdl[id].get(k) for k in ("progress", "eta")}
        steps.mark("timing")
        steps.done("song")
        return out

    def set_view(self, id, view):
        """Study a song with its video or with the sound only."""
        self.store.save_song(id, view=view if view in ("audio", "karaoke") else "video")
        return True

    def save_position(self, id, t):
        """Where you were in the song or clip, to pick up from there next time."""
        self.store.x("UPDATE songs SET position = ? WHERE id = ?", (round(float(t or 0), 2), id))
        return True

    def set_language(self, id, lang):
        if lang not in languages.LANGUAGES and lang not in languages.OTHER and lang != "auto":
            raise UserError("Pick a language from the list.")
        self.store.save_song(id, lang=lang, lang_unsure=0)  # the person said (F13)
        self.analyze(id)
        return self.song(id)

    def update_song(self, id, title=None, artist=None, genre=None, title_native=None, artist_native=None):
        fields = {k: v.strip() for k, v in (("title", title), ("artist", artist), ("genre", genre),
                                            ("title_native", title_native), ("artist_native", artist_native)) if v is not None}
        if fields.get("title") == "":
            fields.pop("title")  # a song always keeps a main title
        self.store.save_song(id, **fields)
        self.events.emit("songs")
        filetags.write_soon(P, self.store, id)  # the names in the library's sound file too (File Explorer)
        return True

    def romanize_names(self, id, title="", artist=""):
        """The title and artist written in the alphabet, from how they're written in the song's native script."""
        s = self.store.song(id) or {}
        code = s.get("lang") or ""
        if code not in languages.LANGUAGES:
            return {"title": "", "artist": ""}
        L = self.lang(code)

        def rom(t):
            t = (t or "").strip()
            if not t or not re.search(r"[^\x00-\u024f]", t):
                return t  # already in the alphabet
            try:
                r = L.romanize(t) or ""
            except Exception:
                return ""
            r = re.sub(r"\s+", " ", r).strip()
            r = re.sub(r"\s+([,.!?)\]」』])", r"\1", re.sub(r"([(\[「『])\s+", r"\1", r))
            if code == "zh":  # names are usually written without tone marks
                r = "".join(c for c in unicodedata.normalize("NFD", r) if unicodedata.category(c) != "Mn").replace("u\u0308", "ü")
            small = {"no", "wa", "ga", "wo", "o", "ni", "de", "to", "e", "mo", "ka", "ya", "he"} if code == "ja" else set()
            return " ".join(w if i and w in small else w[:1].upper() + w[1:] for i, w in enumerate(r.split(" ")))
        return {"title": rom(title), "artist": rom(artist)}

    def find_genre(self, id, title=None, artist=None):
        """The song's genre from Wikidata (CC0, F22: genre.py), by the native names first, then the alphabet ones.
        None when nothing matches. (Apple's iTunes Search was asked after it until 2.0: dropped, decision D6, since
        its terms tie the data to promoting the store.)"""
        import genre
        s = self.store.song(id) or {}
        names = [(s.get("title_native"), s.get("artist_native") or s.get("artist")), (title or s.get("title"), artist or s.get("artist"))]
        for t, a in dict.fromkeys(((t or "").strip(), (a or "").strip()) for t, a in names):
            if t and not t.startswith("http"):
                g = genre.wikidata_genre(t, a, s.get("lang") or "")
                if g:
                    return g
        return None

    def _set_genre(self, sid, g):
        """A genre found for a song: kept, and added to its tags."""
        self.store.save_song(sid, genre=g, genre_tagged=1)
        self._add_tags(sid, [g])

    def find_missing_genres(self):
        """Looks up the genre of every song that has none, and adds it to the song's tags (in the background)."""
        ids = [r["id"] for r in self.store.q("SELECT id FROM songs WHERE COALESCE(kind, 'song') = 'song' AND status = 'ready' "
                                              "AND COALESCE(genre, '') = ''")]

        def work():
            found = 0
            for sid in ids:
                g = self.find_genre(sid)
                if g:
                    self._set_genre(sid, g)
                    found += 1
            self.events.emit("songs")
            self.events.emit("genres", done=True, found=found, total=len(ids))
        threading.Thread(target=work, daemon=True).start()
        return len(ids)

    def playlists(self):
        out = []
        for r in self.store.q("SELECT * FROM playlists ORDER BY created DESC"):
            out.append({"id": r["id"], "name": r["name"], "songs": json.loads(r["songs"] or "[]"), "created": r["created"]})
        return out

    def playlist_save(self, name, songs=None, id=None):
        name = (name or "").strip() or "Playlist"
        songs = [x for x in dict.fromkeys(songs or [])]
        if id:
            self.store.x("UPDATE playlists SET name = ?, songs = ? WHERE id = ?", (name, json.dumps(songs), id))
            return id
        self.store.x("INSERT INTO playlists(name, songs, created) VALUES(?, ?, ?)", (name, json.dumps(songs), time.time()))
        return self.store.one("SELECT MAX(id) id FROM playlists")["id"]

    def playlist_add(self, id, song):
        p = next((x for x in self.playlists() if x["id"] == id), None)
        if not p:
            raise UserError("This playlist is gone.")
        if song not in p["songs"]:
            p["songs"].append(song)
            self.playlist_save(p["name"], p["songs"], id)
        return True

    def playlist_delete(self, id):
        self.store.x("DELETE FROM playlists WHERE id = ?", (id,))
        return True

    def song_meta(self, id, values):
        """The Studio's notes on a song: tempo, first beat (bar 1), key, outro (seconds, or None), sections [{t, name}],
        meter ("4/4"), grid division ("1/16", "1/8T"…), swing (0-1), tempo changes [{t, bpm}], melody tidying {…}."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song is no longer in the library.")
        out = {}
        for k in ("bpm", "beat0", "outro"):
            if k in values:
                out[k] = None if values[k] is None else round(float(values[k]), 3)
        if "key" in values:
            out["song_key"] = values["key"] or None
        if "meter" in values:
            out["meter"] = str(values["meter"] or "4/4")[:6]
        if "division" in values:
            out["grid_div"] = str(values["division"] or "1/16")[:6]
        if "swing" in values:
            out["swing"] = max(0.0, min(1.0, float(values["swing"] or 0)))
        if "tempos" in values:
            out["tempos"] = json.dumps(sorted(({"t": round(float(x["t"]), 3), "bpm": round(max(20.0, min(300.0, float(x["bpm"]))), 2)}
                                               for x in values["tempos"] or []), key=lambda x: x["t"]))
        if "tidy" in values:
            out["tidy"] = json.dumps(values["tidy"] or {})
        if "sections" in values:
            secs = sorted(({"t": round(float(x["t"]), 2), "name": str(x.get("name") or "")[:40]} for x in values["sections"] or []),
                          key=lambda x: x["t"])
            out["sections"] = json.dumps(secs, ensure_ascii=False)
        if out:
            self.store.save_song(id, **out)
        return True
