"""Precise lyric timing: forced alignment of the lyrics on the clean voice, with a language's own model where there is
one, else MMS (F15; models downloaded once). The window's API methods (/api/<name>), mixed into server.Api.

_aligner_model(), _align_song(), _run_align(), _apply_alignment() (its readings): Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/align.py lines 58–201, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F15 "publish")
(adapted: the commercial-use check of a model left out; MMS kept for languages without a model of their own; this
app's downloads, worker and events; 1.10's queue kept).

voice_activity(), _voice_gaps(), _voice_activity_later(): Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/play.py lines 27–43 and 70–105, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F17 "publish")
(adapted: this app's ffmpeg call and events; the song's timing is sent again with "timing").
_heard_kept(), _keep_heard(): Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/play.py lines 45 and 182–199, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F18 "publish")
(adapted: "given" also covers lyrics pasted into a song, which this app marks "Pasted"; used by the library's song()).
"""
import json
import os
import subprocess
import threading
import time
import traceback
from pathlib import Path

import lang as languages
import media
from core.timing import KEEP, voice_gaps
from appname import REPO
from infra import fs, log, net
from paths import KARAOKE_DIR, MODELS, NO_WINDOW, VOCALS_DIR

HEARD_KEEP = 0.5  # share of a given line's characters heard by the transcription for its heard timing to be kept (F18)
ALIGN_DIR = MODELS / "aligner"  # the lyric-timing models, downloaded once: MMS here, a language's own in <lang>/
ALIGN_TAG = "models"  # the app repo's release that holds them
ALIGN_FILES = ("mms-fa-int8.onnx", "mms-fa-labels.json")  # Meta's MMS forced aligner (CC BY-NC 4.0), any language
LANG_FILES = ("model.onnx", "labels.json")  # a language's own model (F15): wav2vec2 converted to ONNX
MMS_MIN_CONF = 0.12  # the lowest confidence of an MMS line (1.10's)
LANGUAGE_NAMES = {"en": "English", "ko": "Korean", "ja": "Japanese", "zh": "Chinese"}


def voice_activity(voice, out, sr=8000, hop=0.05):
    """Each 50 ms of the separated voice: 1 if someone sings (louder than 30 dB under its loud parts), else 0 (F17)."""
    import numpy as np
    p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(voice), "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise RuntimeError("couldn't read the voice")
    x = np.frombuffer(p.stdout, np.float32)
    n = int(sr * hop)
    k = len(x) // n
    if not k:
        frames = []
    else:
        rms = np.sqrt(np.mean(x[:k * n].reshape(k, n).astype(np.float64) ** 2, axis=1)) + 1e-9
        db = 20 * np.log10(rms)
        thr = max(float(np.percentile(db, 95)) - 30.0, -60.0)
        frames = [int(v) for v in (db > thr)]
    fs.atomic_write(out, json.dumps({"hop": hop, "frames": frames}))


class AlignApi:
    # ---------------------------------------------------------------- lyrics you gave (F18)
    @staticmethod
    def _heard_kept(s, lines):
        """Lyrics you gave (pasted, or corrected in the lyrics sheet): what the transcription heard, matched to their
        words character by character (karaoke_times), is kept wherever most of a line was heard; the precise timing
        and the melody only do the rest. -> {line index: (kt, kx)} to put back with _keep_heard."""
        src = s.get("lyrics_source") or ""
        if not (src.startswith("Pasted") or "corrected by you" in src):
            return {}
        return {i: (l["kt"], l["kx"]) for i, l in enumerate(lines) if l.get("kt") and l.get("kx", 0) >= HEARD_KEEP}

    @staticmethod
    def _keep_heard(lines, keep):
        for i, (kt, kx) in keep.items():
            l = lines[i]
            l["kt"], l["kx"], l["kt_heard"] = kt, kx, True
            for k in ("kt_fa", "kt_mel"):
                l.pop(k, None)

    # ---------------------------------------------------------------- where nobody sings (F17)
    def _voice_gaps(self, sid):
        """Where nobody sings (core.timing.voice_gaps), from the loudness of the separated voice (rap and whispers
        count: not the pitch), worked out once in the background and kept in <sid>.vad.json; none before it is
        (opening a song never waits)."""
        voice, f = KARAOKE_DIR / f"{sid}.voice.m4a", KARAOKE_DIR / f"{sid}.vad.json"
        if not voice.exists():
            return []
        if not f.exists() or f.stat().st_mtime < voice.stat().st_mtime:
            self._voice_activity_later(sid)
            return []
        cache = self.__dict__.setdefault("_gaps_cache", {})
        m = f.stat().st_mtime
        if cache.get(sid, (None,))[0] != m:
            try:
                v = json.loads(f.read_text(encoding="utf-8"))
                cache[sid] = (m, voice_gaps(v["frames"], v["hop"]))
            except (OSError, ValueError, KeyError):
                cache[sid] = (m, [])
        return cache[sid][1]

    def _voice_activity_later(self, sid):
        """<sid>.vad.json, in the background (once at a time per song); the song's timing is sent again after."""
        busy = self.__dict__.setdefault("_vad_busy", set())
        if sid in busy:
            return
        busy.add(sid)

        def run():
            try:
                voice_activity(KARAOKE_DIR / f"{sid}.voice.m4a", KARAOKE_DIR / f"{sid}.vad.json")
                self.events.emit("timing", id=sid)
            except Exception as e:
                log.say("timing", "voice activity:", sid, e)
            finally:
                busy.discard(sid)
        threading.Thread(target=run, daemon=True, name="voice-activity").start()

    def retime_check(self, id):
        """Opening a song to sing: one made into karaoke before this existed gets its finer timing now."""
        s = self.store.song(id)
        voice = VOCALS_DIR / f"{id}.flac"
        made = self.store.transcript_time(id)
        if s and self._karaoke_ready(id, s) and voice.exists() and made and made < voice.stat().st_mtime - 5:
            self._retime_after_karaoke(id)
            return True
        if s and self._karaoke_ready(id, s):
            f = KARAOKE_DIR / f"{id}.align.json"
            if not f.exists():
                self._queue_align(id)  # a song made into karaoke before precise timing existed
            elif self._maybe_off(id, f):
                self._queue_align(id, force=True)
        return False

    def _maybe_off(self, sid, f):
        """Timed by 0.5.1 or before with hardly a line landing: the whole song may be off (find_shift), looked at once."""
        from align_run import FEW
        try:
            made = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        n = sum(1 for l in self.store.lines(sid) if l["start"] is not None)
        return "shift" not in made and len(made.get("lines", {})) < FEW * n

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

    # ---------------------------------------------------------------- the timing models (F15)
    def _fetch_align(self, names, label):
        """Release files of the app's "models" release into ALIGN_DIR (names: {release name: path}), each checked
        against the SHA-256 GitHub publishes for it (F45). -> True when all are there."""
        for name, dest in names.items():
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            last = [0.0]

            def progress(done, total):
                if total and time.time() - last[0] > 1:
                    last[0] = time.time()
                    self.events.emit("align", progress=done / total, step=f"Getting the lyric timing model: {done / 1e6:.0f} of {total / 1e6:.0f} MB")
            try:
                url, sha, size = net.github_asset(REPO, ALIGN_TAG, name)
                if not sha:
                    raise net.BadDownload("the release publishes no SHA-256 for it")
                net.download(url, dest, sha256=sha, size=size, progress=progress)
            except Exception as e:
                log.say("models", f"lyric timing model {name}: {e}")
                return False
        self.events.emit("align", done=True, step=f"The lyric timing model is ready ({label}).")
        return True

    def _aligner_model(self, lang=None):
        """The lyric-timing model for a language: its own model (MODELS/aligner/<lang>/model.onnx + labels.json, from
        the "models" release as aligner-<lang>.onnx and aligner-<lang>.labels.json when it's published there), else
        MMS (the model 1.10 used, for every language). -> aligner.ModelInfo with .min_conf, or None (not downloaded).
        Only the labels are read here: the model runs in align_run.py."""
        import aligner
        cache = self.__dict__.setdefault("_aligners", {})
        tried = self.__dict__.setdefault("_align_tried", set())
        if lang and lang not in cache:
            folder = ALIGN_DIR / lang
            files = {f"aligner-{lang}.onnx": folder / LANG_FILES[0], f"aligner-{lang}.labels.json": folder / LANG_FILES[1]}
            have = all(p.exists() for p in files.values())
            if not have and lang not in tried:  # (asked once a run: a release without it means MMS)
                tried.add(lang)
                have = self._fetch_align(files, LANGUAGE_NAMES.get(lang, lang))
            if have:
                info = aligner.ModelInfo(folder / LANG_FILES[0], folder / LANG_FILES[1])
                info.min_conf = 0.0
                cache[lang] = info
        if lang in cache:
            return cache[lang]
        if "mms" not in cache:
            if not all((ALIGN_DIR / f).exists() for f in ALIGN_FILES) and \
                    not self._fetch_align({f: ALIGN_DIR / f for f in ALIGN_FILES}, "MMS"):
                return None
            info = aligner.ModelInfo(ALIGN_DIR / ALIGN_FILES[0], ALIGN_DIR / ALIGN_FILES[1])
            info.min_conf = MMS_MIN_CONF
            cache["mms"] = info
        return cache["mms"]

    def _align_song(self, sid, force=False):
        """Each line's syllables placed where they're sung in the separated voice; saved next to the karaoke files.
        Lines the model isn't sure about (or that changed since, or that land far from where they were heard) keep the
        timing worked out from the transcription. The model runs in its own process (align_run.py): a crash there
        doesn't touch the app."""
        s = self.store.song(sid)
        cache = KARAOKE_DIR / f"{sid}.align.json"
        if not s or s.get("lang") not in languages.LANGUAGES or (cache.exists() and not force):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        if not voice.exists():
            voice = KARAOKE_DIR / f"{sid}.voice.m4a"
        if not voice.exists():
            return
        model = self._aligner_model(s["lang"])
        if model is None:
            return
        L = self.lang(s["lang"]) if model.script == "kana" else None  # a hiragana model: readings chosen by the voice (F16)
        lines, options = [], {}
        for l in self.store.lines(sid):
            if l["start"] is None or l["end"] is None or not l.get("segs"):
                continue
            lines.append({k: l[k] for k in ("idx", "text", "start", "end", "segs")})
            o = L.reading_options(l["segs"]) if L is not None and hasattr(L, "reading_options") else None
            if o:
                options[str(l["idx"])] = {str(k): v for k, v in o.items()}
        if not lines:
            return
        job = {"voice": str(voice), "model": str(model.model), "labels": str(model.labels), "min_conf": model.min_conf,
               "lang": s["lang"], "lines": lines, "options": options,
               "shiftable": not self.store.word_times(sid)}  # (not once words were timed by hand in the Studio)
        # lines the song's model can't read (English in a Korean song): a model that reads letters, English's or MMS
        if model.script != "latin" and s["lang"] != "en":
            en = self._aligner_model("en")
            if en is not None and en.script == "latin":
                job["latin"] = {"model": str(en.model), "labels": str(en.labels), "min_conf": en.min_conf}
        got = self._run_align(sid, job)
        if got is None:
            return
        got, shift = got.get("lines", {}), got.get("shift") or 0.0
        if shift and not self._shift_song(sid, lines, shift):
            return
        fs.atomic_write(cache, json.dumps({"v": 1, "lines": got, "shift": shift}, ensure_ascii=False))
        self._align_cache = {}
        reread = sum(len(g.get("r") or {}) for g in got.values())
        log.say("timing", f"{sid}: {len(got)} lines aligned" + (f", {reread} words read as sung" if reread else ""))
        self.events.emit("timing", id=sid)

    def _shift_song(self, sid, asked, shift):
        """The lyrics were timed on another recording (a longer intro...): every line moves by the one offset measured on
        the voice (align_run.find_shift), instead of staying seconds off with nothing but the sync to correct it. A sync
        set by ear meanwhile did the same job, so it goes back to 0. False when the lyrics changed while it was measured."""
        lines = self.store.lines(sid)
        now = {l["idx"]: (l["text"], l["start"]) for l in lines}
        if any(now.get(l["idx"]) != (l["text"], l["start"]) for l in asked):
            return False
        for l in lines:
            if l["start"] is not None:
                l["start"] = round(max(0.0, l["start"] + shift), 2)
            if l["end"] is not None:
                l["end"] = round(max(0.1, l["end"] + shift), 2)
        self.store.save_lines(sid, lines)
        self.store.save_song(sid, sync=0)
        log.say("timing", f"{sid}: every line moved by {shift:+.2f} s, measured on the voice")
        return True

    def _run_align(self, sid, job):
        """align_run.py in its own process (in this one where there are none: the phone).
        -> {"lines": {line idx: …}, "shift": seconds} or None."""
        import tempfile
        from infra.workers import WorkerFailed, run_worker
        from plat.base import NotAvailable
        fd, jp = tempfile.mkstemp(prefix=f"km-align-{sid}-", suffix=".json")
        os.close(fd)
        out = Path(jp).with_suffix(".out.json")
        try:
            fs.atomic_write(jp, json.dumps(job, ensure_ascii=False))
            try:
                run_worker("align", {"job": jp, "out": str(out)}, silence=300)
            except NotAvailable:
                import align_run
                return align_run.run(job, report=None)
            except WorkerFailed as e:
                log.say("timing", f"{sid}: the timing model stopped: {e}")
                return None
            return json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            log.say("timing", f"{sid}: no timing: {e}")
            return None
        finally:
            fs.delete(jp, queue=False)
            fs.delete(out, queue=False)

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
            if g.get("r"):  # words read as the singer sings them: their furigana follow (F16)
                from aligner import with_readings
                segs = l["segs"] = with_readings(segs, {int(k): r for k, r in g["r"].items() if int(k) < len(segs)})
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
