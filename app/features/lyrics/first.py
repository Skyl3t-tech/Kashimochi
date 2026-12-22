"""Lyrics from LRCLIB before any transcription (V, 22 Dec): when LRCLIB has the song, its lyrics are used; the song is
transcribed only when it doesn't. Synced lyrics of a recording of the same length are used at once, with their times;
otherwise only the words are, timed from the transcription. Either way, what the speech model hears checks them:
lyrics that aren't this song's give way to the transcription."""
import threading

import lang as languages
import lyrics as lyr
from infra import log


class LrclibFirstApi:
    HEARD_ENOUGH = 0.3  # share of the lyrics the transcription must have heard too (lyrics.heard_share)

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

    def _transcribe_with(self, sid, found):
        """The transcription, which gives the words found (if any) their times (features/files _given_lyrics)."""
        if found:
            text = "\n".join(l["text"] for l in lyr.plain_to_lines(found["text"]))
            self._found_lang(sid, text)
            self.store.save_song(sid, lyrics_given=text, lyrics_source="LRCLIB")
        self._queue_transcription(sid, None)

    def _check_found(self, sid, words, model):
        """The song was listened to: are LRCLIB's lyrics (not ones you chose or corrected) what is sung, and when?"""
        s = self.store.song(sid)
        lines = self.store.lines(sid)
        if not s or s.get("lyrics_source") != "LRCLIB" or not lines:
            return
        if lyr.heard_share(lines, words) < self.HEARD_ENOUGH:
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
