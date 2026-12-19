"""Missed singing: after lyrics are written down from the singing, the parts where someone sings but no line was
written (fast singing, a quiet first line, a part the speech model skipped or "heard" as a sign-off) are listened to
again on their own: cut from the separated voice, slowed down (same pitch) so fast words come apart, and written down
with the lines around them as a hint. What it finds is added as new lines, in place. Runs on its own only for lyrics
that came from a transcription (never over pasted or edited lyrics)."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import lyrics as lyr
from infra import fs
from paths import APP, NO_WINDOW, VOCALS_DIR, env, python
from plat import P

import media

SR = 16000
SLOW = 0.8          # the parts are played at 80 % speed for the speech model
MIN_GAP = 1.0       # seconds of singing with no line before it's listened to again
EDGE = 0.4          # seconds kept on each side of a part
SPACE = 1.2         # silence between parts in the clip the speech model hears


def _voice(path):
    import numpy as np
    p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    return np.frombuffer(p.stdout, np.float32)


def sung_parts(x, hop=0.05):
    """Where the separated voice is singing: [(start, end)] in seconds (loud enough for a while, short breaks
    bridged)."""
    import numpy as np
    n = int(hop * SR)
    if len(x) < n * 10:
        return []
    frames = x[: len(x) // n * n].reshape(-1, n)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    loud = np.percentile(rms, 95)
    on = rms > max(0.01, loud * 0.12)
    parts, start = [], None
    for i, v in enumerate(on):
        t = i * hop
        if v and start is None:
            start = t
        elif not v and start is not None:
            parts.append([start, t])
            start = None
    if start is not None:
        parts.append([start, len(on) * hop])
    merged = []
    for a, b in parts:  # breaths and short pauses don't split a part
        if merged and a - merged[-1][1] < 0.35:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged if b - a >= 0.3]


def missed(parts, lines, min_gap=MIN_GAP):
    """The stretches of singing that no line covers (a line covers its time and 0.3 s on each side)."""
    cover = sorted((l["start"] - 0.3, (l["end"] or l["start"]) + 0.3) for l in lines if l.get("start") is not None)
    out = []
    for a, b in parts:
        cur = a
        for c0, c1 in cover:
            if c1 <= cur or c0 >= b:
                continue
            if c0 - cur >= min_gap:
                out.append((cur, c0))
            cur = max(cur, c1)
        if b - cur >= min_gap:
            out.append((cur, b))
    return out


class MissedSingingApi:
    def fill_missed_singing(self, sid, lines=None):
        """Listens again to the singing no line covers. lines: the lines to check (default: the song's); returns the
        lines with what was found added, or None when nothing was added (or there's no separated voice yet)."""
        s = self.store.song(sid)
        voice = VOCALS_DIR / f"{sid}.flac"
        if not s or not voice.exists():
            return None
        lines = lines if lines is not None else self.store.lines(sid)
        x = _voice(voice)
        gaps = missed(sung_parts(x), lines)
        if not gaps:
            return None
        import numpy as np
        dur = len(x) / SR
        pieces, clip, at = [], [], 0.0  # (time in the clip, time in the song, length in the song)
        gap = np.zeros(int(SPACE * SR), np.float32)
        for a, b in gaps:
            a, b = max(0.0, a - EDGE), min(dur, b + EDGE)
            pieces.append((at, a, b - a))
            clip.append(x[int(a * SR):int(b * SR)])
            clip.append(gap)
            at += (b - a) / SLOW + SPACE
        tmp = Path(tempfile.gettempdir()) / f"lyricards-missed-{sid}"
        raw, slow, out = tmp.with_suffix(".f32"), tmp.with_suffix(".wav"), tmp.with_suffix(".json")
        raw.write_bytes(np.concatenate(clip).astype(np.float32).tobytes())
        try:
            subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(raw),
                            "-af", f"atempo={SLOW}", str(slow)], check=True, timeout=300, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            device = {"on": "cuda", "off": "cpu"}.get(self.settings.get("gpu"), "auto")
            model = self.settings.get("model") or "turbo"
            if P.procs.in_process:  # a phone: the same step as a thread (plat/inproc.py)
                from infra.workers import WorkerFailed, run_worker
                try:
                    run_worker("transcribe", {"audio": str(slow), "lang": s.get("lang") or "auto", "model": model,
                                              "device": device, "out": str(out)})
                except WorkerFailed as e:
                    print("missed singing: the speech model failed:", e)
                    return None
            else:
                p = subprocess.run([python(), str(APP / "transcribe.py"), str(slow), s.get("lang") or "auto", model, device,
                                    str(out), str(os.getpid())], capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", env=env(), timeout=1800, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
                if p.returncode != 0:
                    print("missed singing: the speech model failed:", (p.stdout or "")[-300:])
                    return None
            if not out.exists():
                return None
            words = json.loads(out.read_text(encoding="utf-8")).get("words") or []
        finally:
            for f in (raw, slow, out):
                fs.delete(f)
        found = []  # each word back at its time in the song, kept only inside the part it was heard in
        for w in words:
            for c0, a, length in pieces:
                if c0 - 0.05 <= w["s"] <= c0 + length / SLOW + 0.05:
                    s0 = a + (w["s"] - c0) * SLOW
                    e0 = a + (w["e"] - c0) * SLOW
                    if a <= s0 <= a + length:
                        found.append({**w, "s": round(s0, 2), "e": round(min(e0, a + length), 2)})
                    break
        new = [l for l in lyr.lines_from_transcript(found)
               if l["text"].strip() and _sure(found, l) and not _same_as_near(l, lines)
               and not lyr.looped(l["text"]) and not lyr.too_fast(l)]  # a loop in the noise isn't singing
        print(f"missed singing {sid}: {len(gaps)} part(s) listened to again, {len(new)} line(s) found")
        if not new:
            return None
        # a found line can continue a held sound the line before it was still singing: one line
        return lyr.join_held(sorted(lines + new, key=lambda l: l["start"] if l.get("start") is not None else 1e9))


def _sure(words, line):
    """The speech model was fairly sure of the words of a line it found (not a guess in the noise)."""
    ps = [w.get("p", 1) for w in words if line["start"] - 0.01 <= w["s"] <= line["end"] + 0.01]
    return bool(ps) and sum(ps) / len(ps) >= 0.35


def _same_as_near(line, lines):
    """The line repeats one right next to it (heard twice, at the edge of a part)."""
    t = "".join(line["text"].split())
    return any("".join((l["text"] or "").split()) == t and abs((l.get("start") or 0) - line["start"]) < 6 for l in lines)
