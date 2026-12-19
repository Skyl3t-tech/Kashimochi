"""Processing songs: the job queue and workers (download, subtitles, transcription, timing, precise alignment), retrying, re-analysing and cancelling. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import os
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path

import lang as languages
import lyrics as lyr
import media
import video as vid
from features.library import filetags
from plat import Cancelled, P
from infra import fs
from infra.errors import UserError
from infra.workers import WorkerFailed, run_worker
from paths import AUDIO, COVERS, KARAOKE_DIR, NO_WINDOW, PARTIAL, VOCALS_DIR, VOCAL_MODEL


HEAVY_STEPS = ("transcribe", "timing", "retime", "relisten")


class ProcessingApi:
    def retry_song(self, id):
        self.stopped.discard(id)
        s = self.store.song(id)
        self.store.save_song(id, status="queued", step="Waiting...", error="")
        self.events.emit("songs")
        if s and s.get("kind") == "video" and not s.get("audio"):
            self.jobs.submit(id, "clip")
        elif s and s.get("kind") == "video":
            self._queue_transcription(id, None)
        else:
            self.jobs.submit(id, "song")
        return True

    def retranscribe(self, id, model=None):
        self.stopped.discard(id)
        fs.delete(PARTIAL / f"{id}.json")  # asked to do it again: start from the beginning
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("The song's audio isn't downloaded yet.")
        self.store.save_song(id, status="queued", step="Waiting to transcribe...")
        self.events.emit("song", id=id, status="queued", step="Waiting to transcribe...")
        self._queue_transcription(id, model)
        return True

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
        if "lyrics" in parts:  # written down again from the singing, in the song's language: the words, timing and
            self.retranscribe(id)  # translation follow from the new lyrics, so those parts aren't done separately
            parts = [p for p in parts if p not in ("lyrics", "timing", "words", "translation")]
        if "words" in parts:
            self.analyze(id)
        if "karaoke" in parts:
            if not s.get("audio"):
                raise UserError("This song has no sound yet.")
            fs.delete(VOCALS_DIR / f"{id}.flac")
            for f in KARAOKE_DIR.glob(f"{id}.*") if KARAOKE_DIR.exists() else []:
                fs.delete(f)
            self.make_karaoke(id)  # the melody, tempo and timing are worked out again after it
        if "timing" in parts:
            for idx in list(self.store.word_times(id)):
                self.store.set_word_times(id, idx, None, None)
            self.store.save_song(id, sync=0)
            if "karaoke" not in parts and not self.jobs.busy(id, HEAVY_STEPS):
                self.jobs.submit(id, "relisten")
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

    def reanalyze(self, id):
        """Splits the lines into words again (with the current dictionaries) and picks the stand-out words again."""
        s = self.store.song(id)
        if not s or not self.store.lines(id):
            raise UserError("There are no lines to analyze yet.")
        self.analyze(id)
        return self.song(id)

    # ------------------------------------------------------------------ the job runner's steps (infra/jobs.py, F09)
    def _register_jobs(self):
        """The song steps the runner knows. Net: one after another (downloads, clips, previews), as 1.10's one worker.
        Heavy: transcription and timing, as many at once as the "parallel" setting. A failure is shown on the song
        (_fail), except timing's, which only goes to the log, as before."""
        J = self.jobs
        J.register("song", lambda ctx, sid, a: self._job_song(sid, ctx=ctx), "net", on_fail=self._fail)
        J.register("clip", lambda ctx, sid, a: self._job_clip(sid, a), "net", on_fail=self._fail)
        J.register("file", lambda ctx, sid, a: self._job_file(sid, ctx=ctx), "light", on_fail=self._fail)
        J.register("source", lambda ctx, sid, a: self._job_source(sid), "net", on_fail=self._fail)
        J.register("proxy", lambda ctx, sid, a: self._job_proxy(sid), "net", on_fail=self._fail)
        J.register("transcribe", self._step_transcribe, "heavy", on_fail=self._fail, memory="whisper")
        J.register("timing", lambda ctx, sid, a: self._job_timing(sid, ctx=ctx), "heavy", on_fail=self._timing_failed,
                   memory="whisper")
        J.register("retime", lambda ctx, sid, a: self._job_timing(sid, clean=True, ctx=ctx), "heavy",
                   on_fail=self._timing_failed, memory="whisper")
        J.register("translate", self._job_translate, "heavy", on_fail=self._mt_failed)  # the built-in translator
        J.register("relisten", lambda ctx, sid, a: self._relisten(sid, ctx=ctx), "heavy", on_fail=self._timing_failed,
                   memory="whisper")

    def _step_transcribe(self, ctx, sid, args):
        if sid in self.stopped:
            return
        self._job_transcribe(sid, args.get("model"), ctx=ctx)
        if self.settings.get("check_lrclib"):
            threading.Thread(target=self._check_lrclib, args=(sid,), daemon=True).start()

    @staticmethod
    def _timing_failed(sid, msg):
        print("timing:", msg)

    def _resume_keep(self, sid, step):
        """Which of the runner's rows from the last run carry on: a song's own steps while the song still waits for
        them (1.10 picked up only songs left "working" or "queued"); timing for a song that is ready."""
        if step not in ("song", "file", "transcribe", "timing", "retime", "relisten"):
            return False
        s = self.store.song(sid)
        if not s:
            return False
        if step in ("song", "file", "transcribe"):
            return s.get("status") in ("working", "queued")
        return s.get("status") == "ready"

    @staticmethod
    def _check(ctx):
        """Inside a job: stop here if its Stop came (or a newer run took its place). Raises Cancelled."""
        if ctx is not None:
            ctx.check()

    def _done(self, sid):
        self.live.pop(sid, None)
        filetags.write_soon(P, self.store, sid)  # its names in the library's sound file (File Explorer)
        self._auto_karaoke(sid)
        threading.Thread(target=self._check_lookalikes, args=(sid,), daemon=True, name="lookalikes").start()  # F06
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
        self.store.save_song(sid, status="queued")  # before the job can start (and say "working")
        if not self.jobs.waiting(sid, HEAVY_STEPS):
            self.jobs.submit(sid, "transcribe", {"model": model})  # the runner then tells the waiting songs their place
        else:
            self._announce_queue()

    def _queue_timing(self, sid):
        if not self.jobs.busy(sid, HEAVY_STEPS):
            self.jobs.submit(sid, "timing")

    def _limit(self):
        return self.jobs.limit("heavy")

    def _announce_queue(self):
        """Tells each waiting song where it is in line (the runner calls it when its queue changed)."""
        waiting, running = self.jobs.snapshot()
        heavy = [(sid, step) for sid, step, res in waiting if res == "heavy"]
        busy = sum(1 for _, _, res in running if res == "heavy")
        limit = self._limit()
        for i, (sid, step_name) in enumerate(heavy):
            if step_name != "transcribe":
                continue
            ahead = busy + i
            step = f"Waiting to be transcribed ({ahead} song{'s' if ahead != 1 else ''} ahead)"
            if i == 0 and busy < limit:
                step = "Starting..."
            self.store.save_song(sid, step=step)
            self.live.pop(sid, None)
            self.events.emit("song", id=sid, status="queued", step=step)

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

    def _job_song(self, sid, ctx=None):
        s = self.store.song(sid)
        if not s or s.get("status") == "stopped":
            return
        if s.get("source_path") and not s.get("url"):  # a song from your own file (features/files): no download
            if not s.get("audio"):
                return self._job_file(sid, ctx=ctx)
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
                    self._queue_rename(sid, real)  # (a party guest's song keeps its place in the queue: features/party)
                    return
                self.store.delete_song(sid)
                self.store.revive(real)  # (a link you added again after deleting its song)
                self.store.save_song(real, url=info["url"], lang=s.get("lang") or "auto", status="working", hint=s.get("hint"),
                                     tags=json.dumps(tags, ensure_ascii=False), auto_kara=s.get("auto_kara") or 0)
                self.events.emit("song", id=sid, status="renamed", replaced_by=real)
                self._queue_rename(sid, real)
                self.live[real] = self.live.pop(sid, {"started": time.time()})
                if ctx is not None:
                    ctx.follow(real)  # a Stop on the song's new id reaches this job
                sid = real
            try:  # the song's own names, when it came from a Spotify list
                hint = json.loads(s.get("hint") or "null") or {}
            except ValueError:
                hint = {}
            if hint.get("title"):
                info = {**info, "title": hint["title"], "artist": hint.get("artist") or info["artist"]}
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
                self._check(ctx)
            if video:
                # the sound for the transcription and the card clips comes from the video file
                AUDIO.mkdir(parents=True, exist_ok=True)
                audio = Path(vid.extract_audio(vid.VIDEOS / video, AUDIO / f"{sid}.m4a")).name
            else:
                self.progress(sid, "Downloading the audio...", 0.05)
                def started(p):
                    self.active[sid] = p
                    if ctx is not None:
                        ctx.track(p)
                try:
                    audio = media.download_audio(info["url"], sid, lambda f, eta: self.progress(
                        sid, "Downloading the audio...", 0.05 + 0.15 * f, eta), started)
                finally:
                    self.active.pop(sid, None)
            if sid in self.stopped:
                return
            self._check(ctx)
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
        self._check(ctx)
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
            # English subtitles are a translation only for a song in another language, known by now: for an English
            # song (or one whose language isn't known yet) they're the same words, not a translation
            en = self._choose_sub(choices, lang, "auto", english=True) if lang in languages.LANGUAGES and lang != "en" else None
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
                fs.delete(f)

    def _check_lrclib(self, sid):
        s = self.store.song(sid)
        try:
            found = self._lrclib_names(s)
        except Exception:
            return
        good = [f for f in found if f["synced"] and (not s.get("duration") or abs((f["duration"] or 0) - s["duration"]) < 8)]
        if good:
            self.events.emit("lrclib", id=sid, count=len(good))

    def _job_transcribe(self, sid, model=None, ctx=None):
        s = self.store.song(sid)
        if not s or sid in self.stopped:
            return
        model = model or self.settings.get("model") or "turbo"
        self.store.save_song(sid, status="working")
        self.progress(sid, "Getting the speech model ready...", 0.2)
        result = self._run_whisper(sid, s, model, ctx=ctx)
        self._check(ctx)  # a result from before a Stop is never written
        words = result["words"]
        self.store.save_transcript(sid, words, model)
        lang = s.get("lang")
        heard = result.get("language")
        if lang not in languages.LANGUAGES and lang not in languages.OTHER and (heard in languages.LANGUAGES or heard in languages.OTHER):
            self.store.save_song(sid, lang=heard)  # a language not studied yet is kept too (Spanish...)
            if result.get("lang_sure") is False:  # the song's parts disagreed: the window asks (F13)
                self.store.save_song(sid, lang_unsure=1)
                self.events.emit("lang_unsure", id=sid, lang=heard, votes=result.get("lang_votes") or {})
        if s.get("lyrics_given") and self._given_lyrics(sid, words):  # lyrics that came with the file (features/files)
            self.analyze(sid)
            self.store.save_song(sid, status="ready", step="", error="")
            self._done(sid)
            threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
            self.events.emit("song", id=sid, status="ready")
            self.events.emit("songs")
            return
        lines = lyr.lines_from_transcript(words)
        if not lines:
            raise UserError("No singing was found in this song. You can paste the lyrics instead.")
        try:  # singing no line covers (fast, quiet...): listened to again, slowed down (needs the separated voice)
            self.progress(sid, "Listening again to the parts without lyrics...", 0.96)
            lines = self.fill_missed_singing(sid, lines, ctx=ctx) or lines
        except Exception as e:
            if isinstance(e, Cancelled):
                raise
            traceback.print_exc()
        self._check(ctx)
        self.store.save_lines(sid, lines)
        self.store.save_song(sid, lyrics_source=f"Transcription ({model})")
        self.analyze(sid)
        self.store.save_song(sid, status="ready", step="", error="")
        self._done(sid)
        threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
        self.events.emit("song", id=sid, status="ready")
        self.events.emit("songs")

    def _job_timing(self, sid, clean=False, ctx=None):
        """Listens to a song only to learn when each word is sung: lyrics that came from elsewhere, or (clean) the
        song again on its separated voice once it has a karaoke version, for more precise karaoke timing."""
        s = self.store.song(sid)
        if not s or not s.get("audio") or (self.store.transcript(sid) and not clean):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        if clean and not voice.exists():
            return
        model = self.settings.get("model") or "turbo"
        result = self._run_whisper(sid, s, model, quiet=True, voice=voice if clean else None, ctx=ctx)
        self._check(ctx)
        if result.get("words"):
            self.store.save_transcript(sid, result["words"], model)
        if clean and (s.get("lyrics_source") or "").startswith("Transcription"):
            try:  # the separated voice is new: singing no line covers is listened to again
                lines = self.fill_missed_singing(sid, ctx=ctx)  # (Stop: it raises, nothing is written)
                if lines:
                    self.store.save_lines(sid, lines)
                    self.analyze(sid)
                    threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
                    self.events.emit("song", id=sid, status="ready")
            except Cancelled:
                raise
            except Exception:
                traceback.print_exc()
        self.events.emit("timing", id=sid)
        if clean:
            self._queue_align(sid, force=True)

    def _relisten(self, sid, ctx=None):
        """Re-analyze song › Lyric timing: the words listened to again, then each line moved to where it's sung
        (only near where it is now, so a line can't jump to a repeat of it elsewhere)."""
        s = self.store.song(sid)
        if not s or not s.get("audio"):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        try:
            result = self._run_whisper(sid, s, self.settings.get("model") or "turbo", quiet=True,
                                       voice=voice if voice.exists() else None, ctx=ctx)
            self._check(ctx)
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

    def _run_whisper(self, sid, s, model, quiet=False, voice=None, ctx=None):
        """transcribe.py in its own process (F10), on the clean voice when there is one. ctx: the job it runs in."""
        voice = voice or self._clean_vocals(sid, s, quiet, ctx=ctx)
        lo, span = (0.45, 0.5) if voice else (0.2, 0.75)
        out = Path(tempfile.gettempdir()) / f"lyricards-{sid}.json"
        if ctx is not None:
            ctx.temp(out)
        device = {"on": "cuda", "off": "cpu"}.get(self.settings.get("gpu"), "auto")
        PARTIAL.mkdir(parents=True, exist_ok=True)
        partial = PARTIAL / f"{sid}.json"
        args = {"audio": str(voice or AUDIO / s["audio"]), "lang": s.get("lang") or "auto", "model": model, "device": device,
                "out": str(out), "partial": str(partial), "threads": max(1, (os.cpu_count() or 4) // self._limit())}

        def progress(frac, eta, text):
            if not quiet:
                self.progress(sid, text, lo + span * frac, eta)
        try:
            tail = run_worker("transcribe", args, ctx=ctx, on_progress=progress,
                              on_start=lambda h: self.active.__setitem__(sid, h))
        except WorkerFailed as e:
            raise UserError(f"Couldn't write down the lyrics: {e}")
        finally:
            self.active.pop(sid, None)
        if not out.exists():
            raise UserError(f"Couldn't write down the lyrics: {tail[-1] if tail else 'unknown error'}")
        result = json.loads(out.read_text(encoding="utf-8"))
        fs.delete(out)
        fs.delete(partial)
        return result

    def analyze(self, sid):
        s = self.store.song(sid)
        if s.get("lang") not in languages.LANGUAGES:
            text = " ".join(l["text"] for l in self.store.lines(sid))
            guess = "" if s.get("lang") in languages.OTHER else languages.detect(text)  # a language set by hand stays
            if not guess:  # a language that isn't studied yet: the lyrics still show, word by word
                lines = self.store.lines(sid)
                for l in lines:
                    l["segs"] = languages.plain(l["text"])
                self.store.save_lines(sid, lines)
                return
            self.store.save_song(sid, lang=guess)
            s["lang"] = guess
        L = self.lang(s["lang"])
        lines = self.store.lines(sid)
        for l in lines:
            l["segs"] = L.analyze(l["text"])
        if s["lang"] == "ja":  # the furigana you corrected win (F20)
            lines = self.user_readings(self.store.song(sid) or s, lines)
        self.store.save_lines(sid, lines)

    def cancel(self, id):
        """Stop button: ends a running job at once, or takes a waiting song out of the queue."""
        self.stopped.add(id)
        threading.Timer(2, lambda: fs.delete(PARTIAL / f"{id}.json")).start()  # Stop means start over
        self.jobs.stop(id)  # waiting steps dropped; running ones ended with their processes (infra/jobs.py)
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
