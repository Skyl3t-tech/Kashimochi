"""Videos and study clips: a song's video, opening a video source, cutting clips from it, and frames for lines. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import re
import secrets
import subprocess
import threading
import time
import traceback
import urllib.request
from pathlib import Path

import lang as languages
import media
import video as vid
from core.fmt import fmt_clock
from infra import fs
from infra.plain import plain
from infra.errors import UserError
from infra.routes import caller
from paths import AUDIO, COVERS, NO_WINDOW



def drop_old_video(old):
    """A song's previous video, once a new one replaced it: deleted only when it's the library's own copy. A song added
    from your own video left where it is names that file by its full path: it is never deleted (review, 22 Dec)."""
    if old and fs.is_inside(vid.VIDEOS / old, vid.VIDEOS):
        fs.delete_soon([vid.VIDEOS / old])
        return True
    return False

class VideoApi:
    def _download_song_video(self, sid, url, report=None):
        """The song's video; "" when it can't be had (the song then carries on with the sound only).
        report(fraction, seconds left): progress for a song already in the library."""
        vid.VIDEOS.mkdir(parents=True, exist_ok=True)
        dest = vid.VIDEOS / f"{sid}.mp4"
        height = int(self.settings.get("video_quality") or 720)
        if not report:
            self.progress(sid, "Downloading the video...", 0.05)
            report = lambda f, eta: self.progress(sid, "Downloading the video...", 0.05 + 0.15 * f, eta)  # noqa: E731
        try:
            vid.download_video(url, dest, height, report, lambda p: self.active.__setitem__(sid, p))
            return dest.name if dest.exists() else ""
        except media.MediaError:
            traceback.print_exc()
            return ""
        finally:
            self.active.pop(sid, None)

    def add_video(self, id):
        """Downloads the video for a song added with its sound only."""
        s = self.store.song(id)
        if not s or not s.get("url") or s.get("kind") == "video":
            raise UserError("This song has no link to download a video from.")

        if id in self.vdl:
            return True
        self.vdl[id] = {"progress": 0, "eta": None, "part": 0, "last": 0}

        def report(f, eta):
            # yt-dlp fetches the picture, then the sound: two runs from 0 to 100 %, the picture being most of it
            st = self.vdl.get(id)
            if st is None:
                return
            if f + 0.3 < st["last"]:
                st["part"] = 1
            st["last"] = f
            total = 0.88 * f if st["part"] == 0 else 0.88 + 0.12 * f
            st["progress"] = max(st["progress"], total)
            st["eta"] = None if eta is None or eta < 0 else eta + (5 if st["part"] == 0 else 0)
            self.events.emit("vdl", id=id, progress=st["progress"], eta=st["eta"])

        def work():
            self.events.emit("vdl", id=id, progress=0, eta=None)
            try:
                name = self._download_song_video(id, s["url"], report)
            finally:
                stopped = self.vdl.pop(id, {}).get("stopped")
            if stopped:
                fs.delete(vid.VIDEOS / f"{id}.mp4")
                self.events.emit("vdl", id=id, stopped=True)
                return
            if name:
                self.store.save_song(id, video=name, view="video")
                self.events.emit("song", id=id, status="video-ready")
            else:
                self.events.emit("song", id=id, status="video-failed")
        threading.Thread(target=work, daemon=True).start()
        return True

    # ------------------------------------------------------------ the music video for a song
    # For a song whose video is only its cover art, a lyric video or nothing: its music video, found on YouTube, plays
    # muted under the song. The song's own sound and timings stay; the video is lined up with the song by their sounds
    # (song time + offset = video time, part by part when the video adds scenes or pauses).
    MV_GOOD = ("mv", "m v", "music video", "official video", "뮤직비디오", "ミュージックビデオ", "官方mv", "官方 mv")
    MV_NOT = ("lyric", "lyrics", "audio", "live", "dance practice", "cover", "reaction", "teaser", "karaoke", "instrumental",
              "sped up", "slowed", "fancam", "behind", "making", "shorts", "8d", "1 hour", "loop")

    def mv_search(self, id):
        """Music videos for a song: YouTube results, the likeliest first."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library any more.")
        title, artist = s.get("title") or "", s.get("artist") or ""
        code, out, err = media.run([*media.yt(), "-J", "--flat-playlist", "--no-warnings", f"ytsearch10:{artist} {title} MV"], timeout=90)
        if code != 0:
            raise UserError(media.friendly(err))
        try:
            entries = [e for e in (json.loads(out).get("entries") or []) if e and e.get("id")]
        except ValueError:
            raise UserError("YouTube sent back something unexpected. Try again in a moment.")
        cur = re.search(r"[?&]v=([\w-]{11})|youtu\.be/([\w-]{11})", s.get("url") or "")
        cur = cur and (cur.group(1) or cur.group(2))

        def norm(x):
            return re.sub(r"[^\w]+", " ", (x or "").lower()).strip()

        def score(e):
            t, ch = f" {norm(e.get('title'))} ", norm(e.get("channel") or e.get("uploader"))
            v = 0
            v += 3 if any(f" {w} " in t for w in self.MV_GOOD) else 0
            v += 2 if norm(title) and norm(title) in t else 0
            v += 1 if norm(artist) and (norm(artist) in t or norm(artist) in ch) else 0
            v -= 4 if ch.endswith(" topic") else 0
            v -= sum(3 for w in self.MV_NOT if f" {w} " in t and f" {w} " not in f" {norm(title)} ")
            d = e.get("duration") or 0
            if d and s.get("duration"):
                v -= 2 if d < s["duration"] - 15 else 0  # shorter than the song: a teaser or a cut
            return v
        ranked = sorted(entries, key=score, reverse=True)
        return [{"id": e["id"], "url": f"https://www.youtube.com/watch?v={e['id']}", "title": e.get("title") or "",
                 "channel": e.get("channel") or e.get("uploader") or "", "duration": e.get("duration") or 0,
                 "thumb": f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg", "current": e["id"] == cur,
                 "likely": score(e) >= 4} for e in ranked]

    def _mv_sound(self, path):
        import numpy as np
        import analysis as A
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", str(A.SR),
                            "-f", "f32le", "-"], capture_output=True, timeout=900, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        return np.frombuffer(p.stdout, np.float32)

    def mv_use(self, id, url):
        """Downloads this music video for the song and lines it up with the song's sound (in the background; the
        song page shows the download like Download the video)."""
        if not re.match(r"^https?://", url or "", re.I):
            raise UserError("Paste a link that starts with http:// or https://")
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("This song has no sound yet.")
        if id in self.vdl:
            return True
        self.vdl[id] = {"progress": 0, "eta": None, "part": 0, "last": 0}

        def report(f, eta):
            st = self.vdl.get(id)
            if st is None:
                return
            if f + 0.3 < st["last"]:
                st["part"] = 1
            st["last"] = f
            st["progress"] = max(st["progress"], 0.8 * f if st["part"] == 0 else 0.8 + 0.1 * f)
            st["eta"] = None if eta is None or eta < 0 else eta
            self.events.emit("vdl", id=id, progress=st["progress"], eta=st["eta"])

        def work():
            import analysis as A
            tmp = vid.VIDEOS / f"{id}-mv.mp4"
            vid.VIDEOS.mkdir(parents=True, exist_ok=True)
            self.events.emit("vdl", id=id, progress=0, eta=None)
            note = ""
            try:
                vid.download_video(url, tmp, int(self.settings.get("video_quality") or 720), report,
                                   lambda p: self.active.__setitem__("mv:" + id, p))  # (its own key: not the song's steps)
                if self.vdl.get(id, {}).get("stopped"):
                    raise media.MediaError("stopped")
                self.events.emit("vdl", id=id, progress=0.92, eta=None, step="Lining the video up with the song…")
                m = A.align_offset(self._mv_sound(AUDIO / s["audio"]), self._mv_sound(tmp))
                if not m or m["clear"] < 10:
                    fs.delete(tmp)
                    self.events.emit("song", id=id, status="video-failed",
                                     message="This video's sound doesn't match the song, so it wasn't used. Try another one.")
                    return
                old, name = s.get("video"), f"{id}-mv{int(time.time())}.mp4"  # a new name: the window may still hold the old one
                fs.move(tmp, vid.VIDEOS / name)
                self.store.save_song(id, video=name, view="video", video_map=json.dumps(m["map"]))
                drop_old_video(old)
                if len(m["map"]) > 1:
                    note = "The video adds scenes the song doesn't have; the picture skips them to stay with the music."
                self.events.emit("song", id=id, status="video-ready", message=note)
            except Exception:  # (any failure: the window is told, not only a download's)
                traceback.print_exc()
                fs.delete(tmp)
                if not self.vdl.get(id, {}).get("stopped"):
                    self.events.emit("song", id=id, status="video-failed")
            finally:
                self.active.pop("mv:" + id, None)
                if self.vdl.pop(id, {}).get("stopped"):
                    self.events.emit("vdl", id=id, stopped=True)
        threading.Thread(target=work, daemon=True).start()
        return True

    def stop_video(self, id):
        if id in self.vdl:
            self.vdl[id]["stopped"] = True
            p = self.active.get("mv:" + id) or self.active.get(id)
            if p:
                try:
                    p.kill()
                except Exception:
                    pass
        return True

    def _source(self, sid):
        r = self.store.one("SELECT * FROM sources WHERE id = ?", (sid,))
        if not r:
            raise UserError("This video source is gone. Open it again.")
        for k in ("subs", "audio", "extra"):
            r[k] = json.loads(r[k] or "[]" if k != "extra" else r[k] or "{}")
        return r

    def _save_source(self, sid, **f):
        for k in ("subs", "audio", "extra"):
            if k in f and not isinstance(f[k], str):
                f[k] = json.dumps(f[k], ensure_ascii=False)
        if not self.store.one("SELECT id FROM sources WHERE id = ?", (sid,)):
            self.store.x("INSERT INTO sources(id, created) VALUES(?, ?)", (sid, time.time()))
        cols = ", ".join(f"{k} = ?" for k in f)
        self.store.x(f"UPDATE sources SET {cols} WHERE id = ?", (*f.values(), sid))

    def _src_progress(self, sid, step, frac=None, eta=None):
        live = self.live.setdefault("src:" + sid, {"started": time.time()})
        live.update(step=step, progress=frac, eta=eta if eta is not None and eta >= 0 else None, at=time.time())
        self._save_source(sid, step=step)
        self.events.emit("source", id=sid, status="working", **live)

    def source_open(self, kind, ref):
        """Starts getting a video ready to cut clips from. kind: link or file."""
        ref = (ref or "").strip().strip('"')
        if kind == "link" and not re.match(r"^https?://", ref):
            raise UserError("Paste a link that starts with http:// or https://")
        if kind == "file" and not Path(ref).is_file():
            raise UserError("That file doesn't exist.")
        sid = "src-" + secrets.token_hex(5)
        self._save_source(sid, kind=kind, ref=ref, title=Path(ref).stem if kind == "file" else ref, status="working",
                          step="Starting...", subs=[], audio=[], extra={})
        self.jobs.submit(sid, "source")
        return {"id": sid}

    def source(self, id):
        r = self._source(id)
        r["live"] = self.live.get("src:" + id)
        if r.get("preview"):
            r["preview_url"] = self._media_url(r["preview"])
        return r

    def _media_url(self, path):
        p = Path(path)
        if p.parent == vid.SOURCES:
            return f"/media/sources/{urllib.parse.quote(p.name)}"
        tok = self.local_tokens.get(str(p))
        if not tok:
            tok = secrets.token_hex(8)
            self.local_tokens[str(p)] = tok
            self.local_files[tok] = str(p)
        return f"/media/local/{tok}{p.suffix.lower()}"

    def _job_source(self, sid):
        r = self._source(sid)
        try:
            if r["kind"] == "link":
                self._src_progress(sid, "Reading the link...")
                info = vid.link_info(r["ref"])
                subs = vid.link_sub_choices(info)
                self._save_source(sid, title=info.get("title") or r["ref"], duration=info.get("duration") or 0, subs=subs,
                                  extra={"url": info.get("webpage_url") or r["ref"], "thumb": info.get("thumbnail", ""),
                                         "language": info.get("language") or ""})
                self._src_progress(sid, "Downloading a preview to pick from...", 0)
                try:
                    path = vid.download_link_preview(r["ref"], sid, lambda f, eta: self._src_progress(
                        sid, "Downloading a preview to pick from...", f, eta), lambda p: self.active.__setitem__("src:" + sid, p))
                finally:
                    self.active.pop("src:" + sid, None)
                p = Path(path) if Path(path).is_absolute() else vid.SOURCES / Path(path).name
                self._save_source(sid, preview=str(p), playable=1)
            elif r["kind"] == "file":
                self._src_progress(sid, "Reading the file...")
                info = vid.probe(r["ref"])
                subs = vid.sidecar_subs(r["ref"]) + [
                    {"kind": "embedded", "n": x["n"], "lang": x["lang"], "label": f"Built in: {x['lang'] or 'unknown'} ({x['codec']})",
                     "auto": False} for x in info["subs"] if x["text"]]
                ext = Path(r["ref"]).suffix.lower()
                playable = ext in vid.PLAYABLE and info["video"] and info["video"][0]["codec"] in ("h264", "vp9", "av1", "vp8")
                self._save_source(sid, duration=info["duration"], subs=subs, audio=info["audio"],
                                  preview=r["ref"] if playable else "", playable=1 if playable else 0)
            self._save_source(sid, status="ready", step="")
            self.live.pop("src:" + sid, None)
            self.events.emit("source", id=sid, status="ready")
        except (UserError, media.MediaError) as e:
            self._save_source(sid, status="failed", error=str(e), step="")
            self.events.emit("source", id=sid, status="failed", error=str(e))
        except Exception as e:
            traceback.print_exc()
            self._save_source(sid, status="failed", error=plain(e), step="")
            self.events.emit("source", id=sid, status="failed", error=plain(e))

    def source_proxy(self, id):
        """The window can't play this file as it is: make a light copy to pick the parts from."""
        self._save_source(id, status="working", step="Making a preview...")
        self.jobs.submit(id, "proxy")
        return True

    def _job_proxy(self, sid):
        r = self._source(sid)
        src = r["ref"]
        vid.SOURCES.mkdir(parents=True, exist_ok=True)
        dest = vid.SOURCES / f"{sid}-preview.mp4"
        try:
            vid.make_preview(src, dest, lambda f, eta: self._src_progress(sid, "Making a preview to pick from...", f, eta),
                             lambda p: self.active.__setitem__("src:" + sid, p))
            self._save_source(sid, preview=str(dest), playable=1, status="ready", step="")
            self.events.emit("source", id=sid, status="ready")
        except Exception as e:
            self._save_source(sid, status="failed", error=str(e), step="")
            self.events.emit("source", id=sid, status="failed", error=str(e))
        finally:
            self.active.pop("src:" + sid, None)
            self.live.pop("src:" + sid, None)

    def source_cancel(self, id):
        p = self.active.get("src:" + id)
        if p:
            p.kill()
        return True

    def make_clips(self, source_id, clips, lang="auto", target_sub="auto", english_sub="auto", audio_track=0):
        """One library entry per clip; each is cut, then gets subtitles or a transcription."""
        r = self._source(source_id)
        if not clips:
            raise UserError("Mark at least one part with In and Out first.")
        ids = []
        for i, c in enumerate(clips):
            a, b = float(c["start"]), float(c["end"])
            if b - a < 1:
                raise UserError("A clip needs to be at least a second long.")
            cid = f"clip-{secrets.token_hex(5)}"
            title = (c.get("title") or "").strip() or f"{r['title']} ({fmt_clock(a)}–{fmt_clock(b)})"
            self.store.save_song(cid, url=r["ref"] if r["kind"] != "file" else "", title=title, artist=r["title"],
                                 lang=lang, duration=b - a, status="queued", step="Waiting to be cut...", kind="video",
                                 source_id=source_id, clip_start=a, clip_end=b, source_title=r["title"])
            self.jobs.submit(cid, "clip", {"target_sub": target_sub, "english_sub": english_sub, "audio_track": audio_track})
            ids.append(cid)
        self.events.emit("songs")
        return {"ids": ids}

    def _choose_sub(self, subs, lang, choice, english=False):
        if choice == "none":
            return None
        if choice not in (None, "", "auto"):
            return next((x for i, x in enumerate(subs) if str(i) == str(choice)), None)
        want = "en" if english else lang
        found = [x for x in subs if x["lang"] == want]
        human = [x for x in found if not x.get("auto")]
        if human:
            return human[0]
        # automatic English is the site's translation (useful); automatic target-language captions are skipped
        return found[0] if found and english else None

    def _sub_cues(self, r, sub):
        tmp = vid.SOURCES / f"{r['id']}-sub-{secrets.token_hex(3)}.srt"
        vid.SOURCES.mkdir(parents=True, exist_ok=True)
        try:
            if sub["kind"] == "link":
                got = vid.download_link_subs(r["extra"].get("url") or r["ref"], r["id"], [sub])
                if not got:
                    return []
                return vid.parse_subs(Path(got[0]["path"]).read_text(encoding="utf-8", errors="replace"))
            if sub["kind"] == "file":
                raw = Path(sub["path"]).read_bytes()
                for enc in ("utf-8-sig", "utf-16", "cp949", "shift_jis", "gb18030"):
                    try:
                        return vid.parse_subs(raw.decode(enc))
                    except UnicodeDecodeError:
                        continue
                return vid.parse_subs(raw.decode("utf-8", "replace"))
            if sub["kind"] == "embedded":
                vid.extract_embedded(r["ref"], sub["n"], tmp)
                return vid.parse_subs(tmp.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            traceback.print_exc()
            return []
        finally:
            fs.delete(tmp)
        return []

    def _job_clip(self, cid, opts):
        s = self.store.song(cid)
        if not s or s.get("status") == "stopped":
            return
        r = self._source(s["source_id"])
        a, b = s["clip_start"], s["clip_end"]
        vid.VIDEOS.mkdir(parents=True, exist_ok=True)
        AUDIO.mkdir(parents=True, exist_ok=True)
        dest = vid.VIDEOS / f"{cid}.mp4"
        height = int(self.settings.get("video_quality") or 720)
        self.store.save_song(cid, status="working")
        prog = lambda f, eta: self.progress(cid, "Cutting the clip...", 0.02 + 0.18 * f, eta)  # noqa: E731
        reg = lambda p: self.active.__setitem__(cid, p)  # noqa: E731
        self.progress(cid, "Cutting the clip...", 0.02)
        try:
            if r["kind"] == "link":
                vid.cut_link(r["extra"].get("url") or r["ref"], a, b, dest, height, prog, reg)
            else:
                vid.cut_file(r["ref"], a, b, dest, height, prog, reg, int(opts.get("audio_track") or 0))
        finally:
            self.active.pop(cid, None)
        if cid in self.stopped:
            return
        audio = AUDIO / f"{cid}.m4a"
        vid.extract_audio(dest, audio)
        COVERS.mkdir(parents=True, exist_ok=True)
        thumb = vid.frame(dest, (b - a) * 0.3, COVERS / f"{cid}.jpg")
        self.store.save_song(cid, video=dest.name, audio=audio.name, thumb=Path(thumb).name if thumb else "")
        lang = s.get("lang")
        if lang not in languages.LANGUAGES:
            lang = vid.norm_lang(r["extra"].get("language", "")) if r["kind"] == "link" else ""
            if lang not in languages.LANGUAGES:
                aud = next((x["lang"] for x in r.get("audio") or [] if x["lang"] in languages.LANGUAGES), "")
                lang = aud or "auto"
            self.store.save_song(cid, lang=lang)
        # English line by line (from subtitles), when there are some: picked by hand, or picked for a clip in another
        # language (for English, or a language not known yet, they'd be the same words, not a translation)
        pick = opts.get("english_sub")
        en = self._choose_sub(r["subs"], lang, pick, english=True) \
            if pick not in (None, "", "auto") or (lang in languages.LANGUAGES and lang != "en") else None
        if en:
            self.progress(cid, "Getting the English subtitles...", 0.2)
            cues = vid.window(self._sub_cues(r, en), a, b)
            if cues:
                label = "English subtitles" + (" (machine translation)" if en.get("auto") else "")
                self.store.x("INSERT OR REPLACE INTO translations VALUES(?,?,?)", (cid, json.dumps(cues, ensure_ascii=False), label))
        # the words: people-made subtitles in the language if there are some, else Whisper
        target = self._choose_sub(r["subs"], lang, opts.get("target_sub")) if self.settings.get("prefer_subs") or \
            opts.get("target_sub") not in (None, "", "auto") else None
        if target and lang in languages.LANGUAGES:
            self.progress(cid, "Reading the subtitles...", 0.22)
            cues = vid.window(self._sub_cues(r, target), a, b)
            if cues:
                self.store.save_lines(cid, [{"start": c["start"], "end": c["end"], "text": c["text"]} for c in cues])
                self.store.save_song(cid, lyrics_source=f"Subtitles ({target['label']})")
                self.analyze(cid)
                self.store.save_song(cid, status="ready", step="", error="")
                self._done(cid)
                threading.Thread(target=self._auto_translate, args=(cid,), daemon=True).start()
                self.events.emit("song", id=cid, status="ready")
                self.events.emit("songs")
                return
        self._queue_transcription(cid, None)

    def recent_sources(self):
        rows = self.store.q("SELECT id, kind, ref, title, duration, status FROM sources WHERE status = 'ready' "
                            "ORDER BY created DESC LIMIT 12")
        if caller()[0] != "window":  # a paired phone isn't told where the computer's files are (review, 22 Dec)
            rows = [{**r, "ref": "" if r.get("kind") == "file" else r.get("ref")} for r in rows]
        return rows

    def pick_file(self):
        f = self.hooks.get("pick_file")
        return f() if f else ""

    def line_frame(self, song_id, idx):
        """Still picture from the middle of a line (for cards)."""
        s = self.store.song(song_id)
        line = self.store.one("SELECT start, end FROM lines WHERE song_id = ? AND idx = ?", (song_id, idx))
        if not s or not s.get("video") or not line or line["start"] is None:
            return ""
        name = f"{song_id}-{idx}.jpg"
        if not (vid.FRAMES / name).exists():
            vid.frame(vid.VIDEOS / s["video"], (line["start"] + line["end"]) / 2, vid.FRAMES / name)
        return name if (vid.FRAMES / name).exists() else ""
