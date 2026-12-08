"""Files for iPhones and iPads (the window's API methods, mixed into server.Api; served under /media/iosv and /media/mix).

Safari plays one file well, not two kept in step (a second sound or a muted video beside the music started late,
jumped late and stalled). So an iPhone gets one file with everything in it, made here once and kept:
- with a video: the video with its sound in it. Study: the song as downloaded; Karaoke: the music without the singer,
  the singer's voice on or off (an iPhone's karaoke has two modes, guide vocal on and off);
- without a video: the karaoke music with the singer's voice mixed in (guide vocal on; off is the music itself).
They're only made for songs played on an iPhone, and kept up to a size (Settings › Your phone, iphone_cache_gb): past
it the ones played longest ago go (made again in a few seconds when played).
"""
import hashlib
import json
import re
import subprocess
import threading
import time

import video as vid
from infra import fs
from paths import AUDIO, KARAOKE_DIR, NO_WINDOW, tool

IOS_NAME = re.compile(r"([\w\-]+)((?:\.k[+-]\d+)?)~(full|on|off)\.mp4")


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
    return [f for f in list(vid.VIDEOS.glob("*.ios-*.mp4")) + list(KARAOKE_DIR.glob("*.mix100.m4a")) if ".part." not in f.name]


class IosMediaApi:
    _ios_locks = {}

    _ios_played = {}  # file name -> when an iPhone last asked for it (since かしもち started; else the file's date)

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

    def iphone_space(self):
        """How much the iPhone copies take (Settings › Your phone)."""
        return {"used": sum(f.stat().st_size for f in _ios_files() if f.is_file()), "gb": self.settings.get("iphone_cache_gb") or 2}

    def _ios_lock(self, out):
        return self._ios_locks.setdefault(out.name, threading.Lock())

    def _mix_file(self, name):
        """Without a video: the karaoke music with the singer's voice mixed in. name: '<music file stem>~100.m4a'
        (the stem: '<id>' or '<id>.k+1'; its voice: '<stem>.voice.m4a'). None if it can't be made."""
        m = re.fullmatch(r"([\w\-]+(?:\.k[+-]\d+)?)~100\.m4a", name or "")
        if not m:
            return None
        stem = m.group(1)
        music, voice = KARAOKE_DIR / f"{stem}.m4a", KARAOKE_DIR / f"{stem}.voice.m4a"
        out = KARAOKE_DIR / f"{stem}.mix100.m4a"
        if not music.exists() or not voice.exists():
            return None
        with self._ios_lock(out):
            if out.exists() and out.stat().st_mtime >= max(music.stat().st_mtime, voice.stat().st_mtime):
                return self._ios_used(out)
            tmp = out.with_name(out.stem + ".part.m4a")
            r = _ffmpeg(["-i", str(music), "-i", str(voice), "-filter_complex", "[0:a][1:a]amix=inputs=2:normalize=0:duration=longest",
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)], 300)
            if r.returncode or not tmp.exists():
                print("sound for iPhone:", name, (r.stderr or "")[-300:])
                fs.delete(tmp)
                return None
            fs.move(tmp, out)
            print(f"sound for iPhone: {out.name} made")
        self._ios_prune(out)
        return out

    def _ios_video(self, name, other=True):
        """With a video: the video with its sound in it. name: '<id>~full.mp4' (the song as downloaded) or
        '<id>[.k+N]~on.mp4' / '~off.mp4' (the karaoke music in that key, the singer's voice on or off).
        Made once and kept beside the video (a few seconds: the picture is copied as it is; about a minute when the
        video's timeline differs from the song's, or it isn't H.264, and the picture is made again). None if it can't."""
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
        out = vid.VIDEOS / f"{sid}{key}.ios-{mode}-{tag}.mp4"
        with self._ios_lock(out):
            newest = max(p.stat().st_mtime for p in [video, *sounds])
            made = not (out.exists() and out.stat().st_mtime >= newest)
            if made:
                if not self._ios_make(video, sounds, vmap, out, name):
                    return None
                for old in vid.VIDEOS.glob(f"{sid}{key}.ios-{mode}-*.mp4"):  # made for an earlier video timeline
                    if old != out:
                        fs.delete(old)
            else:
                self._ios_used(out)
        if made:
            self._ios_prune(out)
        if made and other and mode != "full":  # the other karaoke mode, ready for when the guide vocal is switched
            twin = f"{sid}{key}~{'off' if mode == 'on' else 'on'}.mp4"
            threading.Thread(target=self._ios_video, args=(twin, False), daemon=True).start()
        return out

    def _ios_make(self, video, sounds, vmap, out, name):
        info = vid.probe(sounds[0])
        length = info.get("duration") or 0
        copy = not vmap and any(v.get("codec") == "h264" for v in vid.probe(video).get("video", []))
        args = ["-i", str(video)] + [x for p in sounds for x in ("-i", str(p))]
        audio = "[1:a][2:a]amix=inputs=2:normalize=0:duration=longest[ao]" if len(sounds) == 2 else "[1:a]anull[ao]"
        if copy:
            args += ["-filter_complex", audio, "-map", "0:v:0", "-map", "[ao]", "-c:v", "copy"]
        else:
            args += ["-filter_complex", f"{_video_part(vmap, length)};{audio}", "-map", "[vo]", "-map", "[ao]",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "21"]
        if length:
            args += ["-t", f"{length:.3f}"]  # the song's length (the video may be longer or shorter)
        tmp = out.with_name(out.stem + ".part.mp4")
        args += ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)]
        r = _ffmpeg(args, 1800)
        if r.returncode or not tmp.exists():
            print("video for iPhone:", name, (r.stderr or "")[-300:])
            fs.delete(tmp)
            return False
        fs.move(tmp, out)
        print(f"video for iPhone: {out.name} made ({'copied' if copy else 'made again'})")
        return True
