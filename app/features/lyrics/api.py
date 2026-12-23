"""Lyrics: finding them (LRCLIB, sites, a page), using and editing them, their timing by hand, subtitles out, and lyrics read from a video. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import re
import threading
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import lang as languages
import lyrics as lyr
import video as vid
from infra import fs
from infra.errors import UserError
from paths import KARAOKE_DIR

from .first import NO_TIMING, LrclibFirstApi


class LyricsApi(LrclibFirstApi):
    def set_line_times(self, id, changes):
        """Lines moved or stretched in the Studio: [{idx, start, end}]. The karaoke fill follows (it's worked out
        from the line's time and what was heard in it)."""
        lines = self.store.lines(id)
        by = {l["idx"]: l for l in lines}
        hand = self.store.word_times(id)
        for c in changes or []:
            l = by.get(int(c["idx"]))
            if l is None:
                continue
            st, en = max(0.0, float(c["start"])), float(c["end"])
            if en - st < 0.2:
                en = st + 0.2
            self.store.x("UPDATE lines SET start = ?, end = ? WHERE song_id = ? AND idx = ?", (round(st, 2), round(en, 2), id, l["idx"]))
            if l["idx"] in hand and l.get("start") is not None:  # words timed by hand move with their line
                text, words = hand[l["idx"]]
                if abs((en - st) - ((l.get("end") or 0) - l["start"])) < 0.02:
                    d = st - l["start"]
                    self.store.set_word_times(id, l["idx"], text, [[round(w[0] + d, 3), round(w[1] + d, 3)] if w else w for w in words])
                else:
                    self.store.set_word_times(id, l["idx"], text, None)
            self._shift_alignment(id, l, st, en)
        self.events.emit("timing", id=id)
        return True

    def _shift_alignment(self, sid, l, st, en):
        """A line moved by hand: its precise timing moves with it (or, stretched, is dropped for the worked-out fill)."""
        f = KARAOKE_DIR / f"{sid}.align.json"
        if not f.exists() or l.get("start") is None:
            return
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        g = data.get("lines", {}).get(str(l["idx"]))
        if not g:
            return
        if abs((en - st) - ((l.get("end") or 0) - l["start"])) < 0.02:
            d = st - l["start"]
            g["t"] = [[round(x[0] + d, 3), round(x[1] + d, 3)] if x else x for x in g["t"]]
        else:
            data["lines"].pop(str(l["idx"]), None)
        fs.atomic_write(f, json.dumps(data))

    def set_word_times(self, id, idx, words=None):
        """A line's words timed by hand in the Studio: [[start, end]] per word (seg), or None to go back to the
        worked-out timing. Returns the line's karaoke fill as it now is."""
        l = next((x for x in self.store.lines(id) if x["idx"] == int(idx)), None)
        if not l:
            raise UserError("This line is no longer there.")
        if words is not None:
            words = [[round(max(0.0, float(w[0])), 3), round(max(float(w[0]), float(w[1])), 3)] if w else None for w in words]
        self.store.set_word_times(id, l["idx"], l["text"], words)
        self.events.emit("timing", id=id)
        return True

    def _lrclib_names(self, s):
        """LRCLIB, with the song's native-script names first when it has them, then its names in the alphabet."""
        tries = [(s.get("title_native"), s.get("artist_native") or s.get("artist")), (s["title"], s.get("artist")),
                 (lyr.bare_title(s["title"]), s.get("artist"))]
        found = []
        for title, artist in dict.fromkeys((t.strip(), (a or "").strip()) for t, a in tries if t and t.strip()):
            found = lyr.lrclib_search(title, artist, s.get("duration"), s.get("lang"))
            if found:
                break
        return found

    def lrclib(self, id):
        s = self.store.song(id)
        try:
            return self._lrclib_names(s)
        except Exception as e:
            raise UserError(f"Couldn't search LRCLIB ({e}).")

    def search_lrclib(self, title, artist="", duration=None, lang=None):
        try:
            return lyr.lrclib_search(title, artist, duration, lang)
        except Exception as e:
            raise UserError(f"Couldn't search LRCLIB ({e}).")

    def page_lyrics(self, id, url):
        if not re.match(r"^https?://", url or "", re.I):  # a web page, never a file on the computer
            raise UserError("Paste a link that starts with http:// or https://")
        s = self.store.song(id)
        L = self.lang(s["lang"]) if s.get("lang") in languages.LANGUAGES else None
        script = L.script if L else re.compile(r"[\uac00-\ud7a3\u3040-\u30ff\u4e00-\u9fff]")
        try:
            text = lyr.from_page(url, script)
        except Exception as e:
            text = ""
            err = str(e)
        else:
            err = ""
        if not text and self.hooks.get("render_page"):
            text = self.hooks["render_page"](url, script.pattern) or ""
            text = "\n".join(lyr.clean_lines(text))
        if not text:
            raise UserError("Couldn't find lyrics on that page" + (f" ({err})" if err else "") +
                            ". Copy them from the page and paste them instead.")
        return {"text": text}

    def lyric_sites(self):
        mine = self.settings.get("lyric_sites")
        return mine if isinstance(mine, list) else [dict(x) for x in lyr.DEFAULT_SITES]

    def save_lyric_sites(self, sites):
        clean = []
        for x in sites or []:
            if not x.get("search") or "{" not in x["search"] or not re.match(r"^https?://", x["search"]):
                raise UserError(f"The search address for {x.get('name') or 'a site'} needs {{q}} where the song name goes.")
            clean.append({"name": (x.get("name") or urllib.parse.urlparse(x["search"]).hostname or "Site")[:40],
                          "langs": [l for l in x.get("langs") or [] if l in languages.LANGUAGES] or list(languages.LANGUAGES),
                          "search": x["search"], "on": bool(x.get("on", True))})
        self.settings.update({"lyric_sites": clean})
        return clean

    def site_template(self, url, words):
        t = lyr.template_from_example((url or "").strip(), (words or "").strip())
        if not t:
            raise UserError("Couldn't find the words you searched in that address. Search the site for a song, copy the "
                            "address of the results page, and type exactly the words you searched.")
        return {"search": t, "name": (urllib.parse.urlparse(t).hostname or "").removeprefix("www.")}

    def _get_html(self, url):
        if not re.match(r"^https?://", url or "", re.I):  # a site's address, never a file (F39)
            raise UserError("A lyrics site's address must start with http:// or https://")
        try:
            return lyr.fetch_page(url)
        except Exception as e:
            render = self.hooks.get("render_html")
            if render:
                html_ = render(url)
                if html_:
                    return html_
            raise e

    def site_lyrics(self, id, title=None, artist=None, only=None):
        """Searches the switched-on lyrics sites for the song's language; returns what each one found."""
        s = self.store.song(id)
        title = (title if title is not None else s.get("title") or "").strip()
        artist = (artist if artist is not None else s.get("artist") or "").strip()
        lang = s.get("lang")
        L = self.lang(lang) if lang in languages.LANGUAGES else None
        script = L.script if L else re.compile(r"[\uac00-\ud7a3\u3040-\u30ff\u4e00-\u9fff]")
        sites = [x for x in self.lyric_sites() if x.get("on") and (not L or lang in x["langs"]) and (not only or x["name"] == only)]
        if not sites:
            raise UserError("No lyrics sites are switched on for this language. Add one in Settings → Lyrics sites.")

        def one(site):
            try:
                url = lyr.site_url(site["search"], title, artist)
                links = lyr.site_links(self._get_html(url), url, title, artist)
                if not links and artist and "{q}" in site["search"]:
                    url = lyr.site_url(site["search"], title, "")
                    links = lyr.site_links(self._get_html(url), url, title, artist)
                if not links:
                    return {"site": site["name"], "error": "No match for this song."}
                for score, link, label in links[:2]:
                    text = lyr.site_text(self._get_html(link), script)
                    if len(text) > 30:
                        return {"site": site["name"], "url": link, "found": label, "text": text, "lines": text.count("\n") + 1}
                return {"site": site["name"], "error": "Found the song, but couldn't read its lyrics.", "url": links[0][1]}
            except Exception as e:
                code = getattr(e, "code", None)
                why = "The site turned the visit away." if code in (403, 429, 503) else f"Couldn't reach the site ({e})."
                return {"site": site["name"], "error": why}

        with ThreadPoolExecutor(4) as ex:
            return list(ex.map(one, sites))

    def use_lyrics(self, id, text, source="Pasted", page="", retime=False):
        t0 = time.time()
        try:
            return self._use_lyrics(id, text, source, page, retime)
        finally:
            print(f"use_lyrics {id}: {time.time() - t0:.2f}s")  # in the log, to see where saving an edit spends its time

    def _use_lyrics(self, id, text, source, page, retime=False):
        lines = lyr.plain_to_lines(text)
        if not lines:
            raise UserError("There are no lyrics in that text.")
        timed = all(l["start"] is not None for l in lines)
        words = self.store.transcript(id)
        if timed and retime and words:
            # times read off the video say when a line is on screen; the singing inside that window is more exact
            sung = lyr.align([{**l, "start": None, "end": None} for l in lines], words, fill=False)
            n = 0
            for l, a in zip(lines, sung):
                if a["start"] is not None and l["start"] - 1.5 <= a["start"] <= max(l["end"] or 0, l["start"] + 8) + 0.5:
                    l["start"], l["end"] = a["start"], a["end"]
                    n += 1
            if n:
                source += " (timed from the singing)"
        elif not timed and words:
            lines = lyr.align(lines, words)
            source += " (timed from the transcription)"
        elif not timed:
            s = self.store.song(id)
            lyr.fill_gaps(lines, s.get("duration"))
            source += NO_TIMING
        self.store.save_lines(id, lines)
        self.store.save_song(id, lyrics_source=source, lyrics_page=page, status="ready", error="", step="")
        s = self.store.song(id)
        if s.get("lang") not in languages.LANGUAGES:
            guess = languages.detect(text)
            if guess:
                self.store.save_song(id, lang=guess)
        self.analyze(id)
        self.events.emit("songs")
        if not words:  # never listened to (the lyrics were looked up or pasted first): the times come from the singing
            self._queue_timing(id)
        return self.song(id)

    def edit_line(self, id, idx, text):
        s = self.store.song(id)
        line = self.store.one("SELECT * FROM lines WHERE song_id = ? AND idx = ?", (id, idx))
        segs = self.lang(s["lang"]).analyze(text) if s.get("lang") in languages.LANGUAGES else languages.plain(text)
        self.store.x("UPDATE lines SET text = ?, segs = ? WHERE song_id = ? AND idx = ?",
                     (text, json.dumps(segs, ensure_ascii=False), id, idx))
        return {"idx": idx, "text": text, "segs": segs, "start": line["start"], "end": line["end"]}

    def export_srt(self, id):
        """The clip's lines as an .srt subtitle file (in the export folder)."""
        s = self.store.song(id)
        lines = [l for l in self.store.lines(id) if l["start"] is not None]
        if not lines:
            raise UserError("There are no timed lines to save.")

        def ts(t):
            ms = int(round((t or 0) * 1000))
            return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"
        body = "\n".join(f"{i}\n{ts(l['start'])} --> {ts(l['end'])}\n{l['text']}\n" for i, l in enumerate(lines, 1))
        folder = Path(self.settings.get("export_folder") or Path.home() / "Downloads")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (re.sub(r'[<>:"/\\|?*]', "_", s["title"])[:120] + f".{s.get('lang') or 'xx'}.srt")
        fs.atomic_write(path, body)
        return {"path": str(path)}

    def _video_file(self, s):
        if s and s.get("video"):
            f = vid.VIDEOS / s["video"]
            if f.exists():
                return f
        return None

    def video_text_status(self, id):
        import ocr
        s = self.store.song(id)
        job = getattr(self, "_ocr", {}).get(id)
        return {"video": bool(self._video_file(s)), "models": ocr.have(s.get("lang")), "busy": bool(job and job.get("busy")),
                "lines": job.get("lines") if job else None}

    def read_video_text(self, id):
        """Reads the lyrics shown in the song's video, in the background ("ocr" events);
        the lines come back in the last event and from video_text_status."""
        import ocr
        s = self.store.song(id)
        path = self._video_file(s)
        if not path:
            raise UserError("This song has no video to read.")
        self._ocr = getattr(self, "_ocr", {})
        if self._ocr.get(id, {}).get("busy"):
            return True
        job = self._ocr[id] = {"busy": True, "lines": None}
        lang = s.get("lang") or ""

        def work():
            try:
                if not ocr.have(lang):
                    ocr.download(lang, lambda f: self.events.emit("ocr", id=id, progress=f * 0.1, step="Downloading the text reader…"))
                t0 = time.time()
                lines = ocr.read_video(path, lang, report=lambda f: self.events.emit(
                    "ocr", id=id, progress=0.1 + f * 0.9, step="Reading the video…"))
                print(f"ocr {id}: {len(lines)} lines in {time.time() - t0:.0f}s")
                job["lines"] = lines
                self.events.emit("ocr", id=id, done=True, lines=lines,
                                 step="Read {n} lines from the video." if lines else "No lyrics found in the video's picture.")
            except Exception as e:
                traceback.print_exc()
                self.events.emit("ocr", id=id, error=True, step=f"Couldn't read the video: {e}")
            finally:
                job["busy"] = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def lyrics_text(self, id, timed=False):
        lines = self.store.lines(id)
        if timed:
            return "\n".join(f"[{int(l['start'] // 60):02d}:{l['start'] % 60:05.2f}]{l['text']}" if l["start"] is not None
                             else l["text"] for l in lines)
        return "\n".join(l["text"] for l in lines)
