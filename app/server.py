"""The app's engine room: a small local web server the window talks to.
  POST /api/<name>   JSON in, JSON out (methods of Api below)
  POST /upload       a file from the window (Anki import); returns a token
  GET  /events       server-sent events: job progress and changes
  GET  /media/...    audio, clips and covers (with seeking)
  GET  /...          the window itself (web/)
"""
import json
import mimetypes
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import features
import lang as languages
import lyrics as lyr
import media
import ollama_engine as oe
import video as vid
from core.timing import KEEP
from infra.errors import UserError
from infra.events import Events
from paths import (APP, AUDIO, CLIPS, COVERS, DATA, DICTS, EXTRA_DICTS, FONTS_DIR, KARAOKE_DIR, MODELS, NO_WINDOW,
                   PARTIAL, RESTORE, ROOT, TAKES_DIR, VOCALS_DIR, VOCAL_MODEL, WEB, env, python)
from store import Settings, Store
from version import GITHUB_REPO, VERSION

languages.EXTRA_DIR = EXTRA_DICTS


def mac_ui_lang():
    """The app language matching the Mac's first preferred language, English otherwise."""
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5).stdout
        first = re.findall(r'"?([A-Za-z]{2,3}(?:-[A-Za-z]{2,4})?(?:-[A-Za-z]{2})?)"?', out.replace("(", " "))[0]
    except Exception:
        return "en"
    if first.startswith("zh"):
        return "zh-Hant" if any(x in first for x in ("Hant", "TW", "HK", "MO")) else "zh-Hans"
    return first[:2] if first[:2] in ("fr", "ja", "ko", "es") else "en"


# kinds of words, for focused review sessions (parts of speech as the analyzers name them)


# Clean vocals: HT-Demucs v4 fine-tuned vocals model (Meta, MIT), ONNX export by StemSplit (fp16 weights)
ALIGN_DIR = MODELS / "aligner"  # the lyric-timing model (MMS forced aligner), downloaded once
ALIGN_URL = "https://github.com/Skyl3t-tech/Kashimochi/releases/download/models/"
ALIGN_FILES = ("mms-fa-int8.onnx", "mms-fa-labels.json")


class Api(*features.MIXINS):
    def __init__(self, window_hooks=None):
        DATA.mkdir(parents=True, exist_ok=True)
        self.store = Store(DATA / "library.db")
        self.settings = Settings(DATA / "settings.json")
        self.events = Events()
        self.hooks = window_hooks or {}
        self.jobs = queue.Queue()
        self.uploads = {}
        self.active = {}
        self.live = {}
        self.local_files, self.local_tokens = {}, {}
        self.stopped = set()
        self.vdl = {}  # songs whose video is being downloaded: progress, time left
        self.kara = {}  # songs whose karaoke version is being made: progress, time left
        self.key_q, self.key_worker, self.key_want, self.key_lock = {}, {}, {}, threading.Lock()  # karaoke keys being made
        self.closing = False
        self._meaning_busy = set()  # songs whose meaning the local AI is working out
        if not self.settings.get("sync_reset"):  # 1.7.1: the karaoke sync is never set automatically anymore
            self.store.x("UPDATE songs SET sync = 0 WHERE sync IS NOT NULL AND sync != 0")
            self.settings.update({"sync_reset": True})
        self.engine = oe.Engine()  # the built-in local AI (Ollama), started when translations need it
        self._first_run()
        # two lines of work: downloads (light, one after another) and transcriptions (heavy;
        # how many run together is the "parallel" setting, 1 by default)
        self.tq, self.tcond, self.running = [], threading.Condition(), set()
        self.sep_lock = threading.Lock()
        threading.Thread(target=self._worker, daemon=True).start()
        for _ in range(3):
            threading.Thread(target=self._transcriber, daemon=True).start()
        # songs that were mid-way when the app closed go back in the queue
        for s in self.store.q("SELECT id, audio FROM songs WHERE status IN ('working', 'queued') ORDER BY created"):
            if s["audio"]:
                self._queue_transcription(s["id"], None)
            else:
                self.store.save_song(s["id"], status="queued", step="Waiting to download...")
                self.jobs.put(("song", s["id"], {}))
        # karaoke versions that were being made (or waiting for their song) when the app closed
        def resume_karaoke():
            time.sleep(4)
            for r in self.store.q("SELECT id FROM songs WHERE auto_kara = 1 AND status = 'ready' ORDER BY created"):
                self._auto_karaoke(r["id"])
        threading.Thread(target=resume_karaoke, daemon=True).start()

    # ------------------------------------------------------------------ helpers
    def lang(self, code):
        if code not in languages.LANGUAGES:
            raise UserError("Pick the song's language first.")
        return languages.get(code, DICTS)


    # ------------------------------------------------------------------ batches, playlists, tags
    def retry_song(self, id):
        self.stopped.discard(id)
        s = self.store.song(id)
        self.store.save_song(id, status="queued", step="Waiting...", error="")
        self.events.emit("songs")
        if s and s.get("kind") == "video" and not s.get("audio"):
            self.jobs.put(("clip", id, {}))
        elif s and s.get("kind") == "video":
            self._queue_transcription(id, None)
        else:
            self.jobs.put(("song", id, {}))
        return True

    def retranscribe(self, id, model=None):
        self.stopped.discard(id)
        (PARTIAL / f"{id}.json").unlink(missing_ok=True)  # asked to do it again: start from the beginning
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("The song's audio isn't downloaded yet.")
        self.store.save_song(id, status="queued", step="Waiting to transcribe...")
        self.events.emit("song", id=id, status="queued", step="Waiting to transcribe...")
        self._queue_transcription(id, model)
        return True

    REANALYZE = ("timing", "words", "translation", "melody", "karaoke")

    def reanalyze_song(self, id, parts):
        """Re-analyze song: only the chosen parts made again (Start over, "everything", is reset_song).
        timing: the words listened to again (on the clean voice when there is one), the lines lined up with the
        singing, hand timings and sync dropped; words: split again; translation: translated again; melody: heard
        again, with tempo and key; karaoke: the voice taken out again (timing and melody follow it)."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        parts = [p for p in self.REANALYZE if p in (parts or [])]
        if not parts:
            raise UserError("Choose what to analyze again.")
        if s.get("status") in ("working", "queued") or id in self.kara:
            raise UserError("Wait until it's done, then try again.")
        if not self.store.lines(id):
            raise UserError("This song has no lyrics yet: start it over instead.")
        if "words" in parts:
            self.analyze(id)
        if "karaoke" in parts:
            if not s.get("audio"):
                raise UserError("This song has no sound yet.")
            (VOCALS_DIR / f"{id}.flac").unlink(missing_ok=True)
            for f in KARAOKE_DIR.glob(f"{id}.*") if KARAOKE_DIR.exists() else []:
                f.unlink(missing_ok=True)
            self.make_karaoke(id)  # the melody, tempo and timing are worked out again after it
        if "timing" in parts:
            for idx in list(self.store.word_times(id)):
                self.store.set_word_times(id, idx, None, None)
            self.store.save_song(id, sync=0)
            if "karaoke" not in parts:
                with self.tcond:
                    if id not in [x[0] for x in self.tq] and id not in self.running:
                        self.tq.append((id, "relisten"))
                        self.tcond.notify_all()
        if "melody" in parts and "karaoke" not in parts:
            def melody():
                try:
                    if (VOCALS_DIR / f"{id}.flac").exists():
                        self.redetect_melody(id)
                    self.analyze_song(id, force=True)
                    self.events.emit("timing", id=id)
                    self.events.emit("reanalyze", id=id, part="melody", done=True)
                except Exception as e:
                    print("re-analyze melody:", id, e)
                    self.events.emit("reanalyze", id=id, part="melody", error=f"Couldn't hear the melody again: {e}")
            threading.Thread(target=melody, daemon=True).start()
        if "translation" in parts:
            def translate():
                try:
                    lines = [l["text"] for l in self.store.lines(id)]
                    # every translation shown (one or two) is made again; none shown: the default one
                    choices = [c for c in self._shown(s) if c not in ("subs", "off")] or [self._default_target()]
                    for choice in choices:
                        key = self._mt_key(choice)
                        if lines:
                            self.store.x(f"DELETE FROM mt WHERE target = ? AND src IN ({','.join('?' * len(lines))})", (key, *lines))
                    self.store.x("DELETE FROM translations WHERE song_id = ? AND label NOT LIKE '%subtitles%'", (id,))
                    for choice in choices:
                        self._fill(self.store.song(id), choice)
                    self.store.save_song(id, tr_choice=choices[0], tr_shown=json.dumps(choices[:2]))
                    self.events.emit("song", id=id, status="translated")
                    self.events.emit("reanalyze", id=id, part="translation", done=True)
                except UserError as e:
                    self.events.emit("reanalyze", id=id, part="translation", error=str(e))
                except Exception as e:
                    traceback.print_exc()
                    self.events.emit("reanalyze", id=id, part="translation", error=f"Couldn't translate it again: {e}")
            threading.Thread(target=translate, daemon=True).start()
        self.events.emit("songs")
        return {"parts": parts}

    # ------------------------------------------------------------------ review the song (after singing it)

    def reanalyze(self, id):
        """Splits the lines into words again (with the current dictionaries) and picks the stand-out words again."""
        s = self.store.song(id)
        if not s or not self.store.lines(id):
            raise UserError("There are no lines to analyze yet.")
        self.analyze(id)
        return self.song(id)

    # ------------------------------------------------------------------ jobs
    def _worker(self):
        while True:
            kind, sid, opts = self.jobs.get()
            try:
                if kind == "song":
                    self._job_song(sid)
                elif kind == "transcribe":
                    self._job_transcribe(sid, opts.get("model"))
                elif kind == "gpu":
                    self._job_gpu()
                elif kind == "source":
                    self._job_source(sid)
                elif kind == "proxy":
                    self._job_proxy(sid)
                elif kind == "clip":
                    self._job_clip(sid, opts)
            except UserError as e:
                self._fail(sid, str(e))
            except media.MediaError as e:
                self._fail(sid, str(e))
            except Exception as e:
                traceback.print_exc()
                self._fail(sid, f"Something went wrong: {e}")

    def _done(self, sid):
        self.live.pop(sid, None)
        self._auto_karaoke(sid)
        s = self.store.song(sid)
        if s and (s.get("kind") or "song") == "song" and not s.get("genre"):
            def genre():
                g = self.find_genre(sid)
                if g:
                    self._set_genre(sid, g)
            threading.Thread(target=genre, daemon=True).start()

    def _auto_karaoke(self, sid, force=False):
        """A song added from the Karaoke section gets its karaoke version as soon as it's ready."""
        s = self.store.song(sid)
        if not s or not (force or s.get("auto_kara")) or s.get("status") != "ready" or not s.get("audio"):
            return
        if not VOCAL_MODEL.exists():  # waits for the voice model (downloading)
            if force:
                self.store.save_song(sid, auto_kara=1)
            return
        self.store.save_song(sid, auto_kara=0)
        if self._karaoke_ready(sid, s) or sid in self.kara:
            return
        try:
            self.make_karaoke(sid)
        except Exception as e:
            print("auto karaoke:", e)

    def _queue_transcription(self, sid, model):
        with self.tcond:
            if sid not in [x[0] for x in self.tq]:
                self.tq.append((sid, model))
            self.store.save_song(sid, status="queued")
            self._announce_queue()
            self.tcond.notify_all()

    def _queue_timing(self, sid):
        with self.tcond:
            if sid not in [x[0] for x in self.tq] and sid not in self.running:
                self.tq.append((sid, "timing"))
                self.tcond.notify_all()

    def _limit(self):
        try:
            return max(1, min(3, int(self.settings.get("parallel") or 1)))
        except (TypeError, ValueError):
            return 1

    def _announce_queue(self):
        """Tells each waiting song where it is in line (call with tcond held)."""
        for i, (sid, model) in enumerate(self.tq):
            if model in ("timing", "retime", "relisten"):
                continue
            ahead = len(self.running) + i
            step = f"Waiting to be transcribed ({ahead} song{'s' if ahead != 1 else ''} ahead)"
            if i == 0 and len(self.running) < self._limit():
                step = "Starting..."
            self.store.save_song(sid, step=step)
            self.live.pop(sid, None)
            self.events.emit("song", id=sid, status="queued", step=step)

    def _transcriber(self):
        while True:
            with self.tcond:
                while not self.tq or len(self.running) >= self._limit():
                    self.tcond.wait(2)
                sid, model = self.tq.pop(0)
                self.running.add(sid)
                self._announce_queue()
            try:
                if model == "relisten":
                    self._relisten(sid)
                elif model in ("timing", "retime"):
                    self._job_timing(sid, clean=model == "retime")
                elif sid not in self.stopped:
                    self._job_transcribe(sid, model)
                    if self.settings.get("check_lrclib"):
                        threading.Thread(target=self._check_lrclib, args=(sid,), daemon=True).start()
            except UserError as e:
                if model in ("timing", "retime", "relisten"):
                    print("timing:", e)
                else:
                    self._fail(sid, str(e))
            except Exception as e:
                traceback.print_exc()
                if model not in ("timing", "retime", "relisten"):
                    self._fail(sid, f"Something went wrong: {e}")
            finally:
                with self.tcond:
                    self.running.discard(sid)
                    self._announce_queue()
                    self.tcond.notify_all()

    def _fail(self, sid, msg):
        if self.closing:  # the app is closing: leave the song as it was so it carries on next time
            return
        self.live.pop(sid, None)
        if sid in self.stopped:  # stopped on purpose: cancel() already said so
            return
        if sid and self.store.song(sid):
            self.store.save_song(sid, status="failed", error=msg, step="")
        self.events.emit("song", id=sid, status="failed", error=msg)
        self.events.emit("songs")

    def _job_song(self, sid):
        s = self.store.song(sid)
        if not s or s.get("status") == "stopped":
            return
        self.stopped.discard(sid)
        self.store.save_song(sid, status="working")
        if sid.startswith("pending-") or not s.get("audio"):
            self.progress(sid, "Reading the link...", 0.02)
            info = media.fetch_info(s["url"])
            real = info["id"]
            if real != sid and sid.startswith("pending-"):  # a song started over keeps its id
                existing = self.store.song(real)
                tags = json.loads(s.get("tags") or "[]")
                if existing and existing.get("status") == "ready":
                    if tags:
                        self._add_tags(real, tags)
                    if s.get("auto_kara"):
                        self._auto_karaoke(real, force=True)
                    self.store.delete_song(sid)
                    self.events.emit("songs")
                    self.events.emit("song", id=sid, status="duplicate", replaced_by=real)
                    return
                self.store.delete_song(sid)
                self.store.save_song(real, url=info["url"], lang=s.get("lang") or "auto", status="working",
                                     tags=json.dumps(tags, ensure_ascii=False), auto_kara=s.get("auto_kara") or 0)
                self.events.emit("song", id=sid, status="renamed", replaced_by=real)
                self.live[real] = self.live.pop(sid, {"started": time.time()})
                sid = real
            lang = s.get("lang") or "auto"
            if lang == "auto":
                site_lang = info["language"][:2] if info["language"][:2] in languages.LANGUAGES else ""
                guess = languages.detect(info["full_title"] + " " + info["title"] + " " + info["artist"])
                if guess == "zh" and site_lang != "zh":
                    guess = ""  # kanji-only titles are often Japanese: let the transcription hear which it is
                lang = guess or site_lang or "auto"
            self.store.save_song(sid, title=info["title"], artist=info["artist"], duration=info["duration"], lang=lang)
            self.events.emit("songs")
            video = ""
            if self.settings.get("song_video"):
                video = self._download_song_video(sid, info["url"])
                if sid in self.stopped:
                    return
            if video:
                # the sound for the transcription and the card clips comes from the video file
                AUDIO.mkdir(parents=True, exist_ok=True)
                audio = Path(vid.extract_audio(vid.VIDEOS / video, AUDIO / f"{sid}.m4a")).name
            else:
                self.progress(sid, "Downloading the audio...", 0.05)
                try:
                    audio = media.download_audio(info["url"], sid, lambda f, eta: self.progress(
                        sid, "Downloading the audio...", 0.05 + 0.15 * f, eta), lambda p: self.active.__setitem__(sid, p))
                finally:
                    self.active.pop(sid, None)
            if sid in self.stopped:
                return
            if video:
                self.store.save_song(sid, video=video)
            thumb = media.save_cover(info["thumb"], sid)
            if not thumb and video:
                COVERS.mkdir(parents=True, exist_ok=True)
                f = vid.frame(vid.VIDEOS / video, min(30.0, (info.get("duration") or 60) * 0.3), COVERS / f"{sid}.jpg")
                thumb = Path(f).name if f else ""
            self.store.save_song(sid, audio=audio, thumb=thumb)
            self.events.emit("songs")
            if self._song_subtitles(sid, info):
                return
        self._queue_transcription(sid, None)

    def _song_subtitles(self, sid, info):
        """Lyrics from the video's own subtitles when it has people-made ones in the language being
        studied (timed already, usually more accurate than a transcription); English subtitles become
        the line-by-line translation. False when there are none: the song is then transcribed."""
        choices = vid.link_sub_choices(info)
        if not choices:
            return False
        s = self.store.song(sid)
        lang = s.get("lang")
        human = [c for c in choices if not c["auto"] and c["lang"] in languages.LANGUAGES]
        if lang not in languages.LANGUAGES and len({c["lang"] for c in human}) == 1:
            lang = human[0]["lang"]
            self.store.save_song(sid, lang=lang)
        src = {"id": sid, "kind": "link", "ref": info["url"], "extra": {"url": info["url"]}}
        try:
            en = self._choose_sub(choices, lang, "auto", english=True)
            if en:
                self.progress(sid, "Getting the English subtitles...", 0.2)
                cues = self._sub_cues(src, en)
                if cues:
                    label = "English subtitles" + (" (machine translation)" if en.get("auto") else "")
                    self.store.x("INSERT OR REPLACE INTO translations VALUES(?,?,?)",
                                 (sid, json.dumps(cues, ensure_ascii=False), label))
            target = self._choose_sub(choices, lang, "auto") if self.settings.get("prefer_subs") and \
                lang in languages.LANGUAGES else None
            if not target:
                return False
            self.progress(sid, "Reading the subtitles...", 0.22)
            cues = self._sub_cues(src, target)
            if len(cues) < 3:
                return False
            self.store.save_lines(sid, [{"start": round(c["start"], 2), "end": round(c["end"], 2), "text": c["text"]} for c in cues])
            self.store.save_song(sid, lyrics_source=f"Subtitles ({target['label']})")
            self.analyze(sid)
            self.store.save_song(sid, status="ready", step="", error="")
            self._done(sid)
            threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
            self.events.emit("song", id=sid, status="ready")
            self.events.emit("songs")
            return True
        except Exception:
            traceback.print_exc()
            return False
        finally:
            for f in vid.SOURCES.glob(f"{sid}.*"):
                f.unlink(missing_ok=True)

    def _check_lrclib(self, sid):
        s = self.store.song(sid)
        try:
            found = self._lrclib_names(s)
        except Exception:
            return
        good = [f for f in found if f["synced"] and (not s.get("duration") or abs((f["duration"] or 0) - s["duration"]) < 8)]
        if good:
            self.events.emit("lrclib", id=sid, count=len(good))

    def _job_transcribe(self, sid, model=None):
        s = self.store.song(sid)
        if not s or sid in self.stopped:
            return
        model = model or self.settings.get("model") or "turbo"
        self.store.save_song(sid, status="working")
        self.progress(sid, "Getting the speech model ready...", 0.2)
        result = self._run_whisper(sid, s, model)
        words = result["words"]
        self.store.save_transcript(sid, words, model)
        lang = s.get("lang")
        if lang not in languages.LANGUAGES and result.get("language") in languages.LANGUAGES:
            self.store.save_song(sid, lang=result["language"])
        lines = lyr.lines_from_transcript(words)
        if not lines:
            raise UserError("No singing was found in this song. You can paste the lyrics instead.")
        self.store.save_lines(sid, lines)
        self.store.save_song(sid, lyrics_source=f"Transcription ({model})")
        self.analyze(sid)
        self.store.save_song(sid, status="ready", step="", error="")
        self._done(sid)
        threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
        self.events.emit("song", id=sid, status="ready")
        self.events.emit("songs")

    def _job_timing(self, sid, clean=False):
        """Listens to a song only to learn when each word is sung: lyrics that came from elsewhere, or (clean) the
        song again on its separated voice once it has a karaoke version, for more precise karaoke timing."""
        s = self.store.song(sid)
        if not s or not s.get("audio") or (self.store.transcript(sid) and not clean):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        if clean and not voice.exists():
            return
        model = self.settings.get("model") or "turbo"
        result = self._run_whisper(sid, s, model, quiet=True, voice=voice if clean else None)
        if result.get("words"):
            self.store.save_transcript(sid, result["words"], model)
        self.events.emit("timing", id=sid)
        if clean:
            self._queue_align(sid, force=True)

    def _relisten(self, sid):
        """Re-analyze song › Lyric timing: the words listened to again, then each line moved to where it's sung
        (only near where it is now, so a line can't jump to a repeat of it elsewhere)."""
        s = self.store.song(sid)
        if not s or not s.get("audio"):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        try:
            result = self._run_whisper(sid, s, self.settings.get("model") or "turbo", quiet=True, voice=voice if voice.exists() else None)
            words = result.get("words")
            if words:
                self.store.save_transcript(sid, words, self.settings.get("model") or "turbo")
                lines = self.store.lines(sid)
                sung = lyr.align([{**l, "start": None, "end": None} for l in lines], words, fill=False)
                for l, a in zip(lines, sung):
                    if a["start"] is None:
                        continue
                    if l["start"] is None or l["start"] - 4 <= a["start"] <= max(l["end"] or 0, l["start"] + 8) + 2:
                        l["start"], l["end"] = a["start"], a["end"]
                self.store.save_lines(sid, lines)
            self._queue_align(sid, force=True)
        finally:
            self.events.emit("reanalyze", id=sid, part="timing", done=True)
            self.events.emit("timing", id=sid)

    def retime_check(self, id):
        """Opening a song to sing: one made into karaoke before this existed gets its finer timing now."""
        s = self.store.song(id)
        voice = VOCALS_DIR / f"{id}.flac"
        made = self.store.transcript_time(id)
        if s and self._karaoke_ready(id, s) and voice.exists() and made and made < voice.stat().st_mtime - 5:
            self._retime_after_karaoke(id)
            return True
        if s and self._karaoke_ready(id, s) and not (KARAOKE_DIR / f"{id}.align.json").exists():
            self._queue_align(id)  # a song made into karaoke before precise timing existed
        return False

    # ---------- precise lyric timing (forced alignment on the clean voice)
    def _queue_align(self, sid, force=False):
        """Precise timing for a song, in the background (one song at a time); the model downloads first if needed."""
        if not self.settings.get("precise_timing"):
            return
        if not hasattr(self, "_align_q"):
            import queue
            self._align_q, self._align_set = queue.Queue(), set()
            threading.Thread(target=self._align_worker, daemon=True).start()
        if sid in self._align_set:
            return
        self._align_set.add(sid)
        self._align_q.put((sid, force))

    def _align_worker(self):
        while True:
            sid, force = self._align_q.get()
            try:
                if not self.closing:
                    self._align_song(sid, force)
            except Exception:
                traceback.print_exc()
            finally:
                self._align_set.discard(sid)

    def _aligner_model(self):
        """The lyric-timing model, downloaded once (a few hundred MB) from the app's "models" release."""
        if all((ALIGN_DIR / f).exists() for f in ALIGN_FILES):
            if getattr(self, "_aligner", None) is None:
                import aligner
                self._aligner = aligner.Aligner(ALIGN_DIR / ALIGN_FILES[0], ALIGN_DIR / ALIGN_FILES[1])
            return self._aligner
        ALIGN_DIR.mkdir(parents=True, exist_ok=True)
        for name in ALIGN_FILES:
            dest = ALIGN_DIR / name
            if dest.exists():
                continue
            part = dest.with_suffix(dest.suffix + ".part")
            try:
                req = urllib.request.Request(ALIGN_URL + name, headers={"User-Agent": "Kashimochi"})
                with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                    total, done, last = int(r.headers.get("Content-Length") or 0), 0, 0.0
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        if total and time.time() - last > 1:
                            last = time.time()
                            self.events.emit("align", progress=done / total, step=f"Getting the lyric timing model: {done / 1e6:.0f} of {total / 1e6:.0f} MB")
                part.replace(dest)
            except Exception as e:
                part.unlink(missing_ok=True)
                print("lyric timing model:", e)
                return None
        self.events.emit("align", done=True, step="The lyric timing model is ready.")
        return self._aligner_model()

    def _align_song(self, sid, force=False):
        """Each line's syllables placed where they're sung in the separated voice; saved next to the karaoke files.
        Lines the model isn't sure about (or that changed since) keep the timing worked out from the transcription."""
        s = self.store.song(sid)
        cache = KARAOKE_DIR / f"{sid}.align.json"
        if not s or s.get("lang") not in languages.LANGUAGES or (cache.exists() and not force):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        if not voice.exists():
            voice = KARAOKE_DIR / f"{sid}.voice.m4a"
        if not voice.exists():
            return
        model = self._aligner_model()
        if model is None:
            return
        import numpy as np
        import aligner
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(voice), "-ac", "1", "-ar", "16000",
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        wave = np.frombuffer(p.stdout, np.float32)
        out, kept = {}, 0
        for l in self.store.lines(sid):
            if l["start"] is None or l["end"] is None or not l.get("segs"):
                continue
            units = aligner.units_of(s["lang"], l["segs"], KEEP)
            n = sum(1 for sg in l["segs"] for c in sg.get("t", "") if KEEP.match(c))
            if not units or not n:
                continue
            a, b = max(0.0, l["start"] - 0.6), l["end"] + 0.8
            times, conf = model.align_units(wave[int(a * 16000):int(b * 16000)], units, offset=a)
            if conf >= 0.12 and times:
                out[str(l["idx"])] = {"text": l["text"], "t": [times.get(i) for i in range(n)], "c": round(conf, 3)}
                kept += 1
        tmp = cache.with_suffix(".part")
        tmp.write_text(json.dumps({"v": 1, "lines": out}), encoding="utf-8")
        tmp.replace(cache)
        self._align_cache = {}
        print(f"lyric timing {sid}: {kept} lines aligned")
        self.events.emit("timing", id=sid)

    def _apply_alignment(self, sid, lines):
        """The precise timing, where there is some, in place of the worked-out fill (kt per seg, as karaoke_times)."""
        f = KARAOKE_DIR / f"{sid}.align.json"
        if not f.exists():
            return
        cache = getattr(self, "_align_cache", None) or {}
        self._align_cache = cache
        m = f.stat().st_mtime
        if cache.get(sid, (None,))[0] != m:
            try:
                cache[sid] = (m, json.loads(f.read_text(encoding="utf-8")).get("lines", {}))
            except (OSError, ValueError):
                return
        got = cache[sid][1]
        for l in lines:
            g = got.get(str(l.get("idx")))
            segs = l.get("segs") or []
            if not g or g.get("text") != l.get("text") or not segs:
                continue
            t = list(g["t"])
            if not any(t):
                continue
            # characters without a time (punctuation-like, unknown) share the gap between their neighbours
            k = 0
            while k < len(t):
                if t[k]:
                    k += 1
                    continue
                j = k
                while j < len(t) and not t[j]:
                    j += 1
                a = t[k - 1][1] if k else (t[j][0] if j < len(t) else l.get("start") or 0)
                b = t[j][0] if j < len(t) else a + 0.15 * (j - k)
                d = max(0.0, b - a) / (j - k)
                for x in range(k, j):
                    t[x] = [round(a + d * (x - k), 3), round(a + d * (x - k + 1), 3)]
                k = j
            per, i = [], 0
            for sg in segs:
                cs = [c for c in sg.get("t", "") if KEEP.match(c)]
                per.append([list(x) for x in t[i:i + len(cs)]])
                i += len(cs)
            if i == len(t):
                l["kt"], l["kx"], l["kt_fa"] = per, 1.0, True


    # ------------------------------------------------------------------ studio: grid, sections, outro, lyric timing
    def analyze_song(self, id, force=False):
        """The song's tempo, first beat and key (worked out once; the person can change them in the Studio)."""
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("This song has no sound yet.")
        if s.get("bpm") and not force:
            return {"bpm": s["bpm"], "beat0": s.get("beat0") or 0, "key": s.get("song_key"), "tempos": json.loads(s.get("tempos") or "[]")}
        import numpy as np
        import analysis as A
        src = self._studio_music(id, s, 0)
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(src), "-ac", "1", "-ar", str(A.SR),
                            "-t", "240", "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW,
                           stdin=subprocess.DEVNULL)
        x = np.frombuffer(p.stdout, np.float32)
        bpm, beat0 = A.tempo(x)
        tempos = []
        if bpm:
            bpm, beat0, tempos = A.tempo_map(x, bpm, beat0 or 0)
        key = None
        pt = self.pitch(id)
        if pt:
            key = A.key(pt["frames"])[0]
        self.store.save_song(id, bpm=bpm or 0, beat0=beat0 or 0, song_key=key, tempos=json.dumps(tempos))
        return {"bpm": bpm or 0, "beat0": beat0 or 0, "key": key, "tempos": tempos}

    def _analyze_quietly(self, id):
        """Tempo, beats and key worked out as soon as the karaoke version exists, so the Studio's grid is ready."""
        try:
            self.analyze_song(id)
        except Exception:
            traceback.print_exc()

    def _run_whisper(self, sid, s, model, quiet=False, voice=None):
        voice = voice or self._clean_vocals(sid, s, quiet)
        lo, span = (0.45, 0.5) if voice else (0.2, 0.75)
        out = Path(tempfile.gettempdir()) / f"lyricards-{sid}.json"
        device = {"on": "cuda", "off": "cpu"}.get(self.settings.get("gpu"), "auto")
        e = env()
        e["LYRICARDS_THREADS"] = str(max(1, (os.cpu_count() or 4) // self._limit()))
        PARTIAL.mkdir(parents=True, exist_ok=True)
        partial = PARTIAL / f"{sid}.json"
        args = [python(), str(APP / "transcribe.py"), str(voice or AUDIO / s["audio"]), s.get("lang") or "auto", model, device, str(out),
                str(os.getpid()), str(partial)]
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                             errors="replace", env=e, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        self.active[sid] = p
        tail = []
        for line in p.stdout:
            line = line.rstrip()
            if line.startswith("@@ "):
                if quiet:
                    continue
                _, frac, eta, text = line.split(" ", 3)
                self.progress(sid, text, lo + span * float(frac), float(eta))
            elif line:
                tail.append(line)
        code = p.wait()
        self.active.pop(sid, None)
        if code != 0 or not out.exists():
            err = next((l[3:] for l in reversed(tail) if l.startswith("!! ")), tail[-1] if tail else "unknown error")
            raise UserError(f"Couldn't write down the lyrics: {err}")
        result = json.loads(out.read_text(encoding="utf-8"))
        out.unlink(missing_ok=True)
        partial.unlink(missing_ok=True)
        return result

    def analyze(self, sid):
        s = self.store.song(sid)
        if s.get("lang") not in languages.LANGUAGES:
            text = " ".join(l["text"] for l in self.store.lines(sid))
            guess = languages.detect(text)
            if not guess:
                return
            self.store.save_song(sid, lang=guess)
            s["lang"] = guess
        L = self.lang(s["lang"])
        lines = self.store.lines(sid)
        for l in lines:
            l["segs"] = L.analyze(l["text"])
        self.store.save_lines(sid, lines)

    def cancel(self, id):
        """Stop button: ends a running job at once, or takes a waiting song out of the queue."""
        self.stopped.add(id)
        threading.Timer(2, lambda: (PARTIAL / f"{id}.json").unlink(missing_ok=True)).start()  # Stop means start over
        with self.tcond:
            self.tq = [x for x in self.tq if x[0] != id]
            self._announce_queue()
        p = self.active.get(id)
        if p:
            try:
                p.kill()
            except Exception:
                pass
        self.live.pop(id, None)
        if self.store.song(id):
            self.store.save_song(id, status="stopped", step="", error="Stopped. Use Try again to start over.")
        self.events.emit("song", id=id, status="stopped")
        self.events.emit("songs")
        return True

    def shutdown(self):
        self.closing = True
        self.engine.stop()
        for p in list(self.active.values()):
            try:
                p.kill()
            except Exception:
                pass


    # ------------------------------------------------------------------ translations
    # choices: "subs" (the clip's own English subtitles), "deepl:EN-US|EN-GB|FR", "ms:en|fr", "llm:en|fr", "off"
    PROVIDERS = {"deepl": "DeepL", "ms": "Microsoft", "llm": "Local AI"}


    # ------------------------------------------------------------------ first run, updates, problem reports
    def _first_run(self):
        """Choices made in the installer (app language, speech model) arrive in data/install.json."""
        f = DATA / "install.json"
        if f.exists():
            try:
                got = json.loads(f.read_text(encoding="utf-8"))
                self.settings.update({k: v for k, v in got.items() if k in ("ui_lang", "model") and v})
            except Exception:
                traceback.print_exc()
            f.unlink(missing_ok=True)
        if sys.platform == "darwin" and not self.settings.get("setup_done") and not self.settings.get("ui_lang_set"):
            self.settings.update({"ui_lang": mac_ui_lang(), "ui_lang_set": True})  # there's no installer to ask on a Mac
        def fill_parts():  # cards already in the new format: note contractions (날 = 나 + 를, 忘れちゃう = 忘れてしまう) once
            for n in self.store.q("SELECT id, lang, lemma, example FROM notes WHERE fmt >= 2 AND lang IN ('ko', 'ja', 'zh') AND form_parts IS NULL AND COALESCE(example, '') != ''"):
                try:
                    got = self.lang(n["lang"]).word_forms(n["example"]).get(n["lemma"])
                    self.store.x("UPDATE notes SET form_parts = ? WHERE id = ?", (got[3] if got else "", n["id"]))
                except Exception:
                    traceback.print_exc()
        threading.Thread(target=fill_parts, daemon=True).start()
        if not self.settings.get("ja_readings_v2"):  # Japanese readings were improved (私 → わたし…): redo them once
            def redo():
                for row in self.store.q("SELECT id FROM songs WHERE lang = 'ja' AND status = 'ready'"):
                    try:
                        self.analyze(row["id"])
                    except Exception:
                        traceback.print_exc()
                self.settings.update({"ja_readings_v2": True})
            threading.Thread(target=redo, daemon=True).start()
        if not self.settings.get("setup_done") and self.store.one("SELECT COUNT(*) n FROM songs")["n"]:
            self.settings.update({"setup_done": True})  # someone updating from an older version

    def window_fullscreen(self, on):
        f = self.hooks.get("fullscreen")
        if f:
            f(bool(on))
        return True

    # ------------------------------------------------------------------ misc

    def show_in_folder(self, path):
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", "/select,", str(Path(path))])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(Path(path))])
        else:
            subprocess.Popen(["xdg-open", str(Path(path).parent)])
        return True

    def open_url(self, url):
        if re.match(r"^https?://", url or ""):
            import webbrowser
            webbrowser.open(url)
        return True

    def pick_folder(self):
        f = self.hooks.get("pick_folder")
        return f() if f else ""


# ====================================================================== HTTP
class Handler(BaseHTTPRequestHandler):
    api: Api = None
    token = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self):
        return self.headers.get("X-Token") == self.token or \
            urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("t", [""])[0] == self.token

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        if not self._authorized():
            return self._send(403, '{"error":"forbidden"}')
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path == "/upload":
            name = urllib.parse.unquote(self.headers.get("X-Name") or "upload.apkg")
            tmp = Path(tempfile.gettempdir()) / f"lyricards-up-{secrets.token_hex(6)}{Path(name).suffix}"
            tmp.write_bytes(raw)
            tok = secrets.token_hex(8)
            self.api.uploads[tok] = {"path": str(tmp), "name": name}
            return self._send(200, json.dumps({"token": tok}))
        if not path.startswith("/api/"):
            return self._send(404, '{"error":"not found"}')
        name = path[5:]
        fn = getattr(self.api, name, None)
        if name.startswith("_") or not callable(fn):
            return self._send(404, json.dumps({"error": f"no method {name}"}))
        try:
            args = json.loads(raw or b"{}")
            t0 = time.time()
            result = fn(**args)
            if time.time() - t0 > 0.5:  # in the log, to find what makes a page slow to open
                print(f"slow: {name} {time.time() - t0:.2f}s")
            self._send(200, json.dumps({"ok": True, "result": result}, ensure_ascii=False, default=str))
        except UserError as e:
            self._send(200, json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        except Exception as e:
            traceback.print_exc()
            self._send(200, json.dumps({"ok": False, "error": f"Something went wrong: {e}"}, ensure_ascii=False))

    def do_GET(self):
        parts = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parts.path)
        if path == "/events":
            if not self._authorized():
                return self._send(403, "forbidden", "text/plain")
            return self._events()
        if path.startswith("/media/"):
            kind, _, name = path[7:].partition("/")
            if kind == "local":
                path = self.api.local_files.get(name.split(".")[0])
                return self._file(Path(path)) if path else self._send(404, "not found", "text/plain")
            base = {"audio": AUDIO, "clips": CLIPS, "covers": COVERS, "videos": vid.VIDEOS, "sources": vid.SOURCES, "fonts": FONTS_DIR,
                    "frames": vid.FRAMES, "karaoke": KARAOKE_DIR, "takes": TAKES_DIR}.get(kind)
            if not base or "/" in name or "\\" in name or name.startswith("."):
                return self._send(404, "not found", "text/plain")
            return self._file(base / name)
        if path in ("", "/"):
            path = "/index.html"
        target = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() not in target.parents or not target.is_file():
            return self._send(404, "not found", "text/plain")
        return self._file(target)

    def _file(self, p):
        if not p.is_file():
            return self._send(404, "not found", "text/plain")
        size = p.stat().st_size
        ctype = {".svg": "image/svg+xml"}.get(p.suffix) or mimetypes.guess_type(str(p))[0] or "application/octet-stream"  # Windows may not know .svg
        if p.suffix in (".js", ".css", ".html"):
            ctype += "; charset=utf-8"
        if p.suffix == ".webm":
            ctype = "video/webm" if "/sources/" in self.path or "/local/" in self.path else "audio/webm"
        if p.suffix.lower() in (".mp4", ".m4v"):
            ctype = "video/mp4"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2)))
                end = min(end, size - 1)
        length = max(0, end - start + 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            with open(p, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = self.api.events.subscribe()
        try:
            self.wfile.write(b": hi\n\n")
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=15)
                    self.wfile.write(f"data: {msg}\n\n".encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.api.events.unsubscribe(q)


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        # the standard one looks up the computer's network name, which on a Mac can ask to search the local network
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def apply_restore():
    """A backup chosen in Settings is put in place when the app starts, before the library opens. What was there
    is kept aside in data/before-restore-<date>, in case."""
    if not (RESTORE / "library.db").exists():
        return
    aside = DATA / f"before-restore-{time.strftime('%Y%m%d-%H%M%S')}"
    aside.mkdir(parents=True, exist_ok=True)
    for name in ("library.db", "library.db-wal", "library.db-shm", "settings.json"):
        if (DATA / name).exists():
            shutil.move(str(DATA / name), str(aside / name))
    for src in RESTORE.rglob("*"):
        if src.is_file() and src.name != "manifest.json":
            dst = DATA / src.relative_to(RESTORE)
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)
    shutil.rmtree(RESTORE, ignore_errors=True)
    print("restored a backup; the previous library is in", aside)


UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def fix_install():
    """Windows: the uninstall entry and the shortcuts follow the app's folder and name. After the folder was moved or
    renamed (or the app took its new name), they're pointed at where it is now; shortcuts the person deleted stay deleted."""
    if sys.platform != "win32":
        return
    exe = next((ROOT / n for n in ("Kashimochi.exe", "Lyricards.exe") if (ROOT / n).exists()), None)
    if not exe:
        return  # not an installed copy
    import winreg
    try:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + r"\Kashimochi")
        try:
            where = winreg.QueryValueEx(k, "InstallLocation")[0]
        except OSError:
            where = ""
        if os.path.normcase(where.rstrip("\\")) != os.path.normcase(str(ROOT)):
            for name, value in (("DisplayName", "Kashimochi"), ("DisplayVersion", VERSION), ("Publisher", "Skyl3t-tech"),
                                ("URLInfoAbout", f"https://github.com/{GITHUB_REPO}"), ("DisplayIcon", str(ROOT / "icon.ico")),
                                ("InstallLocation", str(ROOT)), ("UninstallString", f'"{ROOT / "Uninstall.exe"}"')):
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
            print("install: uninstall entry now points at", ROOT)
        winreg.CloseKey(k)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + r"\Lyricards")  # the former name's entry
        except OSError:
            pass
    except Exception:
        traceback.print_exc()
    # shortcuts (Desktop and Start menu, wherever Windows keeps them): Lyricards.lnk becomes Kashimochi.lnk, and one
    # pointing at the old place points here
    ps = r"""
$root = $env:K_ROOT; $exe = $env:K_EXE; $sh = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
  $old = Join-Path $dir 'Lyricards.lnk'; $new = Join-Path $dir 'Kashimochi.lnk'
  if (-not ((Test-Path $old) -or (Test-Path $new))) { continue }
  if ((Test-Path $new) -and -not (Test-Path $old) -and ($sh.CreateShortcut($new).TargetPath -eq $exe)) { continue }
  Remove-Item $old -ErrorAction SilentlyContinue
  $l = $sh.CreateShortcut($new); $l.TargetPath = $exe; $l.WorkingDirectory = $root; $l.IconLocation = "$root\icon.ico,0"; $l.Save()
  Write-Output "shortcut: $new"
}
"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True,
                           text=True, timeout=60, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                           env={**os.environ, "K_ROOT": str(ROOT), "K_EXE": str(exe)})
        if r.stdout.strip():
            print("install:", r.stdout.strip())
    except Exception:
        traceback.print_exc()


def start(port=0, hooks=None, token=None):
    try:
        apply_restore()
    except Exception:
        traceback.print_exc()
    threading.Thread(target=fix_install, daemon=True).start()
    api = Api(hooks)
    Handler.api = api
    Handler.token = token or secrets.token_urlsafe(16)
    server = LocalServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=api._cleanup_voice_tries, daemon=True).start()
    threading.Thread(target=api._repair_missing, daemon=True).start()
    t = threading.Timer(20, api.meanings_get)  # meaning dictionaries missing for the language learnt from
    t.daemon = True
    t.start()
    return server, api, Handler.token


if __name__ == "__main__":  # development: python server.py [port]
    srv, api, tok = start(int(sys.argv[1]) if len(sys.argv) > 1 else 8790, token="dev")
    print(f"http://127.0.0.1:{srv.server_address[1]}/?t={tok}", flush=True)
    while True:
        time.sleep(3600)
