"""Where a new song's lyrics come from, in V's order (23 Dec): the video's own subtitles (_song_subtitles),
then LRCLIB, then you: its page offers to look them up on the lyrics sites or to paste them, and, last, to write them
down from the singing. Nobody is asked for a song queued to be sung (Karaoke, a party's guest), or with Settings ›
Lyrics & languages › Lyrics › "When no lyrics are found" set to write them down.
LRCLIB's lyrics. Synced lyrics of a recording of the same length are used at once, with their times;
otherwise only the words are, timed from the transcription. Either way, what the speech model hears checks them:
lyrics that aren't this song's give way to the transcription."""
import json
import threading
import traceback

import lang as languages
import lyrics as lyr
import video as vid
from infra import fs, log

NO_TIMING = " (no timing)"  # the end of lyrics_source, for lines nothing timed yet (use_lyrics)


class LrclibFirstApi:
    HEARD_ENOUGH = 0.3  # share of the lyrics the transcription must have heard too (lyrics.heard_share)

    def _song_subtitles(self, sid, info):
        """Lyrics from the video's own subtitles when it has people-made ones in the language being
        studied (timed already, usually more accurate than a transcription); English subtitles become
        the line-by-line translation. False when there are none: they're looked for elsewhere (_lyrics_elsewhere)."""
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

    def _lrclib_first(self, sid):
        """-> (LRCLIB's entry, "synced" or "text"), or (None, ""): not there, not reachable, switched off, a clip, or a
        song that has lyrics already."""
        s = self.store.song(sid)
        if not s or not self.settings.get("check_lrclib") or (s.get("kind") or "song") != "song" or s.get("lyrics_given") \
                or not s.get("title") or self.store.lines(sid) or self.store.transcript(sid):
            return None, ""
        self.progress(sid, "Looking for the lyrics on LRCLIB...", 0.21)
        titles = [s.get("title_native"), s["title"], lyr.bare_title(s["title"])]
        artists = [s.get("artist_native"), s.get("artist")]
        lang = s.get("lang")
        try:
            rows = self._lrclib_names(s)
            best = lyr.lrclib_best(rows, titles, artists, s.get("duration"), lang)
            if not best[0]:  # its artist may be written otherwise there (태양, TAEYANG)
                rows = lyr.lrclib_search(titles[2], "", s.get("duration"), lang)
                best = lyr.lrclib_best(rows, titles, artists, s.get("duration"), lang)
        except Exception as e:
            log.say("lyrics", f"{sid}: LRCLIB didn't answer ({type(e).__name__}: {e})")
            return None, ""
        log.say("lyrics", f"{sid}: LRCLIB: " + (f"entry {best[0]['id']}, {best[1]}" if best[0] else "not there"))
        return best

    def _found_lang(self, sid, text):
        if self.store.song(sid).get("lang") not in languages.LANGUAGES:
            guess = languages.detect(text)
            if guess:
                self.store.save_song(sid, lang=guess)

    def _use_found(self, sid, found):
        """Synced lyrics: the song is ready now; each word's time (and the check) comes from the singing after."""
        lines = lyr.parse_lrc(found["text"])
        lyr.fill_gaps(lines, self.store.song(sid).get("duration"))
        self._found_lang(sid, found["text"])
        self.store.save_lines(sid, lines)
        self.store.save_song(sid, lyrics_source="LRCLIB", lyrics_page="")
        self._ready_with_lyrics(sid)

    def _lyrics_elsewhere(self, sid, ctx=None):
        """A song without lyrics of its own: LRCLIB, else its page asks (or the transcription, see the top)."""
        found, how = self._lrclib_first(sid)
        self._check(ctx)
        if how == "synced":
            self._use_found(sid, found)
        elif found or self.store.song(sid).get("auto_kara") or self.settings.get("no_lyrics") == "write":
            self._transcribe_with(sid, found)
        else:
            self._ask_lyrics(sid)

    def _ask_lyrics(self, sid):
        """The song can be played, and its page (and its tile) says no lyrics were found and what can be done."""
        log.say("lyrics", f"{sid}: none found; waiting for yours")
        self.store.save_song(sid, status="ready", step="", error="")
        self._done(sid)
        self.events.emit("song", id=sid, status="ready", no_lyrics=True)
        self.events.emit("songs")

    def _no_lyrics(self, s):
        return s.get("status") == "ready" and (s.get("kind") or "song") == "song" and bool(s.get("audio")) and \
            not self.store.one("SELECT 1 n FROM lines WHERE song_id = ? LIMIT 1", (s["id"],))

    def _time_given(self, sid, words):
        """Lyrics you pasted without times into a song that was never listened to: now it was, each line gets its own."""
        s = self.store.song(sid)
        source, lines = (s or {}).get("lyrics_source") or "", self.store.lines(sid)
        if not source.endswith(NO_TIMING) or not lines:
            return
        self.store.save_lines(sid, lyr.align([{"start": None, "end": None, "text": l["text"]} for l in lines], words))
        self.store.save_song(sid, lyrics_source=source.removesuffix(NO_TIMING) + " (timed from the transcription)")
        self.analyze(sid)
        self.events.emit("song", id=sid, status="ready")
        self.events.emit("songs")

    def _transcribe_with(self, sid, found):
        """The transcription, which gives the words found (if any) their times (features/files _given_lyrics)."""
        if found:
            text = "\n".join(l["text"] for l in lyr.plain_to_lines(found["text"]))
            self._found_lang(sid, text)
            self.store.save_song(sid, lyrics_given=text, lyrics_source="LRCLIB")
        self._queue_transcription(sid, None)

    def _check_found(self, sid, words, model, sure=True):
        """The song was listened to: are LRCLIB's lyrics (not ones you chose or corrected) what is sung, and when?
        sure: False when a lighter speech model listened (a phone short of memory): it doesn't overrule them."""
        s = self.store.song(sid)
        lines = self.store.lines(sid)
        if not s or s.get("lyrics_source") != "LRCLIB" or not lines:
            return
        if lyr.heard_share(lines, words) < self.HEARD_ENOUGH:
            if not sure:
                return
            new = lyr.lines_from_transcript(words)
            if not new:
                return
            log.say("lyrics", f"{sid}: LRCLIB's lyrics aren't what is sung; the transcription is used")
            self.store.save_lines(sid, new)
            self.store.save_song(sid, lyrics_source=f"Transcription ({model})")
            self.analyze(sid)
            threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
        else:
            shift = lyr.clock_shift(lines, words)
            if not shift:
                return
            log.say("lyrics", f"{sid}: LRCLIB's times moved by {shift} s to fit this recording")
            self.store.save_lines(sid, [{"start": round(max(0.0, l["start"] + shift), 2), "end": round(max(0.1, l["end"] + shift), 2),
                                         "text": l["text"]} for l in lines])
            self.analyze(sid)
        self.events.emit("song", id=sid, status="ready")
        self.events.emit("songs")
