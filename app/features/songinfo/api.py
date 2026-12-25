"""Editing a song (B5): the song's sections found from its lyrics (F14), its details and "Show the file" (F21), its
lyrics one line a row (F19) and its furigana (F20). The window's API methods (/api/<name>), mixed into server.Api.

Provenance: tobi-engine 0.72.0, tobi_engine/server/songinfo.py lines 54–55, 95–147 and 416–429, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F21 "publish")
Provenance: tobi-engine 0.72.0, tobi_engine/server/songinfo.py lines 264–362 and 451–489, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F19 "publish")
Provenance: tobi-engine 0.72.0, tobi_engine/server/songinfo.py lines 364–392, tobi_engine/pipeline/__init__.py lines 549–566, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F20 "publish")
Adapted: this app's store, events and precise-timing queue; the details sheet keeps 1.10's own Edit info (names,
language, tags) and adds the file and "Show the file"; the corrected-lines collection of the engine (F24, not part of
this app) and the video-text "shown" times were left out; with_readings() is this app's own (the engine's sits with
the lyric timing, F15/F16, not ported here).
"""
import difflib
import json
import re
from pathlib import Path

import lang as languages
import lyrics as lyr
import video as vid
from infra import log
from infra.errors import UserError
from paths import AUDIO


class SongInfoApi:
    @staticmethod
    def _sections_auto(s, lines):
        """The song's sections found from its timed lyrics (F14, sections.py): the suggestion shown where no sections
        were marked by hand in the Studio. -> [{"t", "end", "kind", "n"}]"""
        import sections
        try:
            return [{"t": x["start"], "end": x["end"], "kind": x["kind"], "n": x["n"]}
                    for x in sections.find([{**l, "idx": i} for i, l in enumerate(lines)], s.get("duration"))]
        except Exception:
            log.error("library", "sections")
            return []

    # ------------------------------------------------------------------ the song's details (F21)
    def song_show_file(self, id):
        """Show the song's file in the computer's file manager: your own file where it was added from (F01), else the
        library's copy of its sound or video. Only the song's own paths, never one from the caller. -> True"""
        s = self._songinfo_song(id)
        src = s.get("source_path")
        f = Path(src) if src and Path(src).is_file() else None
        if f is None:
            for which, base in (("audio", AUDIO), ("video", vid.VIDEOS)):
                if s.get(which) and (base / s[which]).is_file():
                    f = base / s[which]
                    break
        if f is None:
            raise UserError("The song's file isn't on this computer anymore.")
        return self._reveal(f)

    def song_details(self, id):
        """-> {"id", "title", "artist", "title_native", "artist_native", "album", "lang", "lyrics_source", "genre",
        "file": the file's name, "own_file": added from your own file, "lines": [{"idx", "start", "end", "text"}],
        "busy"}; Japanese songs: each line's "words" [{"t", "rb", "k": has kanji, "fixed": a reading you set}]."""
        s = self._songinfo_song(id)
        out = {k: s.get(k) for k in ("id", "title", "artist", "title_native", "artist_native", "album", "lang",
                                      "lyrics_source", "genre", "duration")}
        out["file"] = (s.get("source_path") or s.get("audio") or "").replace("\\", "/").rsplit("/", 1)[-1]
        out["own_file"] = bool(s.get("source_path"))
        lines = self.store.lines(id)
        out["lines"] = [{"idx": i, "start": l["start"], "end": l["end"], "text": l["text"]} for i, l in enumerate(lines)]
        if s.get("lang") == "ja":  # the words with kanji and their furigana, for Edit furigana
            fixed = _readings(s)
            for o, l in zip(out["lines"], lines):
                f = fixed.get(l["text"]) or {}
                o["words"] = [{"t": g.get("t", ""), "rb": g.get("rb") or [[g.get("t", ""), ""]],
                               "k": any(_kanji(c) for c in g.get("t", "")), "fixed": str(i) in f,
                               "l": ((g.get("w") or [{}])[0] or {}).get("k") or ""}
                              for i, g in enumerate(l.get("segs") or [])]
        out["busy"] = self._lyrics_busy(id, s)
        return out

    def _songinfo_song(self, id):
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        return s

    def _lyrics_busy(self, id, s):
        return s.get("status") in ("working", "queued") or self.jobs.busy(id, ("transcribe",))

    # ------------------------------------------------------------------ lyrics, one line a row (F19)
    def lyrics_edit(self, id, text, reset_readings=None, placed=None):
        """text: the lyrics, one line a row (empty rows left out). Lines matched to the old ones in order keep their
        times (reworded too); the others are timed from what the singing was heard as, else between their
        neighbours. Then the words are split again and the precise timing done again (when it's on).
        reset_readings: the lines you pasted in or rewrote: their corrected furigana go back to the worked-out ones;
        the other lines keep theirs. placed: [{"text", "at": seconds}]: new lines added where the song was playing
        ("Add a line at 0:42"). A row starting with a time tag ([01:23.45]) is placed there too. -> song_details"""
        s = self._songinfo_song(id)
        if self._lyrics_busy(id, s):
            raise UserError("Wait until the song is ready, then try again.")
        rows, tagged = [], []
        for r in str(text or "").splitlines():
            m = TIME_TAG.match(r.strip())
            r = " ".join((r.strip()[m.end():] if m else r).split())
            if r:
                rows.append(r)
                if m:
                    tagged.append({"text": r, "at": int(m.group(1)) * 60 + float(m.group(2).replace(":", "."))})
        if len(rows) > MAX_LINES:
            raise UserError(f"Lyrics can have up to {MAX_LINES:,} lines. These have {len(rows):,}.")
        if not rows:
            raise UserError("The lyrics are empty.")
        old = self.store.lines(id)
        reset = {" ".join(str(r).split()) for r in reset_readings or []} & set(rows)
        fix = _readings(s)
        if reset and any(t in fix for t in reset):
            fix = {t: v for t, v in fix.items() if t not in reset}
            self.store.save_song(id, readings=json.dumps(fix, ensure_ascii=False) if fix else None)
            if [l["text"] for l in old] == rows:  # the same lyrics pasted again: only their furigana go back
                self.analyze(id)
                self.events.emit("song", id=id, status="ready")
                return self.song_details(id)
        if [l["text"] for l in old] == rows and not tagged:
            return self.song_details(id)
        lines = _carry_times(old, rows)
        same = _unchanged(old, rows)
        given = set()  # (lines added at a given time: kept there)
        for x in placed or []:
            t, at = " ".join(str(x.get("text") or "").split()), x.get("at")
            if not isinstance(at, (int, float)) or at < 0:
                continue
            k = next((k for k, l in enumerate(lines) if l["text"] == t and l["start"] is None and k not in given), None)
            if k is not None:
                lines[k]["start"], lines[k]["end"] = round(float(at), 2), round(float(at) + 3.0, 2)
                given.add(k)
        j = 0
        for x in tagged:  # rows with a time tag: that time, in order (a chorus sung twice is two rows)
            k = next((k for k in range(j, len(lines)) if lines[k]["text"] == x["text"]), None)
            if k is not None:
                lines[k]["start"], lines[k]["end"] = round(x["at"], 2), round(x["at"] + 3.0, 2)
                given.add(k)
                j = k + 1
        lines, same, given = _place_given(lines, same, given)  # a line put at a time goes where that time is
        words = self.store.transcript(id)
        if words:  # pasted or reworded lines: placed where the singing has them
            timed = lyr.align([dict(l) for l in lines], words, fill=False)
            for k, (l, a) in enumerate(zip(lines, timed)):
                if k not in same and k not in given and a["start"] is not None:
                    l["start"], l["end"] = a["start"], a["end"]
            _keep_order(lines, same | given)
        if any(l["start"] is None for l in lines):
            lyr.fill_gaps(lines, s.get("duration"))
        for k in given:  # (ends before the next line starts)
            nxt = next((l["start"] for l in lines[k + 1:] if l["start"] is not None), None)
            if lines[k]["start"] is not None and nxt is not None and lines[k]["start"] < nxt < lines[k]["end"]:
                lines[k]["end"] = nxt
        self.store.save_lines(id, [{"start": l["start"], "end": l["end"], "text": l["text"]} for l in lines])
        source = s.get("lyrics_source") or ""
        if not old or s.get("status") in ("failed", "stopped"):  # lyrics given to a song with none
            self.store.save_song(id, status="ready", error="", step="",
                                 lyrics_source="Pasted" + (" (timed from the transcription)" if words else " (no timing)"))
        else:
            self.store.save_song(id, lyrics_source=(source.split(" (corrected")[0] + " (corrected by you)").strip())
        if s.get("lang") in (None, "", "auto"):  # not known yet: guessed from the lyrics' characters
            guess = languages.detect("\n".join(rows))
            if guess:
                self.store.save_song(id, lang=guess)
        self.analyze(id)
        if s.get("audio"):
            self._queue_align(id, force=True)
        self.events.emit("song", id=id, status="ready")
        self.events.emit("songs")
        return self.song_details(id)

    # ------------------------------------------------------------------ furigana (F20)
    def reading_choices(self, word, lemma=None):
        """Readings to offer for a word in Edit furigana: the dictionary's, in hiragana, most common first. -> [kana]"""
        from lang.kana import to_hiragana
        L = self.lang("ja")
        out = []
        for w in (word, lemma):
            if not w:
                continue
            try:
                found = L.lookup(w, 8)
            except Exception:  # (no Japanese dictionary yet: nothing to offer)
                found = []
            for e in found:
                r = to_hiragana(e.get("reading") or "")
                if r and r not in out:
                    out.append(r)
        return out[:6]

    def readings_save(self, id, fixes):
        """fixes: [{"text": the line, "seg": the word's index, "r": its reading in kana, or "" to go back to the
        worked-out one}]. Kept by line text and word, over the readings the app works out, also after the song is
        analysed again. -> song_details"""
        s = self._songinfo_song(id)
        if s.get("lang") != "ja":
            raise UserError("Furigana are only for songs in Japanese.")
        if self._lyrics_busy(id, s):
            raise UserError("Wait until the song is ready, then try again.")
        fix = _readings(s)
        texts = {l["text"] for l in self.store.lines(id)}
        for x in fixes or []:
            text, seg, r = str(x.get("text") or ""), int(x.get("seg", -1)), "".join(str(x.get("r") or "").split())
            if text not in texts or seg < 0:
                continue
            if r and not KANA.fullmatch(r):
                raise UserError(f"Write the reading of a word in kana (ひらがな or カタカナ): {r}")
            f = fix.setdefault(text, {})
            if r:
                f[str(seg)] = r
            else:
                f.pop(str(seg), None)
            if not f:
                fix.pop(text, None)
        self.store.save_song(id, readings=json.dumps(fix, ensure_ascii=False) if fix else None)
        self.analyze(id)  # the words split again, the corrected readings over them
        self.events.emit("song", id=id, status="ready")
        return self.song_details(id)

    def user_readings(self, s, lines):
        """The readings you corrected (songs.readings, by line text and word), over the worked-out ones: they win.
        (with_readings is this app's own, on 1.10's kana.furigana.)"""
        fix = _readings(s)
        if not fix:
            return lines
        for l in lines:
            f = fix.get(l.get("text"))
            segs = l.get("segs") or []
            if f and segs:
                l["segs"] = with_readings(segs, {int(k): r for k, r in f.items() if int(k) < len(segs)})
        return lines


MAX_LINES = 2000
TIME_TAG = re.compile(r"^\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]\s*")
KANA = re.compile(r"[\u3041-\u309f\u30a0-\u30ffー・]+")


def _kanji(c):
    return "\u4e00" <= c <= "\u9fff" or "\u3400" <= c <= "\u4dbf" or c in "々〆ヶ"


def _readings(s):
    try:
        return json.loads(s.get("readings") or "{}") or {}
    except ValueError:
        return {}


def _unchanged(old, rows):
    """The indexes of the rows that are an old line unchanged (they keep their time as it is)."""
    sm = difflib.SequenceMatcher(None, [l["text"] for l in old], rows, autojunk=False)
    return {b0 + k for op, a0, a1, b0, b1 in sm.get_opcodes() if op == "equal" for k in range(b1 - b0)}


def _carry_times(old, rows):
    """The new rows as lines, with the times of the old lines they replace: equal lines, and reworded ones (a block
    of as many changed lines as before) keep theirs; added lines get none."""
    olds = [l["text"] for l in old]
    out = [{"text": r, "start": None, "end": None} for r in rows]
    sm = difflib.SequenceMatcher(None, olds, rows, autojunk=False)
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op == "equal" or (op == "replace" and a1 - a0 == b1 - b0):
            for k in range(b1 - b0):
                out[b0 + k]["start"], out[b0 + k]["end"] = old[a0 + k]["start"], old[a0 + k]["end"]
        elif op == "replace":  # merged or split lines: the block's time shared out by length
            a, b = old[a0]["start"], old[a1 - 1]["end"]
            if a is not None and b is not None and b > a:
                n = sum(max(1, len(r)) for r in rows[b0:b1])
                t = a
                for k in range(b0, b1):
                    d = (b - a) * max(1, len(rows[k])) / n
                    out[k]["start"], out[k]["end"] = round(t, 2), round(t + d, 2)
                    t += d
    return out


def _place_given(lines, same, given):
    """Lines you put at a time ([0:42] or "Add a line here") move to where that time falls among the timed lines, so
    the lines after them keep their own times (left where they were typed, a later line would look out of order and
    lose its time). -> (lines, same, given) with the indexes renumbered."""
    if not given:
        return lines, same, given
    tagged = [dict(l, _same=k in same, _given=k in given) for k, l in enumerate(lines)]
    moved = [l for l in tagged if l["_given"]]
    rest = [l for l in tagged if not l["_given"]]
    for l in sorted(moved, key=lambda l: l["start"]):
        at = next((i for i, r in enumerate(rest) if r["start"] is not None and r["start"] > l["start"]), None)
        if at is None:  # after every timed line: after the last of them (untimed lines after it stay after)
            last = max((i for i, r in enumerate(rest) if r["start"] is not None), default=-1)
            at = last + 1
        rest.insert(at, l)
    out = [{k: v for k, v in l.items() if not k.startswith("_")} for l in rest]
    return out, {k for k, l in enumerate(rest) if l["_same"]}, {k for k, l in enumerate(rest) if l["_given"]}


def _keep_order(lines, fixed=frozenset()):
    """Lines timed out of order lose their time (filled in between their neighbours after). The fixed ones (unchanged,
    or put at a time by you) always keep theirs: a realigned line that lands outside its fixed neighbours is the one
    that goes."""
    for k, l in enumerate(lines):
        if k in fixed or l["start"] is None:
            continue
        before = max((lines[i]["start"] for i in fixed if i < k and lines[i]["start"] is not None), default=None)
        after = min((lines[i]["start"] for i in fixed if i > k and lines[i]["start"] is not None), default=None)
        if (before is not None and l["start"] < before - 0.5) or (after is not None and l["start"] > after + 0.5):
            l["start"] = l["end"] = None
    last = -1.0
    for k, l in enumerate(lines):
        if l["start"] is None:
            continue
        if l["start"] < last - 0.5 and k not in fixed:
            l["start"] = l["end"] = None
        else:
            last = l["start"]


def with_readings(segs, fixes):
    """The words with the readings you set ({word index: kana}): the furigana over the kanji worked out from it, the
    dictionary reading of the word replaced, and the word marked as corrected. (This app's own code.)"""
    from lang.kana import furigana, to_hiragana
    out = []
    for i, g in enumerate(segs):
        r = fixes.get(i)
        if r and any(_kanji(c) for c in g.get("t", "")):
            g = {**g, "rb": [list(p) for p in furigana(g["t"], r)], "fixed": True}
            if g.get("w"):
                g["w"] = [{**g["w"][0], "r": to_hiragana(r)}] + list(g["w"][1:])
        out.append(g)
    return out
