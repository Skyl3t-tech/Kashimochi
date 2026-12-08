"""Karaoke: the song without the singer, keys, sync, and saving the instrumental or a karaoke video. The window's API methods (/api/<name>), mixed into server.Api."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

import media
import video as vid
from infra import fs
from infra.errors import UserError
from paths import APP, AUDIO, COVERS, KARAOKE_DIR, MODELS, NO_WINDOW, VOCALS_DIR, VOCAL_MODEL, env, python

SEP_SILENCE = int(os.environ.get("LYRICARDS_SEP_SILENCE") or 300)  # seconds without any news from a voice separation before it counts as stuck


# the characters that get a time of their own in the karaoke fill (not spaces or punctuation)
LRC_KEEP = re.compile(r"[^\s\.,!?、。！？…~〜・\-—'\"“”‘’()（）「」『』\[\]]")


class KaraokeApi:
    _mix_locks = {}

    def _mix_file(self, name):
        """For iPhones (one sound, not two kept in step): the karaoke music with the singer's voice mixed in at a level.
        name: '<music file stem>~<level %>.m4a' (the stem: '<id>' or '<id>.k+1'; its voice: '<stem>.voice.m4a').
        Made once (a few seconds), then kept beside them; None if it can't be."""
        m = re.fullmatch(r"([\w\-]+(?:\.k[+-]\d+)?)~(25|50|75|100)\.m4a", name or "")
        if not m:
            return None
        stem, level = m.group(1), int(m.group(2))
        music, voice = KARAOKE_DIR / f"{stem}.m4a", KARAOKE_DIR / f"{stem}.voice.m4a"
        out = KARAOKE_DIR / f"{stem}.mix{level}.m4a"
        if not music.exists() or not voice.exists():
            return None
        lock = self._mix_locks.setdefault(out.name, threading.Lock())
        with lock:
            if out.exists() and out.stat().st_mtime >= max(music.stat().st_mtime, voice.stat().st_mtime):
                return out
            tmp = out.with_name(out.stem + ".part.m4a")
            r = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(music), "-i", str(voice),
                                "-filter_complex", f"[1:a]volume={level / 100:.2f}[v];[0:a][v]amix=inputs=2:normalize=0:duration=longest",
                                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)],
                               capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            if r.returncode or not tmp.exists():
                print("mix for iPhone:", name, (r.stderr or "")[-300:])
                fs.delete(tmp)
                return None
            fs.move(tmp, out)
            print(f"mix for iPhone: {out.name} made")
            return out

    def set_sync(self, id, sync):
        """Shifts the karaoke fill of one song earlier (-) or later (+), in seconds."""
        v = round(max(-3.0, min(3.0, float(sync))), 2)
        self.store.save_song(id, sync=v)
        return v

    def _retime_after_karaoke(self, sid):
        """The karaoke version is made: if the words were timed on the full song, time them again on the clean
        voice (in the background); then line the timing up with the singing."""
        voice = VOCALS_DIR / f"{sid}.flac"
        made = self.store.transcript_time(sid)
        if voice.exists() and (not made or made < voice.stat().st_mtime - 5):
            with self.tcond:
                if sid not in [x[0] for x in self.tq] and sid not in self.running:
                    self.tq.append((sid, "retime"))
                    self.tcond.notify_all()
        else:
            self.events.emit("timing", id=sid)
            self._queue_align(sid, force=True)

    def _separate(self, sid, s, report=None):
        """Runs separate.py: the voice alone (16 kHz FLAC, for transcription) and the music without it (.m4a, for karaoke).
        report(fraction, seconds left, text). Returns True when both files are there."""
        src = AUDIO / s["audio"]
        VOCALS_DIR.mkdir(parents=True, exist_ok=True)
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        voice, music, sing = VOCALS_DIR / f"{sid}.flac", KARAOKE_DIR / f"{sid}.m4a", KARAOKE_DIR / f"{sid}.voice.m4a"
        device = {"on": "cuda", "off": "cpu"}.get(self.settings.get("gpu"), "auto")
        args = [python(), str(APP / "separate.py"), str(src), str(voice), str(VOCAL_MODEL), device, str(os.getpid()), str(music), str(sing)]
        # one separation at a time: two at once share the graphics card's memory and can stall each other
        if not self.sep_lock.acquire(blocking=False):
            if report:
                report(0, -1, "Waiting for another song's voice separation...")
            self.sep_lock.acquire()
        try:
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace", env=env(), creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            self.active[f"{sid}|sep"] = p
            tail, last, hung = [], [time.time()], []

            def watch():  # no news for SEP_SILENCE seconds: it's stuck, so it's stopped (and the song can try again)
                while p.poll() is None:
                    time.sleep(5)
                    if time.time() - last[0] > SEP_SILENCE:
                        hung.append(True)
                        try:
                            p.kill()
                        except Exception:
                            pass
                        return
            threading.Thread(target=watch, daemon=True).start()
            for line in p.stdout:
                last[0] = time.time()
                line = line.rstrip()
                if line.startswith("@@ "):
                    _, frac, eta, text = line.split(" ", 3)
                    if report:
                        report(float(frac), float(eta), text)
                elif line:
                    tail.append(line)
            code = p.wait()
            self.active.pop(f"{sid}|sep", None)
        finally:
            self.sep_lock.release()
        if hung:
            print("separation stopped responding:", sid, "\n".join(tail[-5:]))
            for f in (voice, music, sing):
                fs.delete(f)
            raise RuntimeError("the voice separation stopped responding. Try again; if it happens again, restart かしもち")
        if code != 0 or not voice.exists():
            print("separation failed:", "\n".join(tail[-5:]))
            for f in (voice, music, sing):
                fs.delete(f)
            raise RuntimeError(next((x[3:] for x in reversed(tail) if x.startswith("!! ")), "the separation didn't finish"))
        return music.exists() and sing.exists()

    def _karaoke_ready(self, sid, s):
        """The song's two parts (music, voice), when they've been made from its current sound."""
        f, v = KARAOKE_DIR / f"{sid}.m4a", KARAOKE_DIR / f"{sid}.voice.m4a"
        if s.get("audio") and f.exists() and v.exists() and (AUDIO / s["audio"]).exists() \
                and f.stat().st_mtime >= (AUDIO / s["audio"]).stat().st_mtime:
            return f
        return None

    def make_karaoke(self, id):
        """Makes the song's karaoke version in the background: the music without the singer (and the video with it)."""
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("This song has no sound yet.")
        if not VOCAL_MODEL.exists():
            raise UserError("Download the voice separation model first (Settings › Clean vocals).")
        if id in self.kara:
            return True
        if s.get("status") in ("working", "queued"):  # the song is still being made: its karaoke version comes right after
            self.store.save_song(id, auto_kara=1)
            return {"waiting": True}
        self.kara[id] = {"progress": 0, "eta": None, "step": "Starting…"}
        self.store.save_song(id, auto_kara=1)  # until it's done: made again if Kashimochi closes before

        def report(frac, eta, text):
            st = self.kara.get(id)
            if st is None:
                return
            st.update(progress=0.95 * frac, eta=None if eta < 0 else eta, step=text.replace("Separating the vocals", "Taking the voice out"))
            self.events.emit("kara", id=id, **st)

        def work():
            self.events.emit("kara", id=id, progress=0, eta=None, step="Starting…")
            try:
                self._separate(id, s, report)
                stopped = self.kara.pop(id, {}).get("stopped")
                if stopped:
                    raise UserError("Stopped.")
                self.store.save_song(id, view="karaoke", auto_kara=0)
                self.events.emit("kara", id=id, done=True)
                self._queue_keys(id, [1, -1, 2, -2])  # the keys most often used, ready before they're asked for
                threading.Thread(target=lambda: (self.pitch(id), self._analyze_quietly(id), self._retime_after_karaoke(id),
                                                 self.events.emit("timing", id=id)), daemon=True).start()  # melody, grid, finer timing
            except Exception as e:
                stopped = self.kara.pop(id, {}).get("stopped")
                self.store.save_song(id, auto_kara=0)
                print("karaoke:", id, e)
                for f in KARAOKE_DIR.glob(f"{id}.*"):
                    fs.delete(f)
                self.events.emit("kara", id=id, stopped=True) if stopped else self.events.emit("kara", id=id, error=f"Couldn't make the karaoke version: {e}")
        threading.Thread(target=work, daemon=True).start()
        return True

    @staticmethod
    def _key_tag(semi):
        return f".k{'+' if semi > 0 else '-'}{abs(semi)}"

    def _key_ready(self, sid, semi):
        base = KARAOKE_DIR / f"{sid}.m4a"
        files = [KARAOKE_DIR / f"{sid}{self._key_tag(semi)}{x}.m4a" for x in ("", ".voice")]
        return base.exists() and all(f.exists() and f.stat().st_mtime >= base.stat().st_mtime for f in files)

    def _shift(self, src, out, semi):
        """The same sound, semi semitones higher or lower, at the same speed."""
        ratio = 2 ** (semi / 12)
        ff = media.tool("ffmpeg")
        tries = [f"rubberband=pitch={ratio:.6f}:formant=preserved",
                 f"asetrate=44100*{ratio:.6f},aresample=44100,atempo={1 / ratio:.6f}"]
        for af in tries:
            code, _, err = media.run([ff, "-v", "error", "-nostdin", "-y", "-i", str(src), "-af", af,
                                      "-ar", "44100", "-c:a", "aac", "-b:a", "192k", str(out)], timeout=900)
            if code == 0 and out.exists():
                return
            print("key change:", af.split("=")[0], err[-200:])
        fs.delete(out)
        raise RuntimeError("ffmpeg couldn't change the key")

    def _make_key(self, sid, semi):
        """Music and voice in the new key, both at once."""
        tag, errs = self._key_tag(semi), []

        def one(x):
            tmp = KARAOKE_DIR / f"{sid}{tag}{x}.part.m4a"
            try:
                self._shift(KARAOKE_DIR / f"{sid}{x}.m4a", tmp, semi)
                fs.move(tmp, KARAOKE_DIR / f"{sid}{tag}{x}.m4a")
            except Exception as e:
                fs.delete(tmp)
                errs.append(e)
        base = KARAOKE_DIR / f"{sid}.m4a"
        todo = [x for x in ("", ".voice") if not ((f := KARAOKE_DIR / f"{sid}{tag}{x}.m4a").exists() and f.stat().st_mtime >= base.stat().st_mtime)]
        ts = [threading.Thread(target=one, args=(x,), daemon=True) for x in todo]
        [t.start() for t in ts]
        [t.join() for t in ts]
        if errs:
            for f in KARAOKE_DIR.glob(f"{sid}{tag}*"):
                fs.delete(f)
            raise errs[0]

    def _queue_keys(self, sid, keys, first=False):
        """Keys made in the background, one song at a time: the one asked for comes first, then those around it."""
        with self.key_lock:
            q = self.key_q.setdefault(sid, [])
            for k in (reversed(keys) if first else keys):
                if k == 0 or not -6 <= k <= 6 or self._key_ready(sid, k):
                    continue
                if k in q:
                    q.remove(k)
                q.insert(0, k) if first else q.append(k)
            if self.key_worker.get(sid) or not q:
                return
            self.key_worker[sid] = True
        threading.Thread(target=self._key_work, args=(sid,), daemon=True).start()

    def _key_work(self, sid):
        while True:
            with self.key_lock:
                q = self.key_q.get(sid) or []
                if not q:
                    self.key_worker.pop(sid, None)
                    return
                semi = q.pop(0)
            try:
                if not self._key_ready(sid, semi):
                    self._make_key(sid, semi)
                err = None
            except Exception as e:
                err = f"Couldn't change the key: {e}"
            want = self.key_want.get(sid)
            if want == semi:  # the key the singer is waiting for
                self.key_want.pop(sid, None)
                if err:
                    self.events.emit("key", id=sid, key=semi, error=err)
                else:
                    self.store.save_song(sid, kara_key=semi)
                    self.events.emit("key", id=sid, key=semi, done=True)
            elif err:
                print(err)

    def _cleanup_voice_tries(self):
        """The singer's voice in other keys is the pitch shift alone: what the earlier tries left behind (OpenVPI's
        vocoder and the guide voice models, and the keys they sang) is removed."""
        fs.delete(MODELS / "vocoder")
        fs.delete(MODELS / "guidevoice")
        if KARAOKE_DIR.exists():
            for m in KARAOKE_DIR.glob("*.voice.natural"):
                fs.delete(m.with_suffix(".m4a"))  # <id>.k+N.voice.m4a, made again by the pitch shift
                fs.delete(m)

    def set_key(self, id, semi):
        """Karaoke key: -6 to +6 semitones. Each key is made once (music and voice) and kept."""
        semi = max(-6, min(6, int(semi)))
        s = self.store.song(id)
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Make the karaoke version first.")
        near = [semi + 1, semi - 1] if semi else []
        if semi == 0 or self._key_ready(id, semi):
            self.key_want.pop(id, None)
            self.store.save_song(id, kara_key=semi)
            self._queue_keys(id, near)  # ready for the next click
            return {"ready": True, "key": semi}
        self.key_want[id] = semi
        self._queue_keys(id, [semi] + near, first=True)
        return {"ready": False, "key": semi}

    def _export_folder(self):
        folder = Path(self.settings.get("export_folder") or Path.home() / "Downloads")
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _export_name(self, s, what, ext):
        base = s.get("title") or s["id"]
        if s.get("artist"):
            base = f"{s['artist']} - {base}"
        base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip(" .")[:110]
        return self._unique(self._export_folder() / f"{base} ({what}){ext}")

    @staticmethod
    def _unique(path):
        n, p = 2, path
        while p.exists():
            p = path.with_name(f"{path.stem} {n}{path.suffix}")
            n += 1
        return p

    def _sung_music(self, id, s):
        """The music without the singer, in the key it's sung in now."""
        key = int(s.get("kara_key") or 0)
        if key and self._key_ready(id, key):
            return KARAOKE_DIR / f"{id}{self._key_tag(key)}.m4a", key
        return KARAOKE_DIR / f"{id}.m4a", 0

    def export_instrumental(self, id):
        """The instrumental (the music without the singer, in its current key) into the export folder."""
        s = self.store.song(id)
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Make the karaoke version first.")
        music, key = self._sung_music(id, s)
        what = "instrumental" + (f", key {'+' if key > 0 else ''}{key}" if key else "")
        out = self._export_name(s, what, ".m4a")
        shutil.copyfile(music, out)
        return {"path": str(out)}

    def export_karaoke_pack(self, id):
        """The instrumental and its lyrics as a timed .lrc beside it, with the same name (karaoke players pick them up
        together): each line at its time, each word (each character in Korean, Japanese, Chinese) at the moment it's
        sung (enhanced LRC, <mm:ss.xx>)."""
        s = self.store.song(id)
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Make the karaoke version first.")
        d = self.song(id)
        lines = [l for l in d["lines"] if l.get("start") is not None]
        if not lines:
            raise UserError("There are no timed lines to save.")
        music, key = self._sung_music(id, s)
        what = "karaoke" + (f", key {'+' if key > 0 else ''}{key}" if key else "")
        out = self._export_name(s, what, ".m4a")
        shutil.copyfile(music, out)
        lrc = out.with_suffix(".lrc")
        fs.atomic_write(lrc, "\ufeff" + self._lrc(s, lines))
        return {"path": str(out), "lrc": str(lrc)}

    def _lrc(self, s, lines):
        sync = float(s.get("sync") or 0)

        def ts(t):
            t = max(0.0, t + sync)
            return f"{int(t // 60):02d}:{t % 60:05.2f}"
        head = [f"[ti:{s.get('title') or ''}]"] + ([f"[ar:{s['artist']}]"] if s.get("artist") else [])
        if s.get("duration"):
            d = float(s["duration"])
            head.append(f"[length:{int(d // 60):02d}:{int(d % 60):02d}]")
        head.append("[re:Kashimochi]")
        out = []
        for l in lines:
            kt, words = l.get("kt") or [], []
            for si, sg in enumerate(l.get("segs") or [{"t": l["text"]}]):
                times = kt[si] if si < len(kt) else []
                text = sg.get("t", "")
                if not times:
                    words.append(text)
                    continue
                if any(ord(c) > 0x2e80 for c in text):  # each character at its own time (as the karaoke video fills them)
                    left, chars = list(times), []
                    for c in text:
                        chars.append(f"<{ts(left.pop(0)[0])}>{c}" if left and LRC_KEEP.match(c) else c)
                    words.append("".join(chars))
                else:  # a word at the time its first sound is sung
                    words.append(f"<{ts(times[0][0])}>{text}")
            out.append(f"[{ts(l['start'])}]{''.join(words).strip()}")
        return "\n".join(head + out) + "\n"

    def _ass(self, id, s):
        """The karaoke lyrics as an .ass subtitle file: two staggered lines that fill as they're sung."""
        d = self.song(id)
        st = self.settings.data
        lines = [l for l in d["lines"] if l.get("start") is not None and l.get("end") is not None]
        sync = float(s.get("sync") or 0)
        fonts = {"ko": ("Malgun Gothic", "Apple SD Gothic Neo"), "ja": ("Yu Gothic", "Hiragino Sans"),
                 "zh": ("Microsoft YaHei", "PingFang SC")}.get(s.get("lang"), ("Segoe UI", "Helvetica Neue"))
        font = fonts[1] if sys.platform == "darwin" else fonts[0]

        def col(hexc, default):
            h = (hexc or default).lstrip("#")
            return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()

        def ts(t):
            t = max(0.0, t)
            return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
        out = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1920", "PlayResY: 1080", "WrapStyle: 2", "",
               "[V4+ Styles]",
               "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
               "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
               f"Style: K,{font},92,{col(st.get('kara_fill'), '#ffd84d')},{col(st.get('kara_rest'), '#ffffff')},&H00000000,&H64000000,"
               "1,0,0,0,100,100,0,0,1,5,2,5,0,0,0,1", "",
               "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
        keep = re.compile(r"[^\s\.,!?、。！？…~〜・\-—'\"“”‘’()（）「」『』\[\]]")
        shown_until = [0.0, 0.0]
        for i, l in enumerate(lines):
            start, end = l["start"] + sync, l["end"] + sync
            row = i % 2
            show = max(shown_until[row] + 0.15, start - 3.0, (lines[i - 1]["start"] + sync) if i else 0.0)
            hide = end + 0.6
            shown_until[row] = hide
            # each character fills over the time it's sung: {\k} for the wait before it, {\kf} for the fill
            parts, t = [], show
            kt = l.get("kt") or []
            for si, sg in enumerate(l.get("segs") or [{"t": l["text"]}]):
                times = list(kt[si]) if si < len(kt) else []
                for ch in sg.get("t", ""):
                    txt = ch.replace("{", "(").replace("}", ")").replace("\\", "/")
                    if keep.match(ch) and times:
                        a, b = times.pop(0)
                        a, b = a + sync, b + sync
                        if a > t:
                            parts.append(f"{{\\k{int(round((a - t) * 100))}}}")
                        parts.append(f"{{\\kf{max(1, int(round((b - max(a, t)) * 100)))}}}{txt}")
                        t = max(t, b)
                    else:
                        parts.append(txt)
            pos = r"{\an1\pos(150,840)}" if row == 0 else r"{\an3\pos(1770,990)}"
            out.append(f"Dialogue: 0,{ts(show)},{ts(hide)},K,,0,0,0,,{pos}{''.join(parts)}")
        return "\n".join(out) + "\n"

    def export_karaoke_video(self, id):
        """A karaoke video into the export folder (in the background): the song's video (or its cover), the music
        without the singer in its current key, and the lyrics filling as they're sung."""
        s = self.store.song(id)
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Make the karaoke version first.")
        job = f"{id}|video"
        if job in self.kara:
            return True
        music, key = self._sung_music(id, s)
        out = self._export_name(s, "karaoke" + (f", key {'+' if key > 0 else ''}{key}" if key else ""), ".mp4")
        self.kara[job] = {"progress": 0}

        def work():
            tmp = Path(tempfile.mkdtemp(prefix="lyricards-kv-"))
            try:
                (tmp / "k.ass").write_text(self._ass(id, s), encoding="utf-8-sig")
                video = vid.VIDEOS / (s.get("video") or "")
                cover = COVERS / (s.get("thumb") or "")
                dur = float(s.get("duration") or 0) or 1.0
                fit = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
                if s.get("video") and video.is_file():
                    ins = ["-i", str(video), "-i", str(music)]
                    vf = f"[0:v]{fit},subtitles=k.ass[v]"
                elif s.get("thumb") and cover.is_file():
                    ins = ["-loop", "1", "-framerate", "25", "-i", str(cover), "-i", str(music)]
                    vf = f"[0:v]{fit},boxblur=20:2,eq=brightness=-0.18,subtitles=k.ass[v]"
                else:
                    ins = ["-f", "lavfi", "-i", "color=c=0x15161c:s=1920x1080:r=25", "-i", str(music)]
                    vf = "[0:v]subtitles=k.ass[v]"
                args = [media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *ins, "-filter_complex", vf,
                        "-map", "[v]", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", "-progress", "pipe:1", str(out)]
                p = subprocess.Popen(args, cwd=str(tmp), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                     env=env(), creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
                self.active[job] = p
                for line in p.stdout:
                    if line.startswith("out_time_ms="):
                        try:
                            frac = min(0.99, int(line.split("=")[1]) / 1e6 / dur)
                        except ValueError:
                            continue
                        if frac - self.kara.get(job, {}).get("progress", 0) >= 0.01:
                            self.kara[job] = {"progress": frac}
                            self.events.emit("kvid", id=id, progress=frac)
                err = p.stderr.read()
                code = p.wait()
                self.active.pop(job, None)
                if self.kara.get(job, {}).get("stopped"):
                    fs.delete(out)
                    self.events.emit("kvid", id=id, stopped=True)
                elif code != 0 or not out.exists():
                    print("karaoke video failed:", err[-500:])
                    fs.delete(out)
                    self.events.emit("kvid", id=id, error="Couldn't make the karaoke video.")
                else:
                    self.events.emit("kvid", id=id, done=True, path=str(out))
            except Exception as e:
                traceback.print_exc()
                self.events.emit("kvid", id=id, error=f"Couldn't make the karaoke video: {e}")
            finally:
                self.kara.pop(job, None)
                fs.delete(tmp)
        threading.Thread(target=work, daemon=True).start()
        return True

    def stop_karaoke_video(self, id):
        job = f"{id}|video"
        if job in self.kara:
            self.kara[job]["stopped"] = True
            p = self.active.get(job)
            if p:
                try:
                    p.kill()
                except Exception:
                    pass
        return True

    def song_sung(self, id):
        """A song sung (at least half a minute of it): for "Recently sung" and "Most sung"."""
        s = self.store.song(id)
        if s:
            self.store.save_song(id, sung_count=int(s.get("sung_count") or 0) + 1, sung_at=time.time())
        return True

    def stop_karaoke(self, id):
        if id in self.kara:
            self.kara[id]["stopped"] = True
            p = self.active.get(f"{id}|sep")
            if p:
                try:
                    p.kill()
                except Exception:
                    pass
        return True

    def _clean_vocals(self, sid, s, quiet=False):
        """The song's voice alone (16 kHz FLAC), when "Clean vocals" is on and its model is downloaded.
        Kept with the song so transcribing again doesn't separate again. None: use the full song."""
        if not self.settings.get("clean_vocals") or not VOCAL_MODEL.exists():
            return None
        src = AUDIO / s["audio"]
        dst = VOCALS_DIR / f"{sid}.flac"
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
            return dst
        try:
            # the music without the voice comes out of the same run: the karaoke version is then ready too
            self._separate(sid, s, None if quiet else lambda f, eta, text: self.progress(sid, text, 0.2 + 0.25 * f, eta))
            if sid in self.stopped:
                raise UserError("Stopped.")
            return dst if dst.exists() else None
        except UserError:
            raise
        except Exception:
            if sid in self.stopped:
                raise UserError("Stopped.")
            traceback.print_exc()
            return None
