"""The studio's effects for a mix: the voice chain (low cut, tone, evening out), then echo and reverb."""


# The Studio's effects, the same in the window (studio.js) and in the exported mix: echo = two repeats a beat apart
# (or 3/8 s without a tempo); reverb = a room made of short repeats. Amounts 0-1.
REVERB_TAPS = [(0.023, 0.50), (0.037, 0.44), (0.051, 0.40), (0.067, 0.35), (0.083, 0.31), (0.101, 0.27),
               (0.127, 0.23), (0.151, 0.19), (0.179, 0.16), (0.211, 0.13), (0.251, 0.10), (0.293, 0.08)]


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
    rev = max(0.0, min(1.0, float(l.get("reverb") or 0)))
    if rev > 0.01:
        taps += [(t, g * rev) for t, g in REVERB_TAPS]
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
