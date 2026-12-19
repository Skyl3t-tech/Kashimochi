"""Precise lyric timing: forced alignment of the lyrics on the clean voice (MMS model, downloaded once). The window's API methods (/api/<name>), mixed into server.Api.

voice_activity(), _voice_gaps(), _voice_activity_later(): Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/play.py lines 27–43 and 70–105, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F17 "publish")
(adapted: this app's ffmpeg call and events; the song's timing is sent again with "timing").
_heard_kept(), _keep_heard(): Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/play.py lines 45 and 182–199, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F18 "publish")
(adapted: "given" also covers lyrics pasted into a song, which this app marks "Pasted"; used by the library's song()).
"""
import json
import subprocess
import threading
import time
import traceback

import lang as languages
import media
from core.timing import KEEP, voice_gaps
from appname import REPO
from infra import fs, log, net
from paths import KARAOKE_DIR, MODELS, NO_WINDOW, VOCALS_DIR

HEARD_KEEP = 0.5  # share of a given line's characters heard by the transcription for its heard timing to be kept (F18)
ALIGN_DIR = MODELS / "aligner"  # the lyric-timing model (MMS forced aligner), downloaded once
ALIGN_TAG = "models"  # the app repo's release that holds it
ALIGN_FILES = ("mms-fa-int8.onnx", "mms-fa-labels.json")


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
        if s and self._karaoke_ready(id, s) and not (KARAOKE_DIR / f"{id}.align.json").exists():
            self._queue_align(id)  # a song made into karaoke before precise timing existed
        return False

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
            last = [0.0]

            def progress(done, total):
                if total and time.time() - last[0] > 1:
                    last[0] = time.time()
                    self.events.emit("align", progress=done / total, step=f"Getting the lyric timing model: {done / 1e6:.0f} of {total / 1e6:.0f} MB")
            try:  # checked against the SHA-256 GitHub publishes for the release file (F45)
                url, sha, size = net.github_asset(REPO, ALIGN_TAG, name)
                if not sha:
                    raise net.BadDownload("the release publishes no SHA-256 for it")
                net.download(url, dest, sha256=sha, size=size, progress=progress)
            except Exception as e:
                log.say("models", f"lyric timing model {name}: {e}")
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
