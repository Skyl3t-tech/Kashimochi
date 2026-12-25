"""The studio's effects for a mix: the voice chain (low cut, tone, evening out), then echo and reverb."""


import math
import subprocess

from paths import NO_WINDOW, WEB

# The Studio's effects, the same in the window (studio.js) and in the exported mix: echo = two repeats a beat apart
# (or 3/8 s without a tempo); reverb = a room (x.room: room, hall or plate), the track convolved with that room's
# impulse response (app/web/ir/<room>.wav, made by build/make_ir.py) and added at x.reverb (0-1) times ROOM_WET.
# ROOM_GAIN brings each file to the same loudness (its energy to 1); the window uses the same numbers.
ROOMS = ("room", "hall", "plate")
ROOM_GAIN = {"room": 0.0811, "hall": 0.0503, "plate": 0.0513}
ROOM_LEN = {"room": 1.3, "hall": 3.4, "plate": 2.6}
ROOM_WET = 0.6


def studio_fx(l, bpm, length):
    """ffmpeg filters for a layer's fades, voice chain, echo and reverb (after its trim)."""
    out = ""
    fi, fo = max(0.0, float(l.get("fade_in") or 0)), max(0.0, float(l.get("fade_out") or 0))
    if fi > 0.01:
        out += f",afade=t=in:st=0:d={fi:.3f}"
    if fo > 0.01 and length < 1e8:
        out += f",afade=t=out:st={max(0.0, length - fo):.3f}:d={fo:.3f}"
    out += studio_tone(l)
    taps = []
    echo = max(0.0, min(1.0, float(l.get("echo") or 0)))
    if echo > 0.01:
        d = 60 / bpm if bpm > 0 else 0.375
        taps += [(d, 0.5 * echo), (2 * d, 0.25 * echo)]
    if taps:
        out += ",apad=pad_dur=1.5,aecho=1:1:" + "|".join(f"{t * 1000:.0f}" for t, _ in taps) + ":" + "|".join(f"{g:.3f}" for _, g in taps)
    return out


# The voice chain, the same as the window's (studio-fx.js): low cut at 90 Hz; warmth (low shelf, 200 Hz), body (peak,
# 1 kHz), air (high shelf, 6 kHz) in dB; "Even out" 0-1 = a compressor (threshold -10 to -34 dB, ratio 1.5 to 6, the
# level brought back up by half of what it takes off).
def comp_of(a):
    threshold, ratio = -10 - 24 * a, 1.5 + 4.5 * a
    return threshold, ratio, -threshold * (1 - 1 / ratio) * 0.5


def studio_tone(l):
    """ffmpeg filters for a layer's voice chain (before its echo and reverb)."""
    out = ""
    if l.get("lowcut"):
        out += ",highpass=f=90:p=2"
    for key, kind, hz in (("low", "lowshelf", 200), ("mid", "equalizer", 1000), ("high", "highshelf", 6000)):
        g = max(-12.0, min(12.0, float(l.get(key) or 0)))
        if abs(g) < 0.05:
            continue
        out += f",equalizer=f={hz}:t=q:w=0.9:g={g:.2f}" if kind == "equalizer" else f",{kind}=f={hz}:g={g:.2f}"
    a = max(0.0, min(1.0, float(l.get("comp") or 0)))
    if a > 0.01:
        th, ratio, mk = comp_of(a)
        lin = lambda d: 10 ** (d / 20)  # noqa: E731
        out += (f",acompressor=threshold={max(0.000976563, lin(th)):.5f}:ratio={ratio:.2f}:attack=5:release=150:knee=2"
                f":makeup={min(64.0, lin(mk)):.4f}")
    return out


# The volume line of a track (automation): points [[song time, dB]], the level between two points changing in a
# straight line (in gain, as the window's linearRampToValueAtTime does), the first point's level before it and the
# last one's after it. -36 dB or less = silent.
AUTO_FLOOR = -36.0


def auto_gain(db):
    db = max(AUTO_FLOOR, min(6.0, float(db)))
    return 0.0 if db <= AUTO_FLOOR else 10 ** (db / 20)


def studio_auto(points, offset=0.0):
    """An ffmpeg volume filter following a track's volume line ("" when it has none); offset: the song time of the
    stream's time 0 (a clip's place in the song)."""
    pts = sorted(([float(t), auto_gain(d)] for t, d in (p[:2] for p in points or [] if len(p) >= 2)), key=lambda p: p[0])[:400]
    if not pts:
        return ""
    T = f"(t+{float(offset):.4f})"
    expr = f"{pts[-1][1]:.5f}"
    for (t0, g0), (t1, g1) in reversed(list(zip(pts, pts[1:]))):
        seg = f"{g0:.5f}" if t1 - t0 < 1e-4 else f"{g0:.5f}+{g1 - g0:.5f}*({T}-{t0:.4f})/{t1 - t0:.4f}"
        expr = f"if(lt({T},{t1:.4f}),{seg},{expr})"
    expr = f"if(lt({T},{pts[0][0]:.4f}),{pts[0][1]:.5f},{expr})"
    return f",volume='{expr}':eval=frame"


def studio_pan(pan, mono=False):
    """An ffmpeg pan filter with the window's own pan law (Web Audio's StereoPannerNode, equal power), so a mix comes out
    with each track as loud, and in the same place, as it was heard: a voice (one channel) in the middle is 3 dB down on
    each side; two channels are left as they are in the middle, and move into the other side."""
    pan = max(-1.0, min(1.0, float(pan or 0)))
    if mono:
        a = (pan + 1) * math.pi / 4
        return f"pan=stereo|c0={math.cos(a):.4f}*c0|c1={math.sin(a):.4f}*c0"
    if pan <= 0:
        a = (pan + 1) * math.pi / 2
        return f"pan=stereo|c0=c0+{math.cos(a):.4f}*c1|c1={math.sin(a):.4f}*c1"
    a = pan * math.pi / 2
    return f"pan=stereo|c0={math.cos(a):.4f}*c0|c1=c1+{math.sin(a):.4f}*c0"


_afir_opt = None


def afir_opts(ffmpeg):
    """afir without any gain of its own (the IR used as it is): 'irnorm=-1' in newer ffmpeg, 'gtype=none' in older."""
    global _afir_opt
    if _afir_opt is None:
        try:
            h = subprocess.run([ffmpeg, "-hide_banner", "-h", "filter=afir"], capture_output=True, text=True, timeout=30,
                               creationflags=NO_WINDOW, stdin=subprocess.DEVNULL).stdout
        except (OSError, subprocess.SubprocessError):
            h = ""
        _afir_opt = "irnorm=-1" if "irnorm" in h else "gtype=none" if "gtype" in h else ""
    return _afir_opt


def studio_room(x, ins, f, label, ffmpeg):
    """A part's filters (f, ending in its output label) with the track's room after them, when it has reverb: the
    room's file added to the inputs (ins), the part split into dry and wet, the wet convolved and mixed back in."""
    rev = max(0.0, min(1.0, float(x.get("reverb") or 0)))
    if rev <= 0.01:
        return f
    room = x.get("room") if x.get("room") in ROOMS else "hall"
    j = len(ins) // 2
    ins += ["-i", str(WEB / "ir" / f"{room}.wav")]
    b, opt = label[1:-1], afir_opts(ffmpeg)
    wet = rev * ROOM_WET * ROOM_GAIN[room]
    return (f[:-len(label)] + f",apad=pad_dur={ROOM_LEN[room]:.1f}[{b}x];[{b}x]asplit=2[{b}d][{b}w];"
            f"[{j}:a]aformat=sample_fmts=fltp:channel_layouts=stereo[{b}i];[{b}w][{b}i]afir=dry=1:wet=1{':' + opt if opt else ''}[{b}r];"
            f"[{b}d][{b}r]amix=inputs=2:weights='1 {wet:.5f}':normalize=0{label}")
