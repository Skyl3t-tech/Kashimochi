"""Files for iPhones and iPads (the window's API methods, mixed into server.Api; served under /media/iosv and /media/mix).

Safari plays one file well, not two kept in step (a second sound or a muted video beside the music started late,
jumped late and stalled). So an iPhone gets one file with everything in it, made here once and kept:
- with a video: the video with its sound in it. Study: the song as downloaded; Karaoke: the music without the singer,
  the singer's voice on or off (an iPhone's karaoke has two modes, guide vocal on and off);
- without a video: the karaoke music with the singer's voice mixed in (guide vocal on; off is the music itself).
The Mac's window (WebKit too) plays the same mixes, with the voice at 10 to 100 % (web/parts/media-mix.js, 25 Dec).
They're only made for songs played on an iPhone, and kept up to a size (Settings › Your phone, iphone_cache_gb): past
it the ones played longest ago go (made again in a few seconds when played).
A video an iPhone can play as it is (H.264, at most 1080p, the song's timeline) is copied in a few seconds, inside the
request. Any other is made again at most 1080p, which takes minutes for a big one (a 4K VP9 video): that's done in the
background (Safari gives up waiting); the request answers 404 meanwhile, `iphone_prepare(name)` says whether it's ready
and starts it, and the event "iphone.ready" (name, ok) says when it is, after "iphone.progress" (name, progress, eta)
about once a second. The window opens the player at once and plays the sound alone if it can't be made (F26).

Provenance: tobi-engine 0.72.0, tobi_engine/phone_media.py lines 1–295, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F26 "publish")
Adapted: this app's paths, log and events; H.264 by libx264 (the engine's video.h264() picks an LGPL encoder); the
progress read from ffmpeg's -progress lines here (the engine's infra/ffmpeg.progress isn't in this app); the half-made
files of a stopped make cleared at once (one app owns this library, no day's wait).
"""
import hashlib
import json
import re
import subprocess
import threading
import time

import video as vid
from infra import fs, log
from paths import AUDIO, KARAOKE_DIR, NO_WINDOW, tool

IOS_NAME = re.compile(r"([\w\-]+)((?:\.k[+-]\d+)?)~(full|on|off)\.mp4")
IOS_HEIGHT = 1080  # an iPhone's copy at most this tall: quick to make, small enough for Wi-Fi
H264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]


def _ffmpeg(args, timeout):
    return subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *args], capture_output=True, text=True,
                          timeout=timeout, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)


def _video_part(vmap, length):
    """ffmpeg filter for a video whose timeline differs from the song's (song.video_map: [[song time, offset], ...]):
    each stretch of the song gets the video from song time + offset (black where the video hasn't started)."""
    marks = sorted((float(t), float(o)) for t, o in vmap) or [(0.0, 0.0)]
    if marks[0][0] > 0:
        marks.insert(0, (0.0, 0.0))
    parts, labels = [], []
    for i, (t0, off) in enumerate(marks):
        t1 = marks[i + 1][0] if i + 1 < len(marks) else length
        if t1 <= t0:
            continue
        a, b = t0 + off, t1 + off
        black = max(0.0, -a)  # the song starts before the video: black first
        f = f"[0:v]trim=start={max(0.0, a):.3f}:end={max(0.0, b):.3f},setpts=PTS-STARTPTS"
        if black:
            f += f",tpad=start_duration={min(black, t1 - t0):.3f}:color=black"
        parts.append(f + f",fps=30,format=yuv420p[p{i}]")
        labels.append(f"[p{i}]")
    return ";".join(parts) + f";{''.join(labels)}concat=n={len(labels)}:v=1:a=0[vo]"


def _ios_files():
    return [f for f in list(vid.VIDEOS.glob("*.ios-*.mp4")) + list(KARAOKE_DIR.glob("*.mix*.m4a")) if ".part." not in f.name]


def _progress(lines, length):
    """ffmpeg's -progress lines -> the share done (0–1), as they come."""
    for line in lines:
        if line.startswith("out_time_ms=") and length:
            try:
                yield min(1.0, int(line.split("=")[1]) / 1e6 / length)
            except ValueError:
                continue


_parts_cleared = []


def _clear_parts():
    """Once per run: what a make stopped half-way left (the app closed: hundreds of MB for a big video)."""
    if _parts_cleared:
        return
    _parts_cleared.append(True)
    for f in list(vid.VIDEOS.glob("*.ios-*.part.mp4")) + list(KARAOKE_DIR.glob("*.mix*.part.m4a")):
        try:
            fs.delete(f)
        except OSError:
            pass


class IosMediaApi:
    _ios_locks = {}
    _ios_making = set()  # names being made in the background
    _ios_played = {}  # file name -> when an iPhone last asked for it (since かしもち started; else the file's date)
    _ios_progress = {}  # name -> {"progress": 0–1, "eta": seconds left or None}, while it's made again

    def _ios_used(self, out):
        """Served to an iPhone: noted as just played (the copies played longest ago go first); the size checked at most
        once a minute. Only noted here: changing the file's date while Safari reads it in many pieces at once locked it
        on Windows, and a piece that couldn't be opened left Safari waiting for data that never came."""
        self._ios_played[out.name] = time.time()
        if time.time() - getattr(self, "_ios_checked", 0) > 60:
            self._ios_checked = time.time()
            self._ios_prune(out)
        return out

    def _ios_prune(self, keep):
        """Keeps the iPhone copies under the chosen size: the ones played longest ago go."""
        cap = float(self.settings.get("iphone_cache_gb") or 2) * 1024 ** 3
        files = sorted(((f, f.stat()) for f in _ios_files() if f.is_file()), key=lambda x: max(x[1].st_mtime, self._ios_played.get(x[0].name, 0)))
        total = sum(st.st_size for _, st in files)
        for f, st in files:
            if total <= cap:
                break
            lock = self._ios_locks.get(f.name)
            if f == keep or (lock and lock.locked()):
                continue
            fs.delete(f)
            total -= st.st_size

    LEVELS_KEPT = 3  # per song and key

    def _mix_levels(self, stem, keep):
        """A Mac plays Karaoke as one sound with the voice mixed in, a file for each guide vocal level tried: only the
        ones played last stay."""
        rx = re.compile(re.escape(stem) + r"\.mix\d+\.m4a")
        files = [f for f in KARAOKE_DIR.glob(f"{stem}.mix*.m4a") if rx.fullmatch(f.name) and f != keep]
        files.sort(key=lambda f: max(f.stat().st_mtime, self._ios_played.get(f.name, 0)), reverse=True)
        for f in files[self.LEVELS_KEPT - 1:]:
            lock = self._ios_locks.get(f.name)
            if not (lock and lock.locked()):
                fs.delete(f)

    def iphone_space(self):
        """How much the iPhone copies take (Settings › Your phone)."""
        _clear_parts()
        return {"used": sum(f.stat().st_size for f in _ios_files() if f.is_file()), "gb": self.settings.get("iphone_cache_gb") or 2}

    def _ios_lock(self, out):
        return self._ios_locks.setdefault(out.name, threading.Lock())

    def _mix_file(self, name):
        """Without a video: the karaoke music with the singer's voice mixed in. name: '<music file stem>~<voice, %>.m4a'
        (10 to 100, in tens; the stem: '<id>' or '<id>.k+1'; its voice: '<stem>.voice.m4a'). None if it can't be made."""
        m = re.fullmatch(r"([\w\-]+(?:\.k[+-]\d+)?)~(100|[1-9]0)\.m4a", name or "")
        if not m:
            return None
        _clear_parts()
        stem, level = m.group(1), int(m.group(2))
        music, voice = KARAOKE_DIR / f"{stem}.m4a", KARAOKE_DIR / f"{stem}.voice.m4a"
        out = KARAOKE_DIR / f"{stem}.mix{level}.m4a"
        if not music.exists() or not voice.exists():
            return None
        with self._ios_lock(out):
            if out.exists() and out.stat().st_mtime >= max(music.stat().st_mtime, voice.stat().st_mtime):
                return self._ios_used(out)
            tmp = out.with_name(out.stem + ".part.m4a")
            r = _ffmpeg(["-i", str(music), "-i", str(voice), "-filter_complex", f"[1:a]volume={level / 100}[v];[0:a][v]amix=inputs=2:normalize=0:duration=longest",
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)], 300)
            if r.returncode or not tmp.exists():
                log.say("iphone", "sound for iPhone:", name, (r.stderr or "")[-300:])
                fs.delete(tmp)
                return None
            fs.move(tmp, out)
            log.say("iphone", f"sound for iPhone: {out.name} made")
        self._mix_levels(stem, out)
        self._ios_prune(out)
        return out

    def _ios_plan(self, name):
        """What an iPhone file is made of: (out, video, sounds, video map, mode, sid, key), or None."""
        m = IOS_NAME.fullmatch(name or "")
        if not m:
            return None
        sid, key, mode = m.groups()
        s = self.store.song(sid)
        if not s or not s.get("video"):
            return None
        video = vid.VIDEOS / s["video"]
        if mode == "full":
            sounds = [AUDIO / s["audio"]] if s.get("audio") else []
        else:
            sounds = [KARAOKE_DIR / f"{sid}{key}.m4a"] + ([KARAOKE_DIR / f"{sid}{key}.voice.m4a"] if mode == "on" else [])
        if not video.exists() or not sounds or not all(p.exists() for p in sounds):
            return None
        vmap = json.loads(s.get("video_map") or "[]") or []
        tag = hashlib.md5(json.dumps(vmap).encode()).hexdigest()[:6] if vmap else "0"
        return vid.VIDEOS / f"{sid}{key}.ios-{mode}-{tag}.mp4", video, sounds, vmap, mode, sid, key

    @staticmethod
    def _ios_fresh(out, video, sounds):
        return out.exists() and out.stat().st_mtime >= max(p.stat().st_mtime for p in [video, *sounds])

    @staticmethod
    def _ios_copyable(video, vmap):
        """The picture can go in as it is: H.264, at most 1080p, on the song's timeline."""
        v = next((x for x in vid.probe(video).get("video", []) if not x.get("cover")), {})
        return not vmap and v.get("codec") == "h264" and (v.get("height") or 0) <= IOS_HEIGHT

    def _ios_video(self, name, other=True, wait=False):
        """With a video: the video with its sound in it. name: '<id>~full.mp4' (the song as downloaded) or
        '<id>[.k+N]~on.mp4' / '~off.mp4' (the karaoke music in that key, the singer's voice on or off).
        Made once and kept beside the video: copied in a few seconds; made again (another timeline, not H.264, over
        1080p) in the background unless wait, None meanwhile (the event "iphone.ready" when it's there). None if it can't."""
        _clear_parts()
        plan = self._ios_plan(name)
        if not plan:
            return None
        out, video, sounds, vmap, mode, sid, key = plan
        if self._ios_fresh(out, video, sounds):
            return self._ios_used(out)
        if not wait and not self._ios_copyable(video, vmap):
            self._ios_later(name)
            return None
        with self._ios_lock(out):
            made = not self._ios_fresh(out, video, sounds)
            if made:
                if not self._ios_make(video, sounds, vmap, out, name):
                    return None
                for old in vid.VIDEOS.glob(f"{sid}{key}.ios-{mode}-*.mp4"):  # made for an earlier video timeline
                    if old != out and ".part." not in old.name:
                        fs.delete(old)
            else:
                self._ios_used(out)
        if made:
            self._ios_prune(out)
        if made and other and mode != "full":  # the other karaoke mode, ready for when the guide vocal is switched
            twin = f"{sid}{key}~{'off' if mode == 'on' else 'on'}.mp4"
            threading.Thread(target=self._ios_video, args=(twin, False, True), daemon=True).start()
        return out

    def _ios_later(self, name):
        """Makes it in the background (once at a time per file), then the event "iphone.ready" (name, ok)."""
        if name in self._ios_making:
            return
        self._ios_making.add(name)

        def run():
            ok = False
            try:
                ok = bool(self._ios_video(name, wait=True))
            except Exception as e:
                log.say("iphone", "video for iPhone:", name, e)
            finally:
                self._ios_making.discard(name)
            self.events.emit("iphone.ready", name=name, ok=ok)
        threading.Thread(target=run, daemon=True, name="iphone-file").start()

    def _ios_encode(self, args, length, name):
        """ffmpeg making a picture again, with its progress: the event "iphone.progress" (name, progress, eta) about
        once a second (the player shows it while the iPhone waits)."""
        cmd = [tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-progress", "pipe:1", "-nostats", *args]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=NO_WINDOW,
                                stdin=subprocess.DEVNULL)
        err = []
        threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True).start()
        t0, last = time.time(), 0.0
        self._ios_progress[name] = {"progress": 0.0, "eta": None}
        try:
            for done in _progress(proc.stdout, length):
                spent = time.time() - t0
                eta = round(spent / done * (1 - done)) if done > 0.02 and spent > 2 else None
                self._ios_progress[name] = {"progress": round(done, 3), "eta": eta}
                if time.time() - last >= 1:
                    last = time.time()
                    self.events.emit("iphone.progress", name=name, **self._ios_progress[name])
            proc.wait(timeout=1800)
        finally:
            self._ios_progress.pop(name, None)
            if proc.poll() is None:
                proc.kill()
        return subprocess.CompletedProcess(cmd, proc.returncode, "", "".join(err))

    def iphone_prepare(self, name):
        """For an iPhone about to play name ('<id>[.k+N]~on|off|full.mp4'): {ready: True} if its file is there; else
        it's made in the background ({making: True}; the event "iphone.ready" (name, ok) when done), or {error}."""
        _clear_parts()
        plan = self._ios_plan(name)
        if not plan:
            return {"ready": False, "error": "This song has no video for an iPhone (or its music isn't made yet)."}
        out, video, sounds = plan[:3]
        if self._ios_fresh(out, video, sounds):
            return {"ready": True}
        self._ios_later(name)
        return {"ready": False, "making": True, **self._ios_progress.get(name, {"progress": None, "eta": None})}

    def _ios_make(self, video, sounds, vmap, out, name):
        info = vid.probe(sounds[0])
        length = info.get("duration") or 0
        copy = self._ios_copyable(video, vmap)
        args = ["-i", str(video)] + [x for p in sounds for x in ("-i", str(p))]
        audio = "[1:a][2:a]amix=inputs=2:normalize=0:duration=longest[ao]" if len(sounds) == 2 else "[1:a]anull[ao]"
        if copy:
            args += ["-filter_complex", audio, "-map", "0:v:0", "-map", "[ao]", "-c:v", "copy"]
        else:
            part = _video_part(vmap, length).replace("[vo]", f"[vf];[vf]scale=-2:'min({IOS_HEIGHT},ih)'[vo]")
            args += ["-filter_complex", f"{part};{audio}", "-map", "[vo]", "-map", "[ao]", *H264]
        if length:
            args += ["-t", f"{length:.3f}"]  # the song's length (the video may be longer or shorter)
        tmp = out.with_name(out.stem + ".part.mp4")
        args += ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)]
        r = _ffmpeg(args, 1800) if copy else self._ios_encode(args, length, name)
        if r.returncode or not tmp.exists():
            log.say("iphone", "video for iPhone:", name, (r.stderr or "")[-300:])
            fs.delete(tmp)
            return False
        fs.move(tmp, out)
        log.say("iphone", f"video for iPhone: {out.name} made ({'copied' if copy else 'made again'})")
        return True
